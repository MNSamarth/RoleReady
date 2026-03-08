"""
Confluence data ingestion service.
Fetches Confluence pages, converts to plaintext, chunks, creates embeddings, and stores in PGVector.
"""
import os
import uuid
import time
import logging
from typing import List, Dict, Any
from dotenv import load_dotenv
from atlassian import Confluence
import html2text
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.supabase import get_service_role_client
from app.core.embeddings import embed_batch_with_retries, chunked
from app.models.embedding import Embedding

load_dotenv()
logger = logging.getLogger(__name__)

# ---------- CONFIG ----------
CONFLUENCE_URL = os.getenv("CONFLUENCE_URL")
CONFLUENCE_EMAIL = os.getenv("CONFLUENCE_EMAIL")
CONFLUENCE_API_TOKEN = os.getenv("CONFLUENCE_API_TOKEN")
BATCH_SIZE = 32
# EMBEDDING_MODEL managed in app.core.embeddings
# SUPABASE_URL/KEY managed in app.core.supabase
# ----------------------------

# Init Supabase client
supabase = get_service_role_client()


def get_confluence_client() -> Confluence:
    """Initialize and return Confluence client."""
    if not all([CONFLUENCE_URL, CONFLUENCE_EMAIL, CONFLUENCE_API_TOKEN]):
        raise RuntimeError(
            "Confluence credentials not configured. Set CONFLUENCE_URL, CONFLUENCE_EMAIL, and CONFLUENCE_API_TOKEN environment variables."
        )
    return Confluence(
        url=CONFLUENCE_URL,
        username=CONFLUENCE_EMAIL,
        password=CONFLUENCE_API_TOKEN,
        cloud=True
    )


def confluence_to_plaintext(html_content: str) -> str:
    """Convert Confluence HTML/storage format to plaintext."""
    if not html_content:
        return ""
    
    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = True
    h.body_width = 0  # Don't wrap lines
    return h.handle(html_content).strip()


def fetch_confluence_page_content(confluence_client: Confluence, page_id: str) -> Dict[str, Any]:
    """Fetch and parse a single Confluence page."""
    try:
        page = confluence_client.get_page_by_id(
            page_id,
            expand="body.storage,version,space,ancestors"
        )
        
        title = page.get("title", "")
        body_html = page.get("body", {}).get("storage", {}).get("value", "")
        body_text = confluence_to_plaintext(body_html)
        
        full_content = f"Page: {title}\n\n{body_text}"
        
        space = page.get("space", {})
        version_info = page.get("version", {})
        
        base_url = CONFLUENCE_URL.rstrip("/wiki")
        page_url = f"{base_url}/wiki/spaces/{space.get('key', '')}/pages/{page_id}"
        
        metadata = {
            "page_id": page_id,
            "title": title,
            "source_url": page_url,
            "space_key": space.get("key", ""),
            "space_name": space.get("name", ""),
            "version": version_info.get("number", 1),
            "created_by": version_info.get("by", {}).get("displayName", ""),
            "last_updated": version_info.get("when", "")
        }
        
        return {
            "content": full_content,
            "metadata": metadata
        }
    except Exception as e:
        logger.error("Error fetching Confluence page %s: %s", page_id, e)
        raise e


def fetch_confluence_pages_for_space(confluence_client: Confluence, space_key: str, max_results: int = 1000) -> List[Dict[str, Any]]:
    """Fetch all pages in a Confluence space."""
    logger.info("Fetching Confluence pages for space %s...", space_key)
    start = 0
    limit = 50
    all_pages = []
    
    while start < max_results:
        try:
            result = confluence_client.get_all_pages_from_space(
                space=space_key,
                start=start,
                limit=limit,
                expand="version"
            )
            if not result:
                break
            
            for page in result:
                page_id = page["id"]
                try:
                    page_data = fetch_confluence_page_content(confluence_client, page_id)
                    all_pages.append(page_data)
                except Exception as e:
                    logger.warning("Skipping page %s due to error: %s", page_id, e)
            
            start += len(result)
            if len(result) < limit:
                break
        except Exception as e:
            logger.error("Error fetching pages at offset %d: %s", start, e)
            break
            
    logger.info("Fetched %d total pages from Confluence", len(all_pages))
    return all_pages


def process_batch(batch, project_id):
    """Embed and prepare rows for Supabase insertion."""
    texts = [d.page_content for d in batch]
    embeddings = embed_batch_with_retries(texts)

    rows = []
    for idx, (doc, emb) in enumerate(zip(batch, embeddings)):
        doc_id = str(uuid.uuid4())
        metadata = doc.metadata or {}
        metadata["excerpt"] = doc.page_content[:512]

        embedding_record = Embedding(
            id=uuid.UUID(doc_id),
            vectors=emb,
            chunk_index=doc.metadata.get("start_index", idx) if doc.metadata else idx,
            metadata=metadata,
            project_id=project_id,
            document_id=None,
            source='confluence', # Explicitly tracking confluence
            content=doc.page_content
        )

        rows.append(embedding_record.model_dump(mode='json'))
    return rows


def process_confluence_space(project_id: str, space_key: str):
    """
    Main function to process all Confluence pages in a space sequentially.
    Matches the pattern and payload of github_embeddings.py.
    """
    logger.info("Starting Confluence ingestion for space %s (project_id=%s)", space_key, project_id)

    # 1. Delete existing embeddings for this project and source='confluence'
    try:
        logger.info("Deleting existing 'confluence' embeddings for project %s...", project_id)
        supabase.schema("RoleReady").table("embedding").delete().eq("project_id", project_id).eq("source", "confluence").execute()
    except Exception as e:
        logger.error("Error deleting existing embeddings: %s", e)
        pass

    start = time.time()
    
    # Init client
    confluence_client = get_confluence_client()
    
    # 2. Fetch content
    try:
        pages = fetch_confluence_pages_for_space(confluence_client, space_key)
    except Exception as e:
        logger.error("Failed to fetch Confluence space %s: %s", space_key, e)
        raise e

    if not pages:
        logger.warning("No pages found in Confluence space %s", space_key)
        return {"inserted_count": 0, "elapsed_seconds": time.time() - start}

    # 3. Chunk content using standard text splitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True
    )
    
    docs = []
    for page in pages:
        page_docs = text_splitter.create_documents(
            [page["content"]], 
            metadatas=[page["metadata"]]
        )
        docs.extend(page_docs)
        
    logger.info("Created %d document chunks", len(docs))

    # 4. Prepare batches
    batches = list(chunked(docs, BATCH_SIZE))
    logger.info("Prepared %d batches (batch_size=%d)", len(batches), BATCH_SIZE)

    inserted = 0
    embed_errors = 0
    db_errors = 0

    # 5. Process sequentially
    for i, batch in enumerate(batches):
        try:
            rows = process_batch(batch, project_id)
        except Exception as e:
            embed_errors += 1
            logger.error("[batch %d] embedding failed: %s", i, e)
            continue

        try:
            if rows:
                resp = supabase.schema("RoleReady").table("embedding").insert(rows).execute()
                inserted += len(resp.data)
                logger.info("[batch %d] inserted %d rows (total=%d)", i, len(resp.data), inserted)
        except Exception as e:
            db_errors += 1
            logger.error("[batch %d] DB insert failed: %s: %s", i, type(e).__name__, e)

    end = time.time()
    elapsed = end - start
    logger.info("Done. Inserted %d rows in %.2fs (embed_errors=%d, db_errors=%d)", inserted, elapsed, embed_errors, db_errors)

    if inserted == 0 and len(docs) > 0:
        if embed_errors > 0:
            logger.error("Embedding generation failed for all %d batches.", len(batches))
        if db_errors > 0:
            logger.error("All %d database inserts failed. Check Supabase permissions.", db_errors)
        raise RuntimeError(f"Ingestion produced {len(docs)} chunks but 0 were saved to the database")

    return {"inserted_count": inserted, "elapsed_seconds": elapsed}


if __name__ == "__main__":
    # Test run
    TEST_PROJECT_ID = "62b9636b-f43c-4b3a-9ee2-14da954368b9"
    TEST_SPACE_KEY = "DOCS"
    try:
        result = process_confluence_space(TEST_PROJECT_ID, TEST_SPACE_KEY)
        print(f"Result: {result}")
    except Exception as e:
        print(f"Test failed: {e}")
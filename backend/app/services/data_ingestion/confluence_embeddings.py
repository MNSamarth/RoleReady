"""
Confluence data ingestion service.
Fetches Confluence pages, converts to plaintext, chunks, creates embeddings, and stores in PGVector.
"""
import os
import uuid
import hashlib
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
from atlassian import Confluence
import html2text

from app.core.supabase import get_supabase_client
from app.core.embeddings import embed_batch_with_retries, chunked
from app.core.chunking import chunk_text_with_metadata
from app.models.embedding import Embedding
from app.services.data_ingestion.ingestion_audit import (
    create_ingestion_run,
    update_ingestion_run,
    create_file_status,
    update_file_status,
    complete_ingestion_run
)
from app.services.data_ingestion.jira_embeddings import generate_deterministic_id

load_dotenv()

# Configuration
CONFLUENCE_URL = os.getenv("CONFLUENCE_URL")
CONFLUENCE_EMAIL = os.getenv("CONFLUENCE_EMAIL")
CONFLUENCE_API_TOKEN = os.getenv("CONFLUENCE_API_TOKEN")
BATCH_SIZE = 32
MAX_WORKERS = 4

supabase = get_supabase_client()


def get_confluence_client() -> Confluence:
    """
    Initialize and return Confluence client.
    
    Raises:
        RuntimeError: If Confluence credentials are not configured
    """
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
    """
    Convert Confluence HTML/storage format to plaintext.
    
    Args:
        html_content: HTML content from Confluence
    
    Returns:
        Plain text string
    """
    if not html_content:
        return ""
    
    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = True
    h.body_width = 0  # Don't wrap lines
    
    return h.handle(html_content).strip()


def fetch_confluence_page_content(confluence_client: Confluence, page_id: str) -> Dict[str, Any]:
    """
    Fetch and parse a single Confluence page.
    
    Args:
        confluence_client: Authenticated Confluence client
        page_id: Confluence page ID
    
    Returns:
        Dict with page content and metadata
    """
    try:
        page = confluence_client.get_page_by_id(
            page_id,
            expand="body.storage,version,space,ancestors"
        )
        
        # Extract content
        title = page.get("title", "")
        body_html = page.get("body", {}).get("storage", {}).get("value", "")
        body_text = confluence_to_plaintext(body_html)
        
        # Combine title and content
        full_content = f"Page: {title}\n\n{body_text}"
        
        # Build metadata
        space = page.get("space", {})
        version_info = page.get("version", {})
        
        # Build page URL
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
            "metadata": metadata,
            "page_id": page_id,
            "title": title
        }
    
    except Exception as e:
        print(f"Error fetching Confluence page {page_id}: {e}")
        raise


def fetch_confluence_pages_for_space(
    confluence_client: Confluence,
    space_key: str,
    max_results: int = 1000
) -> List[Dict[str, Any]]:
    """
    Fetch all pages in a Confluence space.
    
    Args:
        confluence_client: Authenticated Confluence client
        space_key: Confluence space key
        max_results: Maximum number of pages to fetch
    
    Returns:
        List of page content dicts
    """
    print(f"Fetching Confluence pages for space {space_key}...")
    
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
            
            # Fetch full content for each page
            for page in result:
                page_id = page["id"]
                try:
                    page_data = fetch_confluence_page_content(confluence_client, page_id)
                    all_pages.append(page_data)
                    print(f"Fetched page: {page_data['title']}")
                except Exception as e:
                    print(f"Skipping page {page_id} due to error: {e}")
            
            start += len(result)
            
            # Check if we've reached the end
            if len(result) < limit:
                break
        
        except Exception as e:
            print(f"Error fetching pages at offset {start}: {e}")
            break
    
    print(f"Fetched {len(all_pages)} total pages")
    return all_pages


def process_confluence_page_batch(
    pages_batch: List[Dict[str, Any]],
    project_id: str,
    run_id: str
) -> tuple:
    """
    Process a batch of Confluence pages: chunk, embed, and prepare for insertion.
    
    Returns:
        Tuple of (embedding_rows, file_status_updates)
    """
    embedding_rows = []
    file_status_updates = []
    
    for page_data in pages_batch:
        page_id = page_data["page_id"]
        title = page_data["title"]
        content = page_data["content"]
        base_metadata = page_data["metadata"]
        
        # Create file status record
        file_status_id = create_file_status(
            run_id=run_id,
            file_name=f"Confluence Page: {title}",
            source_type="confluence",
            source_url=base_metadata["source_url"]
        )
        
        try:
            # Chunk the content
            chunks = chunk_text_with_metadata(
                text=content,
                metadata=base_metadata
            )
            
            if not chunks:
                update_file_status(file_status_id, status="failed", error_message="No chunks created")
                continue
            
            # Extract text from chunks
            texts = [chunk.page_content for chunk in chunks]
            
            # Generate embeddings
            embeddings = embed_batch_with_retries(texts)
            
            # Create embedding records
            for idx, (chunk, embedding_vector) in enumerate(zip(chunks, embeddings)):
                embedding_id = generate_deterministic_id(
                    project_id=project_id,
                    source="confluence",
                    identifier=page_id,
                    chunk_index=idx
                )
                
                chunk_metadata = chunk.metadata.copy()
                chunk_metadata["chunk_index"] = idx
                chunk_metadata["total_chunks"] = len(chunks)
                chunk_metadata["excerpt"] = chunk.page_content[:512]
                
                embedding_record = Embedding(
                    id=embedding_id,
                    vectors=embedding_vector,
                    chunk_index=idx,
                    metadata=chunk_metadata,
                    project_id=uuid.UUID(project_id),
                    document_id=None,
                    source="confluence"
                )
                
                embedding_rows.append(embedding_record.model_dump(mode='json'))
            
            # Mark file as completed
            update_file_status(file_status_id, status="completed", chunks_created=len(chunks))
            file_status_updates.append({"status": "success", "chunks": len(chunks)})
        
        except Exception as e:
            print(f"Error processing page {title}: {e}")
            update_file_status(file_status_id, status="failed", error_message=str(e))
            file_status_updates.append({"status": "failed", "chunks": 0})
    
    return embedding_rows, file_status_updates


def process_confluence_space(project_id: str, space_key: str) -> Dict[str, Any]:
    """
    Main function to process all Confluence pages in a space.
    
    Args:
        project_id: RoleReady project UUID
        space_key: Confluence space key
    
    Returns:
        Dict with ingestion statistics
    """
    print(f"Starting Confluence ingestion for project {project_id}, space: {space_key}")
    
    # Create ingestion run
    run_id = create_ingestion_run(
        project_id=project_id,
        run_type="confluence",
        metadata={"space_key": space_key}
    )
    
    try:
        # Initialize Confluence client
        confluence_client = get_confluence_client()
        
        # Delete existing Confluence embeddings for this project (idempotency)
        print(f"Deleting existing Confluence embeddings for project {project_id}...")
        try:
            supabase.schema("RoleReady").table("embedding").delete()\
                .eq("project_id", project_id)\
                .eq("source", "confluence")\
                .execute()
        except Exception as e:
            print(f"Error deleting existing embeddings: {e}")
        
        # Fetch all pages
        pages = fetch_confluence_pages_for_space(confluence_client, space_key)
        
        if not pages:
            print("No pages found")
            complete_ingestion_run(run_id, success=True)
            return {"inserted_count": 0, "pages_processed": 0}
        
        # Update run with total documents
        update_ingestion_run(run_id, total_documents=len(pages))
        
        # Process in batches
        page_batches = list(chunked(pages, BATCH_SIZE))
        total_inserted = 0
        successful_pages = 0
        failed_pages = 0
        total_chunks = 0
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {
                executor.submit(process_confluence_page_batch, batch, project_id, run_id): idx
                for idx, batch in enumerate(page_batches)
            }
            
            for future in as_completed(futures):
                batch_idx = futures[future]
                try:
                    embedding_rows, file_updates = future.result()
                    
                    # Count successes and failures
                    for update in file_updates:
                        if update["status"] == "success":
                            successful_pages += 1
                            total_chunks += update["chunks"]
                        else:
                            failed_pages += 1
                    
                    # Insert embeddings
                    if embedding_rows:
                        try:
                            supabase.schema("RoleReady").table("embedding").insert(embedding_rows).execute()
                            total_inserted += len(embedding_rows)
                            print(f"[batch {batch_idx}] Inserted {len(embedding_rows)} embeddings (total={total_inserted})")
                        except Exception as e:
                            print(f"[batch {batch_idx}] DB insert failed: {e}")
                            failed_pages += len(file_updates)
                
                except Exception as e:
                    print(f"[batch {batch_idx}] Processing failed: {e}")
                    failed_pages += len(page_batches[batch_idx])
        
        # Update final run statistics
        update_ingestion_run(
            run_id=run_id,
            successful_documents=successful_pages,
            failed_documents=failed_pages,
            total_chunks=total_chunks
        )
        
        complete_ingestion_run(run_id, success=True)
        
        print(f"Confluence ingestion completed: {successful_pages} pages successful, {failed_pages} failed, {total_inserted} embeddings created")
        
        return {
            "inserted_count": total_inserted,
            "pages_processed": successful_pages,
            "pages_failed": failed_pages,
            "run_id": run_id
        }
    
    except Exception as e:
        print(f"Confluence ingestion failed: {e}")
        update_ingestion_run(run_id, error_message=str(e))
        complete_ingestion_run(run_id, success=False, error_message=str(e))
        raise


if __name__ == "__main__":
    # Test with your Confluence space key
    TEST_PROJECT_ID = "62b9636b-f43c-4b3a-9ee2-14da954368b9"
    TEST_SPACE_KEY = "DOCS"  # Replace with your actual Confluence space key
    
    result = process_confluence_space(TEST_PROJECT_ID, TEST_SPACE_KEY)
    print(f"Result: {result}")
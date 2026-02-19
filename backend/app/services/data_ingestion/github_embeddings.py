import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from gitingest import ingest
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.models.embedding import Embedding
from app.core.supabase import get_service_role_client
from app.core.embeddings import chunked, embed_batch_with_retries, EMBEDDING_MODEL

logger = logging.getLogger(__name__)

# ---------- CONFIG ----------
BATCH_SIZE = 32        # tune: 16 / 32 / 64
MAX_WORKERS = 4        # tune by CPU / Ollama setup
# EMBEDDING_MODEL managed in app.core.embeddings
# SUPABASE_URL/KEY managed in app.core.supabase
# ----------------------------

# Init Supabase client
supabase = get_service_role_client()

# ---------- helpers ----------


def process_batch(batch, project_id=None):
    texts = [d.page_content for d in batch]
    embeddings = embed_batch_with_retries(texts)

    rows = []
    for idx, (doc, emb) in enumerate(zip(batch, embeddings)):
        doc_id = str(uuid.uuid4())
        metadata = doc.metadata or {}
        metadata["excerpt"] = doc.page_content[:512]

        # Validate with Pydantic model
        embedding_record = Embedding(
            id=uuid.UUID(doc_id),
            vectors=emb,
            chunk_index=doc.metadata.get("start_index", idx) if doc.metadata else idx,
            metadata=metadata,
            project_id=project_id,
            document_id=None,
            source='github',
            content=doc.page_content
        )

        # Convert to dict for Supabase insertion (serialization of UUIDs handled by mode='json')
        rows.append(embedding_record.model_dump(mode='json'))
    return rows

def process_github_repo(project_id, repo_url):
    logger.info("Starting ingestion for %s (project_id=%s)", repo_url, project_id)

    # 1. Delete existing embeddings for this project and source='github'
    try:
        logger.info("Deleting existing 'github' embeddings for project %s...", project_id)
        supabase.schema("RoleReady").table("embedding").delete().eq("project_id", project_id).eq("source", "github").execute()
    except Exception as e:
        logger.error("Error deleting existing embeddings: %s", e)
        # Proceeding anyway? Or allow fail? Idempotency implies we should succeed in clean up.
        # But if table empty or permission issue, it might raise.
        # For now, print and proceed, or re-raise if strict.
        pass

    start = time.time()
    
    # Ingest repo
    try:
        summary, tree, content = ingest(repo_url)
    except Exception as e:
        logger.error("Failed to ingest repo %s: %s", repo_url, e)
        raise e

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True
    )

    # Chunk content
    docs = text_splitter.create_documents([content])
    logger.info("Created %d document chunks", len(docs))

    # Prepare batches
    batches = list(chunked(docs, BATCH_SIZE))
    logger.info("Prepared %d batches (batch_size=%d)", len(batches), BATCH_SIZE)

    inserted = 0
    embed_errors = 0
    db_errors = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(process_batch, batch, project_id): i
            for i, batch in enumerate(batches)
        }

        for future in as_completed(futures):
            batch_idx = futures[future]
            try:
                rows = future.result()
            except Exception as e:
                embed_errors += 1
                logger.error("[batch %d] embedding failed: %s", batch_idx, e)
                continue

            try:
                resp = supabase.schema("RoleReady").table("embedding").insert(rows).execute()
                inserted += len(resp.data)
                logger.info("[batch %d] inserted %d rows (total=%d)", batch_idx, len(resp.data), inserted)
            except Exception as e:
                db_errors += 1
                logger.error("[batch %d] DB insert failed: %s: %s", batch_idx, type(e).__name__, e)

    end = time.time()
    elapsed = end - start
    logger.info("Done. Inserted %d rows in %.2fs (embed_errors=%d, db_errors=%d)", inserted, elapsed, embed_errors, db_errors)

    if inserted == 0 and len(docs) > 0:
        if embed_errors > 0:
            raise RuntimeError(
                f"Embedding generation failed for all {len(batches)} batches. "
                f"Is the Ollama model '{EMBEDDING_MODEL}' running? (ollama run {EMBEDDING_MODEL})"
            )
        if db_errors > 0:
            raise RuntimeError(f"All {db_errors} database inserts failed. Check Supabase permissions.")
        raise RuntimeError(f"Ingestion produced {len(docs)} chunks but 0 were saved to the database")

    return {"inserted_count": inserted, "elapsed_seconds": elapsed}

if __name__ == "__main__":
    # Test run
    REPO_URL = "https://github.com/saiompal/championsleague"
    process_github_repo(None, REPO_URL)

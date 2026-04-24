import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from gitingest import ingest
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.core.embeddings import chunked
from app.core.exceptions import ExternalServiceError, InfraError, NotFoundError
from app.repositories.factory import build_embedding_repository
from app.services.data_ingestion.common import (
    build_remote_embedding_rows,
    delete_embeddings_for_scope,
    insert_embedding_rows,
    raise_if_no_embeddings_saved,
)

logger = logging.getLogger(__name__)

# ---------- CONFIG ----------
BATCH_SIZE = 32        # tune: 16 / 32 / 64
MAX_WORKERS = 4        # tune by CPU / Ollama setup
# EMBEDDING_MODEL managed in app.core.embeddings
# SUPABASE_URL/KEY managed in app.core.supabase
# ----------------------------

def process_batch(batch, project_id=None):
    return build_remote_embedding_rows(batch, project_id=project_id, source="github")


def _fetch_repo_content(repo_url: str, github_token: str | None = None) -> str:
    try:
        if github_token:
            _, _, content = ingest(repo_url, token=github_token)
        else:
            _, _, content = ingest(repo_url)
    except Exception as exc:
        raise ExternalServiceError(f"Failed to ingest repo {repo_url}: {exc}") from exc
    return content

def process_github_repo(project_id, repo_url, github_token=None):
    logger.info("Starting ingestion for %s (project_id=%s)", repo_url, project_id)
    embedding_repo = build_embedding_repository()

    logger.info("Deleting existing 'github' embeddings for project %s...", project_id)
    delete_embeddings_for_scope(embedding_repo, project_id=project_id, source="github")

    start = time.time()
    content = _fetch_repo_content(repo_url, github_token)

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
            except ExternalServiceError as exc:
                embed_errors += 1
                logger.error("[batch %d] embedding failed: %s", batch_idx, exc)
                continue

            try:
                inserted_count = insert_embedding_rows(embedding_repo, rows)
                inserted += inserted_count
                logger.info("[batch %d] inserted %d rows (total=%d)", batch_idx, inserted_count, inserted)
            except InfraError as exc:
                if "23503" in str(exc) and "project" in str(exc):
                    logger.warning("Project %s deleted during ingestion. Aborting GitHub.", project_id)
                    executor.shutdown(wait=False, cancel_futures=True)
                    raise NotFoundError(f"Project {project_id} deleted")
                db_errors += 1
                logger.error("[batch %d] DB insert failed: %s", batch_idx, exc)

    end = time.time()
    elapsed = end - start
    logger.info("Done. Inserted %d rows in %.2fs (embed_errors=%d, db_errors=%d)", inserted, elapsed, embed_errors, db_errors)

    raise_if_no_embeddings_saved(
        inserted=inserted,
        doc_count=len(docs),
        batch_count=len(batches),
        embed_errors=embed_errors,
        db_errors=db_errors,
        source_label=f"github repo {repo_url}",
    )

    return {"inserted_count": inserted, "elapsed_seconds": elapsed}

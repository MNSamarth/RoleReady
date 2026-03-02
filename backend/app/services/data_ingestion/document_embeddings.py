import logging
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List

from app.models.embedding import Embedding
from app.core.supabase import get_service_role_client
from app.core.embeddings import chunked, embed_batch_with_retries

logger = logging.getLogger(__name__)

# ---------- CONFIG ----------
BATCH_SIZE = 32
MAX_WORKERS = 4
# EMBEDDING_MODEL managed in app.core.embeddings
# SUPABASE_URL/KEY managed in app.core.supabase
DOCUMENT_FETCH_LIMIT = 1000   # safety cap per run
# ----------------------------

supabase = get_service_role_client()

# Helpers


def fetch_unprocessed_documents(project_id=None, document_ids=None, limit=DOCUMENT_FETCH_LIMIT, ignore_processed=False):
    """
    Returns a list of document dicts from RoleReady.documents.
    If ignore_processed=True, processed status is ignored (for re-ingestion).
    """
    q = supabase.schema("RoleReady").table("document").select("*")
    
    if not ignore_processed:
        q = q.eq("processed", False)
    
    if project_id:
        q = q.eq("project_id", project_id)
        
    if document_ids:
        q = q.in_("id", document_ids)
    
    # Apply limit only if we're not fetching specific IDs
    # (or if we are bulk re-processing, maybe we still want a limit? user said "all documents")
    if not document_ids:
        q = q.limit(limit)
        
    resp = q.execute()
    # resp.data is expected to be a list of dicts
    return resp.data

def insert_embeddings_batch(rows: List[dict]):
    """
    rows: list of dicts ready for insertion into RoleReady.embeddings (serialized JSON from Embedding.model_dump()).
    Returns (data, count) the supabase response.
    """
    resp = supabase.schema("RoleReady").table("embedding").insert(rows).execute()
    return resp.data

def mark_documents_processed(doc_ids: List[str]):
    """
    Mark document rows processed = true. Performs per-id update via Supabase.
    (Supabase Python client doesn't expose a bulk 'in' helper reliably, so we update per id.)
    """
    for doc_id in doc_ids:
        supabase.schema("RoleReady").table("document").update({"processed": True}).eq("id", doc_id).execute()

def prepare_embedding_rows_from_documents(docs_batch):
    """
    Given a batch of document dicts (each with id, project_id, content, chunk_index, metadata),
    return a list of dicts matching the Embedding model JSON shape.
    """
    texts = []
    doc_ids = []
    chunk_indexes = []
    metadatas = []
    project_ids = []
    for d in docs_batch:
        # If a document's content is large / needs chunking, split here and return multiple embedding rows.
        # For now we assume documents are pre-chunked.
        texts.append(d.get("content") or "")
        doc_ids.append(d["id"])
        chunk_indexes.append(d.get("chunk_index", 0))
        metadatas.append(d.get("metadata") or {})
        project_ids.append(d.get("project_id"))

    # embed
    embeddings = embed_batch_with_retries(texts)

    rows = []
    rows = []
    for doc_id, proj_id, ck, meta, emb, content_text in zip(doc_ids, project_ids, chunk_indexes, metadatas, embeddings, texts):
        emb_id = uuid.uuid4()
        # normalize metadata: keep excerpt small for storage
        meta = dict(meta) if meta else {}
        if "excerpt" not in meta:
            meta["excerpt"] = (texts[0][:512] if texts else "")  # small safety default; optional tweak
        
        # Determine source: use metadata 'source' if available, else default to 'uploads'
        source_val = meta.get("source", "uploads")

        embedding_record = Embedding(
            id=emb_id,
            project_id=uuid.UUID(proj_id) if proj_id else None,
            vectors=emb,
            chunk_index=ck,
            metadata=meta,
            document_id=uuid.UUID(doc_id),
            source=source_val,
            content=content_text
        )
        # model_dump(mode='json') yields JSON-serializable dict (UUIDs will be stringified)
        rows.append(embedding_record.model_dump(mode="json"))
    return rows, doc_ids

def process_documents_for_project(project_id=None, document_ids=None):
    if document_ids and not project_id:
        raise ValueError("project_id is required when document_ids are provided")

    # 1. Delete existing embeddings
    try:
        delete_q = supabase.schema("RoleReady").table("embedding").delete()
        if document_ids:
            # Delete only for specific docs
            logger.info("Deleting embeddings for %d documents...", len(document_ids))
            delete_q = delete_q.in_("document_id", document_ids)
            if project_id:
                delete_q = delete_q.eq("project_id", project_id)
        elif project_id:
            # Delete all 'uploads' for project
            logger.info("Deleting all 'uploads' embeddings for project %s...", project_id)
            delete_q = delete_q.eq("project_id", project_id).eq("source", "uploads")
        
        delete_q.execute()
    except Exception as e:
        logger.error("Error deleting existing embeddings: %s", e)
        # Proceed/Log

    # 2. Fetch documents (force fetch even if processed, since we just deleted embeddings)
    # If document_ids provided, we definitely want those.
    # If project_id provided without doc_ids, user implies "convert ALL documents".
    # So we set ignore_processed=True.
    docs = fetch_unprocessed_documents(project_id=project_id, document_ids=document_ids, ignore_processed=True)
    if not docs:
        logger.warning("No documents found to process.")
        return 0

    # Prepare batches (each batch is a list of docs)
    batches = list(chunked(docs, BATCH_SIZE))
    inserted_total = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        future_to_batch_idx = {ex.submit(prepare_embedding_rows_from_documents, b): i for i, b in enumerate(batches)}
        for fut in as_completed(future_to_batch_idx):
            batch_idx = future_to_batch_idx[fut]
            try:
                rows, doc_ids = fut.result()
            except Exception as e:
                logger.error("[batch %d] prepare failed: %s", batch_idx, e)
                continue

            if not rows:
                logger.warning("[batch %d] no rows prepared, skipping", batch_idx)
                continue

            # insert to embeddings table
            try:
                insert_embeddings_batch(rows)
                inserted_total += len(rows)
                logger.info("[batch %d] inserted %d embeddings (total=%d)", batch_idx, len(rows), inserted_total)
            except Exception as e:
                logger.error("[batch %d] DB insert failed: %s", batch_idx, e)
                # do not mark docs processed; they will be retried later
                continue

            # mark original documents processed
            try:
                mark_documents_processed(doc_ids)
            except Exception as e:
                logger.error("[batch %d] marking documents processed failed: %s", batch_idx, e)

    return inserted_total

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.services.data_ingestion.document_embeddings <project_id>")
        sys.exit(1)

    project_id_arg = sys.argv[1]
    start_ts = time.time()
    inserted = process_documents_for_project(project_id_arg)
    elapsed = time.time() - start_ts
    print(f"Done: inserted {inserted} embeddings in {elapsed:.2f}s")

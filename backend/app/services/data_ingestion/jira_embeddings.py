"""
Jira data ingestion service.
Fetches Jira issues, converts to plaintext, chunks, creates embeddings, and stores in PGVector.
"""
import os
import uuid
import time
import logging
from typing import List, Dict, Any
from dotenv import load_dotenv
from atlassian import Jira
import html2text
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.supabase import get_service_role_client
from app.core.embeddings import embed_batch_with_retries, chunked
from app.models.embedding import Embedding

load_dotenv()
logger = logging.getLogger(__name__)

# ---------- CONFIG ----------
JIRA_URL = os.getenv("JIRA_URL")
JIRA_EMAIL = os.getenv("JIRA_EMAIL")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")
BATCH_SIZE = 32
# EMBEDDING_MODEL managed in app.core.embeddings
# SUPABASE_URL/KEY managed in app.core.supabase
# ----------------------------

# Init Supabase client
supabase = get_service_role_client()


def get_jira_client() -> Jira:
    """Initialize and return Jira client."""
    if not all([JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN]):
        raise RuntimeError(
            "Jira credentials not configured. Set JIRA_URL, JIRA_EMAIL, and JIRA_API_TOKEN environment variables."
        )
    return Jira(
        url=JIRA_URL,
        username=JIRA_EMAIL,
        password=JIRA_API_TOKEN,
        cloud=True
    )


def adf_to_plaintext(adf_content: Any) -> str:
    """Convert Atlassian Document Format (ADF) to plaintext."""
    if not adf_content:
        return ""
    
    # If it's already a string, treat as HTML and convert
    if isinstance(adf_content, str):
        h = html2text.HTML2Text()
        h.ignore_links = False
        h.ignore_images = True
        return h.handle(adf_content).strip()
    
    # If it's ADF JSON, recursively extract text
    if isinstance(adf_content, dict):
        text_parts = []
        if adf_content.get("type") == "text":
            text_parts.append(adf_content.get("text", ""))
        if "content" in adf_content:
            for node in adf_content["content"]:
                text_parts.append(adf_to_plaintext(node))
        return " ".join(text_parts).strip()
    
    if isinstance(adf_content, list):
        return " ".join(adf_to_plaintext(item) for item in adf_content).strip()
    
    return str(adf_content)


def fetch_jira_issue_content(jira_client: Jira, issue_key: str) -> Dict[str, Any]:
    """Fetch and parse a single Jira issue."""
    try:
        issue = jira_client.issue(issue_key, expand="renderedFields")
        fields = issue["fields"]
        
        summary = fields.get("summary", "")
        description = adf_to_plaintext(fields.get("description", ""))
        
        comments = []
        if "comment" in fields and "comments" in fields["comment"]:
            for comment in fields["comment"]["comments"]:
                comment_text = adf_to_plaintext(comment.get("body", ""))
                author = comment.get("author", {}).get("displayName", "Unknown")
                comments.append(f"Comment by {author}: {comment_text}")
        
        content_parts = [
            f"Issue: {issue_key}",
            f"Summary: {summary}",
            f"\nDescription:\n{description}"
        ]
        if comments:
            content_parts.append(f"\nComments:\n" + "\n\n".join(comments))
        
        full_content = "\n".join(content_parts)
        
        metadata = {
            "issue_key": issue_key,
            "summary": summary,
            "source_url": f"{JIRA_URL}/browse/{issue_key}",
            "issue_type": fields.get("issuetype", {}).get("name", ""),
            "status": fields.get("status", {}).get("name", ""),
            "priority": fields.get("priority", {}).get("name", ""),
            "created": fields.get("created", ""),
            "updated": fields.get("updated", "")
        }
        
        return {
            "content": full_content,
            "metadata": metadata
        }
    except Exception as e:
        logger.error("Error fetching Jira issue %s: %s", issue_key, e)
        raise e


def fetch_jira_issues_for_project(jira_client: Jira, project_key: str, max_results: int = 1000) -> List[Dict[str, Any]]:
    """Fetch all issues for a Jira project."""
    jql = f"project = {project_key} ORDER BY created DESC"
    start_at = 0
    max_per_request = 50
    all_issues = []
    
    logger.info("Fetching Jira issues for project %s...", project_key)
    
    while start_at < max_results:
        try:
            results = jira_client.jql(
                jql,
                start=start_at,
                limit=max_per_request,
                fields="key"
            )
            issues = results.get("issues", [])
            if not issues:
                break
            
            for issue in issues:
                issue_key = issue["key"]
                try:
                    issue_data = fetch_jira_issue_content(jira_client, issue_key)
                    all_issues.append(issue_data)
                except Exception as e:
                    logger.warning("Skipping issue %s due to error: %s", issue_key, e)
            
            start_at += len(issues)
            if len(issues) < max_per_request:
                break
        except Exception as e:
            logger.error("Error fetching issues at offset %d: %s", start_at, e)
            break
            
    logger.info("Fetched %d total issues from Jira", len(all_issues))
    return all_issues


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
            source='jira',
            content=doc.page_content
        )

        rows.append(embedding_record.model_dump(mode='json'))
    return rows


def process_jira_project(project_id: str, jira_project_key: str):
    """
    Main function to process all Jira issues for a project sequentially.
    Matches the pattern and payload of github_embeddings.py.
    """
    logger.info("Starting Jira ingestion for %s (project_id=%s)", jira_project_key, project_id)

    # 1. Delete existing embeddings for this project and source='jira'
    try:
        logger.info("Deleting existing 'jira' embeddings for project %s...", project_id)
        supabase.schema("RoleReady").table("embedding").delete().eq("project_id", project_id).eq("source", "jira").execute()
    except Exception as e:
        logger.error("Error deleting existing embeddings: %s", e)
        pass

    start = time.time()
    
    # Init client
    jira_client = get_jira_client()
    
    # 2. Fetch content
    try:
        issues = fetch_jira_issues_for_project(jira_client, jira_project_key)
    except Exception as e:
        logger.error("Failed to fetch Jira project %s: %s", jira_project_key, e)
        raise e

    if not issues:
        logger.warning("No issues found in Jira project %s", jira_project_key)
        return {"inserted_count": 0, "elapsed_seconds": time.time() - start}

    # 3. Chunk content using standard text splitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True
    )
    
    docs = []
    for issue in issues:
        # Generate generic Document objects matching Langchain split
        issue_docs = text_splitter.create_documents(
            [issue["content"]], 
            metadatas=[issue["metadata"]]
        )
        docs.extend(issue_docs)
        
    logger.info("Created %d document chunks", len(docs))

    # 4. Prepare batches
    batches = list(chunked(docs, BATCH_SIZE))
    logger.info("Prepared %d batches (batch_size=%d)", len(batches), BATCH_SIZE)

    inserted = 0
    embed_errors = 0
    db_errors = 0

    # 5. Process sequentially (skipping threads as requested)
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
    TEST_JIRA_PROJECT_KEY = "PROJ"
    try:
        result = process_jira_project(TEST_PROJECT_ID, TEST_JIRA_PROJECT_KEY)
        print(f"Result: {result}")
    except Exception as e:
        print(f"Test failed: {e}")
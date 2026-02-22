"""
Jira data ingestion service.
Fetches Jira issues, converts to plaintext, chunks, creates embeddings, and stores in PGVector.
"""
import os
import uuid
import hashlib
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
from atlassian import Jira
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

load_dotenv()

# Configuration
JIRA_URL = os.getenv("JIRA_URL")
JIRA_EMAIL = os.getenv("JIRA_EMAIL")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")
BATCH_SIZE = 32
MAX_WORKERS = 4

supabase = get_supabase_client()


def get_jira_client() -> Jira:
    """
    Initialize and return Jira client.
    
    Raises:
        RuntimeError: If Jira credentials are not configured
    """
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
    """
    Convert Atlassian Document Format (ADF) to plaintext.
    
    Args:
        adf_content: ADF JSON structure or HTML string
    
    Returns:
        Plain text string
    """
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
        
        # Handle text nodes
        if adf_content.get("type") == "text":
            text_parts.append(adf_content.get("text", ""))
        
        # Recursively process content
        if "content" in adf_content:
            for node in adf_content["content"]:
                text_parts.append(adf_to_plaintext(node))
        
        return " ".join(text_parts).strip()
    
    if isinstance(adf_content, list):
        return " ".join(adf_to_plaintext(item) for item in adf_content).strip()
    
    return str(adf_content)


def fetch_jira_issue_content(jira_client: Jira, issue_key: str) -> Dict[str, Any]:
    """
    Fetch and parse a single Jira issue.
    
    Args:
        jira_client: Authenticated Jira client
        issue_key: Jira issue key (e.g., 'PROJ-123')
    
    Returns:
        Dict with issue content and metadata
    """
    try:
        issue = jira_client.issue(issue_key, expand="renderedFields")
        fields = issue["fields"]
        
        # Extract key fields
        summary = fields.get("summary", "")
        description = adf_to_plaintext(fields.get("description", ""))
        
        # Get comments
        comments = []
        if "comment" in fields and "comments" in fields["comment"]:
            for comment in fields["comment"]["comments"]:
                comment_text = adf_to_plaintext(comment.get("body", ""))
                author = comment.get("author", {}).get("displayName", "Unknown")
                comments.append(f"Comment by {author}: {comment_text}")
        
        # Combine into single document
        content_parts = [
            f"Issue: {issue_key}",
            f"Summary: {summary}",
            f"\nDescription:\n{description}"
        ]
        
        if comments:
            content_parts.append(f"\nComments:\n" + "\n\n".join(comments))
        
        full_content = "\n".join(content_parts)
        
        # Build metadata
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
            "metadata": metadata,
            "issue_key": issue_key
        }
    
    except Exception as e:
        print(f"Error fetching Jira issue {issue_key}: {e}")
        raise


def fetch_jira_issues_for_project(jira_client: Jira, project_key: str, max_results: int = 1000) -> List[Dict[str, Any]]:
    """
    Fetch all issues for a Jira project.
    
    Args:
        jira_client: Authenticated Jira client
        project_key: Jira project key
        max_results: Maximum number of issues to fetch
    
    Returns:
        List of issue content dicts
    """
    jql = f"project = {project_key} ORDER BY created DESC"
    start_at = 0
    max_per_request = 50
    all_issues = []
    
    print(f"Fetching Jira issues for project {project_key}...")
    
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
            
            # Fetch full content for each issue
            for issue in issues:
                issue_key = issue["key"]
                try:
                    issue_data = fetch_jira_issue_content(jira_client, issue_key)
                    all_issues.append(issue_data)
                    print(f"Fetched issue {issue_key}")
                except Exception as e:
                    print(f"Skipping issue {issue_key} due to error: {e}")
            
            start_at += len(issues)
            
            # Check if we've reached the end
            if len(issues) < max_per_request:
                break
        
        except Exception as e:
            print(f"Error fetching issues at offset {start_at}: {e}")
            break
    
    print(f"Fetched {len(all_issues)} total issues")
    return all_issues


def generate_deterministic_id(project_id: str, source: str, identifier: str, chunk_index: int) -> uuid.UUID:
    """
    Generate a deterministic UUID for idempotent upserts.
    
    Args:
        project_id: Project UUID
        source: Source type ('jira', 'confluence')
        identifier: Unique identifier (issue key, page ID, etc.)
        chunk_index: Chunk index within the document
    
    Returns:
        Deterministic UUID
    """
    content = f"{project_id}:{source}:{identifier}:{chunk_index}"
    hash_digest = hashlib.sha256(content.encode()).hexdigest()
    return uuid.UUID(hash_digest[:32])


def process_jira_issue_batch(issues_batch: List[Dict[str, Any]], project_id: str, run_id: str) -> tuple:
    """
    Process a batch of Jira issues: chunk, embed, and prepare for insertion.
    
    Returns:
        Tuple of (embedding_rows, file_status_updates)
    """
    embedding_rows = []
    file_status_updates = []
    
    for issue_data in issues_batch:
        issue_key = issue_data["issue_key"]
        content = issue_data["content"]
        base_metadata = issue_data["metadata"]
        
        # Create file status record
        file_status_id = create_file_status(
            run_id=run_id,
            file_name=f"Jira Issue: {issue_key}",
            source_type="jira",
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
                    source="jira",
                    identifier=issue_key,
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
                    source="jira"
                )
                
                embedding_rows.append(embedding_record.model_dump(mode='json'))
            
            # Mark file as completed
            update_file_status(file_status_id, status="completed", chunks_created=len(chunks))
            file_status_updates.append({"status": "success", "chunks": len(chunks)})
        
        except Exception as e:
            print(f"Error processing issue {issue_key}: {e}")
            update_file_status(file_status_id, status="failed", error_message=str(e))
            file_status_updates.append({"status": "failed", "chunks": 0})
    
    return embedding_rows, file_status_updates


def process_jira_project(project_id: str, jira_project_key: str) -> Dict[str, Any]:
    """
    Main function to process all Jira issues for a project.
    
    Args:
        project_id: RoleReady project UUID
        jira_project_key: Jira project key (e.g., 'PROJ')
    
    Returns:
        Dict with ingestion statistics
    """
    print(f"Starting Jira ingestion for project {project_id}, Jira project: {jira_project_key}")
    
    # Create ingestion run
    run_id = create_ingestion_run(
        project_id=project_id,
        run_type="jira",
        metadata={"jira_project_key": jira_project_key}
    )
    
    try:
        # Initialize Jira client
        jira_client = get_jira_client()
        
        # Delete existing Jira embeddings for this project (idempotency)
        print(f"Deleting existing Jira embeddings for project {project_id}...")
        try:
            supabase.schema("RoleReady").table("embedding").delete()\
                .eq("project_id", project_id)\
                .eq("source", "jira")\
                .execute()
        except Exception as e:
            print(f"Error deleting existing embeddings: {e}")
        
        # Fetch all issues
        issues = fetch_jira_issues_for_project(jira_client, jira_project_key)
        
        if not issues:
            print("No issues found")
            complete_ingestion_run(run_id, success=True)
            return {"inserted_count": 0, "issues_processed": 0}
        
        # Update run with total documents
        update_ingestion_run(run_id, total_documents=len(issues))
        
        # Process in batches
        issue_batches = list(chunked(issues, BATCH_SIZE))
        total_inserted = 0
        successful_issues = 0
        failed_issues = 0
        total_chunks = 0
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {
                executor.submit(process_jira_issue_batch, batch, project_id, run_id): idx
                for idx, batch in enumerate(issue_batches)
            }
            
            for future in as_completed(futures):
                batch_idx = futures[future]
                try:
                    embedding_rows, file_updates = future.result()
                    
                    # Count successes and failures
                    for update in file_updates:
                        if update["status"] == "success":
                            successful_issues += 1
                            total_chunks += update["chunks"]
                        else:
                            failed_issues += 1
                    
                    # Insert embeddings
                    if embedding_rows:
                        try:
                            supabase.schema("RoleReady").table("embedding").insert(embedding_rows).execute()
                            total_inserted += len(embedding_rows)
                            print(f"[batch {batch_idx}] Inserted {len(embedding_rows)} embeddings (total={total_inserted})")
                        except Exception as e:
                            print(f"[batch {batch_idx}] DB insert failed: {e}")
                            failed_issues += len(file_updates)
                
                except Exception as e:
                    print(f"[batch {batch_idx}] Processing failed: {e}")
                    failed_issues += len(issue_batches[batch_idx])
        
        # Update final run statistics
        update_ingestion_run(
            run_id=run_id,
            successful_documents=successful_issues,
            failed_documents=failed_issues,
            total_chunks=total_chunks
        )
        
        complete_ingestion_run(run_id, success=True)
        
        print(f"Jira ingestion completed: {successful_issues} issues successful, {failed_issues} failed, {total_inserted} embeddings created")
        
        return {
            "inserted_count": total_inserted,
            "issues_processed": successful_issues,
            "issues_failed": failed_issues,
            "run_id": run_id
        }
    
    except Exception as e:
        print(f"Jira ingestion failed: {e}")
        update_ingestion_run(run_id, error_message=str(e))
        complete_ingestion_run(run_id, success=False, error_message=str(e))
        raise


if __name__ == "__main__":
    # Test with your Jira project key
    TEST_PROJECT_ID = "62b9636b-f43c-4b3a-9ee2-14da954368b9"
    TEST_JIRA_PROJECT_KEY = "PROJ"  # Replace with your actual Jira project key
    
    result = process_jira_project(TEST_PROJECT_ID, TEST_JIRA_PROJECT_KEY)
    print(f"Result: {result}")
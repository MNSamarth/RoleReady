from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, HttpUrl
from uuid import UUID
from typing import Optional, List
from app.services.data_ingestion.github_embeddings import process_github_repo
from app.services.data_ingestion.document_embeddings import process_documents_for_project
from app.core.supabase import get_supabase_client

router = APIRouter()

def validate_project_exists(project_id: UUID):
    supabase = get_supabase_client()
    try:
        resp = supabase.schema("RoleReady").table("project").select("id").eq("id", str(project_id)).limit(1).execute()
        if not resp.data:
             raise HTTPException(status_code=404, detail=f"Project {project_id} not found.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error validating project: {str(e)}")

class GithubIngestionRequest(BaseModel):
    project_id: UUID
    repo_url: HttpUrl

class DocumentIngestionRequest(BaseModel):
    project_id: UUID
    document_ids: List[UUID]

@router.post("/github")
def ingest_github_repo(request: GithubIngestionRequest, background_tasks: BackgroundTasks):
    """
    Trigger GitHub ingestion in the background.
    """
    validate_project_exists(request.project_id)
    try:
        # We run this in background to avoid blocking the HTTP request
        background_tasks.add_task(process_github_repo, str(request.project_id), str(request.repo_url))
        return {"message": "Ingestion started", "project_id": request.project_id, "repo_url": request.repo_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/documents")
def ingest_documents(request: DocumentIngestionRequest, background_tasks: BackgroundTasks):
    """
    Trigger ingestion for specific documents in the background.
    Arguments:
    - project_id: The project ID.
    - document_ids: List of document IDs to process.
    """
    validate_project_exists(request.project_id)
    try:
        # Check if list is empty? The service handles it (fetches all if project_id matches), 
        # but here the user explicit request might imply "only these".
        # The service logic: if document_ids is passed, it filters by them. 
        # So we pass it through.
        doc_ids_str = [str(uid) for uid in request.document_ids]
        background_tasks.add_task(process_documents_for_project, str(request.project_id), doc_ids_str)
        return {"message": "Document ingestion started", "project_id": request.project_id, "document_count": len(request.document_ids)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))




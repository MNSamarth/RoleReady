import logging
from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from pydantic import BaseModel, HttpUrl
from uuid import UUID
from typing import List
from app.services.data_ingestion.github_embeddings import process_github_repo
from app.services.data_ingestion.document_embeddings import process_documents_for_project
from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_project_organization_id,
    check_member_of_organization,
)
from app.services.job_tracker import create_job, update_job_status

logger = logging.getLogger(__name__)
router = APIRouter()


class GithubIngestionRequest(BaseModel):
    project_id: UUID
    repo_url: HttpUrl


class DocumentIngestionRequest(BaseModel):
    project_id: UUID
    document_ids: List[UUID]


def _run_github_ingestion(project_id: str, repo_url: str, job_id: str) -> None:
    """Background wrapper: updates job status around the actual ingestion."""
    try:
        update_job_status(job_id, "running")
        process_github_repo(project_id, repo_url)
        update_job_status(job_id, "completed")
    except Exception as e:
        logger.exception("GitHub ingestion failed for project %s", project_id)
        update_job_status(job_id, "failed", error_message=str(e))


def _run_document_ingestion(project_id: str, document_ids: list[str], job_id: str) -> None:
    """Background wrapper: updates job status around the actual ingestion."""
    try:
        update_job_status(job_id, "running")
        process_documents_for_project(project_id, document_ids)
        update_job_status(job_id, "completed")
    except Exception as e:
        logger.exception("Document ingestion failed for project %s", project_id)
        update_job_status(job_id, "failed", error_message=str(e))


@router.post("/github")
async def ingest_github_repo(
    request: GithubIngestionRequest,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Trigger GitHub ingestion in the background."""
    project_id_str = str(request.project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_member_of_organization(user.user_id, org_id)

    job = create_job(project_id_str, user.user_id, "github_ingestion")
    background_tasks.add_task(
        _run_github_ingestion,
        project_id_str,
        str(request.repo_url),
        job["id"],
    )
    return {
        "message": "Ingestion started",
        "project_id": request.project_id,
        "repo_url": str(request.repo_url),
        "job_id": job["id"],
    }


@router.post("/documents")
async def ingest_documents(
    request: DocumentIngestionRequest,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Trigger ingestion for specific documents in the background."""
    project_id_str = str(request.project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_member_of_organization(user.user_id, org_id)

    doc_ids_str = [str(uid) for uid in request.document_ids]
    job = create_job(project_id_str, user.user_id, "document_ingestion")
    background_tasks.add_task(
        _run_document_ingestion,
        project_id_str,
        doc_ids_str,
        job["id"],
    )
    return {
        "message": "Document ingestion started",
        "project_id": request.project_id,
        "document_count": len(request.document_ids),
        "job_id": job["id"],
    }

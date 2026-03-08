import logging
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, HttpUrl
from typing import List
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    authorize_project_admin,
)
from app.core.config import get_settings
from app.core.supabase import get_service_role_client
from app.services.job_execution import run_job_with_status
from app.services.job_tracker import create_job, update_job_status
from app.services.pipeline_steps import run_confluence_ingestion, run_document_ingestion, run_github_ingestion, run_jira_ingestion

logger = logging.getLogger(__name__)

router = APIRouter()
ALLOWED_GITHUB_HOSTS = {"github.com", "www.github.com"}


class GithubIngestionRequest(BaseModel):
    project_id: UUID
    repo_url: HttpUrl


class DocumentIngestionRequest(BaseModel):
    project_id: UUID
    document_ids: List[UUID]


def _validate_github_repo_url(repo_url: str) -> None:
    parsed = urlparse(repo_url)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_GITHUB_HOSTS:
        raise HTTPException(status_code=400, detail="Only github.com repository URLs are allowed")


def _validate_project_document_ids(project_id: str, document_ids: list[str]) -> None:
    if not document_ids:
        raise HTTPException(status_code=400, detail="document_ids must not be empty")

    client = get_service_role_client()
    response = (
        client.schema("RoleReady")
        .table("document")
        .select("id")
        .eq("project_id", project_id)
        .in_("id", document_ids)
        .execute()
    )
    matched_ids = {row["id"] for row in response.data or []}
    requested_ids = set(document_ids)
    missing_ids = requested_ids - matched_ids
    if missing_ids:
        raise HTTPException(
            status_code=400,
            detail="Some document_ids do not belong to the specified project_id",
        )


def _run_github_ingestion(project_id: str, repo_url: str, job_id: str) -> None:
    """Background wrapper for local mode job tracking."""
    run_job_with_status(
        job_id=job_id,
        job_type="github_ingestion",
        project_id=project_id,
        runner=lambda: run_github_ingestion(project_id, repo_url),
    )

def _run_jira_ingestion(project_id: str, jira_project_key: str, job_id: str) -> None:
    """Background wrapper for local mode job tracking."""
    run_job_with_status(
        job_id=job_id,
        job_type="jira_ingestion",
        project_id=project_id,
        runner=lambda: run_jira_ingestion(project_id, jira_project_key),
    )

def _run_confluence_ingestion(project_id: str, space_key: str, job_id: str) -> None:
    """Background wrapper for local mode job tracking."""
    run_job_with_status(
        job_id=job_id,
        job_type="confluence_ingestion",
        project_id=project_id,
        runner=lambda: run_confluence_ingestion(project_id, space_key),
    )


def _run_document_ingestion(project_id: str, document_ids: list[str], job_id: str) -> None:
    """Background wrapper for local mode job tracking."""
    run_job_with_status(
        job_id=job_id,
        job_type="document_ingestion",
        project_id=project_id,
        runner=lambda: run_document_ingestion(project_id, document_ids),
    )


class JiraIngestionRequest(BaseModel):
    project_id: UUID
    jira_url: HttpUrl

class ConfluenceIngestionRequest(BaseModel):
    project_id: UUID
    confluence_url: HttpUrl

@router.post("/github")
async def ingest_github_repo(
    request: GithubIngestionRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
):
    """Trigger GitHub ingestion in the background. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)
    _validate_github_repo_url(str(request.repo_url))

    job = create_job(project_id_str, user.user_id, "github_ingestion")

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job["id"],
                job_type="github_ingestion",
                project_id=project_id_str,
                params={"repo_url": str(request.repo_url)},
            )
        except Exception as e:
            logger.exception("Failed to enqueue github_ingestion for project %s", project_id_str)
            update_job_status(job["id"], "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
    else:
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


@router.post("/jira")
async def ingest_jira_project(
    request: JiraIngestionRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
):
    """Trigger Jira ingestion in the background. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)
    
    # We expect the 'url' part in JiraIngestionRequest to just be the explicit string KEY for the jira board for now based on the model.
    # Actually request.jira_url is HttpUrl type, we must parse out the project key or change the request model logic.
    # The user request model specifies: `jira_url: HttpUrl`. Let's assume the user passes a URL, but the underlying
    # process_jira_project takes a `jira_project_key`.
    
    # Let's extract project key from Jira URL assuming format: "https://domain.atlassian.net/jira/software/projects/PROJ/..."
    # If it's just meant to be a string key, we'll parse it.
    import re
    jira_url_str = str(request.jira_url)
    match = re.search(r"/projects/([^/]+)", jira_url_str)
    if not match:
        match = re.search(r"projectKey=([^&]+)", jira_url_str)
    
    # If we couldn't parse it out from standard URL patterns, we'll throw 400
    if not match:
        raise HTTPException(status_code=400, detail="Could not parse Jira project key from the provided URL. Expected /projects/KEY format.")
        
    jira_project_key = match.group(1).upper()

    job = create_job(project_id_str, user.user_id, "jira_ingestion")

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job["id"],
                job_type="jira_ingestion",
                project_id=project_id_str,
                params={"jira_project_key": jira_project_key},
            )
        except Exception as e:
            logger.exception("Failed to enqueue jira_ingestion for project %s", project_id_str)
            update_job_status(job["id"], "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
    else:
        background_tasks.add_task(
            _run_jira_ingestion,
            project_id_str,
            jira_project_key,
            job["id"],
        )

    return {
        "message": "Jira ingestion started",
        "project_id": request.project_id,
        "jira_project_key": jira_project_key,
        "job_id": job["id"],
    }


@router.post("/confluence")
async def ingest_confluence_space(
    request: ConfluenceIngestionRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
):
    """Trigger Confluence ingestion in the background. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)
    
    # We will try to parse a space key from a confluence space URL
    import re
    confluence_url_str = str(request.confluence_url)
    match = re.search(r"/spaces/([^/]+)", confluence_url_str)
    
    # If we couldn't parse it out from standard URL patterns, we'll throw 400
    if not match:
        raise HTTPException(status_code=400, detail="Could not parse Confluence space key from the provided URL. Expected /spaces/KEY format.")
        
    space_key = match.group(1).upper()

    job = create_job(project_id_str, user.user_id, "confluence_ingestion")

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job["id"],
                job_type="confluence_ingestion",
                project_id=project_id_str,
                params={"space_key": space_key},
            )
        except Exception as e:
            logger.exception("Failed to enqueue confluence_ingestion for project %s", project_id_str)
            update_job_status(job["id"], "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
    else:
        background_tasks.add_task(
            _run_confluence_ingestion,
            project_id_str,
            space_key,
            job["id"],
        )

    return {
        "message": "Confluence ingestion started",
        "project_id": request.project_id,
        "space_key": space_key,
        "job_id": job["id"],
    }


@router.post("/documents")
async def ingest_documents(
    request: DocumentIngestionRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
):
    """Trigger ingestion for specific documents in the background. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    doc_ids_str = [str(uid) for uid in request.document_ids]
    _validate_project_document_ids(project_id_str, doc_ids_str)
    job = create_job(project_id_str, user.user_id, "document_ingestion")

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job["id"],
                job_type="document_ingestion",
                project_id=project_id_str,
                params={"document_ids": doc_ids_str},
            )
        except Exception as e:
            logger.exception("Failed to enqueue document_ingestion for project %s", project_id_str)
            update_job_status(job["id"], "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
    else:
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

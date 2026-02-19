import logging
from typing import Optional
from fastapi import HTTPException
from postgrest.exceptions import APIError
from app.core.supabase import get_service_role_client
from app.models.job import JobType, JobStatus

logger = logging.getLogger(__name__)


def create_job(project_id: str, user_id: str, job_type: JobType) -> dict:
    """Insert a new job row with status='pending'. Returns the created row."""
    client = get_service_role_client()
    try:
        resp = (
            client.schema("RoleReady")
            .table("job")
            .insert({
                "project_id": project_id,
                "user_id": user_id,
                "job_type": job_type,
                "status": "pending",
            })
            .execute()
        )
    except APIError as e:
        logger.error("Failed to create job for project %s: %s", project_id, e.message)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create job: {e.message}",
        )

    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to create job: no data returned")

    return resp.data[0]


def update_job_status(
    job_id: str,
    status: JobStatus,
    error_message: Optional[str] = None,
) -> None:
    """Update a job's status and optionally set an error message."""
    client = get_service_role_client()
    update_data: dict = {"status": status}
    if error_message is not None:
        update_data["error_message"] = error_message
    try:
        client.schema("RoleReady").table("job").update(update_data).eq("id", job_id).execute()
    except APIError as e:
        logger.error("Failed to update job %s to status '%s': %s", job_id, status, e.message)


def get_jobs_for_project(
    project_id: str,
    job_type: Optional[JobType] = None,
) -> list[dict]:
    """Fetch jobs for a project, optionally filtered by job_type. Most recent first."""
    client = get_service_role_client()
    query = (
        client.schema("RoleReady")
        .table("job")
        .select("*")
        .eq("project_id", project_id)
        .order("created_at", desc=True)
    )
    if job_type:
        query = query.eq("job_type", job_type)
    try:
        resp = query.execute()
    except APIError as e:
        logger.error("Failed to fetch jobs for project %s: %s", project_id, e.message)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch jobs: {e.message}",
        )
    return resp.data

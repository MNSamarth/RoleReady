from fastapi import APIRouter, Query
from typing import Optional
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    check_member_of_organization,
    get_project_organization_id,
)
from app.models.job import JobType
from app.services.job_tracker import get_jobs_for_project

router = APIRouter()


@router.get("/{project_id}")
async def list_jobs(
    project_id: UUID,
    user: CurrentUser,
    job_type: Optional[JobType] = Query(None),
):
    """List jobs for a project. Requires organization membership."""
    project_id_str = str(project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_member_of_organization(user.user_id, org_id)

    jobs = get_jobs_for_project(project_id_str, job_type=job_type)
    return jobs

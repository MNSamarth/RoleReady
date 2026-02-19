from fastapi import APIRouter, Depends, Query
from typing import Optional
from uuid import UUID
from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_project_organization_id,
    check_member_of_organization,
)
from app.services.job_tracker import get_jobs_for_project

router = APIRouter()


@router.get("/{project_id}")
async def list_jobs(
    project_id: UUID,
    job_type: Optional[str] = Query(None),
    user: AuthenticatedUser = Depends(get_current_user),
):
    """List jobs for a project. Requires organization membership."""
    project_id_str = str(project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_member_of_organization(user.user_id, org_id)

    jobs = get_jobs_for_project(project_id_str, job_type=job_type)
    return jobs

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any, Dict
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.services.content_generation.generate_infographics import generate_infographic
from app.services.content_generation.infographic_service import (
    get_infographic_for_project,
    upsert_infographic,
)
from app.services.job_tracker import create_job, update_job_status

logger = logging.getLogger(__name__)
router = APIRouter()


class InfographicGenerateRequest(BaseModel):
    project_id: UUID


@router.get("/{project_id}", response_model=Dict[str, Any])
async def get_infographic(
    access: ProjectMemberAccess,
):
    """Retrieve an existing infographic for a project."""
    record = get_infographic_for_project(access.project_id)
    if not record:
        raise HTTPException(status_code=404, detail="Infographic not found for this project.")
    return record


@router.post("/generate")
async def generate_project_infographic(
    request: InfographicGenerateRequest,
    user: CurrentUser,
):
    """Generate or regenerate an infographic for a project. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    job = create_job(project_id_str, user.user_id, "infographic_generation")
    job_id = job["id"]

    try:
        update_job_status(job_id, "running")

        result = generate_infographic(project_id_str)

        if result is None:
            msg = "No synced data found for this project. Sync GitHub or upload documents first."
            update_job_status(job_id, "failed", error_message=msg)
            raise HTTPException(status_code=422, detail=msg)

        if result.get("error") == "ai_generation_failed" or not result.get("text"):
            msg = "AI text generation failed (Gemini API error). Please try again later."
            update_job_status(job_id, "failed", error_message=msg)
            raise HTTPException(status_code=502, detail=msg)

        response_data = upsert_infographic(
            project_id=project_id_str,
            image_url=result.get("image_url"),
            infographic_text=result.get("text"),
        )
        update_job_status(job_id, "completed")
        return response_data

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error in generate endpoint for project %s", project_id_str)
        update_job_status(job_id, "failed", error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))

import logging

from fastapi import APIRouter, HTTPException
from typing import Any, Dict

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.core.config import get_settings
from app.schemas.tts import TTSGenerateRequest
from app.services.content_generation.tts_service import (
    get_audio_for_project,
)
from app.services.job_execution import run_job_with_status
from app.services.job_tracker import create_job, update_job_status
from app.services.pipeline_steps import run_tts_generation

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/{project_id}", response_model=Dict[str, Any])
async def get_audio(
    access: ProjectMemberAccess,
):
    """Retrieve an existing audio record for a project."""
    record = get_audio_for_project(access.project_id)
    if not record:
        raise HTTPException(status_code=404, detail="Audio not found for this project.")
    return record


@router.post("/generate")
async def generate_project_audio(
    request: TTSGenerateRequest,
    user: CurrentUser,
):
    """Generate or regenerate TTS audio for a project. Admin role required."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    job = create_job(project_id_str, user.user_id, "tts_generation")
    job_id = job["id"]

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job_id,
                job_type="tts_generation",
                project_id=project_id_str,
                params={
                    "voice": request.voice,
                    "model": request.model,
                    "format": request.format,
                },
            )
        except Exception as e:
            logger.exception("Failed to enqueue tts_generation for project %s", project_id_str)
            update_job_status(job_id, "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
        return {"job_id": job_id, "status": "pending"}

    try:
        return run_job_with_status(
            job_id=job_id,
            job_type="tts_generation",
            project_id=project_id_str,
            runner=lambda: run_tts_generation(
                project_id_str,
                voice=request.voice,
                model=request.model,
                fmt=request.format,
            ),
        )

    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.exception("Error in TTS generate endpoint for project %s", project_id_str)
        raise HTTPException(status_code=500, detail=str(e))

import logging

from fastapi import APIRouter, HTTPException
from typing import Any, Dict

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.schemas.tts import TTSGenerateRequest
from app.services.content_generation.tts_service import (
    generate_and_upload_audio,
    get_audio_for_project,
    upsert_audio,
)
from app.services.job_tracker import create_job, update_job_status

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

    try:
        update_job_status(job_id, "running")

        result = generate_and_upload_audio(
            project_id=project_id_str,
            voice=request.voice,
            model=request.model,
            fmt=request.format,
        )

        response_data = upsert_audio(
            project_id=project_id_str,
            audio_url=result.get("audio_url"),
            voice=request.voice,
            model=request.model,
            fmt=request.format,
            script=result.get("script"),
        )
        update_job_status(job_id, "completed")
        return response_data

    except ValueError as e:
        msg = str(e)
        update_job_status(job_id, "failed", error_message=msg)
        raise HTTPException(status_code=422, detail=msg)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error in TTS generate endpoint for project %s", project_id_str)
        update_job_status(job_id, "failed", error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))

from __future__ import annotations

from fastapi import APIRouter

from app.core.auth import CurrentUser, ProjectMemberAccess, authorize_project_admin
from app.core.config import get_settings
from app.schemas.video import (
    ProjectVideoResponse,
    VideoGenerateRequest,
    VideoGenerationResponse,
)
from app.services.content_generation.video_service import get_video_for_project
from app.services.job_dispatch import (
    enqueue_tracked_cloud_job,
    run_tracked_job,
    start_tracked_job,
)
from app.services.pipeline_steps import run_video_generation

router = APIRouter()


@router.get("/{project_id}", response_model=ProjectVideoResponse)
async def get_video(access: ProjectMemberAccess):
    """Retrieve an existing video presentation for a project."""
    return ProjectVideoResponse(**get_video_for_project(access.project_id))


@router.post("/generate")
async def generate_project_video(
    request: VideoGenerateRequest,
    user: CurrentUser,
):
    """Generate or regenerate a narrated slideshow video for a project."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    job = start_tracked_job(project_id_str, user.user_id, "video_generation")
    job_id = job["id"]

    settings = get_settings()
    if settings.use_cloud_tasks:
        enqueue_tracked_cloud_job(
            job_id=job_id,
            job_type="video_generation",
            project_id=project_id_str,
            params={
                "prompt": request.prompt,
                "max_docs": request.max_docs,
                "require_context": request.require_context,
                "max_slides": request.max_slides,
                "voice": request.voice,
                "model": request.model,
                "format": request.format,
            },
        )
        return {"job_id": job_id, "status": "pending"}

    saved = run_tracked_job(
        job_id=job_id,
        job_type="video_generation",
        project_id=project_id_str,
        runner=lambda: run_video_generation(
            project_id_str,
            prompt=request.prompt,
            max_docs=request.max_docs,
            require_context=request.require_context,
            max_slides=request.max_slides,
            voice=request.voice,
            model=request.model,
            fmt=request.format,
        ),
    )
    return VideoGenerationResponse(
        video_url=str(saved.get("video_url") or ""),
        retrieved_count=int(saved.get("retrieved_count") or 0),
        slide_count=int(saved.get("slide_count") or 0),
        warning=saved.get("warning"),
    )

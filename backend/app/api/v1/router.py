from fastapi import APIRouter, Depends

from app.api.v1.endpoints import infographics, ingestion, jobs, mindmap, project, prompts, summarization, training, tts, video
from app.core.auth import get_current_user

v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(get_current_user)],
)
# Note:
# - The router dependency above validates identity (JWT).
# - Each endpoint must still declare tenant authorization with
#   `ProjectMemberAccess` / `ProjectAdminAccess` / org-level helpers.

v1_router.include_router(ingestion.router, prefix="/ingestion", tags=["ingestion"])
v1_router.include_router(infographics.router, prefix="/infographics", tags=["infographics"])
v1_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
v1_router.include_router(mindmap.router, prefix="/mindmap", tags=["mindmap"])
v1_router.include_router(project.router, prefix="/projects", tags=["projects"])
v1_router.include_router(prompts.router, prefix="/prompts", tags=["prompts"])
v1_router.include_router(summarization.router, prefix="/summarization", tags=["summarization"])
v1_router.include_router(training.router, prefix="/trainings", tags=["trainings"])
v1_router.include_router(training.assignment_router, prefix="/assignments", tags=["assignments"])
v1_router.include_router(tts.router, prefix="/tts", tags=["tts"])
v1_router.include_router(video.router, prefix="/video", tags=["video"])

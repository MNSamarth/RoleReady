from fastapi import APIRouter, Depends

from app.api.v1.endpoints import infographics, ingestion, jobs, mindmap, project, summarization
from app.core.auth import get_current_user

v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(get_current_user)],
)

v1_router.include_router(ingestion.router, prefix="/ingestion", tags=["ingestion"])
v1_router.include_router(infographics.router, prefix="/infographics", tags=["infographics"])
v1_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
v1_router.include_router(mindmap.router, prefix="/mindmap", tags=["mindmap"])
v1_router.include_router(project.router, prefix="/projects", tags=["projects"])
v1_router.include_router(summarization.router, prefix="/summarization", tags=["summarization"])
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.core.config import get_settings
from app.services.content_generation.mindmap import MindmapError
from app.services.content_generation.mindmap_service import (
    get_mindmap_for_project,
)
from app.services.job_execution import run_job_with_status
from app.services.job_tracker import create_job, update_job_status
from app.services.pipeline_steps import run_mindmap_generation

logger = logging.getLogger(__name__)
router = APIRouter()


class MindmapRequest(BaseModel):
    query: str
    project_id: UUID
    max_docs: int = 6
    require_context: bool = True


class MindmapResponse(BaseModel):
    mermaid: str
    retrievedCount: int
    warning: Optional[str] = None


@router.get("/{project_id}", response_model=MindmapResponse)
async def get_mindmap(access: ProjectMemberAccess):
    """Retrieve an existing mindmap for a project."""
    record = get_mindmap_for_project(access.project_id)
    if not record:
        raise HTTPException(status_code=404, detail="Mindmap not found for this project.")

    return MindmapResponse(
        mermaid=record.get("mermaid", ""),
        retrievedCount=int(record.get("retrieved_count", 0)),
        warning=record.get("warning"),
    )


@router.post("/generate")
async def generate_mindmap_endpoint(request: MindmapRequest, user: CurrentUser):
    """Generate a Mermaid mindmap using Gemini + Supabase vector search."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    job = create_job(project_id_str, user.user_id, "mindmap_generation")
    job_id = job["id"]

    settings = get_settings()
    if settings.use_cloud_tasks:
        from app.core.cloud_tasks import enqueue_job
        try:
            enqueue_job(
                job_id=job_id,
                job_type="mindmap_generation",
                project_id=project_id_str,
                params={
                    "query": request.query,
                    "max_docs": request.max_docs,
                    "require_context": request.require_context,
                },
            )
        except Exception as e:
            logger.exception("Failed to enqueue mindmap_generation for project %s", project_id_str)
            update_job_status(job_id, "failed", error_message=str(e))
            raise HTTPException(status_code=502, detail="Failed to enqueue job")
        return {"job_id": job_id, "status": "pending"}

    try:
        saved = run_job_with_status(
            job_id=job_id,
            job_type="mindmap_generation",
            project_id=project_id_str,
            runner=lambda: run_mindmap_generation(
                project_id_str,
                query=request.query,
                max_docs=request.max_docs,
                require_context=request.require_context,
            ),
        )
        return MindmapResponse(
            mermaid=saved["mermaid"],
            retrievedCount=int(saved["retrieved_count"]),
            warning=saved.get("warning"),
        )

    except MindmapError as e:
        msg = str(e)
        if msg.startswith("Missing query"):
            raise HTTPException(status_code=400, detail=msg)
        if msg.startswith("No embedding context found"):
            raise HTTPException(status_code=404, detail=msg)
        if msg.startswith("Missing GEMINI_API_KEY"):
            raise HTTPException(status_code=500, detail=msg)
        if msg.startswith("Missing Gemini embedding model configuration"):
            raise HTTPException(status_code=500, detail=msg)
        if msg.startswith("Gemini embedding model"):
            raise HTTPException(status_code=502, detail=msg)
        if msg.startswith("Failed to generate Gemini embedding"):
            raise HTTPException(status_code=502, detail=msg)
        if msg.startswith("Failed to generate Mermaid mindmap"):
            raise HTTPException(status_code=502, detail=msg)
        if msg.startswith("GEMINI_EMBEDDING_OUTPUT_DIMENSIONALITY"):
            raise HTTPException(status_code=500, detail=msg)
        if msg.startswith("Error calling Supabase RPC"):
            raise HTTPException(status_code=502, detail=msg)
        raise HTTPException(status_code=500, detail=msg)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error in mindmap generate endpoint for project %s", project_id_str)
        raise HTTPException(status_code=500, detail=f"Error generating mindmap: {str(e)}")

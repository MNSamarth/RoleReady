from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.services.content_generation.mindmap import MindmapError, generate_mindmap
from app.services.content_generation.mindmap_service import (
    get_mindmap_for_project,
    upsert_mindmap,
)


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


@router.post("/generate", response_model=MindmapResponse)
async def generate_mindmap_endpoint(request: MindmapRequest, user: CurrentUser):
    """Generate a Mermaid mindmap using Gemini + Supabase vector search."""
    project_id_str = str(request.project_id)
    await authorize_project_admin(user, project_id_str)

    try:
        result = generate_mindmap(
            query=request.query,
            project_id=project_id_str,
            max_docs=request.max_docs,
            require_context=request.require_context,
        )

        saved = upsert_mindmap(
            project_id=project_id_str,
            mermaid=str(result.get("mermaid", "")),
            retrieved_count=int(result.get("retrievedCount", 0)),
            warning=result.get("warning"),
            sources=result.get("sources") or [],
        )
        return MindmapResponse(
            mermaid=saved["mermaid"],
            retrievedCount=int(saved["retrieved_count"]),
            warning=saved.get("warning"),
        )

    except MindmapError as e:
        msg = str(e)

        # Map common cases to nicer HTTP status codes.
        if msg.startswith("Missing query"):
            raise HTTPException(status_code=400, detail=msg)

        if msg.startswith("No embedding context found"):
            raise HTTPException(status_code=404, detail=msg)

        if msg.startswith("Missing GEMINI_API_KEY"):
            raise HTTPException(status_code=500, detail=msg)
        if msg.startswith("Missing Gemini embedding model configuration"):
            raise HTTPException(status_code=500, detail=msg)

        # External service errors.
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

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating mindmap: {str(e)}")

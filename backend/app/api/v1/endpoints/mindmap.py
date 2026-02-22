from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import UUID

from app.services.content_generation.mindmap import MindmapError, generate_mindmap


router = APIRouter()


class MindmapRequest(BaseModel):
    query: str
    project_id: Optional[UUID] = None
    max_docs: int = 6
    require_context: bool = True


class MindmapResponse(BaseModel):
    mermaid: str
    retrievedCount: int
    warning: Optional[str] = None


@router.post("/generate", response_model=MindmapResponse)
def generate_mindmap_endpoint(request: MindmapRequest):
    """Generate a Mermaid mindmap using Gemini + Supabase vector search."""

    try:
        result = generate_mindmap(
            query=request.query,
            project_id=str(request.project_id) if request.project_id else None,
            max_docs=request.max_docs,
            require_context=request.require_context,
        )

        # service returns extra fields like sources; response_model will filter them out
        return MindmapResponse(**result)

    except MindmapError as e:
        msg = str(e)

        # Map common cases to nicer HTTP status codes.
        if msg.startswith("Missing query"):
            raise HTTPException(status_code=400, detail=msg)

        if msg.startswith("No embedding context found"):
            raise HTTPException(status_code=404, detail=msg)

        if msg.startswith("Missing SUPABASE_") or msg.startswith("Missing GEMINI_API_KEY"):
            raise HTTPException(status_code=500, detail=msg)

        # External API / network errors.
        if msg.startswith("HTTP ") or msg.startswith("Network error"):
            raise HTTPException(status_code=502, detail=msg)

        raise HTTPException(status_code=500, detail=msg)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating mindmap: {str(e)}")

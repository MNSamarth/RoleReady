from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from uuid import UUID

from app.core.auth import (
    CurrentUser,
    ProjectMemberAccess,
    authorize_project_admin,
)
from app.services.content_generation.summarization import get_summary_from_db, summarize_embeddings

router = APIRouter()


class SummarizationRequest(BaseModel):
    project_id: UUID  # Required - must provide project_id


class SummarizationResponse(BaseModel):
    summary: str
    embeddings_count: int
    project_id: str
    saved_to_db: bool


@router.post("/generate", response_model=SummarizationResponse)
async def generate_summary(request: SummarizationRequest, user: CurrentUser):
    """
    Generate an overall project summary based on ALL embeddings for the given project.
    Fetches all embeddings with the specified project_id and creates one comprehensive summary.
    Admin role required.
    
    Args:
        request: Contains required project_id
    
    Returns:
        Overall project summary and metadata
    """
    try:
        project_id_str = str(request.project_id)
        await authorize_project_admin(user, project_id_str)

        result = summarize_embeddings(project_id=project_id_str)

        return SummarizationResponse(**result)

    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error generating summary: {str(e)}"
        )


@router.get("/{project_id}")
async def get_existing_summary(access: ProjectMemberAccess):
    """
    Retrieve an existing summary from the database for a given project.
    
    Args:
        project_id: Project ID to retrieve summary for
    
    Returns:
        Existing summary data if found
    """
    try:
        result = get_summary_from_db(access.project_id)

        if not result:
            raise HTTPException(
                status_code=404,
                detail=f"No summary found for project_id: {access.project_id}"
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving summary: {str(e)}"
        )

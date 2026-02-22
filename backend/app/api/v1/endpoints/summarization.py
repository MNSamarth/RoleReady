from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from app.services.content_generation.summarization import summarize_embeddings, get_summary_from_db

router = APIRouter()

class SummarizationRequest(BaseModel):
    project_id: UUID  # Required - must provide project_id

class SummarizationResponse(BaseModel):
    summary: str
    embeddings_count: int
    project_id: str
    saved_to_db: bool

@router.post("/generate", response_model=SummarizationResponse)
def generate_summary(request: SummarizationRequest):
    """
    Generate an overall project summary based on ALL embeddings for the given project.
    Fetches all embeddings with the specified project_id and creates one comprehensive summary.
    
    Args:
        request: Contains required project_id
    
    Returns:
        Overall project summary and metadata
    """
    try:
        project_id_str = str(request.project_id)
        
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
def get_existing_summary(project_id: UUID):
    """
    Retrieve an existing summary from the database for a given project.
    
    Args:
        project_id: Project ID to retrieve summary for
    
    Returns:
        Existing summary data if found
    """
    try:
        project_id_str = str(project_id)
        result = get_summary_from_db(project_id_str)
        
        if not result:
            raise HTTPException(
                status_code=404,
                detail=f"No summary found for project_id: {project_id_str}"
            )
        
        return result
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving summary: {str(e)}"
        )

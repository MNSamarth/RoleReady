from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from uuid import UUID
from typing import Optional, Dict, Any
from app.services.content_generation.generate_infographics import generate_infographic
from app.core.supabase import get_supabase_client
from app.models.infographic import ProjectInfographic

router = APIRouter()

class InfographicGenerateRequest(BaseModel):
    project_id: UUID

@router.get("/{project_id}", response_model=Dict[str, Any])
def get_infographic(project_id: UUID):
    """
    Retrieve an existing infographic for a project.
    """
    supabase = get_supabase_client()
    try:
        # Assuming table name is 'project_infographic'
        response = supabase.schema("RoleReady").table("project_infographic").select("*").eq("project_id", str(project_id)).limit(1).execute()
        
        if not response.data:
            raise HTTPException(status_code=404, detail="Infographic not found for this project.")
            
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/generate")
def generate_project_infographic(request: InfographicGenerateRequest):
    """
    Generate or regenerate an infographic for a project.
    
    This endpoint triggers the infographic generation process:
    1. Fetches project embeddings.
    2. Generates a text outline using Gemini.
    3. Generates an image using Imagen.
    4. Uploads the image to Supabase Storage.
    5. Saves the metadata to the database.
    """
    project_id_str = str(request.project_id)
    print(f"Received request to generate infographic for project: {project_id_str}")
    
    try:
        # Call generation service synchronously
        result = generate_infographic(project_id_str)
        
        if not result or not result.get("text"):
             raise HTTPException(status_code=500, detail="Failed to generate infographic content.")

        # Store in DB
        supabase = get_supabase_client()
        
        # Check if exists and delete (or rely on unique constraint handling if applicable)
        existing = supabase.schema("RoleReady").table("project_infographic").select("id").eq("project_id", project_id_str).execute()
        if existing.data:
            print(f"Deleting existing infographic record for project {project_id_str}")
            supabase.schema("RoleReady").table("project_infographic").delete().eq("project_id", project_id_str).execute()
            
        new_record = {
            "project_id": project_id_str,
            "image_url": result.get("image_url", ""),
            "is_processed": True
        }
        
        insert_response = supabase.schema("RoleReady").table("project_infographic").insert(new_record).execute()
        
        if insert_response.data:
            response_data = insert_response.data[0]
            # Add text back to response for immediate feedback
            response_data["infographic_text"] = result["text"]
            return response_data
        else:
            raise HTTPException(status_code=500, detail="Failed to save infographic to database.")

    except Exception as e:
        print(f"Error in generate endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

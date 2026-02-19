import logging
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from uuid import UUID
from typing import Dict, Any
from app.services.content_generation.generate_infographics import generate_infographic
from app.core.supabase import get_service_role_client
from app.core.auth import (
    AuthenticatedUser,
    get_current_user,
    get_project_organization_id,
    check_member_of_organization,
    check_admin_for_organization,
)
from app.services.job_tracker import create_job, update_job_status

logger = logging.getLogger(__name__)
router = APIRouter()


class InfographicGenerateRequest(BaseModel):
    project_id: UUID


@router.get("/{project_id}", response_model=Dict[str, Any])
async def get_infographic(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve an existing infographic for a project."""
    project_id_str = str(project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_member_of_organization(user.user_id, org_id)

    supabase = get_service_role_client()
    try:
        response = (
            supabase.schema("RoleReady")
            .table("project_infographic")
            .select("*")
            .eq("project_id", project_id_str)
            .limit(1)
            .execute()
        )

        if not response.data:
            raise HTTPException(status_code=404, detail="Infographic not found for this project.")

        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate")
async def generate_project_infographic(
    request: InfographicGenerateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Generate or regenerate an infographic for a project. Admin role required."""
    project_id_str = str(request.project_id)
    org_id = await get_project_organization_id(project_id_str)
    await check_admin_for_organization(user.user_id, org_id)

    job = create_job(project_id_str, user.user_id, "infographic_generation")
    job_id = job["id"]

    try:
        update_job_status(job_id, "running")

        result = generate_infographic(project_id_str)

        if result is None:
            msg = "No synced data found for this project. Sync GitHub or upload documents first."
            update_job_status(job_id, "failed", error_message=msg)
            raise HTTPException(status_code=422, detail=msg)

        if result.get("error") == "ai_generation_failed" or not result.get("text"):
            msg = "AI text generation failed (Gemini API error). Please try again later."
            update_job_status(job_id, "failed", error_message=msg)
            raise HTTPException(status_code=502, detail=msg)

        supabase = get_service_role_client()

        existing = (
            supabase.schema("RoleReady")
            .table("project_infographic")
            .select("id")
            .eq("project_id", project_id_str)
            .execute()
        )
        if existing.data:
            supabase.schema("RoleReady").table("project_infographic").delete().eq("project_id", project_id_str).execute()

        new_record = {
            "project_id": project_id_str,
            "image_url": result.get("image_url", ""),
            "is_processed": True,
        }

        insert_response = (
            supabase.schema("RoleReady")
            .table("project_infographic")
            .insert(new_record)
            .execute()
        )

        if insert_response.data:
            response_data = insert_response.data[0]
            response_data["infographic_text"] = result["text"]
            update_job_status(job_id, "completed")
            return response_data
        else:
            update_job_status(job_id, "failed", error_message="Failed to save infographic to database.")
            raise HTTPException(status_code=500, detail="Failed to save infographic to database.")

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error in generate endpoint for project %s", project_id_str)
        update_job_status(job_id, "failed", error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))

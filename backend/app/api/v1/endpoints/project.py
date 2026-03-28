"""
Project CRUD endpoints with integrated pipeline trigger.

POST /projects/           – Create a project and kick off the background pipeline
GET  /projects/           – List projects for one organization
GET  /projects/{id}       – Get a single project
PUT  /projects/{id}       – Update a project
DELETE /projects/{id}     – Delete a project

POST /projects/{id}/documents       – Upload a single document
POST /projects/{id}/documents/bulk  – Upload multiple documents
GET  /projects/{id}/documents       – List documents for a project
"""

import base64
import logging
import uuid
from datetime import datetime
from typing import List

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.core.auth import (
    CurrentUser,
    OrganizationMemberAccess,
    ProjectAdminAccess,
    ProjectMemberAccess,
    authorize_organization_admin,
)
from app.core.config import get_settings
from app.core.supabase import get_service_role_client
from app.schemas.project import (
    DocumentResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
)
from app.schemas.training import TrainingCreateFromProject, TrainingResponse
from app.services.job_tracker import update_job_status
from app.services.pipeline_service import run_project_pipeline
from app.services.training.commands import create_training_from_project
from app.services.training.project_assets import list_project_assets as resolve_project_assets

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cleanup_orphan_project(project_id: str) -> None:
    """Best-effort removal of a project row whose pipeline failed to start."""
    client = get_service_role_client()
    try:
        client.schema("RoleReady").table("project").delete().eq("id", project_id).execute()
        logger.info("Cleaned up orphan project %s", project_id)
    except Exception:
        logger.exception("Failed to clean up orphan project %s — manual cleanup required", project_id)


def _update_project_status_direct(project_id: str, status: str) -> None:
    """Update project status without importing the full pipeline module."""
    client = get_service_role_client()
    try:
        client.schema("RoleReady").table("project").update({
            "status": status,
            "updated_at": datetime.utcnow().isoformat(),
        }).eq("id", project_id).execute()
    except Exception:
        logger.exception("Failed to update project %s status to %s", project_id, status)


def generate_project_id() -> str:
    """Generate unique project ID"""
    return str(uuid.uuid4())


async def _insert_document(project_id: str, file: UploadFile) -> "FileUploadResponse":
    """Insert one uploaded file into RoleReady.document."""
    # service_role bypasses RLS, so handlers must call this only after ProjectAdminAccess check.
    supabase = get_service_role_client()
    file_content = await file.read()
    content_type = file.content_type or "application/octet-stream"
    is_text = content_type.startswith("text/")

    content_str = (
        file_content.decode("utf-8", errors="replace")
        if is_text
        else base64.b64encode(file_content).decode("utf-8")
    )

    now = datetime.utcnow().isoformat()
    document_data = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "filename": file.filename or "unknown",
        "content": content_str,
        "chunk_index": 0,
        "metadata": {
            "content_type": content_type,
            "size": len(file_content),
            "encoding": "utf-8" if is_text else "base64",
        },
        "processed": False,
        "created_at": now,
        "updated_at": now,
    }

    response = supabase.schema("RoleReady").table("document").insert(document_data).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to upload document")

    return FileUploadResponse(
        document_id=document_data["id"],
        filename=document_data["filename"],
        content_type=content_type,
        size=len(file_content),
        project_id=project_id,
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.post("/", response_model=ProjectResponse)
async def create_project(
    project: ProjectCreate,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
):
    """
    Create a new project.

    After the row is persisted the automatic pipeline is triggered in the
    background (Data Ingestion → AI Content Generation).  The API returns
    immediately with status ``created``.
    """
    org_id = str(project.organization_id)
    await authorize_organization_admin(user, org_id)

    supabase = get_service_role_client()
    project_id = generate_project_id()
    now = datetime.utcnow()

    project_data = {
        "id": project_id,
        "title": project.title,
        "description": project.description,
        "organization_id": org_id,
        "github_link": project.github_link,
        "jira_link": project.jira_link,
        "confluence_link": project.confluence_link,
        "status": "created",
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }

    try:
        response = supabase.schema("RoleReady").table("project").insert(project_data).execute()
        if not response.data or len(response.data) == 0:
            raise HTTPException(status_code=500, detail="Failed to create project")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

    # Trigger the background pipeline (non-blocking).
    # If the pipeline fails to start, clean up the orphan project row so we
    # don't leave inconsistent data in the database.
    try:
        settings = get_settings()
        if settings.use_cloud_tasks:
            from app.core.cloud_tasks import enqueue_job
            from app.services.job_tracker import create_job

            github_job_enqueued = False
            if project.github_link:
                gh_job = create_job(project_id, user.user_id, "github_ingestion")
                try:
                    enqueue_job(
                        job_id=gh_job["id"],
                        job_type="github_ingestion",
                        project_id=project_id,
                        params={
                            "repo_url": project.github_link,
                            "run_full_pipeline": True,
                        },
                    )
                    github_job_enqueued = True
                except Exception as e:
                    logger.exception("Failed to enqueue github_ingestion for project %s", project_id)
                    update_job_status(gh_job["id"], "failed", error_message=str(e))
                    _update_project_status_direct(project_id, "failed")

            if github_job_enqueued:
                _update_project_status_direct(project_id, "ingesting")
        else:
            background_tasks.add_task(run_project_pipeline, project_id)
    except Exception as exc:
        logger.exception(
            "Pipeline trigger failed for project %s — cleaning up orphan row", project_id
        )
        _cleanup_orphan_project(project_id)
        raise HTTPException(
            status_code=500,
            detail="Project was created but the processing pipeline failed to start. Please try again.",
        ) from exc

    return ProjectResponse(**response.data[0])


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(access: ProjectMemberAccess):
    """Get a project by ID"""
    project_id = access.project_id
    supabase = get_service_role_client()

    try:
        response = supabase.schema("RoleReady").table("project").select("*").eq("id", project_id).execute()
        if response.data and len(response.data) > 0:
            return ProjectResponse(**response.data[0])
        else:
            raise HTTPException(status_code=404, detail="Project not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.get("/", response_model=List[ProjectResponse])
async def list_projects(
    access: OrganizationMemberAccess,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """List projects for one organization."""
    organization_id = access.organization_id
    supabase = get_service_role_client()

    try:
        response = (
            supabase.schema("RoleReady")
            .table("project")
            .select("*")
            .eq("organization_id", organization_id)
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )

        return [ProjectResponse(**project) for project in response.data or []]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(project: ProjectUpdate, access: ProjectAdminAccess):
    """Update a project"""
    project_id = access.project_id
    supabase = get_service_role_client()

    if project.organization_id is not None:
        raise HTTPException(status_code=400, detail="organization_id cannot be updated")

    update_data = {}
    if project.title is not None:
        update_data["title"] = project.title
    if project.description is not None:
        update_data["description"] = project.description
    if project.github_link is not None:
        update_data["github_link"] = project.github_link
    if project.jira_link is not None:
        update_data["jira_link"] = project.jira_link
    if project.confluence_link is not None:
        update_data["confluence_link"] = project.confluence_link

    if not update_data:
        raise HTTPException(status_code=400, detail="No updatable fields provided")

    update_data["updated_at"] = datetime.utcnow().isoformat()

    try:
        response = supabase.schema("RoleReady").table("project").update(update_data).eq("id", project_id).execute()
        if response.data and len(response.data) > 0:
            return ProjectResponse(**response.data[0])
        else:
            raise HTTPException(status_code=404, detail="Project not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.delete("/{project_id}")
async def delete_project(access: ProjectAdminAccess):
    """Delete a project"""
    project_id = access.project_id
    supabase = get_service_role_client()

    try:
        response = supabase.schema("RoleReady").table("project").delete().eq("id", project_id).execute()
        if response.data and len(response.data) > 0:
            return {"message": "Project deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail="Project not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


# ---------------------------------------------------------------------------
# Project assets discovery
# ---------------------------------------------------------------------------

class ProjectAssetResponse(BaseModel):
    asset_type: str
    title: str
    available: bool
    preview: str | None = None


@router.get("/{project_id}/assets", response_model=List[ProjectAssetResponse])
async def list_project_assets(access: ProjectMemberAccess):
    """List which generated assets are available for a project."""
    supabase = get_service_role_client()
    return [
        ProjectAssetResponse(**asset)
        for asset in resolve_project_assets(supabase, access.project_id)
    ]


@router.post("/{project_id}/trainings", response_model=TrainingResponse)
async def create_project_training(
    project_id: str,
    body: TrainingCreateFromProject,
    access: ProjectAdminAccess,
):
    """Create a project-scoped training, modules, assignments, and initial status in one command."""
    if access.project_id != project_id:
        raise HTTPException(status_code=403, detail="Project access mismatch")

    supabase = get_service_role_client()
    training = create_training_from_project(
        supabase,
        project_id=access.project_id,
        organization_id=access.organization_id,
        created_by=access.user_id,
        title=body.title,
        description=body.description,
        due_date=body.due_date,
        asset_types=[asset_type for asset_type in body.asset_types],
        assignee_ids=[str(assignee_id) for assignee_id in body.assignee_ids],
        publish=body.publish,
    )
    return TrainingResponse(**training)


# ---------------------------------------------------------------------------
# Document upload
# ---------------------------------------------------------------------------

class FileUploadResponse(BaseModel):
    document_id: str
    filename: str
    content_type: str
    size: int
    project_id: str


@router.post("/{project_id}/documents", response_model=FileUploadResponse)
async def upload_document(
    access: ProjectAdminAccess,
    file: UploadFile = File(...),
):
    """Upload a document for a project. Admin role required."""
    project_id = access.project_id
    try:
        return await _insert_document(project_id, file)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload error: {str(e)}")


@router.post("/{project_id}/documents/bulk", response_model=List[FileUploadResponse])
async def bulk_upload_documents(
    access: ProjectAdminAccess,
    files: List[UploadFile] = File(...),
):
    """Upload multiple documents for a project. Admin role required."""
    project_id = access.project_id
    results = []
    errors = []

    for file in files:
        try:
            result = await _insert_document(project_id, file)
            results.append(result)
        except HTTPException as e:
            errors.append(f"Error uploading {file.filename}: {e.detail}")
        except Exception as e:
            errors.append(f"Error uploading {file.filename}: {str(e)}")

    if errors and not results:
        raise HTTPException(status_code=500, detail=f"All uploads failed: {'; '.join(errors)}")

    return results


@router.get("/{project_id}/documents", response_model=List[DocumentResponse])
async def list_documents(
    access: ProjectMemberAccess,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """List all documents for a project"""
    project_id = access.project_id
    supabase = get_service_role_client()

    try:
        response = (
            supabase.schema("RoleReady")
            .table("document")
            .select("*")
            .eq("project_id", project_id)
            .range(offset, offset + limit - 1)
            .execute()
        )

        return [DocumentResponse(**doc) for doc in response.data or []]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

"""
Project CRUD endpoints with integrated pipeline trigger.

POST /projects/           – Create a project and kick off the background pipeline
GET  /projects/           – List projects (optionally filtered by organization)
GET  /projects/{id}       – Get a single project
PUT  /projects/{id}       – Update a project
DELETE /projects/{id}     – Delete a project

POST /projects/{id}/documents       – Upload a single document
POST /projects/{id}/documents/bulk  – Upload multiple documents
GET  /projects/{id}/documents       – List documents for a project
"""

from typing import List, Optional
import uuid
import base64
from datetime import datetime

from fastapi import APIRouter, HTTPException, File, UploadFile, BackgroundTasks
from pydantic import BaseModel

from app.core.supabase import get_service_role_client
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    DocumentResponse,
)
from app.services.pipeline_service import run_project_pipeline

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def generate_project_id() -> str:
    """Generate unique project ID"""
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.post("/", response_model=ProjectResponse)
async def create_project(
    project: ProjectCreate,
    background_tasks: BackgroundTasks,
):
    """
    Create a new project.

    After the row is persisted the automatic pipeline is triggered in the
    background (Data Ingestion → AI Content Generation).  The API returns
    immediately with status ``created``.
    """
    supabase = get_service_role_client()
    project_id = generate_project_id()
    now = datetime.utcnow()

    project_data = {
        "id": project_id,
        "title": project.title,
        "description": project.description,
        "organization_id": str(project.organization_id) if project.organization_id else None,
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

    # Trigger the background pipeline (non‑blocking)
    background_tasks.add_task(run_project_pipeline, project_id)

    return ProjectResponse(**response.data[0])


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str):
    """Get a project by ID"""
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
async def list_projects(organization_id: Optional[str] = None, limit: int = 100, offset: int = 0):
    """List all projects, optionally filtered by organization"""
    supabase = get_service_role_client()

    try:
        query = supabase.schema("RoleReady").table("project").select("*")

        if organization_id:
            query = query.eq("organization_id", organization_id)

        response = query.order("created_at", desc=True).range(offset, offset + limit - 1).execute()

        return [ProjectResponse(**project) for project in response.data or []]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(project_id: str, project: ProjectUpdate):
    """Update a project"""
    supabase = get_service_role_client()

    update_data = {}
    if project.title is not None:
        update_data["title"] = project.title
    if project.description is not None:
        update_data["description"] = project.description
    if project.organization_id is not None:
        update_data["organization_id"] = str(project.organization_id)
    if project.github_link is not None:
        update_data["github_link"] = project.github_link
    if project.jira_link is not None:
        update_data["jira_link"] = project.jira_link
    if project.confluence_link is not None:
        update_data["confluence_link"] = project.confluence_link

    if update_data:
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
async def delete_project(project_id: str):
    """Delete a project"""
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
    project_id: str,
    file: UploadFile = File(...),
):
    """Upload a document for a project"""
    supabase = get_service_role_client()

    try:
        file_content = await file.read()

        if file.content_type and file.content_type.startswith("text/"):
            content_str = file_content.decode("utf-8")
        else:
            content_str = base64.b64encode(file_content).decode("utf-8")

        document_data = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "filename": file.filename or "unknown",
            "content": content_str,
            "chunk_index": 0,
            "metadata": {
                "content_type": file.content_type,
                "size": len(file_content),
                "encoding": "utf-8" if file.content_type and file.content_type.startswith("text/") else "base64",
            },
            "processed": False,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }

        response = supabase.schema("RoleReady").table("document").insert(document_data).execute()

        if response.data and len(response.data) > 0:
            return FileUploadResponse(
                document_id=document_data["id"],
                filename=document_data["filename"],
                content_type=file.content_type or "application/octet-stream",
                size=len(file_content),
                project_id=project_id,
            )
        else:
            raise HTTPException(status_code=500, detail="Failed to upload document")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload error: {str(e)}")


@router.post("/{project_id}/documents/bulk", response_model=List[FileUploadResponse])
async def bulk_upload_documents(
    project_id: str,
    files: List[UploadFile] = File(...),
):
    """Upload multiple documents for a project"""
    results = []
    errors = []

    for file in files:
        try:
            result = await upload_document(project_id, file)
            results.append(result)
        except Exception as e:
            errors.append(f"Error uploading {file.filename}: {str(e)}")

    if errors and not results:
        raise HTTPException(status_code=500, detail=f"All uploads failed: {'; '.join(errors)}")

    return results


@router.get("/{project_id}/documents", response_model=List[DocumentResponse])
async def list_documents(project_id: str, limit: int = 100, offset: int = 0):
    """List all documents for a project"""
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

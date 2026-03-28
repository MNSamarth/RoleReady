"""Training system endpoints.

POST   /trainings/                                          – Create training
GET    /trainings/                                          – List trainings (by project_id or organization_id)
GET    /trainings/{training_id}                             – Get training detail
PUT    /trainings/{training_id}                             – Update training
DELETE /trainings/{training_id}                             – Delete training

POST   /trainings/{training_id}/modules                    – Add module
GET    /trainings/{training_id}/modules                    – List modules
PUT    /trainings/{training_id}/modules/{module_id}        – Update module
DELETE /trainings/{training_id}/modules/{module_id}        – Delete module
PUT    /trainings/{training_id}/modules/reorder            – Reorder modules

POST   /trainings/{training_id}/assignments                – Assign user
GET    /trainings/{training_id}/assignments                – List assignments with progress

GET    /assignments/{assignment_id}                         – Get assignment detail with progress
PUT    /assignments/{assignment_id}                         – Update assignment
DELETE /assignments/{assignment_id}                         – Delete assignment
PUT    /assignments/{assignment_id}/modules/{module_id}/progress – Update module progress
"""

import logging
import uuid
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.core.auth import (
    AssignmentAccess,
    CurrentUser,
    TrainingAdminAccess,
    TrainingMemberAccess,
    authorize_organization_admin,
    authorize_organization_member,
    get_project_organization_id,
)
from app.core.supabase import get_service_role_client
from app.schemas.training import (
    ModuleProgressResponse,
    ModuleProgressUpdate,
    ModuleReorderRequest,
    TrainingAssignmentCreate,
    TrainingAssignmentResponse,
    TrainingAssignmentUpdate,
    TrainingCreate,
    TrainingOverviewResponse,
    TrainingModuleCreate,
    TrainingModuleResponse,
    TrainingModuleUpdate,
    TrainingResponse,
    TrainingSummaryResponse,
    TrainingUpdate,
)
from app.services.training.commands import reorder_training_modules, validate_training_assignee
from app.services.training.queries import (
    build_training_overview,
    build_training_summaries,
    compute_assignment_progresses,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _now() -> str:
    return datetime.utcnow().isoformat()


# ═══════════════════════════════════════════════════════════════════════════
# Training CRUD
# ═══════════════════════════════════════════════════════════════════════════

@router.post("/", response_model=TrainingResponse)
async def create_training(body: TrainingCreate, user: CurrentUser):
    """Create a training under a project. Requires org admin."""
    project_id = str(body.project_id)
    org_id = await get_project_organization_id(project_id)
    await authorize_organization_admin(user, org_id)

    client = get_service_role_client()
    now = _now()
    row = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "title": body.title,
        "description": body.description,
        "status": "draft",
        "created_by": user.user_id,
        "created_at": now,
        "updated_at": now,
    }

    resp = client.schema("RoleReady").table("training").insert(row).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to create training")

    return TrainingResponse(**resp.data[0])


@router.get("/", response_model=List[TrainingSummaryResponse])
async def list_trainings(
    user: CurrentUser,
    project_id: Optional[UUID] = Query(None),
    organization_id: Optional[str] = Query(None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    """List trainings filtered by project_id or organization_id."""
    if not project_id and not organization_id:
        raise HTTPException(status_code=400, detail="project_id or organization_id is required")

    client = get_service_role_client()

    if project_id:
        org_id = await get_project_organization_id(str(project_id))
        await authorize_organization_member(user, org_id)

        resp = (
            client.schema("RoleReady")
            .table("training")
            .select("*")
            .eq("project_id", str(project_id))
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
    else:
        await authorize_organization_member(user, organization_id)

        resp = (
            client.schema("RoleReady")
            .table("training")
            .select("*, project:project_id!inner(organization_id)")
            .eq("project.organization_id", organization_id)
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )

    rows = [_strip_nested(row) for row in (resp.data or [])]
    return [
        TrainingSummaryResponse(**summary)
        for summary in build_training_summaries(client, rows, user.user_id)
    ]


@router.get("/{training_id}/overview", response_model=TrainingOverviewResponse)
async def get_training_overview(access: TrainingMemberAccess):
    client = get_service_role_client()
    training_response = (
        client.schema("RoleReady")
        .table("training")
        .select("*")
        .eq("id", access.training_id)
        .limit(1)
        .execute()
    )
    if not training_response.data:
        raise HTTPException(status_code=404, detail="Training not found")

    overview = build_training_overview(
        client,
        training=training_response.data[0],
        viewer_user_id=access.user_id,
        is_admin=access.is_admin,
    )
    user_ids = [
        assignment["user_id"]
        for assignment in overview["assignments"]
    ]
    if overview["viewer_assignment"]:
        user_ids.append(overview["viewer_assignment"]["user_id"])
    profiles = _load_profiles(client, user_ids)
    overview["assignments"] = [
        _attach_profile(assignment, profiles)
        for assignment in overview["assignments"]
    ]
    if overview["viewer_assignment"]:
        overview["viewer_assignment"] = _attach_profile(
            overview["viewer_assignment"],
            profiles,
        )
    return TrainingOverviewResponse(**overview)


@router.get("/{training_id}", response_model=TrainingResponse)
async def get_training(access: TrainingMemberAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training")
        .select("*")
        .eq("id", access.training_id)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Training not found")

    return TrainingResponse(**resp.data[0])


@router.put("/{training_id}", response_model=TrainingResponse)
async def update_training(body: TrainingUpdate, access: TrainingAdminAccess):
    update_data: dict = {}
    if body.title is not None:
        update_data["title"] = body.title
    if body.description is not None:
        update_data["description"] = body.description
    if body.status is not None:
        update_data["status"] = body.status

    if not update_data:
        raise HTTPException(status_code=400, detail="No updatable fields provided")

    update_data["updated_at"] = _now()
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training")
        .update(update_data)
        .eq("id", access.training_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Training not found")

    return TrainingResponse(**resp.data[0])


@router.delete("/{training_id}")
async def delete_training(access: TrainingAdminAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training")
        .delete()
        .eq("id", access.training_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Training not found")

    return {"message": "Training deleted successfully"}


# ═══════════════════════════════════════════════════════════════════════════
# Training Module CRUD
# ═══════════════════════════════════════════════════════════════════════════

@router.post("/{training_id}/modules", response_model=TrainingModuleResponse)
async def create_module(body: TrainingModuleCreate, access: TrainingAdminAccess):
    client = get_service_role_client()
    now = _now()
    row = {
        "id": str(uuid.uuid4()),
        "training_id": access.training_id,
        "title": body.title,
        "description": body.description,
        "module_type": body.module_type,
        "sort_order": body.sort_order,
        "content_url": body.content_url,
        "content_body": body.content_body,
        "is_required": body.is_required,
        "estimated_duration_minutes": body.estimated_duration_minutes,
        "created_at": now,
        "updated_at": now,
    }

    resp = client.schema("RoleReady").table("training_module").insert(row).execute()
    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to create module")

    return TrainingModuleResponse(**resp.data[0])


@router.get("/{training_id}/modules", response_model=List[TrainingModuleResponse])
async def list_modules(access: TrainingMemberAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_module")
        .select("*")
        .eq("training_id", access.training_id)
        .order("sort_order")
        .execute()
    )
    return [TrainingModuleResponse(**r) for r in (resp.data or [])]


@router.put("/{training_id}/modules/{module_id}", response_model=TrainingModuleResponse)
async def update_module(module_id: UUID, body: TrainingModuleUpdate, access: TrainingAdminAccess):
    update_data: dict = {}
    for field in ("title", "description", "module_type", "sort_order", "content_url", "content_body", "is_required", "estimated_duration_minutes"):
        value = getattr(body, field)
        if value is not None:
            update_data[field] = value

    if not update_data:
        raise HTTPException(status_code=400, detail="No updatable fields provided")

    update_data["updated_at"] = _now()
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_module")
        .update(update_data)
        .eq("id", str(module_id))
        .eq("training_id", access.training_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Module not found")

    return TrainingModuleResponse(**resp.data[0])


@router.delete("/{training_id}/modules/{module_id}")
async def delete_module(module_id: UUID, access: TrainingAdminAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_module")
        .delete()
        .eq("id", str(module_id))
        .eq("training_id", access.training_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Module not found")

    return {"message": "Module deleted successfully"}


@router.put("/{training_id}/modules/reorder")
async def reorder_modules(body: ModuleReorderRequest, access: TrainingAdminAccess):
    client = get_service_role_client()
    reorder_training_modules(
        client,
        training_id=access.training_id,
        modules=[
            {
                "module_id": item.module_id,
                "sort_order": item.sort_order,
            }
            for item in body.modules
        ],
    )
    return {"message": "Modules reordered successfully"}


# ═══════════════════════════════════════════════════════════════════════════
# Training Assignment
# ═══════════════════════════════════════════════════════════════════════════

@router.post("/{training_id}/assignments", response_model=TrainingAssignmentResponse)
async def create_assignment(body: TrainingAssignmentCreate, access: TrainingAdminAccess):
    client = get_service_role_client()
    validate_training_assignee(
        client,
        organization_id=access.organization_id,
        assignee_id=str(body.user_id),
    )
    now = _now()
    row = {
        "id": str(uuid.uuid4()),
        "training_id": access.training_id,
        "user_id": str(body.user_id),
        "assigned_by": access.user_id,
        "status": "assigned",
        "due_date": body.due_date.isoformat() if body.due_date else None,
        "created_at": now,
        "updated_at": now,
    }

    try:
        resp = client.schema("RoleReady").table("training_assignment").insert(row).execute()
    except Exception as e:
        if "duplicate key" in str(e).lower() or "unique" in str(e).lower():
            raise HTTPException(status_code=409, detail="User is already assigned to this training")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to create assignment")

    result = resp.data[0]
    result["progress_pct"] = 0
    return TrainingAssignmentResponse(**result)


@router.get("/{training_id}/assignments", response_model=List[TrainingAssignmentResponse])
async def list_assignments(access: TrainingAdminAccess):
    """List all assignments for a training with computed progress."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_assignment")
        .select("*")
        .eq("training_id", access.training_id)
        .order("created_at", desc=True)
        .execute()
    )

    assignments = resp.data or []
    if not assignments:
        return []

    modules_response = (
        client.schema("RoleReady")
        .table("training_module")
        .select("*")
        .eq("training_id", access.training_id)
        .execute()
    )
    progress_response = (
        client.schema("RoleReady")
        .table("module_progress")
        .select("*")
        .in_("assignment_id", [assignment["id"] for assignment in assignments])
        .execute()
    )
    progress_by_assignment_id = compute_assignment_progresses(
        modules=modules_response.data or [],
        assignments=assignments,
        progress_rows=progress_response.data or [],
    )
    profiles = _load_profiles(client, [a["user_id"] for a in assignments])

    return [
        TrainingAssignmentResponse(
            **_attach_profile(assignment, profiles),
            progress_pct=progress_by_assignment_id.get(assignment["id"], 0),
        )
        for assignment in assignments
    ]


# ═══════════════════════════════════════════════════════════════════════════
# Assignment-level endpoints (separate prefix: /assignments)
# ═══════════════════════════════════════════════════════════════════════════

assignment_router = APIRouter()


@assignment_router.get("/{assignment_id}", response_model=TrainingAssignmentResponse)
async def get_assignment(access: AssignmentAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_assignment")
        .select("*")
        .eq("id", access.assignment_id)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Assignment not found")

    row = resp.data[0]
    profiles = _load_profiles(client, [row["user_id"]])
    profile = profiles.get(row["user_id"], {})
    row["progress_pct"] = _compute_progress(client, access.assignment_id, row["training_id"])
    row["display_name"] = profile.get("display_name")
    row["avatar_url"] = profile.get("avatar_url")
    return TrainingAssignmentResponse(**row)


@assignment_router.put("/{assignment_id}", response_model=TrainingAssignmentResponse)
async def update_assignment(body: TrainingAssignmentUpdate, access: AssignmentAccess):
    update_data: dict = {}
    now = _now()

    if body.status is not None:
        update_data["status"] = body.status
        if body.status == "in_progress" and not update_data.get("started_at"):
            update_data["started_at"] = now
        if body.status == "completed":
            update_data["completed_at"] = now

    if body.due_date is not None:
        update_data["due_date"] = body.due_date.isoformat()

    if not update_data:
        raise HTTPException(status_code=400, detail="No updatable fields provided")

    update_data["updated_at"] = now
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_assignment")
        .update(update_data)
        .eq("id", access.assignment_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Assignment not found")

    row = resp.data[0]
    row["progress_pct"] = _compute_progress(client, access.assignment_id, row["training_id"])
    profiles = _load_profiles(client, [row["user_id"]])
    return TrainingAssignmentResponse(**_attach_profile(row, profiles))


@assignment_router.delete("/{assignment_id}")
async def delete_assignment(access: AssignmentAccess):
    if not access.is_admin:
        raise HTTPException(status_code=403, detail="Only admins can delete assignments")

    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("training_assignment")
        .delete()
        .eq("id", access.assignment_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Assignment not found")

    return {"message": "Assignment deleted successfully"}


# ═══════════════════════════════════════════════════════════════════════════
# Module Progress
# ═══════════════════════════════════════════════════════════════════════════

@assignment_router.get("/{assignment_id}/progress", response_model=List[ModuleProgressResponse])
async def get_progress(access: AssignmentAccess):
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("module_progress")
        .select("*")
        .eq("assignment_id", access.assignment_id)
        .execute()
    )
    return [ModuleProgressResponse(**r) for r in (resp.data or [])]


@assignment_router.put(
    "/{assignment_id}/modules/{module_id}/progress",
    response_model=ModuleProgressResponse,
)
async def update_progress(module_id: UUID, body: ModuleProgressUpdate, access: AssignmentAccess):
    if not access.is_assignee and not access.is_admin:
        raise HTTPException(status_code=403, detail="Only the assignee or an admin can update progress")

    client = get_service_role_client()
    now = _now()

    # Upsert: try to find existing row
    existing = (
        client.schema("RoleReady")
        .table("module_progress")
        .select("*")
        .eq("assignment_id", access.assignment_id)
        .eq("module_id", str(module_id))
        .limit(1)
        .execute()
    )

    update_data: dict = {"updated_at": now}
    if body.status is not None:
        update_data["status"] = body.status
        if body.status == "in_progress" and (not existing.data or not existing.data[0].get("started_at")):
            update_data["started_at"] = now
        if body.status == "completed":
            update_data["completed_at"] = now
    if body.progress_pct is not None:
        update_data["progress_pct"] = body.progress_pct
    if body.last_position_seconds is not None:
        update_data["last_position_seconds"] = body.last_position_seconds
    if body.score is not None:
        update_data["score"] = body.score
    if body.max_score is not None:
        update_data["max_score"] = body.max_score

    if existing.data:
        # Update existing
        row = existing.data[0]
        if body.status == "completed" or body.score is not None:
            update_data["attempts"] = row["attempts"] + 1

        resp = (
            client.schema("RoleReady")
            .table("module_progress")
            .update(update_data)
            .eq("id", row["id"])
            .execute()
        )
    else:
        # Insert new
        update_data.update({
            "id": str(uuid.uuid4()),
            "assignment_id": access.assignment_id,
            "module_id": str(module_id),
            "status": body.status or "not_started",
            "progress_pct": body.progress_pct or 0,
            "attempts": 1 if body.status == "completed" else 0,
        })
        resp = (
            client.schema("RoleReady")
            .table("module_progress")
            .insert(update_data)
            .execute()
        )

    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to update module progress")

    # Auto-promote assignment status based on progress
    _maybe_promote_assignment(client, access.assignment_id, access.training_id)

    return ModuleProgressResponse(**resp.data[0])


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

def _compute_progress(client, assignment_id: str, training_id: str) -> int:
    """Compute progress percentage: completed required modules / total required modules."""
    modules_resp = (
        client.schema("RoleReady")
        .table("training_module")
        .select("*")
        .eq("training_id", training_id)
        .execute()
    )
    progress_resp = (
        client.schema("RoleReady")
        .table("module_progress")
        .select("*")
        .eq("assignment_id", assignment_id)
        .execute()
    )
    assignment = {
        "id": assignment_id,
        "training_id": training_id,
        "status": "assigned",
    }
    return compute_assignment_progresses(
        modules=modules_resp.data or [],
        assignments=[assignment],
        progress_rows=progress_resp.data or [],
    ).get(assignment_id, 0)


def _maybe_promote_assignment(client, assignment_id: str, training_id: str) -> None:
    """Auto-update assignment status based on module progress."""
    progress = _compute_progress(client, assignment_id, training_id)
    now = _now()

    if progress >= 100:
        new_status = "completed"
    elif progress > 0:
        new_status = "in_progress"
    else:
        return

    try:
        # Read current assignment to avoid overwriting started_at
        current = (
            client.schema("RoleReady")
            .table("training_assignment")
            .select("status, started_at")
            .eq("id", assignment_id)
            .limit(1)
            .execute()
        )
        if not current.data:
            return

        row = current.data[0]
        update_data: dict = {"status": new_status, "updated_at": now}

        # Only set started_at on first transition to in_progress
        if new_status in ("in_progress", "completed") and not row.get("started_at"):
            update_data["started_at"] = now
        if new_status == "completed":
            update_data["completed_at"] = now

        # Skip if status hasn't changed
        if row["status"] == new_status:
            return

        (
            client.schema("RoleReady")
            .table("training_assignment")
            .update(update_data)
            .eq("id", assignment_id)
            .execute()
        )
    except Exception:
        logger.exception("Failed to auto-promote assignment %s", assignment_id)


def _load_profiles(client, user_ids: list[str]) -> dict[str, dict]:
    """Batch-load display_name and avatar_url from public.profile for a list of user IDs."""
    if not user_ids:
        return {}
    unique_ids = list(set(user_ids))
    try:
        resp = (
            client.table("profile")
            .select("id, display_name, avatar_url")
            .in_("id", unique_ids)
            .execute()
        )
        return {r["id"]: r for r in (resp.data or [])}
    except Exception:
        logger.exception("Failed to load profiles for %d users", len(unique_ids))
        return {}


def _attach_profile(row: dict, profiles: dict[str, dict]) -> dict:
    profile = profiles.get(row["user_id"], {})
    return {
        **row,
        "display_name": profile.get("display_name"),
        "avatar_url": profile.get("avatar_url"),
    }


def _strip_nested(row: dict) -> dict:
    """Remove nested join keys (e.g. 'project') from a Supabase response row."""
    return {k: v for k, v in row.items() if not isinstance(v, dict)}

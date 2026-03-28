import uuid
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from app.services.training.project_assets import list_project_assets


def create_training_from_project(
    client: Any,
    *,
    project_id: str,
    organization_id: str,
    created_by: str,
    title: str,
    description: str | None,
    due_date: datetime | None,
    asset_types: list[str],
    assignee_ids: list[str],
    publish: bool,
) -> dict[str, Any]:
    project_assets = list_project_assets(client, project_id)
    available_assets_by_type = {
        asset["asset_type"]: asset
        for asset in project_assets
        if asset["available"]
    }

    ordered_asset_types = dedupe_preserving_order(asset_types)
    if not ordered_asset_types:
        raise HTTPException(status_code=400, detail="At least one asset type is required")

    missing_asset_types = [
        asset_type
        for asset_type in ordered_asset_types
        if asset_type not in available_assets_by_type
    ]
    if missing_asset_types:
        raise HTTPException(
            status_code=400,
            detail=f"Selected assets are not available for this project: {', '.join(missing_asset_types)}",
        )

    normalized_assignee_ids = dedupe_preserving_order(assignee_ids)
    if normalized_assignee_ids:
        _validate_assignee_membership(
            client,
            organization_id=organization_id,
            assignee_ids=normalized_assignee_ids,
        )

    now = datetime.utcnow().isoformat()
    training_id = str(uuid.uuid4())
    training_row = {
        "id": training_id,
        "project_id": project_id,
        "title": title,
        "description": description,
        "status": "published" if publish else "draft",
        "created_by": created_by,
        "created_at": now,
        "updated_at": now,
    }

    try:
        training_response = (
            client.schema("RoleReady")
            .table("training")
            .insert(training_row)
            .execute()
        )
        if not training_response.data:
            raise HTTPException(status_code=500, detail="Failed to create training")

        module_rows = [
            {
                "id": str(uuid.uuid4()),
                "training_id": training_id,
                "title": available_assets_by_type[asset_type]["title"],
                "description": None,
                "module_type": asset_type,
                "sort_order": index,
                "content_url": None,
                "content_body": None,
                "is_required": True,
                "estimated_duration_minutes": None,
                "created_at": now,
                "updated_at": now,
            }
            for index, asset_type in enumerate(ordered_asset_types)
        ]
        if module_rows:
            module_response = (
                client.schema("RoleReady")
                .table("training_module")
                .insert(module_rows)
                .execute()
            )
            if not module_response.data:
                raise HTTPException(status_code=500, detail="Failed to create training modules")

        assignment_rows = [
            {
                "id": str(uuid.uuid4()),
                "training_id": training_id,
                "user_id": assignee_id,
                "assigned_by": created_by,
                "status": "assigned",
                "due_date": due_date.isoformat() if due_date else None,
                "created_at": now,
                "updated_at": now,
            }
            for assignee_id in normalized_assignee_ids
        ]
        if assignment_rows:
            assignment_response = (
                client.schema("RoleReady")
                .table("training_assignment")
                .insert(assignment_rows)
                .execute()
            )
            if not assignment_response.data:
                raise HTTPException(status_code=500, detail="Failed to create training assignments")

        return training_response.data[0]
    except Exception:
        _cleanup_failed_training_creation(client, training_id)
        raise


def reorder_training_modules(
    client: Any,
    *,
    training_id: str,
    modules: list[dict[str, Any]],
) -> None:
    module_ids = [str(module["module_id"]) for module in modules]
    if len(module_ids) != len(set(module_ids)):
        raise HTTPException(status_code=400, detail="Duplicate module IDs are not allowed")

    existing_response = (
        client.schema("RoleReady")
        .table("training_module")
        .select("id")
        .eq("training_id", training_id)
        .in_("id", module_ids)
        .execute()
    )
    existing_ids = {row["id"] for row in existing_response.data or []}
    missing_ids = [module_id for module_id in module_ids if module_id not in existing_ids]
    if missing_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Modules do not belong to this training: {', '.join(missing_ids)}",
        )

    now = datetime.utcnow().isoformat()
    payload = [
        {
            "id": str(module["module_id"]),
            "sort_order": module["sort_order"],
            "updated_at": now,
        }
        for module in modules
    ]

    response = (
        client.schema("RoleReady")
        .table("training_module")
        .upsert(payload, on_conflict="id")
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to reorder training modules")


def validate_training_assignee(
    client: Any,
    *,
    organization_id: str,
    assignee_id: str,
) -> None:
    _validate_assignee_membership(
        client,
        organization_id=organization_id,
        assignee_ids=[assignee_id],
    )


def dedupe_preserving_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered_values: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered_values.append(value)
    return ordered_values


def _validate_assignee_membership(
    client: Any,
    *,
    organization_id: str,
    assignee_ids: list[str],
) -> None:
    membership_response = (
        client.table("organization_member")
        .select("user_id")
        .eq("organization_id", organization_id)
        .in_("user_id", assignee_ids)
        .execute()
    )
    member_ids = {row["user_id"] for row in membership_response.data or []}
    missing_assignee_ids = [
        assignee_id
        for assignee_id in assignee_ids
        if assignee_id not in member_ids
    ]
    if missing_assignee_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Assignees must belong to the organization: {', '.join(missing_assignee_ids)}",
        )


def _cleanup_failed_training_creation(client: Any, training_id: str) -> None:
    try:
        client.schema("RoleReady").table("training_assignment").delete().eq(
            "training_id", training_id
        ).execute()
        client.schema("RoleReady").table("training_module").delete().eq(
            "training_id", training_id
        ).execute()
        client.schema("RoleReady").table("training").delete().eq("id", training_id).execute()
    except Exception:
        # Best-effort cleanup only; original error should still surface to the caller.
        pass

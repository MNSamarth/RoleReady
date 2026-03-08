"""Shared persistence helpers for single-row project assets."""

from __future__ import annotations

from typing import Any

from app.core.supabase import get_service_role_client


def upsert_project_asset(table_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Upsert a per-project asset row using project_id as the conflict key."""
    if not payload.get("project_id"):
        raise ValueError("project_id is required in asset payload")

    client = get_service_role_client()
    project_id = payload["project_id"]
    
    # Check if a record already exists
    existing = (
        client.schema("RoleReady")
        .table(table_name)
        .select("id")
        .eq("project_id", project_id)
        .limit(1)
        .execute()
    )
    
    if existing.data and len(existing.data) > 0:
        # Update existing record
        record_id = existing.data[0]["id"]
        response = (
            client.schema("RoleReady")
            .table(table_name)
            .update(payload)
            .eq("id", record_id)
            .execute()
        )
    else:
        # Insert new record
        response = (
            client.schema("RoleReady")
            .table(table_name)
            .insert(payload)
            .execute()
        )

    if not response.data:
        raise RuntimeError(f"Failed to save {table_name} record to database.")

    return response.data[0]

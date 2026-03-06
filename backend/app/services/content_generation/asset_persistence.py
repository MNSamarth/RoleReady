"""Shared persistence helpers for single-row project assets."""

from __future__ import annotations

from typing import Any

from app.core.supabase import get_service_role_client


def upsert_project_asset(table_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Upsert a per-project asset row using project_id as the conflict key."""
    if not payload.get("project_id"):
        raise ValueError("project_id is required in asset payload")

    client = get_service_role_client()
    response = (
        client.schema("RoleReady")
        .table(table_name)
        .upsert(payload, on_conflict="project_id")
        .execute()
    )

    if not response.data:
        raise RuntimeError(f"Failed to save {table_name} record to database.")

    return response.data[0]

from typing import Any, Dict, Optional

from app.core.supabase import get_service_role_client
from app.services.project_status_service import promote_failed_project_if_assets_ready


def get_mindmap_for_project(project_id: str) -> Optional[Dict[str, Any]]:
    """Fetch the latest mindmap record for a project."""
    client = get_service_role_client()
    response = (
        client.schema("RoleReady")
        .table("project_mindmap")
        .select("*")
        .eq("project_id", project_id)
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def upsert_mindmap(
    project_id: str,
    mermaid: str,
    retrieved_count: int,
    warning: Optional[str],
    sources: list[dict[str, Any]],
) -> Dict[str, Any]:
    """Delete any existing record for the project, then insert a new one."""
    client = get_service_role_client()

    existing = (
        client.schema("RoleReady")
        .table("project_mindmap")
        .select("id")
        .eq("project_id", project_id)
        .execute()
    )
    if existing.data:
        client.schema("RoleReady").table("project_mindmap").delete().eq(
            "project_id", project_id
        ).execute()

    new_record: Dict[str, Any] = {
        "project_id": project_id,
        "mermaid": mermaid,
        "retrieved_count": retrieved_count,
        "warning": warning,
        "sources": sources,
        "is_processed": True,
    }
    insert_response = (
        client.schema("RoleReady")
        .table("project_mindmap")
        .insert(new_record)
        .execute()
    )
    if not insert_response.data:
        raise RuntimeError("Failed to save mindmap to database.")
    saved = insert_response.data[0]
    promote_failed_project_if_assets_ready(project_id)

    return saved

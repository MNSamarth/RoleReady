from typing import Any, Dict, Optional

from app.core.supabase import get_service_role_client
from app.services.content_generation.asset_persistence import upsert_project_asset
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
    """Upsert one mindmap row per project."""
    saved = upsert_project_asset("project_mindmap", {
        "project_id": project_id,
        "mermaid": mermaid,
        "retrieved_count": retrieved_count,
        "warning": warning,
        "sources": sources,
        "is_processed": True,
    })
    promote_failed_project_if_assets_ready(project_id)

    return saved

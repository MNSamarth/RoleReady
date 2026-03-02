import logging
from typing import Dict, Optional

from app.core.supabase import get_service_role_client
from app.services.project_status_service import promote_failed_project_if_assets_ready

logger = logging.getLogger(__name__)


def get_infographic_for_project(project_id: str) -> Optional[Dict]:
    """Fetch the latest infographic record for a project."""
    client = get_service_role_client()
    response = (
        client.schema("RoleReady")
        .table("project_infographic")
        .select("*")
        .eq("project_id", project_id)
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def upsert_infographic(
    project_id: str,
    image_url: Optional[str],
    infographic_text: Optional[str] = None,
) -> Dict:
    """Delete any existing record for the project, then insert a new one."""
    client = get_service_role_client()

    # Delete existing
    existing = (
        client.schema("RoleReady")
        .table("project_infographic")
        .select("id")
        .eq("project_id", project_id)
        .execute()
    )
    if existing.data:
        client.schema("RoleReady").table("project_infographic").delete().eq(
            "project_id", project_id
        ).execute()

    # Insert new
    new_record = {
        "project_id": project_id,
        "image_url": image_url,
        "infographic_text": infographic_text,
        "is_processed": True,
    }
    insert_response = (
        client.schema("RoleReady")
        .table("project_infographic")
        .insert(new_record)
        .execute()
    )
    if not insert_response.data:
        raise RuntimeError("Failed to save infographic to database.")
    saved = insert_response.data[0]
    promote_failed_project_if_assets_ready(project_id)

    return saved

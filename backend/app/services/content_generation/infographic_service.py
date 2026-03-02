import logging
from typing import Dict, Optional

from app.core.supabase import get_service_role_client
from app.services.content_generation.asset_persistence import upsert_project_asset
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
    """Upsert one infographic row per project."""
    saved = upsert_project_asset("project_infographic", {
        "project_id": project_id,
        "image_url": image_url,
        "infographic_text": infographic_text,
        "is_processed": True,
    })
    promote_failed_project_if_assets_ready(project_id)

    return saved

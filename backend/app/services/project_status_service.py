import logging
from datetime import datetime
from typing import Optional, Tuple

from app.core.supabase import get_service_role_client

logger = logging.getLogger(__name__)


def _update_project_status(project_id: str, status: str) -> None:
    """Persist a new status value on the project row."""
    client = get_service_role_client()
    try:
        (
            client.schema("RoleReady")
            .table("project")
            .update({"status": status, "updated_at": datetime.utcnow().isoformat()})
            .eq("id", project_id)
            .execute()
        )
        logger.info("Project %s status -> %s", project_id, status)
    except Exception as exc:
        logger.error("Failed to update project %s status to %s: %s", project_id, status, exc)


def _get_project_status(project_id: str) -> Optional[str]:
    """Read the current project status."""
    client = get_service_role_client()
    try:
        response = (
            client.schema("RoleReady")
            .table("project")
            .select("status")
            .eq("id", project_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return None
        status = response.data[0].get("status")
        return str(status) if status is not None else None
    except Exception as exc:
        logger.error("Failed to fetch status for project %s: %s", project_id, exc)
        return None


def _has_processed_infographic(project_id: str) -> bool:
    """Return True when an infographic row exists and is marked processed."""
    client = get_service_role_client()
    try:
        response = (
            client.schema("RoleReady")
            .table("project_infographic")
            .select("is_processed")
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return False
        return bool(response.data[0].get("is_processed"))
    except Exception as exc:
        logger.error("Failed to check infographic readiness for project %s: %s", project_id, exc)
        return False


def _has_processed_mindmap(project_id: str) -> bool:
    """Return True when a mindmap row exists and is marked processed."""
    client = get_service_role_client()
    try:
        response = (
            client.schema("RoleReady")
            .table("project_mindmap")
            .select("is_processed")
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return False
        return bool(response.data[0].get("is_processed"))
    except Exception as exc:
        logger.error("Failed to check mindmap readiness for project %s: %s", project_id, exc)
        return False


def _has_processed_audio(project_id: str) -> bool:
    """Return True when an audio row exists and is marked processed."""
    client = get_service_role_client()
    try:
        response = (
            client.schema("RoleReady")
            .table("project_audio")
            .select("is_processed")
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return False
        return bool(response.data[0].get("is_processed"))
    except Exception as exc:
        logger.error("Failed to check audio readiness for project %s: %s", project_id, exc)
        return False


def get_generation_asset_readiness(project_id: str) -> Tuple[bool, bool, bool]:
    """Return (has_infographic, has_mindmap, has_audio) for a project."""
    return (
        _has_processed_infographic(project_id),
        _has_processed_mindmap(project_id),
        _has_processed_audio(project_id),
    )


def promote_failed_project_if_assets_ready(project_id: str) -> bool:
    """
    Promote project status failed -> completed when required generation assets are ready.

    This is used after manual asset regeneration so the UI can recover from an older
    failed pipeline status once infographic and mindmap are both available.
    """
    current_status = _get_project_status(project_id)
    if current_status != "failed":
        return False

    has_infographic, has_mindmap, has_audio = get_generation_asset_readiness(project_id)
    if not (has_infographic and has_mindmap and has_audio):
        logger.info(
            "Project %s remains failed (infographic_ready=%s, mindmap_ready=%s, audio_ready=%s)",
            project_id,
            has_infographic,
            has_mindmap,
            has_audio,
        )
        return False

    _update_project_status(project_id, "completed")
    logger.info("Project %s promoted failed -> completed after manual regeneration", project_id)
    return True

"""
Prompt Service – CRUD and default resolution for per-project AI instructions.

Each generation type (summary, narration, mindmap, infographic_text) has a
default instruction stored in the ``prompt_default`` DB table (seeded by
migration).  Users may override these on a per-project basis via the
``project_prompt`` table.

Resolution order:
    1. project_prompt  (per-project user override)
    2. prompt_default  (system default, DB-seeded by migration)

Single source of truth for default prompt text is the migration:
    frontend/supabase/migrations/20260301080000_create_project_prompt_table.sql
"""

import logging
from typing import Any, Dict, List, Optional

from app.core.supabase import get_service_role_client

logger = logging.getLogger(__name__)

VALID_PROMPT_TYPES = frozenset({"summary", "narration", "mindmap", "infographic_text"})


# ---------------------------------------------------------------------------
# prompt_default table CRUD
# ---------------------------------------------------------------------------

def get_all_defaults() -> List[Dict[str, Any]]:
    """Fetch all rows from prompt_default."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("prompt_default")
        .select("*")
        .execute()
    )
    return resp.data or []


def get_default_instruction(prompt_type: str) -> Optional[str]:
    """Fetch a single default instruction from prompt_default."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("prompt_default")
        .select("instruction")
        .eq("prompt_type", prompt_type)
        .limit(1)
        .execute()
    )
    if resp.data:
        return resp.data[0]["instruction"]
    return None


def get_prompt_for_project(project_id: str, prompt_type: str) -> Optional[Dict[str, Any]]:
    """Fetch a single custom prompt for a project + type pair."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("project_prompt")
        .select("*")
        .eq("project_id", project_id)
        .eq("prompt_type", prompt_type)
        .limit(1)
        .execute()
    )
    return resp.data[0] if resp.data else None


def get_all_prompts_for_project(project_id: str) -> List[Dict[str, Any]]:
    """Fetch all custom prompts saved for a project."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("project_prompt")
        .select("*")
        .eq("project_id", project_id)
        .execute()
    )
    return resp.data or []


def upsert_prompt(project_id: str, prompt_type: str, instruction: str) -> Dict[str, Any]:
    """Insert or update a custom prompt instruction for a project."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("project_prompt")
        .upsert(
            {
                "project_id": project_id,
                "prompt_type": prompt_type,
                "instruction": instruction,
            },
            on_conflict="project_id,prompt_type",
        )
        .execute()
    )
    if not resp.data:
        raise RuntimeError("Failed to upsert project prompt")
    return resp.data[0]


def delete_prompt(project_id: str, prompt_type: str) -> bool:
    """Remove a per-project override so the project reverts to the system default."""
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("project_prompt")
        .delete()
        .eq("project_id", project_id)
        .eq("prompt_type", prompt_type)
        .execute()
    )
    return bool(resp.data)


def resolve_instruction(project_id: str, prompt_type: str) -> str:
    """Return per-project instruction → DB default.

    Raises RuntimeError if neither source provides an instruction,
    which indicates a missing DB seed (migration not applied).
    """
    try:
        row = get_prompt_for_project(project_id, prompt_type)
        if row and row.get("instruction"):
            return row["instruction"]
    except Exception as exc:
        logger.warning(
            "Failed to fetch custom prompt for project %s / %s: %s",
            project_id,
            prompt_type,
            exc,
        )

    try:
        db_default = get_default_instruction(prompt_type)
        if db_default:
            return db_default
    except Exception as exc:
        logger.error(
            "Failed to fetch DB default for %s: %s",
            prompt_type,
            exc,
        )

    raise RuntimeError(
        f"No instruction found for prompt_type '{prompt_type}'. "
        "Ensure the prompt_default table is seeded (run migrations)."
    )

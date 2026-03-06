"""
Pipeline Service – Orchestrates the automated flow:

    Create Project
        → Data Ingestion (GitHub / Documents)
            → AI Content Generation (summarization → infographic / mindmap / audio)

All steps run in the background and communicate exclusively via ``project_id``.
The project's ``status`` column is updated at every stage so the frontend can
poll for progress.
"""

import logging
from datetime import datetime
from typing import Optional

from app.core.supabase import get_service_role_client
from app.services.content_generation.summarization import summarize_embeddings
from app.services.pipeline_steps import (
    run_document_ingestion,
    run_github_ingestion,
    run_infographic_generation,
    run_mindmap_generation,
    run_tts_generation,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers – project status management
# ---------------------------------------------------------------------------

def _update_project_status(project_id: str, status: str) -> None:
    """Persist a new status value on the project row."""
    client = get_service_role_client()
    try:
        client.schema("RoleReady").table("project").update({
            "status": status,
            "updated_at": datetime.utcnow().isoformat(),
        }).eq("id", project_id).execute()
        logger.info("Project %s status → %s", project_id, status)
    except Exception as exc:
        logger.error("Failed to update project %s status to %s: %s", project_id, status, exc)


def _get_project(project_id: str) -> Optional[dict]:
    """Fetch the full project row."""
    client = get_service_role_client()
    try:
        resp = (
            client.schema("RoleReady")
            .table("project")
            .select("*")
            .eq("id", project_id)
            .limit(1)
            .execute()
        )
        return resp.data[0] if resp.data else None
    except Exception as exc:
        logger.error("Failed to fetch project %s: %s", project_id, exc)
        return None


# ---------------------------------------------------------------------------
# Data‑ingestion step
# ---------------------------------------------------------------------------

def _run_ingestion(project_id: str, github_link: Optional[str]) -> bool:
    """
    Run all applicable data‑ingestion steps for a project.

    Returns ``True`` when at least one ingestion source succeeded.
    """
    success = False

    # 1. GitHub ingestion (if a repo link is configured)
    if github_link:
        try:
            logger.info("Starting GitHub ingestion for project %s …", project_id)
            run_github_ingestion(project_id, github_link)
            success = True
            logger.info("GitHub ingestion completed for project %s", project_id)
        except Exception as exc:
            logger.error("GitHub ingestion failed for project %s: %s", project_id, exc)

    # 2. Document ingestion (process any uploaded documents)
    try:
        logger.info("Starting document ingestion for project %s …", project_id)
        inserted = run_document_ingestion(project_id)
        if inserted and inserted > 0:
            success = True
            logger.info("Document ingestion completed for project %s (%d embeddings)", project_id, inserted)
        else:
            logger.info("No documents to ingest for project %s", project_id)
    except Exception as exc:
        logger.error("Document ingestion failed for project %s: %s", project_id, exc)

    return success


# ---------------------------------------------------------------------------
# AI content‑generation step
# ---------------------------------------------------------------------------

def _run_ai_generation(project_id: str) -> bool:
    """
    Trigger all AI content‑generation services for a project.

    Each service reads the project summary (or embeddings) by itself –
    we only pass ``project_id``.

    Returns ``True`` if at least one generation succeeded.
    """
    summary_ok = False
    infographic_ok = False
    mindmap_ok = False
    audio_ok = False

    # 1. Summarization – must run first because other services depend on it
    try:
        logger.info("Generating summary for project %s …", project_id)
        summary_result = summarize_embeddings(project_id=project_id)
        summary_ok = bool(summary_result.get("saved_to_db"))
        if not summary_ok:
            raise RuntimeError("Summary generation finished but was not persisted")
        logger.info("Summary generated for project %s", project_id)
    except Exception as exc:
        logger.error("Summarization failed for project %s: %s", project_id, exc)

    # 2. Infographic generation
    try:
        logger.info("Generating infographic for project %s …", project_id)
        run_infographic_generation(project_id)
        infographic_ok = True
        logger.info("Infographic generated and saved for project %s", project_id)
    except Exception as exc:
        logger.error("Infographic generation failed for project %s: %s", project_id, exc)

    # 3. Mindmap generation
    try:
        logger.info("Generating mindmap for project %s …", project_id)
        project = _get_project(project_id)
        query = (project or {}).get("title", "project overview")
        run_mindmap_generation(
            project_id,
            query=query,
            require_context=False,
        )
        mindmap_ok = True
        logger.info("Mindmap generated and saved for project %s", project_id)
    except Exception as exc:
        logger.error("Mindmap generation failed for project %s: %s", project_id, exc)

    # 4. Audio generation (TTS) – requires summary
    if summary_ok:
        try:
            logger.info("Generating TTS audio for project %s …", project_id)
            run_tts_generation(project_id)
            audio_ok = True
            logger.info("TTS audio generated and saved for project %s", project_id)
        except Exception as exc:
            logger.error("Audio generation failed for project %s: %s", project_id, exc)

    return summary_ok and infographic_ok and mindmap_ok and audio_ok


# ---------------------------------------------------------------------------
# Public entry point – called from the project endpoint as a background task
# ---------------------------------------------------------------------------

def _has_data_sources(project: dict, github_link_override: Optional[str] = None) -> bool:
    """Return True when the project has at least one data source to ingest."""
    github_link = github_link_override if github_link_override is not None else project.get("github_link")
    if github_link:
        return True

    # Check whether any documents have been uploaded for this project
    client = get_service_role_client()
    resp = (
        client.schema("RoleReady")
        .table("document")
        .select("id")
        .eq("project_id", project["id"])
        .limit(1)
        .execute()
    )
    if resp.data:
        return True

    return False


def run_project_pipeline(project_id: str, github_link_override: Optional[str] = None) -> None:
    """
    Full background pipeline executed after a project is created.

    The pipeline only runs when the project has at least one data source
    (GitHub link or uploaded documents).  If nothing is configured the
    project stays in ``created`` status so the user can add resources
    and trigger the pipeline later.

    Args:
        project_id: Target project ID.
        github_link_override: Optional immutable repo URL from queued job payload.
            When provided, this value is used for GitHub ingestion instead of
            re-reading ``project.github_link`` from the database.

    Status transitions:
        created → ingesting → ingestion_completed → generating_assets → completed
                                                                       ↘ failed
                            ↘ failed (ingestion)
    """
    logger.info("=== Pipeline started for project %s ===", project_id)

    project = _get_project(project_id)
    if not project:
        logger.error("Pipeline aborted – project %s not found", project_id)
        return

    # ── Guard: only proceed when there is something to ingest ──────────
    try:
        has_data_sources = _has_data_sources(project, github_link_override=github_link_override)
    except Exception:
        logger.exception(
            "Failed to evaluate data sources for project %s. Marking pipeline as failed.",
            project_id,
        )
        _update_project_status(project_id, "failed")
        return

    if not has_data_sources:
        logger.info(
            "No data sources configured for project %s – "
            "pipeline will not run. Project stays in 'created' status.",
            project_id,
        )
        return

    github_link = github_link_override if github_link_override is not None else project.get("github_link")

    # ── Step 1: Data Ingestion ──────────────────────────────────────────
    _update_project_status(project_id, "ingesting")

    ingestion_ok = _run_ingestion(project_id, github_link)

    if not ingestion_ok:
        logger.warning("All ingestion sources failed for project %s – marking failed", project_id)
        _update_project_status(project_id, "failed")
        return

    _update_project_status(project_id, "ingestion_completed")

    # ── Step 2: AI Content Generation ───────────────────────────────────
    _update_project_status(project_id, "generating_assets")

    generation_ok = _run_ai_generation(project_id)

    if generation_ok:
        _update_project_status(project_id, "completed")
        logger.info("=== Pipeline completed for project %s ===", project_id)
    else:
        _update_project_status(project_id, "failed")
        logger.warning("=== Pipeline failed (AI generation) for project %s ===", project_id)

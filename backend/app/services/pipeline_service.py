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
from app.services.content_generation.generate_infographics import generate_infographic
from app.services.content_generation.infographic_service import upsert_infographic
from app.services.content_generation.mindmap import generate_mindmap
from app.services.content_generation.mindmap_service import upsert_mindmap
from app.services.content_generation.summarization import summarize_embeddings
from app.services.content_generation.tts_service import generate_and_upload_audio, upsert_audio
from app.services.data_ingestion.document_embeddings import process_documents_for_project
from app.services.data_ingestion.github_embeddings import process_github_repo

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
            process_github_repo(project_id, github_link)
            success = True
            logger.info("GitHub ingestion completed for project %s", project_id)
        except Exception as exc:
            logger.error("GitHub ingestion failed for project %s: %s", project_id, exc)

    # 2. Document ingestion (process any uploaded documents)
    try:
        logger.info("Starting document ingestion for project %s …", project_id)
        inserted = process_documents_for_project(project_id=project_id)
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
        infographic_result = generate_infographic(project_id)
        if not infographic_result:
            raise RuntimeError("Infographic generation returned no result")

        infographic_text = infographic_result.get("text")
        image_url = infographic_result.get("image_url")
        if not infographic_text and not image_url:
            raise RuntimeError("Infographic result had neither text nor image")

        upsert_infographic(
            project_id=project_id,
            image_url=image_url,
            infographic_text=infographic_text,
        )
        infographic_ok = True
        logger.info("Infographic generated and saved for project %s", project_id)
    except Exception as exc:
        logger.error("Infographic generation failed for project %s: %s", project_id, exc)

    # 3. Mindmap generation
    try:
        logger.info("Generating mindmap for project %s …", project_id)
        project = _get_project(project_id)
        query = (project or {}).get("title", "project overview")
        mindmap_result = generate_mindmap(
            query=query,
            project_id=project_id,
            require_context=False,
        )
        mermaid = str(mindmap_result.get("mermaid", "")).strip()
        if not mermaid:
            raise RuntimeError("Mindmap result did not include mermaid content")

        upsert_mindmap(
            project_id=project_id,
            mermaid=mermaid,
            retrieved_count=int(mindmap_result.get("retrievedCount", 0)),
            warning=mindmap_result.get("warning"),
            sources=mindmap_result.get("sources") or [],
        )
        mindmap_ok = True
        logger.info("Mindmap generated and saved for project %s", project_id)
    except Exception as exc:
        logger.error("Mindmap generation failed for project %s: %s", project_id, exc)

    # 4. Audio generation (TTS) – requires summary
    if summary_ok:
        try:
            logger.info("Generating TTS audio for project %s …", project_id)
            audio_result = generate_and_upload_audio(project_id)
            upsert_audio(
                project_id=project_id,
                audio_url=audio_result.get("audio_url"),
                script=audio_result.get("script"),
            )
            audio_ok = True
            logger.info("TTS audio generated and saved for project %s", project_id)
        except Exception as exc:
            logger.error("Audio generation failed for project %s: %s", project_id, exc)

    return summary_ok and infographic_ok and mindmap_ok and audio_ok


# ---------------------------------------------------------------------------
# Public entry point – called from the project endpoint as a background task
# ---------------------------------------------------------------------------

def run_project_pipeline(project_id: str) -> None:
    """
    Full background pipeline executed after a project is created.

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

    github_link = project.get("github_link")

    # ── Step 1: Data Ingestion ──────────────────────────────────────────
    _update_project_status(project_id, "ingesting")

    ingestion_ok = _run_ingestion(project_id, github_link)

    if not ingestion_ok:
        # If there was nothing to ingest at all (no github link AND no docs),
        # we still allow proceeding – the project simply has no embeddings yet.
        # But if sources existed and ALL failed, mark as failed.
        has_sources = bool(github_link)
        if has_sources:
            logger.warning("All ingestion sources failed for project %s – marking failed", project_id)
            _update_project_status(project_id, "failed")
            return
        else:
            logger.info("No ingestion sources configured for project %s – skipping to AI generation", project_id)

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

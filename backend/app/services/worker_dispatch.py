"""Worker Dispatch – Route Cloud Tasks jobs to shared pipeline steps."""

import logging
from datetime import datetime
from typing import Any, Optional

from app.core.supabase import get_service_role_client
from app.services.job_execution import run_job_with_status
from app.services.pipeline_service import run_project_pipeline
from app.services.pipeline_steps import (
    run_document_ingestion,
    run_github_ingestion,
    run_infographic_generation,
    run_mindmap_generation,
    run_tts_generation,
)

logger = logging.getLogger(__name__)


def _update_project_status(project_id: str, status: str) -> None:
    client = get_service_role_client()
    try:
        client.schema("RoleReady").table("project").update({
            "status": status,
            "updated_at": datetime.utcnow().isoformat(),
        }).eq("id", project_id).execute()
    except Exception:
        logger.exception("Failed to update project %s status to %s", project_id, status)


def _read_project_status(project_id: str) -> Optional[str]:
    client = get_service_role_client()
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


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def dispatch_job(
    job_id: str,
    job_type: str,
    project_id: str,
    params: dict[str, Any],
) -> None:
    def run() -> None:
        if job_type == "github_ingestion":
            if _as_bool(params.get("run_full_pipeline", False)):
                queued_repo_url = str(params.get("repo_url", "")).strip()
                if not queued_repo_url:
                    _update_project_status(project_id, "failed")
                    raise ValueError("repo_url is required when run_full_pipeline is enabled")

                logger.info("Running full project pipeline in worker for project %s", project_id)
                run_project_pipeline(project_id, github_link_override=queued_repo_url)
                final_status = _read_project_status(project_id)
                if final_status != "completed":
                    if final_status != "failed":
                        _update_project_status(project_id, "failed")
                    raise RuntimeError(
                        "Project pipeline did not complete successfully "
                        f"(project_id={project_id}, final_status={final_status})"
                    )
                return

            run_github_ingestion(project_id, params.get("repo_url", ""))
            return
        if job_type == "document_ingestion":
            document_ids = params.get("document_ids")
            run_document_ingestion(project_id, document_ids=document_ids)
            return
        if job_type == "infographic_generation":
            run_infographic_generation(project_id)
            return
        if job_type == "mindmap_generation":
            run_mindmap_generation(
                project_id,
                query=params.get("query", "project overview"),
                max_docs=params.get("max_docs", 6),
                require_context=params.get("require_context", True),
            )
            return
        if job_type == "tts_generation":
            run_tts_generation(
                project_id,
                voice=params.get("voice", "alloy"),
                model=params.get("model", "tts-1"),
                fmt=params.get("format", "mp3"),
            )
            return

        raise ValueError(f"Unknown job_type: {job_type}")

    run_job_with_status(
        job_id=job_id,
        job_type=job_type,
        project_id=project_id,
        runner=run,
    )

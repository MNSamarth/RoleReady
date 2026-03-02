"""Worker Dispatch – Route Cloud Tasks jobs to shared pipeline steps."""

from typing import Any

from app.services.job_execution import run_job_with_status
from app.services.pipeline_steps import (
    run_document_ingestion,
    run_github_ingestion,
    run_infographic_generation,
    run_mindmap_generation,
    run_tts_generation,
)


def dispatch_job(
    job_id: str,
    job_type: str,
    project_id: str,
    params: dict[str, Any],
) -> None:
    def run() -> None:
        if job_type == "github_ingestion":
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

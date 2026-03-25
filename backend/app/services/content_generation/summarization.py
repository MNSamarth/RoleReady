import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.gemini import generate_content_or_raise
from app.core.supabase import get_service_role_client

logger = logging.getLogger(__name__)

SUMMARY_MODEL = "gemini-2.0-flash"
SUMMARY_TEMPERATURE = 0.2
SUMMARY_MAX_OUTPUT_TOKENS = 1200
MAX_SUMMARY_SOURCE_CHARS = 50000
EMBEDDING_PAGE_SIZE = 500


def fetch_embeddings_from_db(project_id: str) -> List[Dict[str, Any]]:
    """Fetch all embeddings for a project using pagination to avoid OOM."""
    supabase = get_service_role_client()
    all_rows: List[Dict[str, Any]] = []
    offset = 0

    try:
        while True:
            response = (
                supabase.schema("RoleReady")
                .table("embedding")
                .select("content,metadata")
                .eq("project_id", project_id)
                .range(offset, offset + EMBEDDING_PAGE_SIZE - 1)
                .execute()
            )
            batch = response.data or []
            if not batch:
                break
            all_rows.extend(batch)
            if len(batch) < EMBEDDING_PAGE_SIZE:
                break  # last page
            offset += EMBEDDING_PAGE_SIZE

        logger.info(
            "Fetched %d embeddings for project %s (pages: %d)",
            len(all_rows),
            project_id,
            (offset // EMBEDDING_PAGE_SIZE) + 1,
        )
        return all_rows
    except Exception as exc:
        logger.exception("Failed to fetch embeddings for project %s: %s", project_id, exc)
        return []


def extract_text_from_embeddings(embeddings: List[Dict[str, Any]]) -> str:
    """Extract source text from embedding rows."""
    texts: List[str] = []

    for emb in embeddings:
        metadata = emb.get("metadata") or {}

        # Prefer the normalized content column; fallback to metadata payloads.
        content = emb.get("content") or metadata.get("excerpt") or metadata.get("content") or ""
        if isinstance(content, str):
            normalized = content.strip()
            if normalized:
                texts.append(normalized)

    return "\n\n".join(texts)


def _build_summary_prompt(project_id: str, source_text: str, instruction: str) -> str:
    return "\n".join(
        [
            instruction,
            "Return plain text only (no markdown code fences).",
            "Structure the summary with these headings:",
            "1) Project purpose",
            "2) Core capabilities",
            "3) Architecture and technologies",
            "4) Risks and constraints",
            "5) Suggested next steps",
            "",
            f"Project ID: {project_id}",
            "",
            "Source text:",
            source_text,
        ]
    )


def generate_summary_with_gemini(text: str, project_id: str) -> str:
    """Generate project summary using Gemini via shared SDK client."""
    source_text = text.strip()
    if not source_text:
        return "No text available to summarize."

    if len(source_text) > MAX_SUMMARY_SOURCE_CHARS:
        logger.info(
            "Summary source text exceeds limit for project %s (%d chars). Truncating to %d chars.",
            project_id,
            len(source_text),
            MAX_SUMMARY_SOURCE_CHARS,
        )
        source_text = source_text[:MAX_SUMMARY_SOURCE_CHARS] + "\n\n...(truncated)"

    from app.services.content_generation.prompt_service import resolve_instruction
    instruction = resolve_instruction(project_id, "summary")
    prompt = _build_summary_prompt(project_id, source_text, instruction)

    try:
        return generate_content_or_raise(
            prompt,
            model=SUMMARY_MODEL,
            temperature=SUMMARY_TEMPERATURE,
            max_output_tokens=SUMMARY_MAX_OUTPUT_TOKENS,
        )
    except Exception as exc:
        logger.exception("Failed to generate summary for project %s: %s", project_id, exc)
        raise RuntimeError("AI summary generation failed") from exc


def save_summary_to_db(project_id: str, summary: str) -> bool:
    """Upsert project summary in DB."""
    supabase = get_service_role_client()

    try:
        payload = {
            "project_id": project_id,
            "content": summary,
            "status": bool(summary),
            "updated_at": datetime.utcnow().isoformat(),
        }

        (
            supabase.schema("RoleReady")
            .table("project_summary")
            .upsert(payload, on_conflict="project_id")
            .execute()
        )

        logger.info("Saved summary for project %s", project_id)
        return True
    except Exception as exc:
        logger.exception("Failed to save summary for project %s: %s", project_id, exc)
        return False


def get_summary_from_db(project_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve an existing summary for the project."""
    supabase = get_service_role_client()
    try:
        resp = (
            supabase.schema("RoleReady")
            .table("project_summary")
            .select("*")
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        return resp.data[0] if resp.data else None
    except Exception as exc:
        logger.exception("Failed to retrieve summary for project %s: %s", project_id, exc)
        return None


def summarize_embeddings(project_id: str) -> Dict[str, Any]:
    """Generate summary for all embeddings in a project and persist it."""
    embeddings = fetch_embeddings_from_db(project_id)

    if not embeddings:
        raise ValueError(f"No embeddings found for project_id: {project_id}")

    text = extract_text_from_embeddings(embeddings)
    summary = generate_summary_with_gemini(text, project_id)
    save_success = save_summary_to_db(project_id, summary)

    return {
        "summary": summary,
        "embeddings_count": len(embeddings),
        "project_id": project_id,
        "saved_to_db": save_success,
    }

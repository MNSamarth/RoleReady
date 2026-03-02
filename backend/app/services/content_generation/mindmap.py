"""Mindmap generation service using Supabase (pgvector) + Gemini.

Service layer only (no FastAPI imports).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.gemini import embed_text_or_raise, generate_content_or_raise
from app.core.supabase import get_service_role_client

_DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
_GENERATION_MODEL = "gemini-2.0-flash"
_GENERATION_TEMPERATURE = 0.3
_GENERATION_MAX_OUTPUT_TOKENS = 800


class MindmapError(RuntimeError):
    """Raised when mindmap generation fails."""


@dataclass(frozen=True)
class MatchDoc:
    id: str
    content: str
    source: Optional[str]
    document_id: Optional[str]
    chunk_index: Optional[int]
    metadata: Any
    similarity: float


def gemini_embed(
    text: str,
    *,
    model: str,
    output_dimensionality: int,
) -> List[float]:
    """Embed text via shared Gemini SDK client."""
    if not model:
        raise MindmapError("Missing Gemini embedding model configuration")
    if output_dimensionality <= 0:
        raise MindmapError("GEMINI_EMBEDDING_OUTPUT_DIMENSIONALITY must be positive")

    try:
        return embed_text_or_raise(
            text,
            model=model,
            output_dimensionality=output_dimensionality,
            task_type="RETRIEVAL_QUERY",
        )
    except Exception as exc:
        message = str(exc)
        # Surface a clear message when model availability is the issue.
        if "not found" in message.lower() or "404" in message:
            raise MindmapError(
                f"Gemini embedding model '{model}' is unavailable for embedContent."
            ) from exc
        raise MindmapError(f"Failed to generate Gemini embedding: {message}") from exc


def _build_mermaid_prompt(query: str, context: str, instruction: str) -> str:
    return "\n".join(
        [
            instruction,
            "Output contract (strict):",
            "- Your response MUST be Mermaid notation only.",
            "- The first non-empty line MUST be exactly: mindmap",
            "- The second non-empty line MUST define the root node in this form: `  root((...))`",
            "- Use valid Mermaid mindmap syntax only.",
            "- Do NOT output Markdown code fences.",
            "- Do NOT output explanations, headings, or any non-Mermaid prose.",
            "- Do NOT include source annotations or metadata tags (e.g. `[src:...]`, `chunk:...`, `doc:...`).",
            "Keep labels short. Prefer 2-4 levels deep. Avoid special characters that often break parsing.",
            "",
            f"User request: {query}",
            "",
            "Relevant context snippets:",
            context or "(no context)",
            "",
            "Now return ONLY the Mermaid mindmap text:",
        ]
    )


def gemini_generate_mermaid(query: str, context: str, instruction: str) -> str:
    """Generate Mermaid mindmap text via shared Gemini SDK client."""
    prompt = _build_mermaid_prompt(query, context, instruction)

    try:
        mermaid = generate_content_or_raise(
            prompt,
            model=_GENERATION_MODEL,
            temperature=_GENERATION_TEMPERATURE,
            max_output_tokens=_GENERATION_MAX_OUTPUT_TOKENS,
        )
    except Exception as exc:
        raise MindmapError(f"Failed to generate Mermaid mindmap: {exc}") from exc

    # Strip accidental code fences, just in case.
    normalized = mermaid.strip()
    if normalized.lower().startswith("```"):
        normalized = normalized.replace("```mermaid", "```")
        normalized = normalized.lstrip("` ").lstrip()
    if normalized.endswith("```"):
        normalized = normalized[:-3].strip()

    if not normalized:
        raise MindmapError("Gemini returned empty Mermaid text")

    return normalized


def _supabase_rpc_match_embedding(
    *,
    query_embedding: List[float],
    match_count: int,
    filter_project_id: Optional[str],
) -> List[MatchDoc]:
    payload: Dict[str, Any] = {
        "query_embedding": query_embedding,
        "match_count": match_count,
        "filter_project_id": filter_project_id,
    }

    client = get_service_role_client()
    try:
        response = client.rpc("match_embedding", payload).execute()
    except Exception as exc:
        raise MindmapError(f"Error calling Supabase RPC match_embedding: {exc}") from exc

    data = response.data

    if not isinstance(data, list):
        return []

    docs: List[MatchDoc] = []
    for row in data:
        if not isinstance(row, dict):
            continue

        source = row.get("source")
        doc_id = row.get("document_id")
        chunk_idx = row.get("chunk_index")

        docs.append(
            MatchDoc(
                id=str(row.get("id", "")),
                content=str(row.get("content", "")),
                source=None if source is None else str(source),
                document_id=None if doc_id is None else str(doc_id),
                chunk_index=None if chunk_idx is None else int(chunk_idx),
                metadata=row.get("metadata"),
                similarity=float(row.get("similarity", 0.0)),
            )
        )

    return docs


def generate_mindmap(
    *,
    query: str,
    max_docs: int = 6,
    project_id: Optional[str] = None,
    require_context: bool = True,
) -> Dict[str, Any]:
    """Generate a Mermaid mindmap string.

    Returns:
      {"mermaid": str, "retrievedCount": int, "warning": str|None, "sources": [{"id": str}, ...]}
    """

    query = (query or "").strip()
    if not query:
        raise MindmapError("Missing query")

    settings = get_settings()
    if not settings.gemini_api_key:
        raise MindmapError("Missing GEMINI_API_KEY")

    embedding_model = settings.gemini_embedding_model or _DEFAULT_EMBEDDING_MODEL
    embedding_output_dimensionality = settings.gemini_embedding_output_dimensionality

    max_docs_int = max(1, min(12, int(max_docs)))

    embedding = gemini_embed(
        query,
        model=embedding_model,
        output_dimensionality=embedding_output_dimensionality,
    )

    match_docs = _supabase_rpc_match_embedding(
        query_embedding=embedding,
        match_count=max_docs_int,
        filter_project_id=project_id,
    )

    if require_context and len(match_docs) == 0:
        raise MindmapError(
            "No embedding context found for this query. This usually means either the embeddings table is empty for the given project_id, "
            "or your query embedding model/dimension does not match the stored vectors."
        )

    context_blocks: List[str] = []
    for idx, doc in enumerate(match_docs):
        header_parts: List[str] = []
        if doc.source:
            header_parts.append(f"src:{doc.source}")
        if doc.document_id:
            header_parts.append(f"doc:{doc.document_id}")
        if doc.chunk_index is not None:
            header_parts.append(f"chunk:{doc.chunk_index}")

        header = " ".join(header_parts) if header_parts else doc.id
        context_blocks.append(f"[{idx + 1}] {header}\n{doc.content}")

    context = "\n\n".join(context_blocks)

    from app.services.content_generation.prompt_service import resolve_instruction
    instruction = resolve_instruction(project_id or "", "mindmap")
    mermaid = gemini_generate_mermaid(query, context, instruction)

    warning = (
        "Generated mindmap without retrieved embedding context (no matches returned)."
        if len(match_docs) == 0
        else None
    )

    return {
        "mermaid": mermaid,
        "retrievedCount": len(match_docs),
        "warning": warning,
        "sources": [{"id": (doc.document_id or doc.id)} for doc in match_docs],
    }

"""Mindmap generation service using Supabase (pgvector) + Gemini.

This is the service layer (no FastAPI imports). It is a Python port of:
- roleready-mindmap/supabase/functions/generate-mindmap/index.ts

Public API:
- generate_mindmap(...)

Environment variables (optional):
- SUPABASE_URL
- SUPABASE_SERVICE_ROLE_KEY
- GEMINI_API_KEY
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


_DEFAULT_TIMEOUT_S = 30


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


def _post_json(
    url: str,
    body: Dict[str, Any],
    headers: Dict[str, str],
    timeout_s: int = _DEFAULT_TIMEOUT_S,
) -> Any:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url=url, data=data, method="POST")
    for k, v in headers.items():
        req.add_header(k, v)

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8")
            if not raw:
                return None
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8")
        except Exception:
            err_body = ""
        raise MindmapError(f"HTTP {e.code} calling {url}: {err_body or e.reason}") from e
    except (urllib.error.URLError, socket.timeout) as e:
        raise MindmapError(f"Network error calling {url}: {e}") from e


def gemini_embed(text: str, api_key: str) -> List[float]:
    """Embed text via Gemini embedContent API."""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent"
    )

    data = _post_json(
        url,
        body={"content": {"parts": [{"text": text}]}},
        headers={
            "content-type": "application/json",
            "x-goog-api-key": api_key,
        },
    )

    values = (data or {}).get("embedding", {}).get("values")
    if not isinstance(values, list) or not values:
        raise MindmapError("Gemini embedContent returned no embedding values")

    return [float(v) for v in values]


def gemini_generate_mermaid(query: str, context: str, api_key: str) -> str:
    """Generate Mermaid mindmap text via Gemini generateContent API."""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    )

    prompt = "\n".join(
        [
            "You generate Mermaid diagrams for mindmaps.",
            "Return ONLY valid Mermaid text (no Markdown fences, no commentary).",
            "Use Mermaid mindmap syntax: start with a line `mindmap`.",
            "Keep labels short. Prefer 2-4 levels deep. Avoid special characters that often break parsing.",
            "If you can, append a source marker at the end of a node label like ` [src:SOURCE_ID]`.",
            "",
            f"User request: {query}",
            "",
            "Relevant context snippets:",
            context or "(no context)",
            "",
            "Now output the Mermaid diagram:",
        ]
    )

    data = _post_json(
        url,
        body={
            "contents": [
                {"role": "user", "parts": [{"text": prompt}]},
            ],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 800},
        },
        headers={
            "content-type": "application/json",
            "x-goog-api-key": api_key,
        },
    )

    candidates = (data or {}).get("candidates") or []
    parts: List[str] = []
    if candidates:
        content_obj = (candidates[0] or {}).get("content") or {}
        for part in (content_obj.get("parts") or []):
            text = (part or {}).get("text")
            if isinstance(text, str) and text:
                parts.append(text)

    mermaid = "".join(parts).strip()
    if not mermaid:
        raise MindmapError("Gemini returned empty Mermaid text")

    # Strip accidental code fences, just in case.
    if mermaid.lower().startswith("```"):
        mermaid = mermaid.replace("```mermaid", "```")
        mermaid = mermaid.lstrip("` ").lstrip()
    if mermaid.endswith("```"):
        mermaid = mermaid[: -3].strip()

    return mermaid.strip()


def _supabase_rpc_match_embedding(
    *,
    supabase_url: str,
    service_role_key: str,
    query_embedding: List[float],
    match_count: int,
    filter_project_id: Optional[str],
) -> List[MatchDoc]:
    base = supabase_url.rstrip("/")
    url = f"{base}/rest/v1/rpc/match_embedding"

    payload: Dict[str, Any] = {
        "query_embedding": query_embedding,
        "match_count": match_count,
        "filter_project_id": filter_project_id,
    }

    data = _post_json(
        url,
        body=payload,
        headers={
            "content-type": "application/json",
            "apikey": service_role_key,
            "authorization": f"Bearer {service_role_key}",
        },
    )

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
    supabase_url: Optional[str] = None,
    supabase_service_role_key: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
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

    supabase_url = supabase_url or os.getenv("SUPABASE_URL")
    supabase_service_role_key = supabase_service_role_key or os.getenv(
        "SUPABASE_SERVICE_ROLE_KEY"
    )
    gemini_api_key = gemini_api_key or os.getenv("GEMINI_API_KEY")

    if not supabase_url or not supabase_service_role_key:
        raise MindmapError("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY")
    if not gemini_api_key:
        raise MindmapError("Missing GEMINI_API_KEY")

    max_docs_int = max(1, min(12, int(max_docs)))

    embedding = gemini_embed(query, gemini_api_key)

    match_docs = _supabase_rpc_match_embedding(
        supabase_url=supabase_url,
        service_role_key=supabase_service_role_key,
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
    for idx, d in enumerate(match_docs):
        header_parts: List[str] = []
        if d.source:
            header_parts.append(f"src:{d.source}")
        if d.document_id:
            header_parts.append(f"doc:{d.document_id}")
        if d.chunk_index is not None:
            header_parts.append(f"chunk:{d.chunk_index}")

        header = " ".join(header_parts) if header_parts else d.id
        context_blocks.append(f"[{idx + 1}] {header}\n{d.content}")

    context = "\n\n".join(context_blocks)

    mermaid = gemini_generate_mermaid(query, context, gemini_api_key)

    warning = (
        "Generated mindmap without retrieved embedding context (no matches returned)."
        if len(match_docs) == 0
        else None
    )

    return {
        "mermaid": mermaid,
        "retrievedCount": len(match_docs),
        "warning": warning,
        "sources": [{"id": (d.document_id or d.id)} for d in match_docs],
    }

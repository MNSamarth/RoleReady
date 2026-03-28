from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import DomainError, ExternalServiceError, InfraError, ValidationError
from app.core.gemini import generate_content_or_raise
from app.core.tts import synthesize_speech
from app.repositories.factory import build_prompt_repository, build_storage_repository
from app.services.content_generation.prompt_service import get_prompt_for_project
from app.services.content_generation.retrieval import build_context_text, retrieve_project_context

logger = logging.getLogger(__name__)
VIDEO_SIZE: tuple[int, int] = (1280, 720)
FPS = 24
DEFAULT_COLORS = ["#1E3A8A", "#0F766E", "#6D28D9", "#9A3412", "#0F172A"]
BUCKET_NAME = "RoleReady"
DEFAULT_VIDEO_INSTRUCTION = (
    "Create a concise educational narrated slideshow based on the retrieved project context. "
    "Prioritize architectural understanding, major capabilities, and operational risks. "
    "Keep each slide self-contained and technically precise."
)


def _clamp_int(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(value)))


def _strip_code_fences(text: str) -> str:
    normalized = (text or "").strip()
    if normalized.lower().startswith("```"):
        normalized = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", normalized)
        normalized = normalized.strip()
    if normalized.endswith("```"):
        normalized = normalized[:-3].strip()
    return normalized


def _resolve_video_instruction(project_id: str) -> str:
    try:
        row = get_prompt_for_project(
            build_prompt_repository(),
            project_id,
            "video_presentation",
        )
        if row:
            instruction = row.get("instruction")
            if isinstance(instruction, str) and instruction.strip():
                return instruction.strip()
    except Exception as exc:
        logger.warning(
            "Falling back to built-in video prompt for project %s: %s",
            project_id,
            exc,
        )
    return DEFAULT_VIDEO_INSTRUCTION


def _generate_scenes_json(
    *,
    prompt: str,
    context: str,
    instruction: str,
    max_slides: int,
) -> list[dict[str, str]]:
    system_prompt = (
        f"{instruction}\n\n"
        "Output ONLY a JSON array. Do not output markdown or commentary. "
        "Each array item must be an object with keys: "
        "`text` (string: title line then 2-5 bullet lines) and "
        "`narration` (string: 40-90 words of natural spoken English)."
    )

    user_prompt = "\n".join(
        [
            f"User prompt: {prompt.strip()}",
            "",
            "Retrieved context snippets:",
            context or "(no context)",
            "",
            f"Generate exactly {max_slides} slides total.",
            "Slide 1 must be a title slide with a 6-word-or-fewer title and a second line saying 'Auto-generated summary'.",
            "Slides 2..N should use a title line, a blank line, then bullet lines prefixed with '• '.",
        ]
    )

    raw = generate_content_or_raise(
        system_prompt + "\n\n" + user_prompt,
        model="gemini-2.0-flash",
        temperature=0.3,
        max_output_tokens=1600,
    )
    cleaned = _strip_code_fences(raw)

    try:
        parsed = json.loads(cleaned)
    except Exception as exc:
        raise ExternalServiceError("Failed to parse scene plan JSON from Gemini") from exc

    if not isinstance(parsed, list) or not parsed:
        raise ExternalServiceError("Gemini returned an invalid scene plan")

    scenes: list[dict[str, str]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        narration = str(item.get("narration", "")).strip()
        if not text or not narration:
            continue
        scenes.append({"text": text, "narration": narration})

    if not scenes:
        raise ExternalServiceError("Gemini returned no usable video scenes")

    return scenes[:max_slides]


def _render_slide_images(
    *,
    scenes: list[dict[str, str]],
    out_dir: str,
) -> list[str]:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
        raise InfraError("Pillow is required for video generation") from exc

    os.makedirs(out_dir, exist_ok=True)
    width, height = VIDEO_SIZE
    margin_x = 80
    margin_y = 80

    def load_font(size: int):
        for font_name in ("DejaVuSans.ttf", "Arial.ttf", "arial.ttf", "Helvetica.ttc"):
            try:
                return ImageFont.truetype(font_name, size=size)
            except Exception:
                continue
        return ImageFont.load_default()

    title_font = load_font(56)
    body_font = load_font(36)
    paths: list[str] = []

    for index, scene in enumerate(scenes, start=1):
        image = Image.new("RGB", (width, height), DEFAULT_COLORS[(index - 1) % len(DEFAULT_COLORS)])
        draw = ImageDraw.Draw(image)

        raw_lines = str(scene.get("text", "")).splitlines()
        title = raw_lines[0].strip() if raw_lines else f"Slide {index}"
        body_lines = [line.rstrip() for line in raw_lines[1:] if line.strip()]

        def wrap_line(text: str, font, max_width: int) -> list[str]:
            words = [word for word in re.split(r"\s+", text.strip()) if word]
            if not words:
                return []

            lines: list[str] = []
            current = words[0]
            for word in words[1:]:
                candidate = f"{current} {word}"
                bbox = draw.textbbox((0, 0), candidate, font=font)
                if (bbox[2] - bbox[0]) <= max_width:
                    current = candidate
                else:
                    lines.append(current)
                    current = word
            lines.append(current)
            return lines

        max_width = width - (2 * margin_x)
        cursor_y = margin_y

        for line in wrap_line(title, title_font, max_width):
            draw.text((margin_x, cursor_y), line, font=title_font, fill="white")
            cursor_y += 68

        cursor_y += 18
        rendered_lines = 0
        for line in body_lines:
            for wrapped in wrap_line(line, body_font, max_width):
                if rendered_lines >= 10:
                    break
                draw.text((margin_x, cursor_y), wrapped, font=body_font, fill="white")
                cursor_y += 46
                rendered_lines += 1
            if rendered_lines >= 10:
                break

        path = os.path.join(out_dir, f"slide_{index:03d}.png")
        image.save(path)
        paths.append(path)

    return paths


def _write_audio_files(
    *,
    scenes: list[dict[str, str]],
    out_dir: str,
    voice: str,
    tts_model: str,
    tts_format: str,
) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    paths: list[str] = []

    for index, scene in enumerate(scenes, start=1):
        audio_bytes = synthesize_speech(
            str(scene.get("narration", "")),
            voice=voice,
            model=tts_model,
            response_format=tts_format,
        )
        path = os.path.join(out_dir, f"scene_{index:03d}.{tts_format}")
        with open(path, "wb") as file_handle:
            file_handle.write(audio_bytes)
        paths.append(path)

    return paths


def _make_video(
    *,
    slide_paths: list[str],
    audio_paths: list[str],
    out_path: str,
) -> None:
    try:
        from moviepy import AudioFileClip, ImageClip, concatenate_videoclips
    except Exception:
        try:
            from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips
        except Exception as exc:
            raise InfraError("MoviePy is required for video generation") from exc

    if len(slide_paths) != len(audio_paths):
        raise InfraError("slide_paths and audio_paths length mismatch")

    clips: list[Any] = []
    audio_clips: list[Any] = []
    try:
        for slide_path, audio_path in zip(slide_paths, audio_paths):
            audio = AudioFileClip(audio_path)
            audio_clips.append(audio)
            duration = float(audio.duration or 0.0)
            if duration <= 0:
                duration = 1.0

            image = ImageClip(slide_path)
            image = image.with_duration(duration) if hasattr(image, "with_duration") else image.set_duration(duration)
            image = image.with_audio(audio) if hasattr(image, "with_audio") else image.set_audio(audio)
            clips.append(image)

        final = concatenate_videoclips(clips, method="compose")
        try:
            final.write_videofile(
                out_path,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                logger=None,
            )
        finally:
            final.close()
    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass
        for audio in audio_clips:
            try:
                audio.close()
            except Exception:
                pass


def generate_and_upload_video_presentation(
    *,
    project_id: str,
    prompt: str,
    max_docs: int = 6,
    require_context: bool = True,
    max_slides: int = 10,
    voice: str = "alloy",
    tts_model: str = "tts-1",
    tts_format: str = "mp3",
) -> dict[str, Any]:
    prompt = prompt.strip()
    if not prompt:
        raise ValidationError("prompt is required")

    settings = get_settings()
    if not settings.gemini_api_key:
        raise InfraError("Missing GEMINI_API_KEY")
    if not settings.openai_api_key:
        raise InfraError("Missing OPENAI_API_KEY")

    max_docs_int = _clamp_int(max_docs, 1, 20)
    max_slides_int = _clamp_int(max_slides, 3, 24)

    match_docs = retrieve_project_context(
        query=prompt,
        project_id=project_id,
        max_docs=max_docs_int,
    )
    if require_context and not match_docs:
        raise DomainError(
            "No embedding context found for this prompt. Sync GitHub or upload documents first."
        )

    instruction = _resolve_video_instruction(project_id)
    context = build_context_text(match_docs)
    scenes = _generate_scenes_json(
        prompt=prompt,
        context=context,
        instruction=instruction,
        max_slides=max_slides_int,
    )

    with tempfile.TemporaryDirectory(prefix="roleready_video_") as temp_dir:
        slide_paths = _render_slide_images(
            scenes=scenes,
            out_dir=os.path.join(temp_dir, "slides"),
        )
        audio_paths = _write_audio_files(
            scenes=scenes,
            out_dir=os.path.join(temp_dir, "audio"),
            voice=voice,
            tts_model=tts_model,
            tts_format=tts_format,
        )

        output_path = os.path.join(temp_dir, "video.mp4")
        _make_video(
            slide_paths=slide_paths,
            audio_paths=audio_paths,
            out_path=output_path,
        )

        with open(output_path, "rb") as file_handle:
            video_bytes = file_handle.read()

    public_url = build_storage_repository().upload_public_asset(
        bucket_name=BUCKET_NAME,
        storage_path=f"video/{project_id}.mp4",
        content=video_bytes,
        content_type="video/mp4",
    )

    return {
        "video_url": public_url,
        "retrieved_count": len(match_docs),
        "slide_count": len(scenes),
        "warning": (
            "Generated video without retrieved embedding context (no matches returned)."
            if not match_docs
            else None
        ),
    }

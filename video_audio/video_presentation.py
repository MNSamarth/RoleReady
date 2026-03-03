import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
import urllib.error
from collections import Counter
from dataclasses import dataclass
from math import ceil, log
from typing import Dict, Tuple
from typing import Iterable, List

import edge_tts
from moviepy import AudioFileClip, ColorClip, CompositeVideoClip, CompositeAudioClip, ImageClip, TextClip, concatenate_videoclips
from pypdf import PdfReader


def _load_env_file(path: str) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ.

    - Ignores blank lines and comments starting with '#'
    - Supports optional 'export ' prefix
    - Does not override variables that are already set
    """

    try:
        if not path or not os.path.exists(path):
            return
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.lower().startswith("export "):
                    line = line[7:].lstrip()
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if not key:
                    continue
                if key in os.environ and os.environ.get(key, "") != "":
                    continue
                if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
                    value = value[1:-1]
                os.environ[key] = value
    except Exception:
        # Keep env loading best-effort; do not fail the whole run.
        return


def load_dotenv() -> None:
    """Best-effort load of a local .env file.

    Order:
    1) Current working directory
    2) Directory containing this script
    """

    cwd_path = os.path.join(os.getcwd(), ".env")
    _load_env_file(cwd_path)
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here and os.path.abspath(here) != os.path.abspath(os.getcwd()):
            _load_env_file(os.path.join(here, ".env"))
    except Exception:
        return

VOICE = "en-US-ChristopherNeural"
VIDEO_SIZE = (1280, 720)
FPS = 24
DEFAULT_WPM = 155
DEFAULT_COLORS = ["#1E3A8A", "#0F766E", "#6D28D9", "#9A3412", "#0F172A"]
DEFAULT_KEYWORDS = "education learning document"
STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "your",
    "you",
    "are",
    "was",
    "were",
    "into",
    "about",
    "there",
    "their",
    "they",
    "them",
    "not",
    "but",
    "have",
    "has",
    "had",
    "will",
    "can",
    "could",
    "should",
    "would",
    "also",
    "than",
    "then",
    "when",
    "where",
    "what",
    "which",
    "while",
    "over",
    "under",
    "between",
    "within",
    "without",
    "into",
    "onto",
    "above",
    "below",
    "these",
    "those",
    "such",
    "more",
    "most",
    "some",
    "other",
    # boilerplate / generic slide words
    "chapter",
    "assignment",
    "assignments",
    "key",
    "point",
    "auto",
    "generated",
    "summary",
    "presentation",
    "slide",
    "reminders",
    "recall",
}


@dataclass(frozen=True)
class PexelsPhoto:
    image_url: str
    pexels_url: str
    photographer: str
    photographer_url: str
    alt: str


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def escape_ssml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def apply_prosody_heuristics(text: str) -> str:
    """Convert plain narration into SSML with simple prosody.

    Goal: more natural pacing and tone without requiring a separate ML model.
    """

    normalized = normalize_text(text)
    if not normalized:
        return ""

    # Split into sentences and wrap with prosody/emphasis.
    sentences = split_sentences(normalized)
    if not sentences:
        sentences = [normalized]

    ssml_parts: List[str] = []
    for idx, sentence in enumerate(sentences):
        sentence = sentence.strip()
        if not sentence:
            continue

        escaped = escape_ssml(sentence)

        # Emphasize lecture-y cue phrases.
        escaped = re.sub(
            r"\b(remember|key idea|takeaway|big idea|important|quick tip)\b",
            r"<emphasis level=\"moderate\">\1</emphasis>",
            escaped,
            flags=re.IGNORECASE,
        )

        # Heuristics:
        # - Exclamations get emphasis and a bit more pitch.
        # - Questions get a slight pitch lift.
        # - Otherwise keep neutral.
        # Add subtle variation across sentences to avoid monotone.
        pitch_cycle = ["+2%", "+0%", "+4%", "-1%"]
        rate_cycle = ["+1%", "+0%", "+2%", "-1%"]
        base_pitch = pitch_cycle[idx % len(pitch_cycle)]
        base_rate = rate_cycle[idx % len(rate_cycle)]

        if sentence.endswith("!"):
            wrapped = f"<emphasis level=\"strong\"><prosody pitch=\"+14%\" rate=\"+5%\">{escaped}</prosody></emphasis>"
            pause = "<break time=\"320ms\"/>"
        elif sentence.endswith("?"):
            wrapped = f"<prosody pitch=\"+7%\" rate=\"+2%\">{escaped}</prosody>"
            pause = "<break time=\"260ms\"/>"
        else:
            wrapped = f"<prosody rate=\"{base_rate}\" pitch=\"{base_pitch}\">{escaped}</prosody>"
            pause = "<break time=\"220ms\"/>"

        ssml_parts.append(wrapped)
        ssml_parts.append(pause)

    # Add micro-pauses for commas/semicolons inside sentences.
    # Do this after building sentence-level blocks.
    ssml = " ".join(ssml_parts)
    ssml = re.sub(r",\s+", ", <break time=\"140ms\"/>", ssml)
    ssml = re.sub(r";\s+", "; <break time=\"180ms\"/>", ssml)
    ssml = re.sub(r":\s+", ": <break time=\"180ms\"/>", ssml)
    return ssml.strip()


def build_ssml(narration: str, voice: str, style: str = "") -> str:
    body = apply_prosody_heuristics(narration)
    if not body:
        body = escape_ssml(normalize_text(narration))

    style_open = ""
    style_close = ""
    if style:
        # Azure-style SSML. Edge voices often accept this; if not, we will fall back.
        style_escaped = escape_ssml(style)
        style_open = f"<mstts:express-as style=\"{style_escaped}\">"
        style_close = "</mstts:express-as>"

    return (
        "<speak version=\"1.0\" xmlns=\"http://www.w3.org/2001/10/synthesis\" "
        "xmlns:mstts=\"http://www.w3.org/2001/mstts\" xml:lang=\"en-US\">"
        f"<voice name=\"{escape_ssml(voice)}\">"
        f"{style_open}{body}{style_close}"
        "</voice></speak>"
    )


async def generate_tts_files(
    data: List[dict],
    output_dir: str,
    *,
    use_ssml: bool = True,
    style: str = "",
    concurrency: int = 4,
) -> List[str]:
    # Generate audio in parallel (bounded) to reduce total runtime.
    semaphore = asyncio.Semaphore(max(1, int(concurrency)))
    audio_paths: List[str] = [""] * len(data)

    async def synth_one(index: int, scene: dict) -> None:
        async with semaphore:
            audio_path = os.path.join(output_dir, f"scene_{index + 1}.mp3")
            narration = normalize_text(str(scene.get("narration", "") or ""))

            # NOTE: edge-tts Communicate() does not accept SSML. Passing SSML causes
            # the engine to literally speak markup aloud, exploding duration.
            # We keep the flag for backwards-compat but always synthesize plain text.
            _ = use_ssml
            _ = style
            communicate = edge_tts.Communicate(
                narration,
                VOICE,
                rate="+0%",
                pitch="+0Hz",
            )
            await communicate.save(audio_path)
            audio_paths[index] = audio_path

    await asyncio.gather(*(synth_one(i, scene) for i, scene in enumerate(data)))
    return audio_paths


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    if len(color) != 6:
        raise ValueError(f"Invalid hex color: {color}")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))


def create_scene_clip(scene: dict, audio_path: str, font: str | None, image_path: str | None, debug_images: bool):
    audio_clip = AudioFileClip(audio_path)
    try:
        duration = audio_clip.duration

        background = ColorClip(
            size=VIDEO_SIZE,
            color=hex_to_rgb(scene["color"]),
        ).with_duration(duration)

        image_clip = None
        text_width = VIDEO_SIZE[0] - 160
        text_position = (80, "center")
        if image_path:
            try:
                image_clip = ImageClip(image_path)
                # Make the slide feel more like a presentation:
                # use image as a large panel on the right.
                image_clip = image_clip.resized(height=int(VIDEO_SIZE[1] * 0.62))
                image_clip = image_clip.with_position((VIDEO_SIZE[0] - image_clip.w - 80, 120))
                image_clip = image_clip.with_duration(duration)
                text_width = int(VIDEO_SIZE[0] * 0.5)
                text_position = (80, int(VIDEO_SIZE[1] * 0.2))
            except Exception as exc:
                if debug_images:
                    print(f"[images] failed to load image '{image_path}': {exc}")
                image_clip = None

        text_kwargs = {
            "text": scene["text"],
            "font_size": 54,
            "color": "white",
            "method": "caption",
            "size": (text_width, None),
        }
        if font:
            text_kwargs["font"] = font

        text_clip = (
            TextClip(**text_kwargs)
            .with_position(text_position)
            .with_duration(duration)
        )

        layers = [background]
        if image_clip:
            layers.append(image_clip)
        layers.append(text_clip)

        video = CompositeVideoClip(layers).with_audio(audio_clip)
        return video
    except Exception:
        audio_clip.close()
        raise


def _clamp_int(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(value)))


def _hex_to_rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(color)
    return (int(r), int(g), int(b), int(alpha))


def _find_default_font_path() -> str | None:
    # Prefer Windows system fonts.
    candidates = [
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "segoeui.ttf"),
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "segoeuib.ttf"),
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "arial.ttf"),
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "calibri.ttf"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path

    return None


def build_infographic_image_prompt(
    scene: dict,
    slide_index: int,
    *,
    style: str = "hybrid",
    text_mode: str = "labels",
) -> str:
    """Prompt for generating an infographic-style image.

    text_mode:
      - 'labels': allow short labels/callouts inside the image
      - 'none': no readable text at all
      - 'title': include only the slide title as a header; no other text
    """

    raw_text = str(scene.get("text") or "")
    lines = raw_text.splitlines() or [""]
    title = (lines or [""])[0].strip()
    if not title:
        title = f"Slide {slide_index}"

    text_mode_key = (text_mode or "labels").strip().lower()
    if text_mode_key not in {"labels", "none", "title"}:
        text_mode_key = "labels"

    def _shorten_title_for_image(s: str) -> str:
        s2 = re.sub(r"\s+", " ", (s or "").strip())
        words = [w for w in s2.split(" ") if w]
        if len(words) > 12:
            s2 = " ".join(words[:12]).rstrip() + "…"
        if len(s2) > 72:
            s2 = s2[:71].rstrip() + "…"
        return s2

    title_for_image = _shorten_title_for_image(title)

    # Pull a few body lines (if present) so the generated image can include
    # concrete labeled callouts that match what the slide is trying to teach.
    body_lines: List[str] = []
    for ln in lines[1:]:
        cleaned = re.sub(r"^[\s\-\u2022\*\d\)\.]+", "", (ln or "").strip())
        if cleaned:
            body_lines.append(cleaned)
    body_hint = ""
    if body_lines:
        body_hint = trim_to_words("; ".join(body_lines[:6]), 48)

    # Use narration for extra semantic signal.
    narration = clean_for_speech(str(scene.get("narration") or ""))
    key_terms = ""
    try:
        key_terms = extract_keywords(narration or raw_text, max_keywords=4)
    except Exception:
        key_terms = ""

    style_key = (style or "hybrid").strip().lower()
    if style_key not in {"flat", "isometric", "hybrid"}:
        style_key = "hybrid"

    if style_key == "flat":
        style_clause = (
            "flat vector infographic, crisp lines, simple geometric shapes, minimal icon set, "
            "solid fills with very subtle gradients only, no 3D, no photorealism"
        )
    elif style_key == "isometric":
        style_clause = (
            "45-degree top-down isometric miniature 3D scene, simplified forms, clean soft lighting, "
            "subtle shadows, matte materials, not photorealistic"
        )
    else:
        # Hybrid: combine 3D isometric focal elements with flat vector icon overlays.
        style_clause = (
            "hybrid infographic: 1–2 isometric 3D miniature focal objects/scene in the center (about 70% of visual weight) "
            "+ 3–6 flat vector icon overlays around it (about 30%), like sticker/badge icons and simple geometric callouts; "
            "clean, modern, uncluttered"
        )

    # Keep prompts compact to reduce latency/cost.
    text_rules = ""
    if text_mode_key == "none":
        text_rules = (
            "Text rules: do NOT include any readable text (no words, labels, numbers, axis ticks). "
        )
    elif text_mode_key == "title":
        text_rules = (
            "Text rules: include exactly ONE text element: the slide title as a clean header at the top. "
            "Do NOT include any other labels, numbers, axis ticks, or paragraphs. "
            f"Title text to render exactly: {title_for_image}. "
        )
    else:
        text_rules = (
            "Text rules: include a small amount of readable text INSIDE the image as short labels/callouts. "
            "Use 3–8 short labels (1–4 words each), optionally with simple arrows/connector lines; keep all text accurate and legible at 1280×720. "
            "Do NOT include long paragraphs. "
        )

    prompt = (
        "Create ONE clean, modern infographic image that fully explains the slide topic at a glance. "
        f"Style: {style_clause}. "
        f"IMPORTANT: {text_rules}"
        "Do NOT include watermarks or logos. Avoid UI screenshots. "
        "Avoid photorealism; use simplified shapes. No faces or identifiable people. "
        "Use a composition suitable for a 16:9 slide with clear grouping and a simple visual hierarchy. "
        f"Slide topic/title: {title}. "
    )
    if key_terms:
        prompt += f"Key concepts: {key_terms}. "
    if text_mode_key == "labels" and body_hint:
        prompt += f"The slide content to represent with labeled callouts includes: {body_hint}. "
    if narration:
        prompt += f"Extra context: {trim_to_words(narration, 45)}"
    return prompt.strip()


def generate_gemini_images_for_scenes(
    scenes: List[dict],
    output_dir: str,
    *,
    api_key: str,
    model: str,
    images_per_slide: int,
    style: str = "hybrid",
    text_mode: str = "labels",
    aspect_ratio: str = "16:9",
    image_size: str = "1K",
    debug: bool,
) -> List[List[str]]:
    """Generate per-slide images using Gemini native image generation.

    Requires: `pip install -U google-genai` and `GEMINI_API_KEY`.
    """

    # Ensure .env is loaded for GEMINI_API_KEY fallback.
    load_dotenv()

    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Gemini image generation requires the Google GenAI SDK. Install it with: pip install -U google-genai"
        ) from exc

    ensure_dir(output_dir)

    # Cost-control: Gemini image generation is the main paid component.
    # Force a single, self-explaining infographic per slide by default.
    requested_imgs_per = _clamp_int(int(images_per_slide), 1, 6)
    imgs_per = 1
    if debug and requested_imgs_per != 1:
        print(f"[gemini] forcing images_per_slide=1 (requested {requested_imgs_per})")

    if not (api_key or os.getenv("GEMINI_API_KEY", "")):
        raise RuntimeError(
            "No Gemini API key provided. Set GEMINI_API_KEY or pass --gemini-key (get one from https://aistudio.google.com/apikey)."
        )

    # The SDK reads GEMINI_API_KEY env var by default; allow explicit override.
    try:
        client = genai.Client(api_key=api_key) if api_key else genai.Client()
    except Exception as exc:
        raise RuntimeError(
            "Failed to initialize Gemini client. Check GEMINI_API_KEY/--gemini-key and try again."
        ) from exc

    # Not all models accept image_size; passing it for a model that rejects it can error.
    def build_config():
        try:
            return types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(
                    aspect_ratio=str(aspect_ratio),
                    image_size=str(image_size),
                ),
            )
        except Exception:
            return types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(
                    aspect_ratio=str(aspect_ratio),
                ),
            )

    config = build_config()
    pools: List[List[str]] = [[] for _ in range(len(scenes))]

    for idx, scene in enumerate(scenes, start=1):
        prompt = build_infographic_image_prompt(scene, idx, style=str(style), text_mode=str(text_mode))
        slide_dir = os.path.join(output_dir, f"slide_{idx:03d}")
        ensure_dir(slide_dir)

        for j in range(imgs_per):
            out_path = os.path.join(slide_dir, f"gemini_{j+1}.png")
            if os.path.exists(out_path):
                pools[idx - 1].append(out_path)
                continue

            # Encourage variety across multiple images.
            variant_prompt = prompt
            if imgs_per > 1:
                variant_prompt = f"Variation {j+1} of {imgs_per}. {prompt}"

            try:
                response = client.models.generate_content(
                    model=str(model),
                    contents=[variant_prompt],
                    config=config,
                )
            except Exception as exc:
                if debug:
                    print(f"[gemini] slide {idx} image {j+1} generation failed: {exc}")
                continue

            saved = False
            parts = getattr(response, "parts", None) or []
            for part in parts:
                try:
                    if getattr(part, "inline_data", None) is None:
                        continue
                    image = part.as_image()
                    image.save(out_path)
                    pools[idx - 1].append(out_path)
                    saved = True
                    break
                except Exception:
                    continue

            if debug and not saved:
                print(f"[gemini] slide {idx} image {j+1}: no image returned")

    return pools


def _render_slide_to_png(
    *,
    scene: dict,
    image_path: str | None,
    collage_paths: List[str] | None,
    out_path: str,
    font_hint: str | None,
    debug_images: bool,
    layout: str = "standard",
) -> None:
    """Render a full-slide PNG using Pillow for better typography than MoviePy TextClip."""

    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Pillow is not installed. Install it with: pip install pillow"
        ) from exc

    w, h = VIDEO_SIZE
    bg_hex = str(scene.get("color") or "#0F172A")
    bg = Image.new("RGBA", (w, h), _hex_to_rgba(bg_hex, 255))
    draw = ImageDraw.Draw(bg)

    def _fit_cover(im, target_w: int, target_h: int):
        src_w, src_h = im.size
        scale = max(target_w / max(1, src_w), target_h / max(1, src_h))
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
        im2 = im.resize((new_w, new_h), resample=Image.Resampling.LANCZOS)
        left = max(0, (new_w - target_w) // 2)
        top = max(0, (new_h - target_h) // 2)
        return im2.crop((left, top, left + target_w, top + target_h))

    def _fit_contain(im, target_w: int, target_h: int):
        """Resize to fit entirely within (target_w, target_h), preserving aspect ratio (no crop)."""
        src_w, src_h = im.size
        scale = min(target_w / max(1, src_w), target_h / max(1, src_h))
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
        return im.resize((new_w, new_h), resample=Image.Resampling.LANCZOS)

    def _wrap_text_lines(text: str, font, max_width: int, *, max_lines: int = 2) -> List[str]:
        words = [w for w in re.split(r"\s+", text.strip()) if w]
        if not words:
            return [""]

        lines: List[str] = []
        current = ""
        for word in words:
            candidate = (current + " " + word).strip()
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
                if len(lines) >= max_lines:
                    break
        if len(lines) < max_lines and current:
            lines.append(current)

        # If we exceeded max_lines, truncate last line with ellipsis.
        if len(lines) > max_lines:
            lines = lines[:max_lines]
        if len(lines) == max_lines and (len(words) > len(" ".join(lines).split())):
            last = lines[-1]
            ell = "…"
            while last:
                bbox = draw.textbbox((0, 0), last + ell, font=font)
                if (bbox[2] - bbox[0]) <= max_width:
                    lines[-1] = last + ell
                    break
                last = last[:-1].rstrip()
            else:
                lines[-1] = ell

        return lines

    def _rounded_mask(mask_w: int, mask_h: int, radius: int):
        mask = Image.new("L", (mask_w, mask_h), 0)
        mdraw = ImageDraw.Draw(mask)
        try:
            mdraw.rounded_rectangle((0, 0, mask_w, mask_h), radius=radius, fill=255)
        except Exception:
            mdraw.rectangle((0, 0, mask_w, mask_h), fill=255)
        return mask

    # Full-bleed image-only layout: the generated image fills the entire slide.
    # (No colored background design, no overlay text.)
    if layout == "fullbleed":
        chosen = [p for p in (collage_paths or []) if p]
        if not chosen and image_path:
            chosen = [image_path]
        try:
            if len(chosen) >= 2:
                # 2x2 grid filling the whole frame.
                gap = 18
                tile_w = max(1, (w - gap) // 2)
                tile_h = max(1, (h - gap) // 2)
                slots = [
                    (0, 0),
                    (tile_w + gap, 0),
                    (0, tile_h + gap),
                    (tile_w + gap, tile_h + gap),
                ]
                grid = Image.new("RGB", (w, h), (0, 0, 0))
                for slot_idx, (sx, sy) in enumerate(slots):
                    path = chosen[slot_idx % len(chosen)]
                    try:
                        im = Image.open(path).convert("RGB")
                        tile = _fit_cover(im, tile_w, tile_h)
                        grid.paste(tile, (sx, sy))
                    except Exception as exc:
                        if debug_images:
                            print(f"[images] fullbleed grid tile failed '{path}': {exc}")
                ensure_dir(os.path.dirname(out_path))
                grid.save(out_path, format="PNG", optimize=True)
            elif len(chosen) == 1:
                im = Image.open(chosen[0]).convert("RGB")
                fitted = _fit_cover(im, w, h)
                ensure_dir(os.path.dirname(out_path))
                fitted.save(out_path, format="PNG", optimize=True)
            else:
                ensure_dir(os.path.dirname(out_path))
                bg.convert("RGB").save(out_path, format="PNG", optimize=True)
        except Exception:
            ensure_dir(os.path.dirname(out_path))
            bg.convert("RGB").save(out_path, format="PNG", optimize=True)
        return

    # Title-only infographic layout: small title on top, big image grid, no body text.
    if layout == "infographic":
        outer_margin = 72
        title_y = 44
        title_pad_y = 14
        panel_radius = 22

        # Title
        raw_text = str(scene.get("text") or "").strip()
        title = (raw_text.splitlines() or [""])[0].strip() or "Untitled"

        # Font loading (reuse system fallback logic).
        font_path = _find_default_font_path()
        title_font = None
        for size in (44, 40, 36, 34, 32):
            try:
                if font_hint and os.path.exists(font_hint):
                    title_font = ImageFont.truetype(font_hint, size=size)
                elif font_path:
                    title_font = ImageFont.truetype(font_path, size=size)
                else:
                    title_font = ImageFont.load_default()
                # Ensure a wrapped 1–2 line title fits.
                wrapped = _wrap_text_lines(title, title_font, w - 2 * outer_margin, max_lines=2)
                max_line_w = 0
                for ln in wrapped:
                    bbox = draw.textbbox((0, 0), ln, font=title_font)
                    max_line_w = max(max_line_w, (bbox[2] - bbox[0]))
                if max_line_w <= (w - 2 * outer_margin):
                    break
            except Exception:
                title_font = ImageFont.load_default()
                break

        wrapped_title = _wrap_text_lines(title, title_font, w - 2 * outer_margin, max_lines=2)
        # Compute title block height based on wrapped lines.
        line_bbox = draw.textbbox((0, 0), "Ag", font=title_font)
        line_h = max(1, line_bbox[3] - line_bbox[1])
        line_gap = max(6, int(line_h * 0.22))
        title_h = (len(wrapped_title) * line_h) + ((len(wrapped_title) - 1) * line_gap) + (2 * title_pad_y)

        # Subtle title bar for elegance.
        title_bar = (outer_margin - 14, title_y - 14, w - outer_margin + 14, title_y + title_h)
        try:
            draw.rounded_rectangle(title_bar, radius=18, fill=(0, 0, 0, 32))
        except Exception:
            draw.rectangle(title_bar, fill=(0, 0, 0, 32))

        # Draw wrapped title lines.
        ty = title_y + title_pad_y
        for ln in wrapped_title:
            draw.text((outer_margin, ty), ln, font=title_font, fill=(255, 255, 255, 240))
            ty += line_h + line_gap

        # Big image panel (below title)
        panel_x1 = outer_margin
        panel_y1 = title_y + title_h + 22
        panel_x2 = w - outer_margin
        panel_y2 = h - outer_margin
        panel_w = max(1, panel_x2 - panel_x1)
        panel_h = max(1, panel_y2 - panel_y1)

        # Panel content (we build it offscreen so contain-fit images never clip).
        panel_fill = (255, 255, 255, 18)
        panel_canvas = Image.new("RGBA", (panel_w, panel_h), (0, 0, 0, 0))
        pdraw = ImageDraw.Draw(panel_canvas)
        try:
            pdraw.rounded_rectangle((0, 0, panel_w, panel_h), radius=panel_radius, fill=panel_fill)
        except Exception:
            pdraw.rectangle((0, 0, panel_w, panel_h), fill=panel_fill)

        collage_list = [p for p in (collage_paths or []) if p]
        chosen = collage_list if collage_list else ([image_path] if image_path else [])
        chosen = [p for p in chosen if p]

        try:
            if len(chosen) >= 2:
                # 2x2 grid like the reference (uses first 4 images, repeats if fewer).
                gap = 16
                tile_w = max(1, (panel_w - gap) // 2)
                tile_h = max(1, (panel_h - gap) // 2)
                slots = [
                    (0, 0),
                    (tile_w + gap, 0),
                    (0, tile_h + gap),
                    (tile_w + gap, tile_h + gap),
                ]
                grid = Image.new("RGB", (panel_w, panel_h), (0, 0, 0))
                for slot_idx, (sx, sy) in enumerate(slots):
                    path = chosen[slot_idx % len(chosen)]
                    try:
                        im = Image.open(path).convert("RGB")
                        tile = _fit_cover(im, tile_w, tile_h)
                        grid.paste(tile, (sx, sy))
                    except Exception as exc:
                        if debug_images:
                            print(f"[images] grid tile failed '{path}': {exc}")
                # Composite the grid into the panel canvas, then composite onto bg.
                grid_rgba = grid.convert("RGBA")
                panel_canvas.alpha_composite(grid_rgba, (0, 0))
            elif len(chosen) == 1:
                # Contain-fit so infographic text/callouts are never cropped.
                im = Image.open(chosen[0]).convert("RGB")
                fitted = _fit_contain(im, panel_w, panel_h).convert("RGBA")
                ox = max(0, (panel_w - fitted.size[0]) // 2)
                oy = max(0, (panel_h - fitted.size[1]) // 2)
                panel_canvas.alpha_composite(fitted, (ox, oy))
        except Exception as exc:
            if debug_images:
                print(f"[images] infographic image panel failed: {exc}")

        bg.alpha_composite(panel_canvas, (panel_x1, panel_y1))

        ensure_dir(os.path.dirname(out_path))
        bg.convert("RGB").save(out_path, format="PNG", optimize=True)
        return

    outer_margin = 80
    right_panel_w = int(w * 0.38)
    right_panel_h = int(h * 0.62)
    right_panel_x = w - outer_margin - right_panel_w
    right_panel_y = 120

    # Background right image panel (even if no image; keeps layout stable).
    panel_radius = 18
    panel_box = (right_panel_x, right_panel_y, right_panel_x + right_panel_w, right_panel_y + right_panel_h)
    panel_fill = (255, 255, 255, 18)
    try:
        draw.rounded_rectangle(panel_box, radius=panel_radius, fill=panel_fill)
    except Exception:
        draw.rectangle(panel_box, fill=panel_fill)

    # Optionally reserve space for keyword chips under the image/collage.
    terms = []
    if layout == "infographic":
        try:
            terms = [t for t in extract_keywords(str(scene.get("narration") or scene.get("text") or ""), 4).split() if t]
        except Exception:
            terms = []
    chips_h = 92 if terms else 0
    chips_pad = 12
    image_area_h = max(1, right_panel_h - chips_h - (chips_pad if chips_h else 0))

    # Load and fit the right-side image (or a simple collage).
    collage_list = [p for p in (collage_paths or []) if p]
    if collage_list and len(collage_list) >= 2:
        try:
            collage = Image.new("RGB", (right_panel_w, image_area_h), (0, 0, 0))
            gap = 10
            tile_w = max(1, (right_panel_w - gap) // 2)
            tile_h = max(1, (image_area_h - gap) // 2)
            slots = [(0, 0), (tile_w + gap, 0), (0, tile_h + gap), (tile_w + gap, tile_h + gap)]
            for slot_idx, (x, y) in enumerate(slots):
                path = collage_list[slot_idx % len(collage_list)]
                try:
                    im = Image.open(path).convert("RGB")
                    tile = _fit_cover(im, tile_w, tile_h)
                    collage.paste(tile, (x, y))
                except Exception as exc:
                    if debug_images:
                        print(f"[images] collage tile failed '{path}': {exc}")
            mask = _rounded_mask(right_panel_w, image_area_h, panel_radius)
            bg.paste(collage, (right_panel_x, right_panel_y), mask)
        except Exception as exc:
            if debug_images:
                print(f"[images] collage failed: {exc}")
    elif image_path:
        try:
            im = Image.open(image_path).convert("RGB")
            fitted = _fit_cover(im, right_panel_w, image_area_h)
            mask = _rounded_mask(right_panel_w, image_area_h, panel_radius)
            bg.paste(fitted, (right_panel_x, right_panel_y), mask)
        except Exception as exc:
            if debug_images:
                print(f"[images] Pillow failed to load image '{image_path}': {exc}")

    # Draw keyword chips below the image area for infographic layout.
    if terms:
        chips_y = right_panel_y + image_area_h + chips_pad
        chips_x = right_panel_x + 12
        chip_font = None
        try:
            chip_font = ImageFont.truetype(_find_default_font_path() or "", size=24)
        except Exception:
            chip_font = ImageFont.load_default()

        for term in terms[:4]:
            term = term.strip()
            if not term:
                continue
            bbox = draw.textbbox((0, 0), term, font=chip_font)
            tw = (bbox[2] - bbox[0])
            th = (bbox[3] - bbox[1])
            chip_w = tw + 24
            chip_h = max(28, th + 12)
            if chips_x + chip_w > right_panel_x + right_panel_w - 12:
                break
            box = (chips_x, chips_y, chips_x + chip_w, chips_y + chip_h)
            try:
                draw.rounded_rectangle(box, radius=14, fill=(0, 0, 0, 70), outline=(255, 255, 255, 40), width=2)
            except Exception:
                draw.rectangle(box, fill=(0, 0, 0, 70))
            draw.text((chips_x + 12, chips_y + (chip_h - th) // 2 - 1), term, font=chip_font, fill=(255, 255, 255, 235))
            chips_x += chip_w + 10

    # Text region on the left.
    text_left = outer_margin
    text_right = right_panel_x - 40
    text_top = 110
    text_bottom = h - 90
    text_w = max(1, text_right - text_left)
    text_h = max(1, text_bottom - text_top)

    # Subtle text panel for readability.
    panel2_box = (text_left - 20, text_top - 20, text_right + 20, text_bottom + 20)
    panel2_fill = (0, 0, 0, 40)
    try:
        draw.rounded_rectangle(panel2_box, radius=22, fill=panel2_fill)
    except Exception:
        draw.rectangle(panel2_box, fill=panel2_fill)

    raw_text = str(scene.get("text") or "").strip()
    lines = [ln.rstrip() for ln in raw_text.splitlines() if ln.strip()]
    title = lines[0] if lines else ""
    body_lines = lines[1:] if len(lines) > 1 else []

    def _shorten_phrase(s: str, *, max_words: int = 10, max_chars: int = 84) -> str:
        s2 = re.sub(r"\s+", " ", s.strip())
        words = s2.split(" ")
        if len(words) > max_words:
            s2 = " ".join(words[:max_words]).rstrip() + "…"
        if len(s2) > max_chars:
            s2 = s2[: max_chars - 1].rstrip() + "…"
        return s2

    # Font loading.
    font_path = None
    if font_hint:
        # Allow a path-like hint.
        if os.path.exists(font_hint):
            font_path = font_hint
        else:
            # If a font name is provided, we can't reliably resolve it in Pillow.
            # Fall back to a system font.
            font_path = _find_default_font_path()
    else:
        font_path = _find_default_font_path()

    def load_font(size: int):
        try:
            if font_path:
                return ImageFont.truetype(font_path, size=size)
        except Exception:
            pass
        return ImageFont.load_default()

    def wrap_text(text: str, font_obj, max_px: int) -> List[str]:
        words = re.split(r"\s+", text.strip())
        if not words or words == [""]:
            return []
        out: List[str] = []
        current = ""
        for word in words:
            test = f"{current} {word}".strip()
            bbox = draw.textbbox((0, 0), test, font=font_obj)
            if bbox[2] <= max_px or not current:
                current = test
            else:
                out.append(current)
                current = word
        if current:
            out.append(current)
        return out

    # Fit text by reducing font sizes until it fits.
    title_size = 64 if layout == "infographic" else 60
    body_size = 34 if layout == "infographic" else 36
    min_title = 38
    min_body = 24
    line_gap = 10

    for _ in range(40):
        title_font = load_font(title_size)
        body_font = load_font(body_size)

        wrapped_title = wrap_text(title, title_font, text_w)
        wrapped_body: List[str] = []

        if layout == "infographic":
            bullets: List[str] = []
            for ln in body_lines:
                ln = ln.strip()
                if not ln:
                    continue
                if ln.startswith("•"):
                    bullets.append(ln.lstrip("•").strip())
            bullets = [_shorten_phrase(b) for b in bullets[:3]]
            # Render callouts as a few wrapped lines; we'll draw them in cards later.
            for b in bullets:
                wrapped_body.append(b)
        else:
            for ln in body_lines:
                ln = ln.strip()
                if not ln:
                    continue
                if ln.startswith("•"):
                    content = ln.lstrip("•").strip()
                    bullet = "• "
                    wrapped = wrap_text(content, body_font, text_w - 40)
                    if wrapped:
                        wrapped_body.append(bullet + wrapped[0])
                        for cont in wrapped[1:]:
                            wrapped_body.append("  " + cont)
                    else:
                        wrapped_body.append(bullet + content)
                else:
                    wrapped_body.extend(wrap_text(ln, body_font, text_w))

        # Compute total height.
        y = 0
        if wrapped_title:
            bbox = draw.textbbox((0, 0), "Ag", font=title_font)
            title_line_h = bbox[3] - bbox[1]
            y += len(wrapped_title) * title_line_h + line_gap * (len(wrapped_title) - 1)
            y += 18

        bbox_b = draw.textbbox((0, 0), "Ag", font=body_font)
        body_line_h = bbox_b[3] - bbox_b[1]
        if wrapped_body:
            y += len(wrapped_body) * body_line_h + 8 * (len(wrapped_body) - 1)

        if y <= text_h or (title_size <= min_title and body_size <= min_body):
            break

        # Reduce sizes gradually (title more aggressively).
        if title_size > min_title:
            title_size -= 2
        if body_size > min_body:
            body_size -= 1

    # Draw text.
    text_color = (255, 255, 255, 255)
    y_cursor = text_top
    if wrapped_title:
        for ln in wrapped_title:
            draw.text((text_left, y_cursor), ln, font=title_font, fill=text_color)
            bbox = draw.textbbox((0, 0), "Ag", font=title_font)
            y_cursor += (bbox[3] - bbox[1]) + line_gap
        y_cursor += 12

    if layout == "infographic" and wrapped_body:
        # Draw 2–3 callout cards (infographic-ish) instead of dense bullet text.
        card_gap = 14
        max_cards = min(3, len(wrapped_body))
        card_font = body_font
        card_texts = wrapped_body[:max_cards]
        for card_idx, txt in enumerate(card_texts):
            wrapped = wrap_text(txt, card_font, text_w - 56)
            bbox = draw.textbbox((0, 0), "Ag", font=card_font)
            line_h = (bbox[3] - bbox[1])
            content_h = len(wrapped) * line_h + max(0, len(wrapped) - 1) * 6
            card_h = max(74, content_h + 32)
            if y_cursor + card_h > text_bottom:
                break

            x0, x1 = text_left, text_right
            box = (x0, y_cursor, x1, y_cursor + card_h)
            try:
                draw.rounded_rectangle(box, radius=18, fill=(0, 0, 0, 55), outline=(255, 255, 255, 35), width=2)
            except Exception:
                draw.rectangle(box, fill=(0, 0, 0, 55))

            # Simple marker dot (keeps it feeling like an infographic without icons).
            dot_cx = x0 + 26
            dot_cy = y_cursor + 28
            draw.ellipse((dot_cx - 7, dot_cy - 7, dot_cx + 7, dot_cy + 7), fill=(255, 255, 255, 220))

            tx = x0 + 44
            ty = y_cursor + 18
            for ln in wrapped:
                draw.text((tx, ty), ln, font=card_font, fill=(255, 255, 255, 245))
                ty += line_h + 6

            y_cursor += card_h + card_gap
    else:
        for ln in wrapped_body:
            draw.text((text_left, y_cursor), ln, font=body_font, fill=text_color)
            bbox = draw.textbbox((0, 0), "Ag", font=body_font)
            y_cursor += (bbox[3] - bbox[1]) + 8

    ensure_dir(os.path.dirname(out_path))
    bg.convert("RGB").save(out_path, format="PNG", optimize=True)


def create_scene_clip_pillow(
    scene: dict,
    audio_path: str,
    assets_dir: str,
    slide_index: int,
    font: str | None,
    image_path: str | None,
    collage_paths: List[str] | None,
    debug_images: bool,
    layout: str = "standard",
):
    """Create a slide clip by first rendering the slide to a PNG (Pillow) then using ImageClip."""

    audio_clip = AudioFileClip(audio_path)
    try:
        duration = float(audio_clip.duration or 0.0)
        if duration <= 0:
            duration = 3.0

        slide_dir = os.path.join(assets_dir, "slides")
        slide_png = os.path.join(slide_dir, f"slide_{slide_index:03d}.png")
        _render_slide_to_png(
            scene=scene,
            image_path=image_path,
            collage_paths=collage_paths,
            out_path=slide_png,
            font_hint=font,
            debug_images=debug_images,
            layout=layout,
        )

        video = ImageClip(slide_png).with_duration(duration).with_audio(audio_clip)
        return video
    except Exception:
        audio_clip.close()
        raise


def compute_slide_start_times(audio_paths: List[str]) -> List[float]:
    """Return per-slide start times based on audio durations."""
    starts: List[float] = []
    t = 0.0
    for path in audio_paths:
        starts.append(t)
        clip = AudioFileClip(path)
        try:
            t += float(clip.duration or 0.0)
        finally:
            clip.close()
    return starts


def maybe_mix_bgm_and_sfx(
    final_video,
    *,
    bgm_path: str = "",
    bgm_volume: float = 0.08,
    bgm_fade: float = 1.5,
    transition_sfx_path: str = "",
    transition_sfx_volume: float = 0.35,
    slide_start_times: List[float] | None = None,
):
    """Mix background music (looped) and optional transition SFX into the video's audio."""

    # MoviePy FX import paths vary by version; import lazily with fallbacks.
    try:
        from moviepy.audio.fx.all import audio_loop, volumex, audio_fadein, audio_fadeout  # type: ignore
    except Exception:  # pragma: no cover
        from moviepy.audio.fx.AudioLoop import audio_loop  # type: ignore
        from moviepy.audio.fx.volumex import volumex  # type: ignore
        from moviepy.audio.fx.audio_fadein import audio_fadein  # type: ignore
        from moviepy.audio.fx.audio_fadeout import audio_fadeout  # type: ignore

    base_audio = final_video.audio
    layers = [base_audio] if base_audio is not None else []

    if bgm_path:
        bgm = AudioFileClip(bgm_path)
        try:
            bgm = audio_loop(bgm, duration=float(final_video.duration))
            bgm = volumex(bgm, bgm_volume)
            if bgm_fade > 0:
                bgm = audio_fadein(bgm, min(bgm_fade, float(final_video.duration) / 2.0))
                bgm = audio_fadeout(bgm, min(bgm_fade, float(final_video.duration) / 2.0))
            layers.append(bgm)
        except Exception:
            bgm.close()
            raise

    if transition_sfx_path and slide_start_times:
        # Play at each slide start except t=0 (avoid stepping on intro narration)
        sfx = AudioFileClip(transition_sfx_path)
        try:
            sfx = volumex(sfx, transition_sfx_volume)
            for start in slide_start_times[1:]:
                layers.append(sfx.with_start(float(start)))
        finally:
            # CompositeAudioClip keeps its own refs; safe to close our handle.
            sfx.close()

    if not layers:
        return final_video

    mixed = CompositeAudioClip(layers)
    return final_video.with_audio(mixed)


def master_audio_in_video(
    input_video: str,
    output_video: str,
    *,
    target_lufs: float = -16.0,
    true_peak: float = -1.5,
    lra: float = 11.0,
) -> None:
    """Apply a simple loudness normalization pass using ffmpeg.

    This produces a more podcast-like consistent loudness. Requires ffmpeg to be available.
    """

    loudnorm = f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}"
    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        try:
            import imageio_ffmpeg  # type: ignore

            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_exe = None
    if not ffmpeg_exe:
        raise FileNotFoundError("ffmpeg executable not found")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        input_video,
        "-c:v",
        "copy",
        "-af",
        loudnorm,
        output_video,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def normalize_text(raw_text: str) -> str:
    cleaned = " ".join(raw_text.split())
    return cleaned.strip()


def split_sentences(text: str) -> List[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [part.strip() for part in parts if part.strip()]


def split_long_sentence(sentence: str, max_len: int = 180) -> List[str]:
    if len(sentence) <= max_len:
        return [sentence]
    chunks = re.split(r"[;,:]\s+", sentence)
    refined: List[str] = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        if len(chunk) > max_len:
            refined.append(chunk[:max_len].rstrip() + "…")
        else:
            refined.append(chunk)
    return refined or [sentence[:max_len].rstrip() + "…"]


def clean_for_speech(text: str) -> str:
    """Light cleanup for narration: remove bullet glyphs and odd spacing."""
    t = normalize_text(text)
    # Common bullet glyphs from PDF extraction.
    for bullet in ["•", "●", "◦", "▪", "▫", "‣", "∙", "◆", "■", "▶", "*"]:
        t = t.replace(bullet, " ")
    t = t.replace("[", " ").replace("]", " ")
    # Remove bracketed fragments that often show up as OCR/PDF artifacts.
    t = re.sub(r"\[[^\]]{0,80}\]", " ", t)

    # Remove URLs/emails/DOIs that sound terrible in TTS.
    t = re.sub(r"\bhttps?://\S+\b", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\bwww\.\S+\b", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\b\S+@\S+\b", " ", t)
    t = re.sub(r"\bdoi\s*:\s*\S+\b", " ", t, flags=re.IGNORECASE)

    # Remove common slide headers that are not helpful when spoken.
    t = re.sub(r"\b(distance\s+intersection)\b", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(segment|recall)\b", " ", t, flags=re.IGNORECASE)

    # Remove long runs of symbols and table-like separators.
    t = re.sub(r"[|]{2,}", " ", t)
    t = re.sub(r"[\u2013\u2014\-]{3,}", " ", t)

    # Remove common formula-ish operators that are awkward in TTS.
    t = t.replace("->", " ")
    t = t.replace("||", " ")
    t = t.replace("=", " ")

    # De-glue common PDF extraction artifacts:
    # - add missing spaces after punctuation
    # - split CamelCase tokens
    t = re.sub(r"([,;:])(?=[A-Za-z])", r"\1 ", t)
    t = re.sub(r"([.!?])(?=[A-Za-z])", r"\1 ", t)
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t)

    # If we still have extremely long glued words, split them so TTS doesn't spell them out.
    def split_glued_token(token: str) -> str:
        token = token.strip()
        if len(token) <= 32:
            return token
        # Handle punctuation-wrapped tokens like "NicoleForsgren," or "(Morelinesofcode...)".
        m = re.match(r"^([^A-Za-z]*)([A-Za-z]{33,})([^A-Za-z]*)$", token)
        if not m:
            return token
        prefix, core, suffix = m.groups()
        # Optional: wordninja does surprisingly well for glued English text.
        try:
            import wordninja  # type: ignore

            parts = wordninja.split(core)
            if parts and len(parts) >= 2:
                return f"{prefix}{' '.join(parts)}{suffix}"
        except Exception:
            pass
        # Fallback: chunk into readable pieces.
        return f"{prefix}{' '.join(re.findall(r'.{1,12}', core))}{suffix}"

    pieces = []
    for tok in re.split(r"\s+", t):
        if not tok:
            continue
        pieces.append(split_glued_token(tok))
    t = " ".join(pieces)

    t = re.sub(r"\s+", " ", t).strip()

    # Avoid extremely awkward pauses from repeated punctuation.
    t = re.sub(r"([.!?])\1+", r"\1", t)
    t = re.sub(r"\.{3,}", "…", t)
    return t


def sanitize_title(title: str) -> str:
    t = clean_for_speech(title)
    t = re.sub(r"\s*[:\-]+\s*$", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    # Avoid titles like "Topic!." from PDF line breaks.
    t = re.sub(r"[.!?]{2,}$", "", t)
    t = re.sub(r"[.!?]+$", "", t).strip()
    return t


def is_speakable_sentence(text: str) -> bool:
    s = clean_for_speech(text)
    if not s:
        return False
    if len(s) < 25:
        return False
    if len(s) > 240:
        return False

    letters = sum(ch.isalpha() for ch in s)
    digits = sum(ch.isdigit() for ch in s)
    others = len(s) - letters - digits - sum(ch.isspace() for ch in s)
    if letters < 20:
        return False

    # Reject lines that look like formulas / code.
    if re.search(r"\bhttps?://|\bwww\.|@", text, flags=re.IGNORECASE):
        return False
    if "->" in text or "||" in text:
        return False
    if text.count("=") >= 2:
        return False
    if any(ch in text for ch in ["λ", "θ"]):
        return False
    if re.search(r"\b(return|boolean|class|struct|void)\b", text, flags=re.IGNORECASE):
        return False
    # If it's mostly digits/symbols, it's usually a table or formula fragment.
    if digits > max(6, int(0.12 * len(s))):
        return False
    if others > int(0.20 * len(s)):
        return False
    return True


def estimate_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text or ""))


BORING_LEADIN_RE = re.compile(
    r"^(?:note|notes|in\s+this\s+(?:presentation|chapter|section)|this\s+(?:presentation|chapter|section)|"
    r"objective|objectives|purpose|abstract|introduction|table\s+\d+|figure\s+\d+|copyright|disclaimer)\b",
    flags=re.IGNORECASE,
)


def is_boring_leadin(text: str) -> bool:
    s = normalize_text(text or "").strip()
    return bool(s) and bool(BORING_LEADIN_RE.search(s))


def should_speak_title(title: str) -> bool:
    t = sanitize_title(title)
    if not t:
        return False
    if is_boring_leadin(t):
        return False
    if re.match(r"^chapter\b", t, flags=re.IGNORECASE):
        return False
    if re.match(r"^section\b", t, flags=re.IGNORECASE):
        return False
    return True


def build_reflection_question(terms: List[str], slide_index: int, persona: str) -> str:
    """Return a short rhetorical question to smoothly lead into the next concept."""

    fallback = (
        "As you listen, ask yourself: what would you change first?"
        if persona == "fun-professor"
        else "As you listen, ask yourself: what would you do differently next?"
    )
    if not terms:
        return fallback

    term = terms[0]
    # Very small grammar tweak for common plural terms like "metrics".
    does_do = "do" if term.lower().endswith("s") else "does"
    templates = [
        f"As you listen, ask yourself: where {does_do} {term} show up in your own work?",
        f"Quick question: what would get easier if {term} improved?",
        f"Here’s the question to keep in mind: what’s the simplest way to influence {term}?",
    ]
    return templates[slide_index % len(templates)]


def is_heading_like_sentence(text: str) -> bool:
    """Detect short heading/bullet patterns that sound awkward when spoken."""
    s = normalize_text(text or "").strip()
    if not s:
        return False
    # Strip common bullet prefixes that survive PDF extraction.
    s = re.sub(r"^[\s\-*\u2022]+", "", s).strip()
    # Common pattern in slide notes: "Term: definition..."
    if re.match(r"^[A-Z][^:]{0,45}:\s+", s):
        return True
    return False


def build_ted_style_intro(
    *,
    title: str,
    intro_summary_sentences: List[str],
    global_terms: List[str],
    persona: str,
) -> str:
    """Build a catchy intro hook based on the overall document."""

    safe_title = sanitize_title(title)
    focus_terms = [t for t in global_terms if t][:3]
    focus_phrase = ", ".join(focus_terms)

    if focus_phrase:
        hook = f"Quick question: if you had to explain {focus_phrase} in one sentence, could you?"
        promise = f"In the next few minutes, we’ll connect {focus_phrase} into a simple, usable picture."
    else:
        hook = "Quick question: what separates a concept you can recite from one you can actually use?"
        promise = "In the next few minutes, we’ll turn the key ideas into something you can apply."

    if persona == "fun-professor":
        hook = hook.replace("Quick question:", "Alright—quick question:")

    summary = ""
    if intro_summary_sentences:
        # Keep the hook snappy; use at most one strong sentence.
        summary = trim_to_words(" ".join(intro_summary_sentences[:1]), 24)

    if summary:
        return clean_for_speech(f"{hook} {promise} {summary}")
    return clean_for_speech(f"{hook} {promise} Today we’re breaking down {safe_title}.")


def trim_to_words(text: str, max_words: int) -> str:
    # Keep whitespace as tokens so trimming does not re-glue words.
    tokens = re.findall(r"\s+|[A-Za-z0-9']+|[^\sA-Za-z0-9']+", text or "")
    out: List[str] = []
    count = 0
    for tok in tokens:
        if re.fullmatch(r"[A-Za-z0-9']+", tok):
            if count >= max_words:
                break
            count += 1
        out.append(tok)
    s = "".join(out)
    s = re.sub(r"\s+", " ", s).strip()
    if s and not s.endswith((".", "!", "?", "…")):
        s = s.rstrip(" ,;:") + "…"
    return s


def build_scripted_narration(
    chunk_units: List[str],
    *,
    df: Dict[str, int],
    n_docs: int,
    slide_index: int,
    slide_title: str,
    persona: str = "neutral",
    max_words: int = 90,
    prev_title: str = "",
) -> str:
    """Concise, listener-friendly narration tuned for short videos."""

    summary_sentences = summarize_extractive(
        chunk_units,
        df,
        n_docs,
        max_sentences=2,
        avoid_boring_leadins=(slide_index == 0),
    )
    core = " ".join(summary_sentences).strip() if summary_sentences else ""

    if not core:
        for u in chunk_units:
            if is_speakable_sentence(u):
                core = clean_for_speech(u)
                break

    core = clean_for_speech(core)
    core = trim_to_words(core, max_words=max(12, int(max_words)))

    title_clean = sanitize_title(slide_title)
    prev_clean = sanitize_title(prev_title)
    terms = top_terms_tfidf(" ".join(chunk_units), df, n_docs, k=3)
    question = build_reflection_question(terms, slide_index=slide_index, persona=persona)

    # A smoother "TED-style" connector between concepts.
    bridge = ""
    if slide_index == 0:
        bridge = ""
    elif prev_clean and len(prev_clean.split()) <= 10:
        bridge = f"So that was {prev_clean}. "
    else:
        bridge = "Now, let’s build on that. "

    if persona == "fun-professor":
        if slide_index == 0:
            prefix = "Let’s kick this off with a simple idea. "
        elif slide_index >= 3:
            prefix = "Here’s the shift to notice. "
        else:
            prefix = "Alright—here’s the next piece. "
    else:
        prefix = ""

    if should_speak_title(title_clean) and len(title_clean.split()) <= 9:
        narration = f"{bridge}{prefix}{title_clean}. {core} {question}".strip()
    else:
        narration = f"{bridge}{prefix}{core} {question}".strip()

    narration = clean_for_speech(narration)
    narration = re.sub(r"\s+", " ", narration).strip()
    narration = trim_to_words(narration, max_words=max(20, int(max_words)))
    return narration


def sentence_tfidf_score(sentence: str, df: Dict[str, int], n_docs: int) -> float:
    tokens = tokenize(sentence)
    if not tokens:
        return 0.0
    tf = Counter(tokens)
    score = 0.0
    for term, count in tf.items():
        docfreq = df.get(term, 1)
        idf = log((n_docs + 1) / (docfreq + 1)) + 1.0
        score += float(count) * float(idf)

    # Gentle length penalty: prefer concise spoken sentences.
    length_penalty = 1.0 + (0.012 * max(0, len(sentence) - 60))
    return score / length_penalty


def summarize_extractive(
    units: List[str],
    df: Dict[str, int],
    n_docs: int,
    max_sentences: int = 2,
    *,
    avoid_boring_leadins: bool = False,
    avoid_heading_like: bool = False,
) -> List[str]:
    scored: List[Tuple[float, int, str]] = []
    for i, u in enumerate(units):
        if not is_speakable_sentence(u):
            continue
        # Clean early so filters see the final spoken form (PDF extraction often prefixes bullets).
        s = clean_for_speech(u)
        if avoid_boring_leadins and is_boring_leadin(s):
            continue
        if avoid_heading_like and is_heading_like_sentence(s):
            continue
        scored.append((sentence_tfidf_score(s, df, n_docs), i, s))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked = sorted(scored[: max_sentences * 2], key=lambda x: x[1])
    out: List[str] = []
    seen: set[str] = set()
    for _score, _i, s in picked:
        if s in seen:
            continue
        seen.add(s)
        out.append(s)
        if len(out) >= max_sentences:
            break
    return out


def build_voice_notes_narration(
    chunk_units: List[str],
    *,
    df: Dict[str, int],
    n_docs: int,
    slide_index: int,
    slide_title: str,
    persona: str = "neutral",
    prev_title: str = "",
    max_words: int = 120,
) -> str:
    """Generate a more podcast-like narration from document text."""

    summary_sentences = summarize_extractive(
        chunk_units,
        df,
        n_docs,
        max_sentences=2,
        avoid_boring_leadins=(slide_index == 0),
    )
    core = " ".join(summary_sentences).strip()
    if not core:
        core = clean_for_speech(" ".join(chunk_units))

    transitions = ["First, ", "Next, ", "Now, ", "Then, ", "Finally, "]
    prefix = transitions[min(slide_index, len(transitions) - 1)]

    # Sprinkle a light, fun-professor vibe while staying grounded in the document.
    if persona == "fun-professor":
        top_terms = top_terms_tfidf(" ".join(chunk_units), df, n_docs, k=4)
        hook = "Alright—here’s the big idea: " if slide_index == 0 else "Quick question: why does this matter? "
        prefix = hook

        key_terms = ", ".join(top_terms[:3]) if top_terms else ""
        if key_terms:
            plain = f"In plain English, we’re talking about {key_terms}."
        else:
            plain = "In plain English, let’s keep it simple."

        # Keep the core short: prefer one strong sentence.
        if summary_sentences:
            core = summary_sentences[0]

        takeaway = f"If you remember just one thing, remember {top_terms[0]}." if top_terms else "If you remember just one thing, focus on the main idea."
        core = f"{plain} {core} {takeaway}".strip()

    # Add a gentle bridge from the previous concept + a reflection question.
    title_clean = sanitize_title(slide_title)
    prev_clean = sanitize_title(prev_title)
    terms = top_terms_tfidf(" ".join(chunk_units), df, n_docs, k=3)
    question = build_reflection_question(terms, slide_index=slide_index, persona=persona)

    bridge = ""
    if prev_clean and slide_index > 0 and len(prev_clean.split()) <= 10:
        bridge = f"So that was {prev_clean}. "
    elif slide_index > 0 and persona == "fun-professor":
        bridge = "Alright, let’s connect the dots. "
    elif slide_index > 0:
        bridge = "Now, let’s connect this to the next idea. "

    if should_speak_title(title_clean) and len(title_clean.split()) <= 8:
        narration = f"{bridge}{prefix}{title_clean}. {core} {question}".strip()
    else:
        narration = f"{bridge}{prefix}{core} {question}".strip()

    narration = clean_for_speech(narration)
    narration = trim_to_words(narration, max_words=max(20, int(max_words)))
    return narration


def chunk_units(units: List[str], target_slides: int) -> List[List[str]]:
    if not units:
        return []
    if target_slides <= 1:
        return [units]
    if len(units) < target_slides:
        words = " ".join(units).split()
        words_per = max(1, len(words) // target_slides)
        chunks = [
            " ".join(words[i : i + words_per]).strip()
            for i in range(0, len(words), words_per)
        ]
        return [chunk.split(" | ") if " | " in chunk else [chunk] for chunk in chunks]

    chunk_size = max(1, (len(units) + target_slides - 1) // target_slides)
    return [units[i : i + chunk_size] for i in range(0, len(units), chunk_size)]


def make_slide_title(units: List[str], fallback: str) -> str:
    if not units:
        return fallback
    words = re.split(r"\s+", units[0])
    title = " ".join(words[:6]).strip()
    return title.title() if title else fallback


def iter_pdf_pages(pdf_path: str) -> Iterable[str]:
    reader = PdfReader(pdf_path)
    for page in reader.pages:
        text = page.extract_text() or ""
        normalized = normalize_text(text)
        yield normalized


def build_scenes_from_pdf(
    pdf_path: str,
    max_display_chars: int,
    colors: List[str],
    min_slides: int,
    target_slides: int = 0,
    max_slides: int = 24,
    target_minutes: float = 8.0,
    wpm: int = DEFAULT_WPM,
    narration_mode: str = "voice-notes",
    persona: str = "neutral",
) -> List[dict]:
    scenes: List[dict] = []
    pages = [text for text in iter_pdf_pages(pdf_path) if text]
    full_text = normalize_text(" ".join(pages))
    if not full_text:
        return scenes

    title = os.path.splitext(os.path.basename(pdf_path))[0]
    # Build sentence-level units once so we can do lightweight extractive summarization
    # for narration.
    sentences = split_sentences(full_text)
    units: List[str] = []
    for sentence in sentences:
        units.extend(split_long_sentence(sentence))

    df = build_df(units) if units else {}
    n_docs = max(1, len(units))

    intro_summary: List[str] = []
    global_terms = top_terms_tfidf(" ".join(units), df, n_docs, k=5) if units else []
    if narration_mode in {"voice-notes", "scripted"} and units:
        intro_summary = summarize_extractive(
            units,
            df,
            n_docs,
            max_sentences=1,
            avoid_boring_leadins=True,
            avoid_heading_like=True,
        )

    intro_narration = build_ted_style_intro(
        title=title,
        intro_summary_sentences=intro_summary,
        global_terms=global_terms,
        persona=persona,
    )

    scenes.append(
        {
            "text": f"{title}\nAuto-generated summary",
            "narration": intro_narration,
            "color": colors[0],
        }
    )

    # Decide how many *content* slides (excluding the title slide) we want.
    # If target_slides is set (>0), it represents the total slides including the title slide.
    max_slides = _clamp_int(int(max_slides), 2, 80)
    min_slides = _clamp_int(int(min_slides), 2, max_slides)

    # Convert target minutes to a rough word budget.
    try:
        target_minutes_f = float(target_minutes)
    except Exception:
        target_minutes_f = 8.0
    target_minutes_f = max(3.0, min(20.0, target_minutes_f))
    wpm_int = _clamp_int(int(wpm), 120, 190)
    total_word_budget = int(target_minutes_f * float(wpm_int))

    if int(target_slides or 0) > 0:
        desired_total = _clamp_int(int(target_slides), min_slides, max_slides)
        content_slides = max(1, desired_total - 1)
    else:
        # Budget-aware heuristic: scale slide count by both content size and desired duration.
        # Aim ~80 spoken words per content slide for short videos.
        approx_slides_by_time = max(1, int(ceil(max(300, total_word_budget) / 80.0)) - 1)
        approx_slides_by_text = int(ceil(max(1, len(units)) / 6.0))
        auto_content = max(approx_slides_by_text, approx_slides_by_time)
        content_slides = _clamp_int(auto_content, max(1, min_slides - 1), max(1, max_slides - 1))

    chunks = chunk_units(units, content_slides)

    # Per-slide narration word budget (leave room for intro/outro).
    content_word_budget = max(200, total_word_budget - 60)
    per_slide_words = max(40, int(content_word_budget / max(1, len(chunks))))
    per_slide_words = _clamp_int(per_slide_words, 35, 110)

    prev_content_title = ""
    for index, chunk in enumerate(chunks, start=1):
        title_text = sanitize_title(make_slide_title(chunk, f"Key Point {index}"))
        bullets = [f"• {item}" for item in chunk[:5]]
        display_text = "\n".join([title_text, ""] + bullets).strip()
        if len(display_text) > max_display_chars:
            display_text = display_text[:max_display_chars].rstrip() + "…"

        if narration_mode == "raw":
            narration = clean_for_speech(" ".join(chunk))
        elif narration_mode == "scripted":
            narration = build_scripted_narration(
                chunk,
                df=df,
                n_docs=n_docs,
                slide_index=index - 1,
                slide_title=title_text,
                persona=persona,
                max_words=per_slide_words,
                prev_title=prev_content_title,
            )
        else:
            narration = build_voice_notes_narration(
                chunk,
                df=df,
                n_docs=n_docs,
                slide_index=index - 1,
                slide_title=title_text,
                persona=persona,
                prev_title=prev_content_title,
                max_words=per_slide_words,
            )

        prev_content_title = title_text
        scenes.append(
            {
                "text": display_text,
                "narration": narration,
                "color": colors[(index) % len(colors)],
            }
        )

    return scenes


def extract_keywords(text: str, max_keywords: int = 3) -> str:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    filtered = [word for word in words if word not in STOPWORDS]
    if not filtered:
        return DEFAULT_KEYWORDS
    counts = Counter(filtered)
    top = [word for word, _ in counts.most_common(max_keywords)]
    return " ".join(top) if top else DEFAULT_KEYWORDS


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    return [word for word in words if word not in STOPWORDS]


def compact_phrase(terms: List[str], max_words: int = 4) -> str:
    deduped: List[str] = []
    for term in terms:
        term = term.strip()
        if not term:
            continue
        if term not in deduped:
            deduped.append(term)
        if len(deduped) >= max_words:
            break
    return " ".join(deduped)


DOMAIN_CONTEXT_HINTS: List[Tuple[List[str], str]] = [
    (["ray", "raytrace", "raytracing", "render", "rendering", "pixel"], "computer graphics rendering algorithm"),
    (["sphere", "plane", "vector", "normal", "disc", "intersection"], "3d geometry math diagram"),
    (["shader", "lighting", "camera", "viewport"], "3d rendering lighting shader"),
]


def infer_document_context(docs: List[str], df: Dict[str, int], n_docs: int) -> str:
    joined = " ".join(docs)
    tokens = tokenize(joined)
    if not tokens:
        return ""

    # 1) Try strong domain hints first
    token_set = set(tokens)
    for triggers, phrase in DOMAIN_CONTEXT_HINTS:
        if any(t in token_set for t in triggers):
            return phrase

    # 2) Otherwise use top global TF-IDF terms as context
    global_terms = top_terms_tfidf(joined, df, n_docs, k=5)
    return compact_phrase(global_terms, max_words=3)


def build_df(texts: List[str]) -> Dict[str, int]:
    df: Dict[str, int] = {}
    for text in texts:
        unique = set(tokenize(text))
        for term in unique:
            df[term] = df.get(term, 0) + 1
    return df


def top_terms_tfidf(text: str, df: Dict[str, int], n_docs: int, k: int = 3) -> List[str]:
    tokens = tokenize(text)
    if not tokens:
        return []
    tf = Counter(tokens)
    scored: List[Tuple[float, str]] = []
    for term, count in tf.items():
        docfreq = df.get(term, 1)
        idf = log((n_docs + 1) / (docfreq + 1)) + 1.0
        scored.append((count * idf, term))
    scored.sort(reverse=True)
    out: List[str] = []
    for _, term in scored:
        if term not in out:
            out.append(term)
        if len(out) >= k:
            break
    return out


QUERY_HINTS = {
    "database": "database technology",
    "sql": "database sql",
    "algorithm": "computer algorithm",
    "python": "python code",
    "java": "java code",
    "testing": "software testing",
    "security": "cyber security",
    "network": "computer network",
    "software": "software engineering",
    "assignment": "student studying",
    "homework": "student homework",
    "project": "team project",
    "design": "system design",

    # Measurement / metrics (software engineering)
    "metric": "software metrics dashboard chart",
    "metrics": "software metrics dashboard chart",
    "measurement": "measurement analytics chart",
    "measure": "measurement analytics chart",
    "quality": "software quality assurance",
    "defect": "software defects bug tracking",
    "defects": "software defects bug tracking",
    "reliability": "reliability engineering chart",
    "maintainability": "code maintainability",
    "productivity": "team productivity chart",
    "evaluation": "evaluation report chart",
    "assessment": "assessment checklist report",
    "statistical": "statistics chart",
    "statistics": "statistics chart",
    "mitigation": "risk mitigation diagram",
    "strategy": "strategy roadmap diagram",
    "strategies": "strategy roadmap diagram",

    # Graphics / geometry terms (bias toward diagrams/illustrations instead of GPU hardware).
    "raytrace": "rendering diagram illustration",
    "raytracing": "rendering diagram illustration",
    "rendering": "3d rendering illustration",
    "pixel": "computer graphics pixels",
    "camera": "camera frustum diagram",
    "shader": "shader lighting illustration",
    "sphere": "sphere intersection diagram",
    "plane": "plane geometry diagram",
    "vector": "vector math diagram",
    "normal": "surface normal vector diagram",
    "intersection": "geometry intersection diagram",
    "disc": "circle plane geometry diagram",
}


def detect_query_phrases(tokens: List[str]) -> List[str]:
    token_set = set(tokens)
    phrases: List[str] = []

    # Common software measurement phrasing
    if "goal" in token_set and "question" in token_set and ("metric" in token_set or "metrics" in token_set):
        phrases.append("goal question metric")
    if "software" in token_set and ("metric" in token_set or "metrics" in token_set):
        phrases.append("software metrics")
    if "measurement" in token_set and "program" in token_set:
        phrases.append("measurement program")
    if "process" in token_set and "improvement" in token_set:
        phrases.append("process improvement")
    if ("bug" in token_set or "defect" in token_set or "defects" in token_set) and "tracking" in token_set:
        phrases.append("bug tracking")

    # Graphics/geometry phrasing
    if "ray" in token_set and ("tracing" in token_set or "raytracing" in token_set or "raytrace" in token_set):
        phrases.append("ray tracing")
    if "surface" in token_set and "normal" in token_set:
        phrases.append("surface normal")
    if "sphere" in token_set and "intersection" in token_set:
        phrases.append("sphere intersection")

    return phrases


def build_image_query(scene: dict, df: Dict[str, int], n_docs: int) -> str:
    base_text = f"{scene.get('text','')} {scene.get('narration','')}"
    tokens = tokenize(base_text)
    phrases = detect_query_phrases(tokens)
    terms = top_terms_tfidf(base_text, df, n_docs, k=4)
    hint = ""
    for term in terms:
        if term in QUERY_HINTS:
            hint = QUERY_HINTS[term]
            break
    query = " ".join([hint] + phrases + terms).strip()
    return query or DEFAULT_KEYWORDS


def score_photo_against_query(photo: PexelsPhoto, query_terms: List[str], context_terms: List[str]) -> float:
    haystack = f"{photo.alt} {photo.pexels_url} {photo.photographer}".lower()
    tokens = set(tokenize(haystack))
    score = 0.0
    for term in query_terms:
        if term in tokens:
            score += 2.0
    for term in context_terms:
        if term in tokens:
            score += 1.0
    # prefer photos that actually have an alt description
    if photo.alt:
        score += 0.25

    query_set = set(query_terms) | set(context_terms)

    # Prefer diagram/chart-style visuals when the query leans that way.
    wants_visual = {"diagram", "illustration", "chart", "graph", "flowchart"} & query_set
    if wants_visual:
        if {"diagram", "illustration", "chart", "graph", "flowchart"} & tokens:
            score += 1.25

    # Penalize common irrelevant hardware photos unless explicitly requested.
    hardware_tokens = {"nvidia", "geforce", "rtx", "gpu"}
    if (hardware_tokens & tokens) and not (hardware_tokens & query_set):
        score -= 3.0
    return score


def search_pexels_photo(
    query: str,
    api_key: str,
    debug: bool,
    per_page: int = 10,
    orientation: str = "landscape",
    size: str = "large",
    score_query_terms: List[str] | None = None,
    score_context_terms: List[str] | None = None,
    exclude_image_urls: set[str] | None = None,
    exclude_pexels_urls: set[str] | None = None,
) -> PexelsPhoto | None:
    params = {
        "query": query,
        "per_page": int(max(1, min(per_page, 80))),
        "orientation": orientation,
        "size": size,
    }
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": api_key,
            "User-Agent": "RoleReadyVideo/1.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        if debug:
            try:
                if isinstance(exc, urllib.error.HTTPError):
                    body = exc.read().decode("utf-8", errors="replace")
                    print(f"[images] Pexels HTTP {exc.code} for query='{query}': {body[:250]}")
                else:
                    print(f"[images] Pexels request failed for query='{query}': {exc}")
            except Exception:
                print(f"[images] Pexels request failed for query='{query}': {exc}")
        return None

    photos = payload.get("photos", [])
    if not photos:
        if debug:
            print(f"[images] no photos for query='{query}'")
        return None

    # Build candidates and pick the best match based on alt text.
    # Important: score primarily against the slide-specific terms rather than the full
    # query string (which may include shared document context and otherwise cause
    # repetitive, generic matches).
    query_terms = score_query_terms if score_query_terms is not None else tokenize(query)
    context_terms = score_context_terms if score_context_terms is not None else []
    best: Tuple[float, PexelsPhoto] | None = None
    for raw in photos:
        src = raw.get("src", {})
        image_url = src.get("landscape") or src.get("large") or src.get("large2x") or src.get("original")
        if not image_url:
            continue
        candidate = PexelsPhoto(
            image_url=image_url,
            pexels_url=raw.get("url", ""),
            photographer=raw.get("photographer", ""),
            photographer_url=raw.get("photographer_url", ""),
            alt=raw.get("alt", ""),
        )

        if exclude_image_urls and candidate.image_url in exclude_image_urls:
            continue
        if exclude_pexels_urls and candidate.pexels_url and candidate.pexels_url in exclude_pexels_urls:
            continue

        score = score_photo_against_query(candidate, query_terms=query_terms, context_terms=context_terms)
        if best is None or score > best[0]:
            best = (score, candidate)

    if best is None:
        if debug:
            print(f"[images] no usable photo candidates for query='{query}'")
        return None
    if debug:
        print(f"[images] selected alt='{best[1].alt}' score={best[0]:.2f}")
    return best[1]


def guess_extension(url: str, content_type: str | None) -> str:
    if content_type:
        ct = content_type.lower().split(";")[0].strip()
        if ct == "image/png":
            return ".png"
        if ct in {"image/jpeg", "image/jpg"}:
            return ".jpg"
        if ct == "image/webp":
            return ".webp"

    path = urllib.parse.urlparse(url).path.lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if path.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext
    return ".jpg"


def download_image(url: str, output_dir: str, name: str, debug: bool) -> str:
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:60]
    request = urllib.request.Request(url, headers={"User-Agent": "RoleReadyVideo/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        content_type = response.headers.get("Content-Type")
        ext = guess_extension(url, content_type)
        image_path = os.path.join(output_dir, f"{safe_name}{ext}")
        with open(image_path, "wb") as file:
            file.write(response.read())
    if debug:
        print(f"[images] downloaded {url} -> {image_path}")
    return image_path


def generate_images_for_scenes(
    scenes: List[dict],
    output_dir: str,
    api_key: str,
    debug: bool,
    attribution_path: str | None,
    image_context: str = "",
    per_page: int = 12,
    orientation: str = "landscape",
    size: str = "large",
) -> List[str | None]:
    image_paths: List[str | None] = [None] * len(scenes)

    docs = [scene.get("narration", "") for scene in scenes]
    df = build_df(docs)
    n_docs = max(len(docs), 1)

    document_context = infer_document_context(docs, df, n_docs)
    manual_context = normalize_text(image_context or "")
    combined_context = normalize_text((manual_context + " " + document_context).strip())
    # If this looks like a graphics/geometry document, a slight bias toward diagrams
    # tends to yield more relevant visuals than hardware photos.
    if document_context in {"computer graphics ray tracing", "3d geometry math", "3d rendering"}:
        if "diagram" not in combined_context.lower() and "illustration" not in combined_context.lower():
            combined_context = normalize_text((combined_context + " diagram illustration").strip())
    if debug and combined_context:
        print(f"[images] document context='{combined_context}'")

    attributions: List[str] = []
    used_image_urls: set[str] = set()
    used_pexels_urls: set[str] = set()
    for index, scene in enumerate(scenes):
        if index == 0:
            continue
        try:
            slide_query = build_image_query(scene, df, n_docs)
            query = (combined_context + " " + slide_query).strip() if combined_context else slide_query
            if debug:
                print(f"[images] slide {index} query='{query}'")

            slide_terms = tokenize(slide_query)
            context_terms = tokenize(combined_context)

            photo = search_pexels_photo(
                query,
                api_key,
                debug,
                per_page=per_page,
                orientation=orientation,
                size=size,
                score_query_terms=slide_terms,
                score_context_terms=context_terms,
                exclude_image_urls=used_image_urls,
                exclude_pexels_urls=used_pexels_urls,
            )
            if not photo:
                continue
            image_paths[index] = download_image(photo.image_url, output_dir, f"slide_{index}_{query}", debug)

            used_image_urls.add(photo.image_url)
            if photo.pexels_url:
                used_pexels_urls.add(photo.pexels_url)

            if photo.pexels_url:
                attributions.append(
                    f"Slide {index}: {photo.pexels_url} | Photo by {photo.photographer} ({photo.photographer_url})"
                )
        except Exception as exc:
            if debug:
                print(f"[images] slide {index} failed: {exc}")
            image_paths[index] = None

    if attribution_path and attributions:
        try:
            with open(attribution_path, "w", encoding="utf-8") as file:
                file.write("Photos provided by Pexels\n")
                file.write("\n".join(attributions) + "\n")
        except Exception as exc:
            if debug:
                print(f"[images] failed to write attribution file: {exc}")
    return image_paths


def test_pexels_download(api_key: str, out_dir: str, debug: bool) -> None:
    """Quick sanity-check: downloads one landscape image."""
    ensure_dir(out_dir)
    query = "presentation slide background"
    photo = search_pexels_photo(query, api_key, debug=True)
    if not photo:
        raise RuntimeError("Pexels test failed: no photo returned.")
    download_image(photo.image_url, out_dir, "pexels_test", debug)
    print("[images] Pexels test image saved in assets directory")


def render_pdf_pages_to_images(pdf_path: str, out_dir: str, max_pages: int = 10, zoom: float = 2.0) -> List[str]:
    """Free alternative: render PDF pages to PNG images using PyMuPDF (pymupdf)."""
    try:
        import fitz  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "PyMuPDF is not installed. Install it with: pip install pymupdf"
        ) from exc

    ensure_dir(out_dir)
    doc = fitz.open(pdf_path)
    paths: List[str] = []
    try:
        for i in range(min(len(doc), max_pages)):
            page = doc.load_page(i)
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            path = os.path.join(out_dir, f"pdf_page_{i+1}.png")
            pix.save(path)
            paths.append(path)
    finally:
        doc.close()
    return paths


def parse_args() -> argparse.Namespace:
    # Load .env before we resolve defaults from os.getenv(...)
    load_dotenv()
    parser = argparse.ArgumentParser(description="Generate a narrated slideshow from a PDF.")
    parser.add_argument("pdf", help="Path to the PDF file.")
    parser.add_argument("--output", default="output_video.mp4", help="Output video filename.")
    parser.add_argument(
        "--max-display-chars",
        type=int,
        default=220,
        help="Max characters to show on screen per slide.",
    )
    parser.add_argument(
        "--voice",
        default=VOICE,
        help="Edge TTS voice name.",
    )
    parser.add_argument(
        "--tts-style",
        default="",
        help="(Deprecated) SSML styles are not supported by edge-tts Communicate(); value is ignored.",
    )
    parser.add_argument(
        "--no-ssml",
        action="store_true",
        help="(Deprecated) edge-tts Communicate() does not accept SSML; TTS always uses plain text.",
    )
    parser.add_argument(
        "--font",
        default="",
        help="Optional font name or TTF path for TextClip.",
    )
    parser.add_argument(
        "--min-slides",
        type=int,
        default=6,
        help="Minimum number of slides to generate.",
    )
    parser.add_argument(
        "--target-slides",
        type=int,
        default=0,
        help="Exact total slide count (including title slide). 0 = auto.",
    )
    parser.add_argument(
        "--max-slides",
        type=int,
        default=24,
        help="Maximum total slides when using auto slide count.",
    )
    parser.add_argument(
        "--visual",
        choices=["pillow", "infographic", "image-only", "moviepy"],
        default="pillow",
        help="How to render slide visuals. 'pillow' draws a designed slide PNG. 'infographic' is title-only + image grid. 'image-only' is full-bleed images (no overlay text). 'moviepy' uses TextClip (legacy).",
    )

    parser.add_argument(
        "--collage",
        action="store_true",
        help="When using Pillow visuals, fill the right panel with a 2×2 collage using nearby slide images (if available).",
    )

    parser.add_argument(
        "--encode-preset",
        default="veryfast",
        help="ffmpeg x264 preset used by MoviePy (e.g. ultrafast, veryfast, fast, medium, slow). Faster = larger file / lower compression efficiency.",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=20,
        help="x264 CRF quality (lower=better quality, larger file). Typical: 18-23.",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=0,
        help="ffmpeg threads for encoding (0=auto).",
    )
    parser.add_argument(
        "--narration-mode",
        choices=["scripted", "voice-notes", "raw"],
        default="scripted",
        help="How to generate narration text. 'scripted' targets short, listener-friendly narration. 'voice-notes' is longer. 'raw' uses chunked PDF text.",
    )
    parser.add_argument(
        "--target-minutes",
        type=float,
        default=8.0,
        help="Target total video duration (minutes). Used to control slide count and narration brevity.",
    )
    parser.add_argument(
        "--wpm",
        type=int,
        default=DEFAULT_WPM,
        help="Estimated words-per-minute for pacing/duration targeting.",
    )
    parser.add_argument(
        "--persona",
        choices=["fun-professor", "neutral"],
        default="fun-professor",
        help="Narration persona used when generating voice-notes.",
    )
    parser.add_argument(
        "--dump-narration",
        action="store_true",
        help="Print the generated narration script and exit (no audio/video).",
    )
    parser.add_argument(
        "--tts-concurrency",
        type=int,
        default=4,
        help="How many TTS requests to run in parallel (higher = faster, may be less stable).",
    )
    parser.add_argument(
        "--use-images",
        action="store_true",
        help="Enable stock image search via Pexels.",
    )

    parser.add_argument(
        "--image-provider",
        choices=["none", "pexels", "gemini"],
        default="pexels",
        help="Image source: 'pexels' for stock photos, 'gemini' for generated infographic images, 'none' to disable.",
    )

    parser.add_argument(
        "--images-per-slide",
        type=int,
        default=1,
        help="How many images to fetch/generate per slide. Note: Gemini generation is forced to 1 image/slide for cost + clarity.",
    )
    parser.add_argument(
        "--pexels-key",
        default=os.getenv("PEXELS_API_KEY", ""),
        help="Pexels API key (or set PEXELS_API_KEY env var).",
    )

    parser.add_argument(
        "--gemini-key",
        default=os.getenv("GEMINI_API_KEY", ""),
        help="Gemini API key (or set GEMINI_API_KEY env var).",
    )
    parser.add_argument(
        "--gemini-model",
        default="gemini-2.5-flash-image",
        help="Gemini image model to use (e.g. gemini-2.5-flash-image, gemini-3-pro-image-preview).",
    )
    parser.add_argument(
        "--gemini-style",
        choices=["hybrid", "flat", "isometric"],
        default="hybrid",
        help="Gemini image visual style. 'hybrid' mixes flat vector icons with 3D isometric focal elements.",
    )
    parser.add_argument(
        "--gemini-text-mode",
        choices=["labels", "none", "title"],
        default="labels",
        help="How much text Gemini should include inside generated images: 'labels' (callouts), 'none', or 'title' (only the slide title as a header).",
    )
    parser.add_argument(
        "--gemini-image-size",
        default="1K",
        help="Requested image size for Gemini models that support it (e.g. 1K, 2K, 4K).",
    )
    parser.add_argument(
        "--debug-images",
        action="store_true",
        help="Print Pexels queries, downloads, and errors.",
    )
    parser.add_argument(
        "--attribution-file",
        default="pexels_attribution.txt",
        help="Where to write Pexels photo attribution when using images.",
    )
    parser.add_argument(
        "--assets-dir",
        default="",
        help="Optional directory to store generated audio/images (useful for debugging).",
    )
    parser.add_argument(
        "--test-pexels",
        action="store_true",
        help="Only test Pexels download (saves one image) then exit.",
    )
    parser.add_argument(
        "--pdf-page-backgrounds",
        action="store_true",
        help="Use rendered PDF pages as slide images (free; requires pymupdf).",
    )
    parser.add_argument(
        "--max-pdf-pages",
        type=int,
        default=10,
        help="Max PDF pages to render when using --pdf-page-backgrounds.",
    )
    parser.add_argument(
        "--fetch-images-only",
        action="store_true",
        help="Only fetch images for the generated slides and exit (no audio/video).",
    )

    parser.add_argument(
        "--bgm",
        default="",
        help="Optional background music file (mp3/wav) mixed under narration.",
    )
    parser.add_argument(
        "--bgm-volume",
        type=float,
        default=0.08,
        help="Background music volume multiplier (0.0-1.0).",
    )
    parser.add_argument(
        "--bgm-fade",
        type=float,
        default=1.5,
        help="Fade-in/out seconds for background music.",
    )
    parser.add_argument(
        "--transition-sfx",
        default="",
        help="Optional short SFX played at each slide transition.",
    )
    parser.add_argument(
        "--transition-sfx-volume",
        type=float,
        default=0.35,
        help="Transition SFX volume multiplier (0.0-1.0).",
    )

    parser.add_argument(
        "--master-audio",
        action="store_true",
        help="Run ffmpeg loudness normalization on the final video audio.",
    )
    parser.add_argument(
        "--target-lufs",
        type=float,
        default=-16.0,
        help="Target loudness (LUFS) for --master-audio. Typical podcast: -16.",
    )
    parser.add_argument(
        "--mastered-output",
        default="",
        help="Output filename for mastered video (defaults to <output>_mastered.mp4).",
    )

    parser.add_argument(
        "--image-context",
        default="",
        help="Optional extra context phrase prepended to every image query (e.g. 'computer graphics ray tracing')",
    )
    parser.add_argument(
        "--pexels-per-page",
        type=int,
        default=12,
        help="How many Pexels results to consider per query",
    )
    parser.add_argument(
        "--pexels-orientation",
        default="landscape",
        help="Pexels orientation (e.g. landscape, portrait, square)",
    )
    parser.add_argument(
        "--pexels-size",
        default="large",
        help="Pexels size (e.g. large, medium)",
    )
    return parser.parse_args()


async def main():
    args = parse_args()
    global VOICE
    VOICE = args.voice

    # If the user selects Gemini-generated infographic images, default visuals should match:
    # title + one big image (the image itself contains callouts/labels).
    try:
        provider_hint = str(args.image_provider).strip().lower()
    except Exception:
        provider_hint = ""
    if provider_hint == "gemini" and str(args.visual).strip().lower() == "pillow":
        print("[visual] --image-provider gemini selected; switching --visual to 'infographic' for title+image layout")
        args.visual = "infographic"

    scenes = build_scenes_from_pdf(
        args.pdf,
        max_display_chars=args.max_display_chars,
        colors=DEFAULT_COLORS,
        min_slides=args.min_slides,
        target_slides=args.target_slides,
        max_slides=args.max_slides,
        target_minutes=args.target_minutes,
        wpm=args.wpm,
        narration_mode=args.narration_mode,
        persona=args.persona,
    )

    if not scenes:
        raise ValueError("No extractable text found in the PDF.")

    if args.dump_narration:
        for i, scene in enumerate(scenes, start=1):
            title_line = (scene.get("text", "").splitlines() or [f"Scene {i}"])[0]
            narration = scene.get("narration", "")
            print(f"\n--- Scene {i}: {title_line} ---\n{narration}\n")
        return

    if args.use_images and not args.pexels_key:
        print("[images] --use-images enabled but no API key provided. Set PEXELS_API_KEY or pass --pexels-key.")

    assets_dir = args.assets_dir.strip()
    if assets_dir:
        ensure_dir(assets_dir)

    if args.test_pexels:
        if not args.pexels_key:
            raise ValueError("No Pexels API key provided. Set PEXELS_API_KEY or pass --pexels-key.")
        out_dir = assets_dir or os.path.join(os.getcwd(), "assets")
        test_pexels_download(args.pexels_key, out_dir, debug=True)
        return

    if args.fetch_images_only:
        provider = str(args.image_provider).strip().lower()
        if args.use_images and provider == "none":
            provider = "pexels"

        if provider == "none":
            raise ValueError("--fetch-images-only requires an image provider (set --image-provider pexels|gemini)")

        out_root = assets_dir or os.getcwd()
        pools: List[List[str]]
        if provider == "gemini":
            out_dir = os.path.join(out_root, "gemini")
            gemini_text_mode = str(args.gemini_text_mode).strip().lower()
            if args.visual == "image-only" and gemini_text_mode == "labels":
                gemini_text_mode = "title"
            try:
                pools = generate_gemini_images_for_scenes(
                    scenes,
                    out_dir,
                    api_key=str(args.gemini_key or "").strip(),
                    model=str(args.gemini_model).strip(),
                    images_per_slide=int(args.images_per_slide),
                    style=str(args.gemini_style).strip(),
                    text_mode=gemini_text_mode,
                    aspect_ratio="16:9",
                    image_size=str(args.gemini_image_size).strip(),
                    debug=bool(args.debug_images),
                )
            except Exception as exc:
                print(f"[gemini] {exc}")
                return
        else:
            if not args.use_images and provider == "pexels":
                raise ValueError("--fetch-images-only with Pexels requires --use-images")
            if not args.pexels_key:
                raise ValueError("No Pexels API key provided. Set PEXELS_API_KEY or pass --pexels-key.")
            out_dir = os.path.join(out_root, "pexels")
            ensure_dir(out_dir)
            image_paths = generate_images_for_scenes(
                scenes,
                out_dir,
                args.pexels_key,
                debug=args.debug_images,
                attribution_path=args.attribution_file,
                image_context=args.image_context,
                per_page=args.pexels_per_page,
                orientation=args.pexels_orientation,
                size=args.pexels_size,
            )
            pools = [[p] if p else [] for p in image_paths]

        downloaded = sum(1 for slide in pools if slide)
        print(f"[images] slides with images: {downloaded}/{len(pools)}")
        print(f"[images] saved under: {out_dir}")
        return

    temp_manager = None
    if not assets_dir:
        temp_manager = tempfile.TemporaryDirectory()
        assets_dir = temp_manager.name

    try:
        tts_style = args.tts_style.strip()
        if not tts_style and args.persona == "fun-professor" and args.narration_mode == "voice-notes":
            tts_style = "cheerful"

        audio_paths = await generate_tts_files(
            scenes,
            assets_dir,
            use_ssml=not args.no_ssml,
            style=tts_style,
            concurrency=int(args.tts_concurrency),
        )

        font = args.font.strip() or None
        image_paths = [None] * len(scenes)
        image_pools: List[List[str]] = [[] for _ in range(len(scenes))]

        if args.pdf_page_backgrounds:
            # Render PDF pages and map them to slides (skip title slide).
            page_images = render_pdf_pages_to_images(
                args.pdf,
                os.path.join(assets_dir, "pdf_pages"),
                max_pages=args.max_pdf_pages,
            )
            if args.debug_images:
                print(f"[images] rendered {len(page_images)} PDF page images")
            if page_images:
                for i in range(1, len(scenes)):
                    image_paths[i] = page_images[(i - 1) % len(page_images)]
                image_pools = [[p] if p else [] for p in image_paths]

        else:
            provider = str(args.image_provider).strip().lower()
            if args.use_images and provider == "none":
                provider = "pexels"

            if provider == "gemini":
                gemini_text_mode = str(args.gemini_text_mode).strip().lower()
                if args.visual == "image-only" and gemini_text_mode == "labels":
                    gemini_text_mode = "title"
                try:
                    image_pools = generate_gemini_images_for_scenes(
                        scenes,
                        os.path.join(assets_dir, "gemini"),
                        api_key=str(args.gemini_key or "").strip(),
                        model=str(args.gemini_model).strip(),
                        images_per_slide=int(args.images_per_slide),
                        style=str(args.gemini_style).strip(),
                        text_mode=gemini_text_mode,
                        aspect_ratio="16:9",
                        image_size=str(args.gemini_image_size).strip(),
                        debug=bool(args.debug_images),
                    )
                except Exception as exc:
                    print(f"[gemini] {exc}")
                    image_pools = [[] for _ in range(len(scenes))]
                image_paths = [slide[0] if slide else None for slide in image_pools]
                if args.debug_images:
                    downloaded = sum(1 for slide in image_pools if slide)
                    print(f"[images] generated images: {downloaded}/{len(image_pools)}")

            elif provider == "pexels" and args.use_images and args.pexels_key:
                image_paths = generate_images_for_scenes(
                    scenes,
                    os.path.join(assets_dir, "pexels"),
                    args.pexels_key,
                    debug=args.debug_images,
                    attribution_path=args.attribution_file,
                    image_context=args.image_context,
                    per_page=args.pexels_per_page,
                    orientation=args.pexels_orientation,
                    size=args.pexels_size,
                )
                image_pools = [[p] if p else [] for p in image_paths]

                if args.debug_images:
                    downloaded = sum(1 for p in image_paths if p)
                    print(f"[images] downloaded images: {downloaded}/{len(image_paths)}")

        clips = []
        for idx, (scene, audio_path, image_path) in enumerate(zip(scenes, audio_paths, image_paths), start=1):
            # Build a small image set for optional collages.
            collage_paths = None
            if args.collage:
                # Prefer images generated/fetched for *this* slide first for coherence.
                candidate_indices = [idx, idx - 1, idx + 1, idx - 2]
                picked: List[str] = []
                for ci in candidate_indices:
                    if 1 <= ci <= len(image_pools):
                        for p in (image_pools[ci - 1] or []):
                            if p and p not in picked:
                                picked.append(p)
                            if len(picked) >= 4:
                                break
                    if len(picked) >= 4:
                        break
                collage_paths = picked if len(picked) >= 2 else None

            if args.visual in {"pillow", "infographic", "image-only"}:
                try:
                    layout = "standard"
                    if args.visual == "infographic":
                        layout = "infographic"
                    elif args.visual == "image-only":
                        layout = "fullbleed"
                    clip = create_scene_clip_pillow(
                        scene,
                        audio_path,
                        assets_dir,
                        slide_index=idx,
                        font=font,
                        image_path=image_path,
                        collage_paths=collage_paths,
                        debug_images=args.debug_images,
                        layout=layout,
                    )
                except RuntimeError as exc:
                    print(f"[visual] pillow rendering unavailable ({exc}); falling back to moviepy TextClip")
                    clip = create_scene_clip(scene, audio_path, font, image_path, args.debug_images)
            else:
                clip = create_scene_clip(scene, audio_path, font, image_path, args.debug_images)
            clips.append(clip)

        final_video = concatenate_videoclips(clips, method="compose")

        # Optional audio sweetening: background music and transition SFX.
        slide_starts = None
        if args.transition_sfx.strip() or args.bgm.strip():
            slide_starts = compute_slide_start_times(audio_paths)
            final_video = maybe_mix_bgm_and_sfx(
                final_video,
                bgm_path=args.bgm.strip(),
                bgm_volume=float(args.bgm_volume),
                bgm_fade=float(args.bgm_fade),
                transition_sfx_path=args.transition_sfx.strip(),
                transition_sfx_volume=float(args.transition_sfx_volume),
                slide_start_times=slide_starts,
            )
        try:
            final_video.write_videofile(
                args.output,
                fps=FPS,
                codec="libx264",
                audio_codec="aac",
                preset=str(args.encode_preset),
                threads=None if int(args.threads) <= 0 else int(args.threads),
                ffmpeg_params=["-crf", str(int(args.crf))],
            )
        finally:
            final_video.close()
            for clip in clips:
                clip.close()

        if args.master_audio:
            mastered_output = args.mastered_output.strip()
            if not mastered_output:
                root, _ext = os.path.splitext(args.output)
                mastered_output = f"{root}_mastered.mp4"
            try:
                master_audio_in_video(
                    args.output,
                    mastered_output,
                    target_lufs=float(args.target_lufs),
                )
                print(f"[audio] mastered output written: {mastered_output}")
            except FileNotFoundError:
                print("[audio] ffmpeg not found; cannot master audio. Install ffmpeg and retry.")
            except subprocess.CalledProcessError as exc:
                print("[audio] ffmpeg mastering failed; leaving original output unchanged.")
                try:
                    print(exc.stderr.decode("utf-8", errors="ignore")[:2000])
                except Exception:
                    pass
    finally:
        if temp_manager is not None:
            temp_manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())

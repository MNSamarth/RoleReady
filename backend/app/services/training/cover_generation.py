from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.exceptions import ExternalServiceError, InfraError
from app.repositories.factory import build_storage_repository, build_training_repository
from app.repositories.training_repository import TrainingRepository
from app.repositories.types import TrainingRow

logger = logging.getLogger(__name__)

BUCKET_NAME = "RoleReady"


def run_training_cover_generation(training_id: str) -> TrainingRow:
    repo = build_training_repository()
    training = repo.get_training(training_id)
    prompt = build_training_cover_prompt(
        title=training["title"],
        description=training.get("description"),
    )

    repo.update_training(
        training_id,
        {
            "cover_image_status": "generating",
            "cover_image_prompt": prompt,
            "cover_image_error": None,
            "updated_at": datetime.utcnow().isoformat(),
        },
    )

    try:
        image_url = generate_and_upload_training_cover(training_id, prompt)
    except Exception as exc:
        mark_training_cover_failed(repo, training_id, str(exc))
        raise

    return repo.update_training(
        training_id,
        {
            "cover_image_url": image_url,
            "cover_image_status": "ready",
            "cover_image_error": None,
            "cover_image_generated_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        },
    )


def mark_training_cover_failed(
    repo: TrainingRepository,
    training_id: str,
    error_message: str,
) -> TrainingRow:
    return repo.update_training(
        training_id,
        {
            "cover_image_status": "failed",
            "cover_image_error": error_message[:1000],
            "updated_at": datetime.utcnow().isoformat(),
        },
    )


def build_training_cover_prompt(*, title: str, description: str | None) -> str:
    normalized_description = (description or "").strip() or "No description was provided."
    return "\n".join(
        [
            "Create one polished 16:9 cover image for an internal employee training course.",
            "The image must make the course topic immediately understandable at thumbnail size.",
            "Show concrete visual metaphors for what the employee will learn, based on the",
            "title and description. Prefer recognizable domain objects, workflows, diagrams,",
            "tools, artifacts, and before/after learning outcomes over abstract decoration.",
            "Do not include people, faces, hands, silhouettes, avatars, or character illustrations.",
            "Build the image as a text-free conceptual editorial composition that explains the",
            "learning topic through objects, systems, process flows, architecture diagrams,",
            "annotated-looking but unreadable visual structures, tools, and tangible artifacts.",
            "Set the scene in a realistic present-day workplace or product-education context with",
            "natural light, practical devices, whiteboards, notebooks, printed diagrams, and",
            "contemporary but ordinary interiors when a physical environment helps the concept.",
            "The mood should feel motivating, clear, and useful:",
            "the viewer should think, 'I understand what this teaches, and I want to start.'",
            "Use a strong focal point, readable composition, honest documentary-style realism,",
            "and polished contemporary editorial quality. Avoid generic stock-photo scenery,",
            "vague landscapes, random laptops, decorative gradients, and unrelated symbolic imagery.",
            "Strictly avoid futuristic, sci-fi, cyberpunk, neon, holographic, augmented-reality,",
            "floating transparent screens, glowing network lines, robots, speculative devices,",
            "unreal architecture, or any near-future visual language.",
            "Do not render any readable text, logos, product marks, UI screenshots, or watermarks.",
            "",
            f"Training title: {title.strip()}",
            f"Training description: {normalized_description}",
        ]
    )


def generate_and_upload_training_cover(training_id: str, prompt: str) -> str:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise ExternalServiceError("GEMINI_API_KEY is not configured")

    with tempfile.TemporaryDirectory(prefix="training-cover-") as tmp_dir:
        output_path = os.path.join(tmp_dir, f"{training_id}.png")
        generate_gemini_cover_image(prompt=prompt, output_path=output_path)

        try:
            with open(output_path, "rb") as image_file:
                image_bytes = image_file.read()
        except Exception as exc:
            raise InfraError("Failed to read generated training cover image") from exc

    storage_path = f"training-covers/{training_id}.png"
    return build_storage_repository().upload_public_asset(
        bucket_name=BUCKET_NAME,
        storage_path=storage_path,
        content=image_bytes,
        content_type="image/png",
    )


def generate_gemini_cover_image(*, prompt: str, output_path: str) -> None:
    settings = get_settings()
    image_size = settings.training_cover_image_size.strip().upper() or "1K"
    if image_size not in {"1K", "2K", "4K"}:
        image_size = "1K"

    client = genai.Client(api_key=settings.gemini_api_key)
    config = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(aspect_ratio="16:9", image_size=image_size),
    )

    try:
        response = client.models.generate_content(
            model=settings.training_cover_image_model,
            contents=[prompt],
            config=config,
        )
    except Exception as exc:
        logger.exception("Gemini training cover generation failed for %s", output_path)
        raise ExternalServiceError("Gemini failed to generate training cover image") from exc

    for part in getattr(response, "parts", None) or []:
        if getattr(part, "inline_data", None) is None:
            continue
        image = part.as_image()
        image.save(output_path)
        return

    raise ExternalServiceError("Gemini returned no training cover image")

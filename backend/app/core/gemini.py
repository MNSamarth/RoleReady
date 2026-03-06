import logging
from typing import Optional

from google import genai

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_settings = get_settings()

if not _settings.gemini_api_key:
    logger.warning("GEMINI_API_KEY not found in environment variables.")

# Lazy-initialized client (avoids crash at import time when key is missing)
_client: genai.Client | None = None

def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not _settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        _client = genai.Client(api_key=_settings.gemini_api_key)
    return _client

# Configuration
# Using the stable model from the new SDK documentation or standard list
MODEL_NAME = "gemini-2.0-flash"

def generate_content_or_raise(
    prompt: str,
    *,
    model: str = MODEL_NAME,
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
    system_instruction: Optional[str] = None,
) -> str:
    """Generate text with Gemini and raise on empty/error response."""
    config_kwargs = {}
    if temperature is not None:
        config_kwargs["temperature"] = temperature
    if max_output_tokens is not None:
        config_kwargs["max_output_tokens"] = max_output_tokens
    if system_instruction is not None:
        config_kwargs["system_instruction"] = system_instruction

    config = (
        genai.types.GenerateContentConfig(**config_kwargs)
        if config_kwargs
        else None
    )
    response = _get_client().models.generate_content(
        model=model,
        contents=prompt,
        config=config,
    )
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError(f"Gemini returned empty content for model {model}")
    return text

def generate_content(prompt: str) -> str:
    """
    Generates content using the google-genai SDK.
    """
    try:
        return generate_content_or_raise(prompt)
    except Exception as e:
        logger.error("Error generating content with Gemini (%s): %s", MODEL_NAME, e)
        return ""

def embed_text_or_raise(
    text: str,
    *,
    model: str,
    output_dimensionality: Optional[int] = None,
    task_type: Optional[str] = None,
) -> list[float]:
    """Embed text with Gemini and raise when embedding is unavailable."""
    if not text.strip():
        raise RuntimeError("Text for embedding is empty")
    if not model:
        raise RuntimeError("Embedding model is not configured")

    config_kwargs = {}
    if task_type is not None:
        config_kwargs["task_type"] = task_type
    if output_dimensionality is not None:
        config_kwargs["output_dimensionality"] = output_dimensionality
    config = (
        genai.types.EmbedContentConfig(**config_kwargs)
        if config_kwargs
        else None
    )

    response = _get_client().models.embed_content(
        model=model,
        contents=text,
        config=config,
    )
    embeddings = response.embeddings or []
    if not embeddings:
        raise RuntimeError(f"Gemini returned no embeddings for model {model}")

    values = embeddings[0].values or []
    if not values:
        raise RuntimeError(f"Gemini returned empty embedding vector for model {model}")
    return [float(v) for v in values]

def count_tokens(prompt: str) -> int:
    """
    Counts the number of tokens in the prompt.
    """
    try:
        response = _get_client().models.count_tokens(
            model=MODEL_NAME,
            contents=prompt
        )
        return response.total_tokens
    except Exception as e:
        logger.error("Error counting tokens: %s", e)
        return 0

def generate_image(prompt: str, output_file: str) -> str:
    """
    Generates an image using Imagen 3 and saves it to the output file.
    """
    IMAGE_MODEL = "imagen-4.0-generate-001"
    try:
        response = _get_client().models.generate_images(
            model=IMAGE_MODEL,
            prompt=prompt,
            config=genai.types.GenerateImagesConfig(
                number_of_images=1,
            )
        )
        if response.generated_images:
            image = response.generated_images[0]
            with open(output_file, "wb") as f:
                f.write(image.image.image_bytes)
            return output_file
        return ""
    except Exception as e:
        logger.error("Error generating image: %s", e)
        return ""

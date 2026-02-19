import logging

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

def generate_content(prompt: str) -> str:
    """
    Generates content using the google-genai SDK.
    """
    try:
        response = _get_client().models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )
        return response.text
    except Exception as e:
        logger.error("Error generating content with Gemini (%s): %s", MODEL_NAME, e)
        return ""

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

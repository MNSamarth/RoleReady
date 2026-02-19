from google import genai
import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    print("Warning: GEMINI_API_KEY not found in environment variables.")

# Lazy-initialized client (avoids crash at import time when key is missing)
_client: genai.Client | None = None

def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set")
        _client = genai.Client(api_key=GEMINI_API_KEY)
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
        print(f"Error generating content with Gemini ({MODEL_NAME}): {e}")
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
        print(f"Error counting tokens: {e}")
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
        print(f"Error generating image: {e}")
        return ""

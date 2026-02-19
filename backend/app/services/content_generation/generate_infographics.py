import logging
import os
import sys
from typing import List, Optional, Dict, Any

from app.core.supabase import get_service_role_client
from app.core.gemini import generate_content, count_tokens, generate_image

logger = logging.getLogger(__name__)

MAX_CHARS = 30000
OUTPUT_DIR = "static/infographics"
BUCKET_NAME = "RoleReady"

def fetch_project_embeddings(project_id: str) -> List[str]:
    """
    Fetches all embeddings for a given project ID from Supabase.
    """
    supabase = get_service_role_client()
    try:
        response = supabase.schema("RoleReady").table("embedding").select("content").eq("project_id", project_id).execute()
        return [item['content'] for item in response.data if item.get('content')]
    except Exception as e:
        logger.error("Error fetching embeddings: %s", e)
        return []

def generate_infographic(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Generates an infographic (text outline + image) for a given project.
    Returns a dictionary containing the generated text and the image URL.
    """
    logger.info("Fetching data for project: %s", project_id)
    contents = fetch_project_embeddings(project_id)
    logger.info("fetch_project_embeddings returned %d items for project %s", len(contents), project_id)

    if not contents:
        logger.warning("No content found for project %s.", project_id)
        return None

    logger.info("Found %d chunks of content. Preparing prompt...", len(contents))
    
    full_text = "\n\n".join(contents)
    
    if len(full_text) > MAX_CHARS:
        logger.debug("Content length %d exceeds limit. Truncating to %d chars.", len(full_text), MAX_CHARS)
        full_text = full_text[:MAX_CHARS] + "...(truncated)"
    
    prompt_text = f"""
    You are an expert technical content strategist.
    Analyze the following project documentation and generate a structured outline for a technical infographic.
    The goal is to clearly explain what the project is, what it does, and its technical architecture.

    Project Content:
    {full_text}

    Please provide the output in the following format:

    # [Project Name] - Technical Overview

    ## 1. What is it? (Project Overview)
    [Brief, high-level description of the project's purpose and problem it solves.]

    ## 2. Key Features & Functionality
    - [Feature 1]: [Description]
    - [Feature 2]: [Description]
    - [Feature 3]: [Description]

    ## 3. Technical Architecture & Stack
    - [Component/Layer]: [Technology used]
    - [Data Flow]: [Brief description of how data moves]
    - [Key Tech]: [List major languages/frameworks found]

    ## 4. Why it matters? (Impact/Summary)
    [Concise summary of benefits]

    Make the content suitable for a technical audience but visually structured for an infographic.
    """
    
    # Optional: Log token count for debugging
    # tokens = count_tokens(prompt_text)
    # print(f"Input Token Count: {tokens}")

    logger.info("Calling Gemini API for Text Outline...")
    text_result = generate_content(prompt_text)

    if not text_result:
        logger.error("Failed to generate text outline.")
        return {"text": None, "error": "ai_generation_failed"}

    logger.info("Successfully generated text outline.")

    # 2. Generate Image
    logger.info("Generating visual prompt for image generation...")
    prompt_visual = f"""
    Create a detailed visual prompt for an AI image generator (like Imagen) to create a high-quality, professional technical infographic image.
    
    **Visual Style**: 
    - Clean, modern, and tech-focused (e.g., blueprints, isometric diagrams, glassmorphism).
    - Use a layout that distinctly separates "What it is", "Features", and "Architecture".
    - visual representations for the architecture (databases, servers, code blocks connection lines).
    
    **Content to Visualize**:
    {text_result}
    
    Output ONLY the detailed prompt text for the image generator.
    """
    
    visual_prompt = generate_content(prompt_visual)
    
    if not visual_prompt:
        logger.warning("Failed to generate specific visual prompt. Using fallback.")
        visual_prompt = (
            "A high-quality, professional technical infographic image titled 'Project Architecture'. "
            "Visual style: Modern, clean, blueprint or glassmorphism style. "
            "Content: Sections for 'Overview', 'Features', and 'Tech Stack'. "
            "Use charts, icons, and connection lines to represent data flow and technical components. "
            "Blue and teal color palette."
        )

    logger.debug("Visual Prompt: %s...", visual_prompt[:100])

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, f"{project_id}.png")
    
    logger.info("Calling Imagen API to generate image at %s...", output_path)
    image_path = generate_image(visual_prompt, output_path)
    
    if not image_path:
         logger.error("Failed to generate infographic image.")
         return {
            "text": text_result,
            "image_url": None
        }

    logger.info("Successfully generated infographic image: %s", image_path)
        
    # Upload to Supabase Storage
    logger.info("Uploading to Supabase Storage...")
    supabase = get_service_role_client()
    try:
        with open(image_path, 'rb') as f:
            file_content = f.read()
        
        storage_path = f"infographics/{project_id}.png"
        
        supabase.storage.from_(BUCKET_NAME).upload(
            file=file_content,
            path=storage_path,
            file_options={"content-type": "image/png", "upsert": "true"}
        )
        
        logger.info("Successfully uploaded to Supabase Storage: %s", storage_path)

        public_url = supabase.storage.from_(BUCKET_NAME).get_public_url(storage_path)
        logger.info("Public URL: %s", public_url)
        
        return {
            "text": text_result,
            "image_url": public_url
        }
        
    except Exception as e:
        logger.error("Error uploading to Supabase: %s", e)
        return {
            "text": text_result,
            "image_url": None,
            "error": str(e)
        }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.services.content_generation.generate_infographics <project_id>")
        sys.exit(1)
    
    project_id = sys.argv[1]
    infographic = generate_infographic(project_id)
    
    if infographic:
        print("\n--- Generated Infographic Outline ---\n")
        print(infographic.get("text", "No text generated"))
        print(f"\nImage URL: {infographic.get('image_url', 'No image generated')}")
        print("\n-------------------------------------\n")
    else:
        print("Failed to generate infographic.")

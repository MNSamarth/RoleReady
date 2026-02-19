from app.core.supabase import get_service_role_client
from app.core.gemini import generate_content, count_tokens, generate_image
import os
import sys
from typing import List, Optional, Dict, Any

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
        print(f"Error fetching embeddings: {e}")
        return []

def generate_infographic(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Generates an infographic (text outline + image) for a given project.
    Returns a dictionary containing the generated text and the image URL.
    """
    print(f"Fetching data for project: {project_id}...")
    contents = fetch_project_embeddings(project_id)
    print(f"fetch_project_embeddings returned {len(contents)} items for project {project_id}")

    if not contents:
        print(f"No content found for project {project_id}.")
        return None

    print(f"Found {len(contents)} chunks of content. Preparing prompt...")
    
    full_text = "\n\n".join(contents)
    
    if len(full_text) > MAX_CHARS:
        print(f"Content length {len(full_text)} exceeds limit. Truncating to {MAX_CHARS} chars.")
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

    print("Calling Gemini API for Text Outline...")
    text_result = generate_content(prompt_text)

    if not text_result:
        print("Failed to generate text outline.")
        return {"text": None, "error": "ai_generation_failed"}

    print("Successfully generated text outline.")

    # 2. Generate Image
    print("Generating visual prompt for image generation...")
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
        print("Failed to generate specific visual prompt. Using fallback.")
        visual_prompt = (
            "A high-quality, professional technical infographic image titled 'Project Architecture'. "
            "Visual style: Modern, clean, blueprint or glassmorphism style. "
            "Content: Sections for 'Overview', 'Features', and 'Tech Stack'. "
            "Use charts, icons, and connection lines to represent data flow and technical components. "
            "Blue and teal color palette."
        )

    print(f"Visual Prompt: {visual_prompt[:100]}...")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, f"{project_id}.png")
    
    print(f"Calling Imagen API to generate image at {output_path}...")
    image_path = generate_image(visual_prompt, output_path)
    
    if not image_path:
         print("Failed to generate infographic image.")
         return {
            "text": text_result,
            "image_url": None
        }

    print(f"Successfully generated infographic image: {image_path}")
        
    # Upload to Supabase Storage
    print("Uploading to Supabase Storage...")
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
        
        print(f"Successfully uploaded to Supabase Storage: {storage_path}")
        
        public_url = supabase.storage.from_(BUCKET_NAME).get_public_url(storage_path)
        print(f"Public URL: {public_url}")
        
        return {
            "text": text_result,
            "image_url": public_url
        }
        
    except Exception as e:
        print(f"Error uploading to Supabase: {e}")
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

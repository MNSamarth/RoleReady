from typing import List, Dict, Any, Optional
import requests
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.supabase import get_service_role_client

# Ollama configuration
OLLAMA_MODEL = "llama3:latest"  # You can change this to any model your friend has installed
OLLAMA_BASE_URL = "http://localhost:11434"  # Default Ollama URL

def fetch_embeddings_from_db(project_id: str) -> List[Dict[str, Any]]:
    """
    Fetch ALL embeddings for a specific project from Supabase.
    
    Args:
        project_id: Project ID to filter embeddings (required)
    
    Returns:
        List of all embedding records for the project
    """
    supabase = get_service_role_client()
    
    query = supabase.schema("RoleReady").table("embedding").select("*").eq("project_id", project_id)
    
    try:
        response = query.execute()
        return response.data if response.data else []
    except Exception as e:
        print(f"Error fetching embeddings: {e}")
        return []

def extract_text_from_embeddings(embeddings: List[Dict[str, Any]]) -> str:
    """
    Extract text content from embeddings metadata.
    
    Args:
        embeddings: List of embedding records
    
    Returns:
        Combined text from all embeddings
    """
    texts = []
    
    for emb in embeddings:
        metadata = emb.get("metadata", {})
        
        # Try to extract text from various metadata fields
        excerpt = metadata.get("excerpt", "")
        content = metadata.get("content", "")
        
        text = excerpt or content
        if text:
            texts.append(text)
    
    return "\n\n".join(texts)

def generate_summary_with_ollama(text: str, project_id: str) -> str:
    """
    Generate an overall project summary using Ollama.
    
    Args:
        text: Combined text from all project embeddings
        project_id: The project ID being summarized
    
    Returns:
        Generated project summary
    """
    if not text.strip():
        return "No text available to summarize."
    
    prompt = f"""Please provide a comprehensive overall summary of this entire project. Analyze all the information provided and create a cohesive summary that captures:
- The main purpose and goals of the project
- Key features and functionalities
- Technologies and approaches used
- Important insights and takeaways

Project Content:
{text}

Overall Project Summary:"""
    
    try:
        # Call Ollama API directly
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False
            },
            timeout=300  # 5 minutes for large projects
        )
        response.raise_for_status()
        result = response.json()
        return result.get("response", "No response generated.")
    except requests.exceptions.ConnectionError:
        return "Error: Cannot connect to Ollama. Make sure Ollama is running at http://localhost:11434"
    except requests.exceptions.Timeout:
        return "Error: Ollama request timed out after 5 minutes. The project may be too large."
    except Exception as e:
        return f"Error generating summary: {str(e)}"

def save_summary_to_db(project_id: str, summary: str) -> bool:
    """
    Save or update project summary in the database.
    
    Args:
        project_id: Project ID
        summary: Generated summary text
    
    Returns:
        True if successful, False otherwise
    """
    supabase = get_service_role_client()
    
    try:
        # Check if summary already exists
        existing = supabase.schema("RoleReady").table("project_summary").select("*").eq("project_id", project_id).execute()
        
        if existing.data:
            # Update existing summary
            data = {
                "content": summary,
                "status": True if summary else False,
                "updated_at": datetime.utcnow().isoformat()
            }
            response = supabase.schema("RoleReady").table("project_summary").update(data).eq("project_id", project_id).execute()
        else:
            # Insert new summary (created_at and updated_at will use DEFAULT values)
            data = {
                "project_id": project_id,
                "content": summary,
                "status": True if summary else False
            }
            response = supabase.schema("RoleReady").table("project_summary").insert(data).execute()
        
        print(f"Successfully saved summary to database for project_id: {project_id}")
        return True
    except Exception as e:
        print(f"Error saving summary to database: {e}")
        import traceback
        traceback.print_exc()
        return False

def get_summary_from_db(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve an existing summary from the database for a given project.

    Returns:
        Summary dict if found, None otherwise
    """
    supabase = get_service_role_client()
    try:
        resp = (
            supabase.schema("RoleReady")
            .table("project_summary")
            .select("*")
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"Error retrieving summary: {e}")
        return None


def summarize_embeddings(project_id: str) -> Dict[str, Any]:
    """
    Generate overall project summary for ALL embeddings of a specific project and save to database.
    
    Args:
        project_id: Project ID to summarize (required)
    
    Returns:
        Dictionary containing overall project summary and metadata
    """
    # Fetch ALL embeddings for this project from database
    embeddings = fetch_embeddings_from_db(project_id)
    
    if not embeddings:
        raise ValueError(f"No embeddings found for project_id: {project_id}")
    
    # Extract text from all project embeddings
    text = extract_text_from_embeddings(embeddings)
    
    # Generate overall project summary
    summary = generate_summary_with_ollama(text, project_id)
    
    # Save summary to database
    save_success = save_summary_to_db(project_id, summary)
    
    return {
        "summary": summary,
        "embeddings_count": len(embeddings),
        "project_id": project_id,
        "saved_to_db": save_success
    }


# FastAPI Router
router = APIRouter()

class SummarizeRequest(BaseModel):
    project_id: str

@router.post("/generate")
async def generate_summary(request: SummarizeRequest):
    """
    Generate a summary for all embeddings of a project and save to database.
    """
    try:
        result = summarize_embeddings(request.project_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

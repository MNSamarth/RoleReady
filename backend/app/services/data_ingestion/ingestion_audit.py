"""
Audit and tracking utilities for data ingestion pipeline.
"""
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from app.core.supabase import get_supabase_client

def create_ingestion_run(
    project_id: str,
    run_type: str,
    metadata: Optional[Dict[str, Any]] = None
) -> str:
    """
    Create a new ingestion run record.
    
    Args:
        project_id: UUID of the project
        run_type: Type of ingestion ('jira', 'confluence', 'github', 'documents')
        metadata: Optional metadata dict
    
    Returns:
        UUID of the created ingestion run
    """
    supabase = get_supabase_client()
    
    run_data = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "run_type": run_type,
        "status": "running",
        "started_at": datetime.utcnow().isoformat(),
        "total_documents": 0,
        "successful_documents": 0,
        "failed_documents": 0,
        "total_chunks": 0,
        "metadata": metadata or {}
    }
    
    response = supabase.schema("RoleReady").table("ingestion_runs").insert(run_data).execute()
    return run_data["id"]

def update_ingestion_run(
    run_id: str,
    status: Optional[str] = None,
    total_documents: Optional[int] = None,
    successful_documents: Optional[int] = None,
    failed_documents: Optional[int] = None,
    total_chunks: Optional[int] = None,
    error_message: Optional[str] = None,
    completed_at: Optional[datetime] = None
):
    """Update an ingestion run with new information."""
    supabase = get_supabase_client()
    
    update_data = {}
    if status:
        update_data["status"] = status
    if total_documents is not None:
        update_data["total_documents"] = total_documents
    if successful_documents is not None:
        update_data["successful_documents"] = successful_documents
    if failed_documents is not None:
        update_data["failed_documents"] = failed_documents
    if total_chunks is not None:
        update_data["total_chunks"] = total_chunks
    if error_message:
        update_data["error_message"] = error_message
    if completed_at:
        update_data["completed_at"] = completed_at.isoformat()
    
    if update_data:
        supabase.schema("RoleReady").table("ingestion_runs").update(update_data).eq("id", run_id).execute()

def create_file_status(
    run_id: str,
    file_name: str,
    source_type: str,
    source_url: Optional[str] = None,
    document_id: Optional[str] = None
) -> str:
    """
    Create a file status record for tracking individual document processing.
    
    Returns:
        UUID of the created file status record
    """
    supabase = get_supabase_client()
    
    file_data = {
        "id": str(uuid.uuid4()),
        "ingestion_run_id": run_id,
        "document_id": document_id,
        "file_name": file_name,
        "source_url": source_url,
        "source_type": source_type,
        "status": "pending",
        "chunks_created": 0
    }
    
    response = supabase.schema("RoleReady").table("ingestion_file_status").insert(file_data).execute()
    return file_data["id"]

def update_file_status(
    file_status_id: str,
    status: Optional[str] = None,
    chunks_created: Optional[int] = None,
    error_message: Optional[str] = None
):
    """Update a file status record."""
    supabase = get_supabase_client()
    
    update_data = {"updated_at": datetime.utcnow().isoformat()}
    if status:
        update_data["status"] = status
    if chunks_created is not None:
        update_data["chunks_created"] = chunks_created
    if error_message:
        update_data["error_message"] = error_message
    
    supabase.schema("RoleReady").table("ingestion_file_status").update(update_data).eq("id", file_status_id).execute()

def complete_ingestion_run(run_id: str, success: bool = True, error_message: Optional[str] = None):
    """Mark an ingestion run as completed."""
    status = "completed" if success else "failed"
    update_ingestion_run(
        run_id=run_id,
        status=status,
        error_message=error_message,
        completed_at=datetime.utcnow()
    )
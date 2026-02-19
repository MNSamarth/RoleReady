from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from datetime import datetime

JobType = str  # 'github_ingestion' | 'document_ingestion' | 'infographic_generation'
JobStatus = str  # 'pending' | 'running' | 'completed' | 'failed'


class Job(BaseModel):
    id: UUID
    project_id: UUID
    user_id: UUID
    job_type: JobType
    status: JobStatus
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

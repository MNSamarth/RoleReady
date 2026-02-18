from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from datetime import datetime

class ProjectInfographic(BaseModel):
    id: Optional[UUID] = None
    project_id: UUID
    image_url: Optional[str] = None
    is_processed:   Optional[bool] = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

from uuid import UUID
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field

class Embedding(BaseModel):
    id: UUID
    vectors: List[float]
    chunk_index: int
    metadata: Dict[str, Any]
    project_id: Optional[UUID] = None
    document_id: Optional[UUID] = None
    source: str # Literal['github', 'jira', 'confluence', 'uploads']
    content: str

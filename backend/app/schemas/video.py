from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.tts import TTS_FORMAT, TTS_MODEL, TTS_VOICE


class VideoGenerateRequest(BaseModel):
    project_id: UUID
    prompt: str = Field(..., min_length=1, max_length=2000)
    max_docs: int = Field(default=6, ge=1, le=20)
    require_context: bool = True
    max_slides: int = Field(default=10, ge=3, le=24)
    voice: TTS_VOICE = "alloy"
    model: TTS_MODEL = "tts-1"
    format: TTS_FORMAT = "mp3"


class ProjectVideoResponse(BaseModel):
    id: str
    project_id: str
    video_url: Optional[str]
    prompt: str
    retrieved_count: int = Field(default=0, ge=0)
    slide_count: int = Field(default=0, ge=0)
    warning: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_processed: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class VideoGenerationResponse(BaseModel):
    video_url: str
    retrieved_count: int = Field(default=0, ge=0)
    slide_count: int = Field(default=0, ge=0)
    warning: Optional[str] = None

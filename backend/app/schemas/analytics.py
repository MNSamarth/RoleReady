"""Schemas for manager analytics."""

from typing import Optional

from pydantic import BaseModel, Field


class TrainingAnalytics(BaseModel):
    training_id: str
    title: str
    total_assigned: int
    total_started: int
    total_completed: int
    average_progress_pct: int
    average_completion_days: Optional[float]


class LessonAnalytics(BaseModel):
    lesson_id: str
    title: str
    total_started: int
    total_completed: int
    completion_rate_pct: int
    average_score: Optional[float]
    drop_off_count: int


class LearnerAnalytics(BaseModel):
    user_id: str
    display_name: Optional[str]
    avatar_url: Optional[str]
    total_xp: int
    level: int
    streak_days: int
    trainings_completed: int
    lessons_completed: int
    quiz_accuracy_pct: int


class BottleneckAnalysis(BaseModel):
    lesson_id: str
    lesson_title: str
    drop_off_rate_pct: int
    average_attempts: float
    average_completion_seconds: Optional[float]


class ManagerDashboardResponse(BaseModel):
    organization_id: str
    total_learners: int
    active_learners_7d: int
    total_trainings: int
    average_completion_pct: int
    top_performers: list[LearnerAnalytics] = Field(default_factory=list)
    training_stats: list[TrainingAnalytics] = Field(default_factory=list)
    bottlenecks: list[BottleneckAnalysis] = Field(default_factory=list)

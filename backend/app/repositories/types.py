from __future__ import annotations

from typing import Any, TypedDict


class ProjectRow(TypedDict, total=False):
    id: str
    title: str
    description: str
    organization_id: str
    github_link: str | None
    jira_link: str | None
    confluence_link: str | None
    status: str
    created_at: str
    updated_at: str


class DocumentRow(TypedDict, total=False):
    id: str
    project_id: str
    filename: str
    content: str
    chunk_index: int
    metadata: dict[str, Any]
    processed: bool
    created_at: str
    updated_at: str


class TrainingRow(TypedDict, total=False):
    id: str
    project_id: str
    title: str
    description: str | None
    status: str
    created_by: str
    created_at: str
    updated_at: str


class TrainingModuleRow(TypedDict, total=False):
    id: str
    training_id: str
    title: str
    description: str | None
    module_type: str
    sort_order: int
    content_url: str | None
    content_body: str | None
    is_required: bool
    estimated_duration_minutes: int | None
    created_at: str
    updated_at: str


class TrainingAssignmentRow(TypedDict, total=False):
    id: str
    training_id: str
    user_id: str
    assigned_by: str
    status: str
    due_date: str | None
    started_at: str | None
    completed_at: str | None
    created_at: str
    updated_at: str
    progress_pct: int
    display_name: str | None
    avatar_url: str | None


class ModuleProgressRow(TypedDict, total=False):
    id: str
    assignment_id: str
    module_id: str
    status: str
    progress_pct: int
    last_position_seconds: int | None
    score: int | None
    max_score: int | None
    attempts: int
    started_at: str | None
    completed_at: str | None
    updated_at: str


class ProfileRow(TypedDict, total=False):
    id: str
    display_name: str | None
    avatar_url: str | None

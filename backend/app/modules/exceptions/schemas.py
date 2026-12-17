"""Exception lifecycle request/response schemas (spec §9)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.exceptions.models import ResolutionCategory
from app.modules.reconciliation.schemas import ExceptionOut


class ExceptionDetailOut(ExceptionOut):
    resolution: "ResolutionOut | None" = None


class TransitionRequest(BaseModel):
    """Non-terminal transitions only — resolution has its own endpoint."""

    to_status: Literal["investigating", "escalated"]
    reason: str | None = Field(default=None, max_length=500)


class AssignRequest(BaseModel):
    user_id: uuid.UUID


class NoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exception_id: uuid.UUID
    author_user_id: uuid.UUID | None
    body: str
    created_at: datetime


class ResolveRequest(BaseModel):
    outcome: Literal["resolved", "accepted"]
    category: ResolutionCategory
    explanation: str = Field(min_length=1, max_length=2000)
    supporting_notes: str | None = Field(default=None, max_length=2000)
    external_reference: str | None = Field(default=None, max_length=200)
    evidence: dict[str, Any] | None = None


class ResolutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exception_id: uuid.UUID
    category: str
    outcome: str
    explanation: str
    supporting_notes: str | None
    external_reference: str | None
    evidence: dict[str, Any] | None
    resolved_by: uuid.UUID | None
    resolved_at: datetime
    created_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    from_status: str | None
    to_status: str | None
    actor_user_id: uuid.UUID | None
    detail: str | None
    created_at: datetime

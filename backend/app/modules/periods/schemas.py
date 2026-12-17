"""Period request/response schemas (spec §13, §15)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PeriodCreate(BaseModel):
    period_name: str = Field(min_length=1, max_length=200)
    starts_at: datetime
    ends_at: datetime


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    period_name: str
    starts_at: datetime
    ends_at: datetime
    status: str
    close_summary: dict[str, Any] | None
    closed_by: uuid.UUID | None
    closed_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime


class ReviewRequest(BaseModel):
    """Move a period into review_pending — the 'close review has begun' mark."""

    to_status: Literal["review_pending"]
    reason: str | None = Field(default=None, max_length=1000)


class CloseRequest(BaseModel):
    """Close a period. Outstanding exceptions require an explicit accept."""

    accept_outstanding_reason: str | None = Field(
        default=None, max_length=1000
    )


class ReopenRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class PeriodEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    user_id: uuid.UUID | None
    reason: str | None
    event_metadata: dict[str, Any] | None
    created_at: datetime

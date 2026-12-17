"""Reconciliation run request/response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RunCreate(BaseModel):
    internal_import_id: uuid.UUID
    provider_import_id: uuid.UUID


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    status: str
    organization_id: uuid.UUID
    internal_import_id: uuid.UUID
    provider_import_id: uuid.UUID
    provider_id: uuid.UUID | None
    normalization_version: str
    matching_rules_version: str
    fee_rules_version: str | None
    engine_version: str
    total_internal_records: int
    total_provider_records: int
    matched_records: int
    exception_records: int
    last_error: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime


class RunCreateResponse(BaseModel):
    run: RunOut
    deduplicated: bool = False


class MatchItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transaction_id: uuid.UUID
    record_role: str


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    match_type: str
    outcome: str
    matching_rule: str
    rule_version: str
    evidence: dict[str, Any]
    items: list[MatchItemOut] = Field(default_factory=list)
    created_at: datetime


class ExceptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    reconciliation_run_id: uuid.UUID
    exception_type: str
    status: str
    severity: str
    internal_transaction_id: uuid.UUID | None
    provider_transaction_id: uuid.UUID | None
    expected_amount_minor: int | None
    observed_amount_minor: int | None
    currency: str | None
    evidence: dict[str, Any] | None
    assigned_to: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class RunSummaryOut(BaseModel):
    run_id: uuid.UUID
    status: str
    total_internal_records: int
    total_provider_records: int
    matched_records: int
    exception_records: int
    unmatched_internal: int
    unmatched_provider: int
    outcomes: dict[str, int]
    exceptions_by_type: dict[str, int]

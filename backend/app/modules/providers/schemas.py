"""Provider request/response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ColumnMapping(BaseModel):
    """Canonical field -> source column name for provider files."""

    reference: str
    amount: str
    currency: str
    transaction_date: str
    status: str
    settlement_date: str | None = None
    fee: str | None = None
    gross_amount: str | None = None
    net_amount: str | None = None
    provider_reference: str | None = None
    settlement_batch_reference: str | None = None


class MappingConfiguration(BaseModel):
    columns: ColumnMapping
    status_map: dict[str, str] = Field(default_factory=dict)
    reference_transforms: list[dict[str, Any]] = Field(default_factory=list)


class FeeConfiguration(BaseModel):
    """Declarative fee rule (spec §7). Evaluated by the engine in Phase 4."""

    type: str = Field(pattern="^(fixed|percentage|fixed_plus_percentage)$")
    fixed_minor: int | None = Field(default=None, ge=0)
    percentage: str | None = None  # decimal string, e.g. "1.5" = 1.5%
    min_fee_minor: int | None = Field(default=None, ge=0)
    max_fee_minor: int | None = Field(default=None, ge=0)
    rounding: str = Field(default="half_even", pattern="^(half_even|down|up)$")
    transaction_types: list[str] | None = None


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    provider_code: str = Field(min_length=1, max_length=64, pattern="^[a-z0-9_-]+$")
    configuration: dict[str, Any] | None = None


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    configuration: dict[str, Any] | None = None


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    provider_code: str
    configuration: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class RuleVersionCreate(BaseModel):
    mapping_configuration: MappingConfiguration
    fee_configuration: FeeConfiguration | None = None
    effective_from: datetime
    effective_until: datetime | None = None


class RuleVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_id: uuid.UUID
    version: int
    mapping_configuration: dict[str, Any]
    fee_configuration: dict[str, Any] | None
    effective_from: datetime
    effective_until: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime

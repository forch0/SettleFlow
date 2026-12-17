"""Import request/response schemas."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.modules.imports.models import ImportStatus, ImportType


class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    import_type: str
    status: str
    organization_id: uuid.UUID
    provider_id: uuid.UUID | None
    original_filename: str
    file_hash: str
    file_size_bytes: int
    total_records: int
    accepted_records: int
    rejected_records: int
    duplicate_records: int
    row_limit_hit: bool
    last_error: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    completed_at: datetime | None


class ImportErrorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    row_number: int
    error_code: str
    error_message: str
    original_data: dict[str, Any] | None
    created_at: datetime


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    external_reference: str
    normalized_reference: str
    amount_minor: int
    currency: str
    fee_amount_minor: int | None
    net_amount_minor: int | None
    transaction_status: str
    transaction_date: datetime
    settlement_date: datetime | None
    settlement_state: str
    provider_reference: str | None
    settlement_batch_reference: str | None
    is_duplicate: bool
    duplicate_of_id: uuid.UUID | None
    row_number: int
    created_at: datetime


class UploadResponse(BaseModel):
    import_: ImportOut = Field(serialization_alias="import")
    deduplicated: bool = False


__all__ = [
    "ImportErrorOut",
    "ImportOut",
    "ImportStatus",
    "ImportType",
    "TransactionOut",
    "UploadResponse",
]

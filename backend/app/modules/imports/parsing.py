"""Row iteration and field-level validation for CSV and XLSX files.

Yields ``(row_number, raw_row)`` pairs; raw rows are dicts keyed by the file's
header values. Provider imports are first mapped through the provider's
``mapping_configuration`` so downstream validation sees canonical fields.
"""

import csv
import io
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any, BinaryIO

from app.modules.transactions.models import TRANSACTION_STATUSES
from app.shared.currencies import normalize_currency
from app.shared.dates import parse_timestamp
from app.shared.money import parse_amount_minor
from app.shared.normalization import normalize_reference

# Canonical fields the pipeline understands. Every canonical field maps to a
# source column — for internal files the column names ARE the canonical
# names; for provider files they come from the mapping configuration.
CANONICAL_FIELDS = (
    "reference",
    "amount",
    "currency",
    "transaction_date",
    "settlement_date",
    "status",
    "fee",
    "gross_amount",
    "net_amount",
    "provider_reference",
    "settlement_batch_reference",
)

REQUIRED_FIELDS = ("reference", "amount", "currency", "transaction_date", "status")

MAX_STORED_ROW_ERRORS = 1_000


@dataclass
class ParsedRow:
    row_number: int
    external_reference: str
    normalized_reference: str
    amount_minor: int
    currency: str
    transaction_status: str
    transaction_date: datetime
    settlement_date: datetime | None
    gross_amount_minor: int | None
    fee_amount_minor: int | None
    net_amount_minor: int | None
    provider_reference: str | None
    settlement_batch_reference: str | None
    original_data: dict


@dataclass
class RowError:
    row_number: int
    error_code: str
    error_message: str
    original_data: dict


@dataclass
class ParseResult:
    parsed: ParsedRow | None = None
    error: RowError | None = None


def iter_csv_rows(stream: BinaryIO) -> Iterator[tuple[int, dict[str, str | None]]]:
    """Yield ``(row_number, row_dict)`` for each data row of a CSV stream."""
    text_stream = io.TextIOWrapper(stream, encoding="utf-8-sig", errors="replace")
    reader = csv.DictReader(text_stream)
    if reader.fieldnames is None:
        return
    reader.fieldnames = [str(h).strip() for h in reader.fieldnames]
    for index, row in enumerate(reader, start=2):  # row 1 = headers
        yield index, {str(k): v for k, v in row.items() if k is not None}


def iter_xlsx_rows(stream: BinaryIO) -> Iterator[tuple[int, dict[str, str | None]]]:
    """Yield ``(row_number, row_dict)`` for each data row of an XLSX stream."""
    from openpyxl import load_workbook

    workbook = load_workbook(filename=stream, read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    try:
        header = next(rows)
    except StopIteration:
        workbook.close()
        return
    headers = [str(h).strip() if h is not None else "" for h in header]
    for index, values in enumerate(rows, start=2):
        row = {
            headers[i]: (None if v is None else str(v))
            for i, v in enumerate(values)
            if i < len(headers) and headers[i]
        }
        if any(v not in (None, "") for v in row.values()):
            yield index, row
    workbook.close()


def apply_column_mapping(
    row: dict[str, str | None], mapping: dict[str, str]
) -> dict[str, str | None]:
    """Translate provider column names to canonical field names."""
    return {field: row.get(column) for field, column in mapping.items()}


def _field_error(
    row_number: int, code: str, message: str, raw: dict
) -> ParseResult:
    return ParseResult(error=RowError(row_number, code, message, raw))


def _parse_status(text: str) -> str:
    status = text.lower()
    if status not in TRANSACTION_STATUSES:
        raise ValueError(f"Unknown transaction status {status!r}")
    return status


@dataclass(frozen=True)
class _FieldSpec:
    """How to validate one canonical field.

    ``parse`` receives the stripped text and the values parsed so far, so
    amount fields can read the already-normalized ``currency``.
    """

    name: str
    required: bool
    code: str
    parse: Callable[[str, dict[str, Any]], Any]


_FIELD_SPECS: tuple[_FieldSpec, ...] = (
    _FieldSpec("reference", True, "INVALID_REFERENCE", lambda t, _v: t),
    _FieldSpec("currency", True, "INVALID_CURRENCY", lambda t, _v: normalize_currency(t)),
    _FieldSpec(
        "amount",
        True,
        "INVALID_AMOUNT",
        lambda t, v: parse_amount_minor(t, v["currency"]),
    ),
    _FieldSpec(
        "transaction_date",
        True,
        "INVALID_DATE",
        lambda t, _v: parse_timestamp(t, field="transaction_date"),
    ),
    _FieldSpec("status", True, "INVALID_STATUS", lambda t, _v: _parse_status(t)),
    _FieldSpec(
        "settlement_date",
        False,
        "INVALID_DATE",
        lambda t, _v: parse_timestamp(t, field="settlement_date"),
    ),
    _FieldSpec(
        "fee",
        False,
        "INVALID_AMOUNT",
        lambda t, v: parse_amount_minor(t, v["currency"], strict=False),
    ),
    _FieldSpec(
        "gross_amount",
        False,
        "INVALID_AMOUNT",
        lambda t, v: parse_amount_minor(t, v["currency"], strict=False),
    ),
    _FieldSpec(
        "net_amount",
        False,
        "INVALID_AMOUNT",
        lambda t, v: parse_amount_minor(t, v["currency"], strict=False),
    ),
)


def validate_row(row_number: int, raw: dict[str, str | None]) -> ParseResult:
    """Validate one mapped row into a :class:`ParsedRow`, or capture the error."""
    values: dict[str, Any] = {}
    for spec in _FIELD_SPECS:
        text = (raw.get(spec.name) or "").strip()
        if not text:
            if spec.required:
                return _field_error(
                    row_number,
                    "MISSING_REQUIRED",
                    f"Missing required field: {spec.name}",
                    raw,
                )
            values[spec.name] = None
            continue
        try:
            values[spec.name] = spec.parse(text, values)
        except Exception:
            return _field_error(
                row_number, spec.code, f"Invalid {spec.name} {text!r}", raw
            )

    return ParseResult(
        parsed=ParsedRow(
            row_number=row_number,
            external_reference=values["reference"],
            normalized_reference=normalize_reference(values["reference"]),
            amount_minor=values["amount"],
            currency=values["currency"],
            transaction_status=values["status"],
            transaction_date=values["transaction_date"],
            settlement_date=values["settlement_date"],
            gross_amount_minor=values["gross_amount"],
            fee_amount_minor=values["fee"],
            net_amount_minor=values["net_amount"],
            provider_reference=(raw.get("provider_reference") or None),
            settlement_batch_reference=(
                raw.get("settlement_batch_reference") or None
            ),
            original_data=dict(raw),
        )
    )


def missing_canonical_fields(
    headers: set[str], mapping: dict[str, str]
) -> list[str]:
    """Canonical required fields with no mapped column present in the file."""
    available = set(mapping.keys()) & set(CANONICAL_FIELDS)
    return [
        f
        for f in REQUIRED_FIELDS
        if f not in available or mapping[f] not in headers
    ]

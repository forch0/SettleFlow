"""Timestamp parsing for imported records.

Accepts ISO-8601 (including ``Z`` and date-only forms) plus the common
``YYYY-MM-DD HH:MM:SS`` variant. Everything is normalized to aware UTC —
naive input is assumed to already be UTC rather than the server's clock.
"""

from datetime import UTC, datetime

from app.core.exceptions import ValidationError

_FALLBACK_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y",
)


def parse_timestamp(value: str, *, field: str = "timestamp") -> datetime:
    raw = value.strip()
    if not raw:
        raise ValidationError(f"Empty {field}", code="INVALID_DATE")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        for fmt in _FALLBACK_FORMATS:
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValidationError(
                f"Unparseable {field}: {value!r}",
                code="INVALID_DATE",
                details={"field": field, "value": value},
            )
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)

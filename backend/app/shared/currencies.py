"""Supported currencies and their ISO-4217 minor-unit exponents.

Stored as code rather than a database table: the exponent of a currency is
external reference data, not user-editable configuration. Adding support for
a currency is a code change, which is correct — new currencies require the
ingest/format paths to be validated anyway.
"""

from app.core.exceptions import ValidationError

# ISO 4217 minor units for the currencies SettleFlow supports.
CURRENCY_EXPONENTS: dict[str, int] = {
    "NGN": 2,
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "GHS": 2,
    "KES": 2,
    "ZAR": 2,
    "CAD": 2,
    "AUD": 2,
    "JPY": 0,
    "KRW": 0,
    "KWD": 3,
    "BHD": 3,
}

SUPPORTED_CURRENCIES: frozenset[str] = frozenset(CURRENCY_EXPONENTS)


def normalize_currency(code: str) -> str:
    """Return the canonical uppercase currency code, or raise ValidationError."""
    normalized = code.strip().upper()
    if normalized not in CURRENCY_EXPONENTS:
        raise ValidationError(
            f"Unsupported currency code: {code!r}",
            code="INVALID_CURRENCY",
            details={"currency": code},
        )
    return normalized


def currency_exponent(code: str) -> int:
    return CURRENCY_EXPONENTS[normalize_currency(code)]

"""Exact financial arithmetic.

All money is stored and compared as integer minor units (kobo, cents, …).
Binary floating point is never used for financial values — the only
decimal-ish representation allowed is ``Decimal``, used at parse/format
boundaries.
"""

from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

from app.core.exceptions import ValidationError
from app.shared.currencies import currency_exponent, normalize_currency

AmountInput = str | int | Decimal


def parse_amount_minor(value: AmountInput, currency: str, *, strict: bool = True) -> int:
    """Convert a major-unit amount to integer minor units for ``currency``.

    ``strict=True`` (the default) rejects input that carries more precision
    than the currency supports (e.g. 1.005 NGN) rather than silently
    rounding — importers should report such rows as errors, not guess.
    """
    exponent = currency_exponent(currency)
    try:
        dec = Decimal(str(value).strip().replace(",", ""))
    except InvalidOperation as exc:
        raise ValidationError(
            f"Invalid amount: {value!r}",
            code="INVALID_AMOUNT",
            details={"amount": str(value), "currency": currency},
        ) from exc

    if not dec.is_finite():
        raise ValidationError(
            f"Invalid amount: {value!r}",
            code="INVALID_AMOUNT",
            details={"amount": str(value), "currency": currency},
        )

    factor = Decimal(10) ** exponent
    scaled = dec * factor
    rounded = scaled.to_integral_value(rounding=ROUND_HALF_EVEN)
    if strict and scaled != rounded:
        raise ValidationError(
            f"Amount {value!r} has more precision than {currency} supports",
            code="INVALID_AMOUNT_PRECISION",
            details={"amount": str(value), "currency": currency, "exponent": exponent},
        )
    return int(rounded)


def format_minor(amount_minor: int, currency: str) -> str:
    """Format integer minor units as a decimal string (e.g. 2500000 -> '25000.00')."""
    exponent = currency_exponent(currency)
    dec = Decimal(amount_minor) / (Decimal(10) ** exponent)
    return f"{dec:.{exponent}f}"


def minor_units(value: AmountInput, currency: str) -> int:
    """Non-strict variant of :func:`parse_amount_minor` for derived calculations."""
    return parse_amount_minor(value, currency, strict=False)


def check_currency(code: str) -> str:
    """Validate and return a normalized currency code. Convenience re-export."""
    return normalize_currency(code)

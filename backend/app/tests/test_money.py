"""Unit tests for exact-money handling — no database required."""

import pytest

from app.core.exceptions import ValidationError
from app.shared.currencies import currency_exponent, normalize_currency
from app.shared.money import format_minor, minor_units, parse_amount_minor


class TestParseAmountMinor:
    def test_naira_to_kobo(self):
        assert parse_amount_minor("25000.00", "NGN") == 2_500_000

    def test_integer_input(self):
        assert parse_amount_minor(24500, "NGN") == 2_450_000

    def test_zero_exponent_currency(self):
        assert parse_amount_minor("1500", "JPY") == 1500

    def test_three_exponent_currency(self):
        assert parse_amount_minor("1.234", "KWD") == 1234

    def test_thousands_separator(self):
        assert parse_amount_minor("1,234,567.89", "NGN") == 123_456_789

    def test_case_insensitive_currency(self):
        assert parse_amount_minor("10.00", "usd") == 1000

    def test_excess_precision_rejected_when_strict(self):
        with pytest.raises(ValidationError) as exc_info:
            parse_amount_minor("10.005", "NGN")
        assert exc_info.value.code == "INVALID_AMOUNT_PRECISION"

    def test_excess_precision_rounded_when_non_strict(self):
        # Banker's (half-even) rounding at the currency exponent boundary.
        assert minor_units("10.005", "NGN") == 1000
        assert minor_units("10.015", "NGN") == 1002

    def test_garbage_rejected(self):
        with pytest.raises(ValidationError):
            parse_amount_minor("not-a-number", "NGN")

    def test_non_finite_rejected(self):
        with pytest.raises(ValidationError):
            parse_amount_minor("NaN", "NGN")

    def test_unknown_currency_rejected(self):
        with pytest.raises(ValidationError) as exc_info:
            parse_amount_minor("10.00", "XXX")
        assert exc_info.value.code == "INVALID_CURRENCY"


class TestFormatMinor:
    def test_naira(self):
        assert format_minor(2_500_000, "NGN") == "25000.00"

    def test_zero_exponent(self):
        assert format_minor(1500, "JPY") == "1500"


class TestCurrencies:
    def test_normalize(self):
        assert normalize_currency(" ngn ") == "NGN"

    def test_exponent(self):
        assert currency_exponent("KWD") == 3

    def test_unsupported(self):
        with pytest.raises(ValidationError):
            normalize_currency("BTC")

"""Configurable fee-rule evaluation (spec §7).

Fee rules live in ``provider_rule_versions.fee_configuration`` and are
snapshotted onto the run. The engine never mutates source amounts — it
computes an *expected* fee/net and compares it against what the provider
actually settled.

Supported ``fee_configuration`` shape::

    {
      "type": "fixed" | "percentage" | "fixed_plus_percentage",
      "fixed_amount_minor": 50000,        # for fixed / fixed_plus_percentage
      "percentage_bps": 200,              # basis points (200 = 2.00%)
      "min_fee_minor": null,              # optional floor
      "max_fee_minor": null,              # optional cap
      "applicable_statuses": ["successful"]  # optional filter
    }
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any


@dataclass(frozen=True)
class FeeConfig:
    type: str
    fixed_amount_minor: int = 0
    percentage_bps: int = 0
    min_fee_minor: int | None = None
    max_fee_minor: int | None = None
    applicable_statuses: tuple[str, ...] = ()


def parse_fee_config(raw: Any) -> FeeConfig | None:
    """Defensively parse a JSONB fee configuration; malformed → ``None``."""
    if not isinstance(raw, dict):
        return None
    fee_type = raw.get("type")
    if fee_type not in ("fixed", "percentage", "fixed_plus_percentage"):
        return None

    def _int(value: Any) -> int:
        return int(value) if value is not None else 0

    fixed = _int(raw.get("fixed_amount_minor"))
    bps = _int(raw.get("percentage_bps"))
    if fee_type == "fixed" and fixed <= 0:
        return None
    if fee_type == "percentage" and bps <= 0:
        return None
    if fee_type == "fixed_plus_percentage" and (fixed <= 0 or bps <= 0):
        return None

    statuses = raw.get("applicable_statuses") or ()
    return FeeConfig(
        type=fee_type,
        fixed_amount_minor=fixed,
        percentage_bps=bps,
        min_fee_minor=_int(raw.get("min_fee_minor")) or None,
        max_fee_minor=_int(raw.get("max_fee_minor")) or None,
        applicable_statuses=tuple(str(s) for s in statuses),
    )


def expected_fee(gross_minor: int, config: FeeConfig) -> int:
    """Expected provider deduction for a gross amount — integer minor units.

    Percentage math uses Decimal with banker's rounding to the nearest minor
    unit, matching how settlement systems conventionally round.
    """
    fee = 0
    if config.type in ("fixed", "fixed_plus_percentage"):
        fee += config.fixed_amount_minor
    if config.type in ("percentage", "fixed_plus_percentage"):
        pct = Decimal(gross_minor) * Decimal(config.percentage_bps) / 10_000
        fee += int(pct.to_integral_value(rounding=ROUND_HALF_EVEN))
    if config.min_fee_minor is not None:
        fee = max(fee, config.min_fee_minor)
    if config.max_fee_minor is not None:
        fee = min(fee, config.max_fee_minor)
    return fee


def applies(config: FeeConfig, transaction_status: str) -> bool:
    return (
        not config.applicable_statuses
        or transaction_status in config.applicable_statuses
    )

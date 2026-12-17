"""Engine value types — plain data in, plain data out.

The engine never touches the database, the clock, or mutable global state.
Callers adapt ORM rows into ``EngineRecord``s and persist the returned
decisions; this is what makes the matching core independently testable and
deterministically replayable.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Bumped whenever normalization or matching semantics change — pinned on
# every run so completed runs are reproducible from their stored versions.
NORMALIZATION_VERSION = "1.0"
ENGINE_VERSION = "1.0"

RULE_REFERENCE = "REFERENCE_AMOUNT_CURRENCY"
RULE_ALIAS_PREFIX = "ALIAS"


@dataclass(frozen=True)
class EngineRecord:
    """One canonical transaction as the engine sees it (either source)."""

    id: uuid.UUID
    external_reference: str
    normalized_reference: str
    amount_minor: int
    currency: str
    gross_amount_minor: int | None
    net_amount_minor: int | None
    transaction_status: str
    transaction_date: datetime
    settlement_date: datetime | None
    provider_reference: str | None
    settlement_batch_reference: str | None
    is_duplicate: bool
    duplicate_of_id: uuid.UUID | None
    row_number: int


@dataclass(frozen=True)
class AliasRule:
    """A configured alternative-reference rule (stage 3).

    ``transform`` is deliberately tiny and deterministic — regex-free, so
    snapshots fully describe behavior: ``identity`` | ``strip_prefix`` |
    ``strip_suffix``. ``field`` names the provider-side attribute holding
    the alias value (``provider_reference`` or ``external_reference``).
    """

    id: str
    field: str
    transform: str
    argument: str = ""


@dataclass(frozen=True)
class EngineContext:
    """Everything the run depends on, injected — including 'now'."""

    run_at: datetime
    alias_rules: tuple[AliasRule, ...] = ()
    matching_rules_version: str = "1"


@dataclass(frozen=True)
class Check:
    field: str
    expected: Any
    observed: Any
    passed: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "expected": self.expected,
            "observed": self.observed,
            "passed": self.passed,
        }


@dataclass
class MatchDecision:
    match_type: str
    outcome: str
    rule: str
    rule_version: str
    internal_ids: list[uuid.UUID]
    provider_ids: list[uuid.UUID]
    evidence: dict[str, Any]


@dataclass
class ExceptionDraft:
    exception_type: str
    severity: str
    internal_id: uuid.UUID | None
    provider_id: uuid.UUID | None
    expected_amount_minor: int | None
    observed_amount_minor: int | None
    currency: str | None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class EngineResult:
    matches: list[MatchDecision]
    exceptions: list[ExceptionDraft]
    # transaction ids consumed by matches (any role) — everything else is
    # classified unmatched by the caller-visible pools.
    matched_internal_ids: set[uuid.UUID]
    matched_provider_ids: set[uuid.UUID]
    unmatched_internal_ids: list[uuid.UUID]
    unmatched_provider_ids: list[uuid.UUID]

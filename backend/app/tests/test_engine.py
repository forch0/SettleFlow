"""Pure engine tests — no database.

The determinism contract is the point of the engine, so the headline test
is: shuffled inputs produce byte-identical decisions.
"""

import random
import uuid
from datetime import UTC, datetime

from app.modules.reconciliation.engine import (
    AliasRule,
    EngineContext,
    EngineRecord,
    run_matching,
)

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
DAY = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC)


def rec(
    ref: str,
    amount: int = 2_500_000,
    currency: str = "NGN",
    status: str = "successful",
    *,
    is_duplicate: bool = False,
    duplicate_of: uuid.UUID | None = None,
    provider_reference: str | None = None,
    txn_date: datetime = DAY,
) -> EngineRecord:
    return EngineRecord(
        id=uuid.uuid4(),
        external_reference=ref,
        normalized_reference=ref,
        amount_minor=amount,
        currency=currency,
        gross_amount_minor=None,
        net_amount_minor=None,
        transaction_status=status,
        transaction_date=txn_date,
        settlement_date=None,
        provider_reference=provider_reference,
        settlement_batch_reference=None,
        is_duplicate=is_duplicate,
        duplicate_of_id=duplicate_of,
        row_number=1,
    )


CTX = EngineContext(run_at=NOW)


class TestStageOneTwo:
    def test_exact_match(self):
        internal = [rec("TXN-001")]
        provider = [rec("TXN-001")]
        result = run_matching(internal, provider, CTX)

        assert len(result.matches) == 1
        match = result.matches[0]
        assert match.outcome == "exact_match"
        assert match.rule == "REFERENCE_AMOUNT_CURRENCY"
        checks = {c["field"]: c for c in match.evidence["checks"]}
        assert all(c["passed"] for c in checks.values())
        assert result.exceptions == []

    def test_amount_mismatch_produces_match_and_exception(self):
        internal = [rec("TXN-001", amount=2_500_000)]
        provider = [rec("TXN-001", amount=2_450_000)]
        result = run_matching(internal, provider, CTX)

        assert result.matches[0].outcome == "mismatch"
        exc = result.exceptions[0]
        assert exc.exception_type == "amount_mismatch"
        assert exc.expected_amount_minor == 2_500_000
        assert exc.observed_amount_minor == 2_450_000
        # Records are related — consumed from the pools.
        assert result.unmatched_internal_ids == []
        assert result.unmatched_provider_ids == []

    def test_currency_mismatch(self):
        internal = [rec("TXN-001", currency="NGN")]
        provider = [rec("TXN-001", currency="USD")]
        result = run_matching(internal, provider, CTX)
        assert result.exceptions[0].exception_type == "currency_mismatch"

    def test_status_mismatch(self):
        internal = [rec("TXN-001", status="successful")]
        provider = [rec("TXN-001", status="pending")]
        result = run_matching(internal, provider, CTX)
        assert result.exceptions[0].exception_type == "status_mismatch"

    def test_provider_gross_compared_when_present(self):
        prv = rec("TXN-001", amount=2_450_000)
        prv = EngineRecord(**{**prv.__dict__, "gross_amount_minor": 2_500_000})
        result = run_matching([rec("TXN-001")], [prv], CTX)
        assert result.matches[0].outcome == "exact_match"


class TestAliases:
    def test_alias_rule_matches_transformed_reference(self):
        internal = [rec("TXN-001")]
        provider = [rec("PL-TXN-001")]
        provider = [
            EngineRecord(
                **{**provider[0].__dict__, "provider_reference": "PL-TXN-001"}
            )
        ]
        ctx = EngineContext(
            run_at=NOW,
            alias_rules=(
                AliasRule(
                    id="strip_pl",
                    field="provider_reference",
                    transform="strip_prefix",
                    argument="PL-",
                ),
            ),
        )
        result = run_matching(internal, provider, ctx)
        assert result.matches[0].outcome == "exact_match"
        assert result.matches[0].rule == "ALIAS:strip_pl"
        assert result.matches[0].evidence["alias_rule"] == "strip_pl"

    def test_alias_not_applied_when_prefix_absent(self):
        internal = [rec("TXN-001")]
        provider = [rec("XX-TXN-001", provider_reference="XX-TXN-001")]
        ctx = EngineContext(
            run_at=NOW,
            alias_rules=(
                AliasRule(
                    id="strip_pl",
                    field="provider_reference",
                    transform="strip_prefix",
                    argument="PL-",
                ),
            ),
        )
        result = run_matching(internal, provider, ctx)
        assert result.matches == []
        types = {e.exception_type for e in result.exceptions}
        assert "missing_settlement" in types
        assert "unknown_provider_transaction" in types


class TestDuplicatesAndUnmatched:
    def test_flagged_duplicates_become_exceptions(self):
        original = rec("TXN-001")
        dupe = rec("TXN-001", is_duplicate=True, duplicate_of=original.id)
        result = run_matching(
            [original, dupe], [rec("TXN-001")], CTX
        )
        assert len(result.matches) == 1  # first-seen still matched
        dup_excs = [
            e
            for e in result.exceptions
            if e.exception_type == "duplicate_internal_record"
        ]
        assert len(dup_excs) == 1
        assert dup_excs[0].internal_id == dupe.id

    def test_missing_settlement_only_for_successful(self):
        successful = rec("TXN-A", status="successful")
        failed = rec("TXN-B", status="failed")
        result = run_matching([successful, failed], [], CTX)
        missing = [
            e
            for e in result.exceptions
            if e.exception_type == "missing_settlement"
        ]
        assert len(missing) == 1
        assert missing[0].internal_id == successful.id

    def test_unknown_provider_records_flagged(self):
        result = run_matching([], [rec("PRV-9")], CTX)
        exc = result.exceptions[0]
        assert exc.exception_type == "unknown_provider_transaction"
        assert exc.observed_amount_minor == 2_500_000


class TestDeterminism:
    def test_shuffled_inputs_identical_outputs(self):
        internal = [rec(f"TXN-{i:03d}", amount=i * 1000) for i in range(50)]
        provider = [
            rec(f"TXN-{i:03d}", amount=i * 1000) for i in range(0, 50, 2)
        ] + [rec("PRV-X"), rec("PRV-Y")]

        baseline = run_matching(internal, provider, CTX)
        for seed in range(5):
            rng = random.Random(seed)
            shuffled_i = internal[:]
            shuffled_p = provider[:]
            rng.shuffle(shuffled_i)
            rng.shuffle(shuffled_p)
            result = run_matching(shuffled_i, shuffled_p, CTX)

            assert [m.evidence for m in result.matches] == [
                m.evidence for m in baseline.matches
            ]
            assert sorted(
                (e.exception_type, str(e.internal_id), str(e.provider_id))
                for e in result.exceptions
            ) == sorted(
                (e.exception_type, str(e.internal_id), str(e.provider_id))
                for e in baseline.exceptions
            )

"""Pure engine tests — no database.

The determinism contract is the point of the engine, so the headline test
is: shuffled inputs produce byte-identical decisions.
"""

import random
import uuid
from datetime import UTC, datetime, timedelta

from app.modules.reconciliation.engine import (
    AliasRule,
    EngineContext,
    EngineRecord,
    run_matching,
)
from app.modules.reconciliation.engine.fees import expected_fee, parse_fee_config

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
    gross: int | None = None,
    fee: int | None = None,
    net: int | None = None,
    batch: str | None = None,
    txn_date: datetime = DAY,
) -> EngineRecord:
    return EngineRecord(
        id=uuid.uuid4(),
        external_reference=ref,
        normalized_reference=ref,
        amount_minor=amount,
        currency=currency,
        gross_amount_minor=gross,
        fee_amount_minor=fee,
        net_amount_minor=net,
        transaction_status=status,
        transaction_date=txn_date,
        settlement_date=None,
        provider_reference=provider_reference,
        settlement_batch_reference=batch,
        is_duplicate=is_duplicate,
        duplicate_of_id=duplicate_of,
        row_number=1,
    )


CTX = EngineContext(run_at=NOW)
FEE_CTX = EngineContext(
    run_at=NOW,
    fee_config=parse_fee_config(
        {"type": "fixed", "fixed_amount_minor": 50_000}
    ),
)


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
        # No real match — but identical amount/currency/day makes the
        # fallback stage nominate the pair for review, not auto-accept it.
        assert [m.outcome for m in result.matches] == ["potential_match"]
        types = {e.exception_type for e in result.exceptions}
        assert "potential_match" in types
        assert "missing_settlement" not in types
        assert "unknown_provider_transaction" not in types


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
        successful = rec(
            "TXN-A", status="successful", txn_date=DAY - timedelta(days=30)
        )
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


class TestFeeRules:
    """Spec fee case: gross 2,500,000; fixed fee 50,000; settled 2,450,000."""

    def test_exact_net_settlement_is_fee_adjusted_match(self):
        internal = [rec("TXN-001", amount=2_500_000)]
        provider = [rec("TXN-001", amount=2_450_000)]
        result = run_matching(internal, provider, FEE_CTX)

        match = result.matches[0]
        assert match.outcome == "fee_adjusted_match"
        assert result.exceptions == []
        leg = match.settlement_legs[0]
        assert leg.gross_amount_minor == 2_500_000
        assert leg.fee_amount_minor == 50_000
        assert leg.settled_amount_minor == 2_450_000

    def test_provider_fee_breakdown_disagreeing_is_fee_discrepancy(self):
        internal = [rec("TXN-001", amount=2_500_000)]
        provider = [
            # Settled 2,420,000 claiming an 80,000 fee — the rule says 50,000.
            rec("TXN-001", amount=2_420_000, fee=80_000, net=2_420_000)
        ]
        result = run_matching(internal, provider, FEE_CTX)

        assert result.matches[0].outcome == "mismatch"
        exc = result.exceptions[0]
        assert exc.exception_type == "fee_discrepancy"

    def test_unexplained_gap_remains_amount_mismatch(self):
        internal = [rec("TXN-001", amount=2_500_000)]
        provider = [rec("TXN-001", amount=2_400_000)]  # 100k gap, not the 50k fee
        result = run_matching(internal, provider, FEE_CTX)

        assert result.exceptions[0].exception_type == "amount_mismatch"

    def test_same_gap_without_fee_rule_is_amount_mismatch(self):
        internal = [rec("TXN-001", amount=2_500_000)]
        provider = [rec("TXN-001", amount=2_450_000)]
        result = run_matching(internal, provider, CTX)
        assert result.exceptions[0].exception_type == "amount_mismatch"

    def test_expected_fee_math(self):
        config = parse_fee_config(
            {
                "type": "fixed_plus_percentage",
                "fixed_amount_minor": 10_000,
                "percentage_bps": 150,  # 1.50%
                "max_fee_minor": 200_000,
            }
        )
        assert config is not None
        # 1.5% of 2,500,000 = 37,500 + 10,000 fixed = 47,500
        assert expected_fee(2_500_000, config) == 47_500
        # Cap applies: 1.5% of 20,000,000 = 300,000 + 10,000 > 200,000 cap
        assert expected_fee(20_000_000, config) == 200_000


class TestGroupMatching:
    def test_one_internal_settled_by_many_provider_legs(self):
        internal = [rec("TXN-001", amount=250_000, batch="B-1")]
        provider = [
            rec("P-A", amount=150_000, batch="B-1"),
            rec("P-B", amount=100_000, batch="B-1"),
            rec("P-NOISE", amount=999, batch="B-1"),
        ]
        result = run_matching(internal, provider, CTX)

        match = result.matches[0]
        assert match.outcome == "group_match"
        assert match.match_type == "one_to_many"
        assert len(match.provider_ids) == 2
        assert len(match.settlement_legs) == 2
        # Noise leg is left unmatched and classified.
        types = {e.exception_type for e in result.exceptions}
        assert "unknown_provider_transaction" in types

    def test_many_internal_covered_by_one_provider_settlement(self):
        internal = [
            rec("TXN-A", amount=100_000, batch="B-2"),
            rec("TXN-B", amount=50_000, batch="B-2"),
        ]
        provider = [rec("P-SETTLE", amount=150_000, batch="B-2")]
        result = run_matching(internal, provider, CTX)

        match = result.matches[0]
        assert match.match_type == "many_to_one"
        assert set(match.internal_ids) == {internal[0].id, internal[1].id}
        assert match.provider_ids == [provider[0].id]

    def test_oversized_group_degrades_to_potential_match(self):
        internal = [rec("TXN-001", amount=250_000, batch="B-3")]
        provider = [
            rec(f"P-{i}", amount=1_000, batch="B-3") for i in range(12)
        ]
        ctx = EngineContext(run_at=NOW, max_group_candidates=5)
        result = run_matching(internal, provider, ctx)

        types = {e.exception_type for e in result.exceptions}
        assert "potential_match" in types

    def test_records_in_different_groups_do_not_match(self):
        internal = [rec("TXN-001", amount=250_000, batch="B-4")]
        provider = [
            rec("P-A", amount=150_000, batch="OTHER"),
            rec("P-B", amount=100_000, batch="OTHER"),
        ]
        result = run_matching(internal, provider, CTX)
        assert result.matches == []


class TestFallbackAndGrace:
    def test_fallback_nominates_single_candidate(self):
        internal = [rec("TXN-001", amount=200_000)]
        provider = [rec("P-UNK", amount=200_000)]
        # Different references -> no stage-1 match; same amount/currency/day
        # -> stage 6 nominates a potential match instead of auto-matching.
        result = run_matching(internal, provider, CTX)

        match = result.matches[0]
        assert match.outcome == "potential_match"
        assert match.rule == "FALLBACK_AMOUNT_CURRENCY_WINDOW"
        types = {e.exception_type for e in result.exceptions}
        assert "potential_match" in types
        # Both records are related now — not classified as lost.
        assert "missing_settlement" not in types
        assert "unknown_provider_transaction" not in types

    def test_fallback_respects_date_window(self):
        internal = [rec("TXN-001", amount=200_000)]
        provider = [
            rec("P-OLD", amount=200_000, txn_date=DAY - timedelta(days=30))
        ]
        result = run_matching(internal, provider, CTX)
        assert result.matches == []
        types = {e.exception_type for e in result.exceptions}
        assert "unknown_provider_transaction" in types

    def test_within_grace_is_awaiting_not_missing(self):
        recent = rec("TXN-NEW", txn_date=NOW - timedelta(days=2))
        result = run_matching([recent], [], CTX)
        exc = result.exceptions[0]
        assert exc.exception_type == "awaiting_settlement"
        assert exc.severity == "low"

    def test_past_grace_is_missing_settlement(self):
        old = rec("TXN-OLD", txn_date=NOW - timedelta(days=30))
        result = run_matching([old], [], CTX)
        exc = result.exceptions[0]
        assert exc.exception_type == "missing_settlement"
        assert exc.severity == "high"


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

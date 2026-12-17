"""Engine invariant tests — seeded random datasets, no hypothesis needed.

These are the engine's *laws*: for any input, every record is accounted
for exactly once, outcomes are deterministic under shuffling, and
emitted structures satisfy their contracts. Hypothesis can't run here
(its native extension is blocked by the App Control policy), so inputs
are generated with a fixed-seed stdlib PRNG — the invariants hold for
every seed exercised.
"""

import random
import uuid
from datetime import UTC, datetime, timedelta

from app.modules.reconciliation.engine import EngineContext, EngineRecord, run_matching

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
BASE_DAY = datetime(2026, 11, 1, 10, 0, 0, tzinfo=UTC)
CURRENCIES = ("NGN", "USD")
STATUSES = ("successful", "pending", "failed")

CTX = EngineContext(run_at=NOW)


def _rand_record(rng: random.Random, i: int, side: str) -> EngineRecord:
    ref = rng.choice(
        [f"REF-{rng.randrange(40):03d}", f"{side}-ALT-{rng.randrange(10):02d}"]
    )
    return EngineRecord(
        id=uuid.uuid4(),
        external_reference=ref,
        normalized_reference=ref,
        amount_minor=rng.randrange(1_000, 5_000_000),
        currency=rng.choice(CURRENCIES),
        gross_amount_minor=None,
        fee_amount_minor=None,
        net_amount_minor=None,
        transaction_status=rng.choice(STATUSES),
        transaction_date=BASE_DAY + timedelta(days=rng.randrange(0, 20)),
        settlement_date=None,
        provider_reference=None,
        settlement_batch_reference=None,
        is_duplicate=rng.random() < 0.05,
        duplicate_of_id=None,
        row_number=i,
    )


def _dataset(rng: random.Random, n_internal: int, n_provider: int):
    internal = [_rand_record(rng, i, "I") for i in range(n_internal)]
    provider = [_rand_record(rng, i, "P") for i in range(n_provider)]
    return internal, provider


class TestPartitionInvariants:
    """Every record is consumed or classified — nothing vanishes."""

    def test_every_record_accounted_for(self):
        for seed in range(20):
            rng = random.Random(seed)
            internal, provider = _dataset(rng, 30, 30)
            result = run_matching(internal, provider, CTX)

            live_internal = {r.id for r in internal if not r.is_duplicate}
            live_provider = {r.id for r in provider if not r.is_duplicate}

            # Match decisions reference only live records on both sides.
            for m in result.matches:
                assert set(m.internal_ids) <= live_internal
                assert set(m.provider_ids) <= live_provider

            # Matched/unmatched pools partition the live records:
            # records nominated as POTENTIAL_MATCH count as consumed.
            consumed_i = set(result.matched_internal_ids)
            consumed_p = set(result.matched_provider_ids)
            assert consumed_i & set(result.unmatched_internal_ids) == set()
            assert consumed_p & set(result.unmatched_provider_ids) == set()
            assert consumed_i | set(result.unmatched_internal_ids) == live_internal
            assert consumed_p | set(result.unmatched_provider_ids) == live_provider

    def test_exceptions_well_formed(self):
        rng = random.Random(42)
        internal, provider = _dataset(rng, 40, 40)
        result = run_matching(internal, provider, CTX)
        for exc in result.exceptions:
            assert exc.exception_type
            assert exc.severity in {"low", "medium", "high", "critical"}
            # An exception always names at least one side.
            assert exc.internal_id is not None or exc.provider_id is not None

    def test_missing_settlement_only_for_successful(self):
        rng = random.Random(7)
        internal, _ = _dataset(rng, 40, 0)
        result = run_matching(internal, [], CTX)
        by_id = {r.id: r for r in internal}
        for exc in result.exceptions:
            if exc.exception_type == "missing_settlement":
                assert exc.internal_id is not None
                assert by_id[exc.internal_id].transaction_status == "successful"


class TestDeterminismLaws:
    def test_double_run_identical(self):
        rng = random.Random(99)
        internal, provider = _dataset(rng, 50, 50)
        a = run_matching(internal, provider, CTX)
        b = run_matching(internal, provider, CTX)
        assert [m.evidence for m in a.matches] == [
            m.evidence for m in b.matches
        ]

    def test_shuffle_invariance_holds_at_scale(self):
        rng = random.Random(123)
        internal, provider = _dataset(rng, 60, 60)
        baseline = run_matching(internal, provider, CTX)
        for seed in range(5):
            shuffler = random.Random(seed)
            shuffled_i = internal[:]
            shuffled_p = provider[:]
            shuffler.shuffle(shuffled_i)
            shuffler.shuffle(shuffled_p)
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


class TestSettlementLegs:
    def test_legs_have_positive_amounts_and_valid_refs(self):
        rng = random.Random(5)
        internal, provider = _dataset(rng, 50, 50)
        # Guarantee at least one exact match exists.
        provider[0] = EngineRecord(
            **{**provider[0].__dict__,
               "normalized_reference": internal[0].normalized_reference,
               "amount_minor": internal[0].amount_minor,
               "currency": internal[0].currency,
               "transaction_status": internal[0].transaction_status,
               "transaction_date": internal[0].transaction_date}
        )
        result = run_matching(internal, provider, CTX)
        valid_ids = {r.id for r in internal} | {r.id for r in provider}
        for match in result.matches:
            for leg in match.settlement_legs:
                assert leg.settled_amount_minor > 0
                assert leg.internal_id in valid_ids
                assert leg.provider_id in valid_ids
                assert leg.fee_amount_minor >= 0

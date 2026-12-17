"""Bounded group matching (spec §6.2 stages 4-5).

Grouping is *explainable*: candidates must share a declared grouping key —
``settlement_batch_reference`` when present, else same-day +
same-currency windows. Within a group a bounded depth-first subset-sum
(max ``max_group_size`` legs, hard node budget) finds exact-equality
subsets. Oversized or unsolved groups degrade to POTENTIAL_MATCH for
humans rather than being searched combinatorially.
"""

from collections.abc import Callable
from dataclasses import dataclass

from app.modules.reconciliation.engine.types import EngineRecord

SUBSET_NODE_BUDGET = 20_000


@dataclass(frozen=True)
class GroupBounds:
    max_group_size: int = 10
    max_group_candidates: int = 500
    settlement_window_days: int = 3


def observed_amount(record: EngineRecord) -> int:
    """The amount the provider actually reported for this record."""
    return (
        record.gross_amount_minor
        if record.gross_amount_minor is not None
        else record.amount_minor
    )


def group_key(record: EngineRecord) -> tuple[str, str]:
    """Grouping key: batch reference preferred, else same-day + currency."""
    if record.settlement_batch_reference:
        return ("batch", record.settlement_batch_reference)
    return ("day", f"{record.transaction_date.date().isoformat()}:{record.currency}")


def shares_group(a: EngineRecord, b: EngineRecord) -> bool:
    return group_key(a) == group_key(b)


def bounded_subset_sum(
    candidates: list[EngineRecord],
    target: int,
    *,
    max_size: int,
    value: Callable[[EngineRecord], int] = observed_amount,
) -> list[EngineRecord] | None:
    """First subset (sorted DFS order) whose values sum exactly to target.

    Returns ``None`` when no subset exists within the bounds. Deterministic:
    candidates are taken in the order given (callers pre-sort), and DFS
    explores branches in that order with a hard node budget.
    """
    if target <= 0 or not candidates:
        return None
    budget = [SUBSET_NODE_BUDGET]

    def dfs(index: int, remaining: int, picked: list[EngineRecord]) -> bool:
        budget[0] -= 1
        if budget[0] <= 0:
            return False
        if remaining == 0:
            return True
        if remaining < 0 or len(picked) >= max_size or index >= len(candidates):
            return False
        # Prune: if every remaining candidate can't possibly close the gap
        # fast enough — all values positive, so overshoot already failed.
        for i in range(index, len(candidates)):
            value_i = value(candidates[i])
            if value_i <= remaining:
                picked.append(candidates[i])
                if dfs(i + 1, remaining - value_i, picked):
                    return True
                picked.pop()
            if budget[0] <= 0:
                return False
        return False

    picked: list[EngineRecord] = []
    return picked if dfs(0, target, picked) else None

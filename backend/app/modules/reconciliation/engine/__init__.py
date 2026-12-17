"""Pure deterministic matching engine — no DB, no clock, no globals."""

from app.modules.reconciliation.engine.engine import run_matching
from app.modules.reconciliation.engine.types import (
    ENGINE_VERSION,
    NORMALIZATION_VERSION,
    AliasRule,
    EngineContext,
    EngineRecord,
    EngineResult,
    ExceptionDraft,
    MatchDecision,
)

__all__ = [
    "ENGINE_VERSION",
    "NORMALIZATION_VERSION",
    "AliasRule",
    "EngineContext",
    "EngineRecord",
    "EngineResult",
    "ExceptionDraft",
    "MatchDecision",
    "run_matching",
]

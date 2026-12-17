"""Reference normalization — versioned.

``NORMALIZATION_VERSION`` is stamped onto imports and reconciliation runs so
results stay reproducible when the algorithm changes (spec §12).

v1 is deliberately conservative: trim outer whitespace and collapse internal
whitespace runs. It never touches casing or removes characters — aggressive
normalization could collapse two distinct references into one identity
(spec §6.2 warning).
"""

NORMALIZATION_VERSION = "1.0"


def normalize_reference(reference: str) -> str:
    return " ".join(reference.strip().split())

"""Deterministic sample-data generator for demos and benchmarks.

Produces a matched pair of internal/provider CSVs with every engine
outcome deliberately baked in, plus expected.json so results are
verifiable without reading the engine.

Usage:
    python scripts/generate_sample_data.py [--rows 40] [--out sample-data]

Fee assumption baked into expectations: provider rule version with
{"type": "fixed", "fixed_amount_minor": 5000} (₦50 flat).
"""

import argparse
import csv
import json
import random
from pathlib import Path

FEE_MINOR = 5_000  # 50.00 in a 2-decimal currency

INTERNAL_HEADER = [
    "reference", "amount", "currency", "transaction_date", "status",
]
PROVIDER_HEADER = [
    "reference", "amount", "currency", "transaction_date", "status",
    "provider_reference", "settlement_batch_reference",
]


def minor(amount: float) -> int:
    return round(amount * 100)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=40,
                        help="count of clean exact-match pairs")
    parser.add_argument("--out", type=Path, default=Path("sample-data"))
    args = parser.parse_args()
    rng = random.Random(20261210)
    args.out.mkdir(parents=True, exist_ok=True)

    internal: list[dict] = []
    provider: list[dict] = []
    expected: dict = {
        "fee_rule": {"type": "fixed", "fixed_amount_minor": FEE_MINOR},
        "required_alias_rules": [
            {"id": "strip_pl", "field": "provider_reference",
             "transform": "strip_prefix", "argument": "PL-"}
        ],
        "matches": {},
        "exceptions": [],
    }

    def i_row(ref: str, amount: float, date: str,
              status: str = "successful", currency: str = "NGN") -> None:
        internal.append({
            "reference": ref, "amount": f"{amount:.2f}", "currency": currency,
            "transaction_date": date, "status": status,
        })

    def p_row(ref: str, amount: float, date: str,
              status: str = "successful", currency: str = "NGN",
              pref: str | None = None, batch: str | None = None) -> None:
        provider.append({
            "reference": ref, "amount": f"{amount:.2f}", "currency": currency,
            "transaction_date": date, "status": status,
            "provider_reference": pref or "", "settlement_batch_reference": batch or "",
        })

    # --- 1. Clean exact matches -------------------------------------------
    for n in range(1, args.rows + 1):
        ref = f"TXN-{n:04d}"
        amount = round(rng.uniform(500, 9000), 2)
        date = f"2020-11-{1 + n % 20:02d}T10:{n % 60:02d}:00Z"
        i_row(ref, amount, date)
        p_row(ref, amount, date)
    expected["matches"]["exact_match"] = args.rows

    # --- 2. Fee-adjusted match: gross 25000, fee 50 -> settled 24950 ------
    i_row("TXN-FEE-001", 25000.00, "2020-12-01T10:00:00Z")
    p_row("TXN-FEE-001", 24950.00, "2020-12-01T10:00:00Z")
    expected["matches"]["fee_adjusted_match"] = 1

    # --- 3. Amount mismatch: related pair, unexplained gap -----------------
    i_row("TXN-MISM-001", 1500.50, "2020-12-02T11:00:00Z", currency="USD")
    p_row("TXN-MISM-001", 1600.00, "2020-12-02T11:00:00Z", currency="USD")
    expected["matches"]["mismatch"] = 1
    expected["exceptions"].append({
        "exception_type": "amount_mismatch", "reference": "TXN-MISM-001",
    })

    # --- 4. 1:N group: one internal settled as two legs --------------------
    # gross 40000 -> expected net 39950; legs 25000 + 14950. Batch refs are
    # left empty on purpose — both sides then group by same-day+currency.
    i_row("TXN-GRP-001", 40000.00, "2020-12-03T09:00:00Z")
    i_row("TXN-GRP-001", 40000.00, "2020-12-03T09:00:00Z")  # in-file duplicate
    p_row("SET-A", 25000.00, "2020-12-03T09:00:00Z")
    p_row("SET-B", 14950.00, "2020-12-03T09:00:00Z")
    expected["matches"]["group_match"] = 1
    expected["exceptions"].append({
        "exception_type": "duplicate_internal_record",
        "reference": "TXN-GRP-001",
    })

    # --- 5. N:1 group: two internals covered by one settlement -------------
    # nets: 9950 + 4950 = 14900
    i_row("TXN-GRP-A", 10000.00, "2020-12-04T09:00:00Z")
    i_row("TXN-GRP-B", 5000.00, "2020-12-04T09:00:00Z")
    p_row("SET-BULK", 14900.00, "2020-12-04T09:00:00Z")
    expected["matches"]["group_match"] += 1

    # --- 5b. Alias: provider prefixes references with PL- -------------------
    # Requires alias rule {id: strip_pl, field: provider_reference,
    # transform: strip_prefix, argument: PL-} on the provider version.
    i_row("TXN-ALIAS-001", 4242.00, "2020-12-10T10:00:00Z")
    p_row("PL-TXN-ALIAS-001", 4242.00, "2020-12-10T10:00:00Z",
          pref="PL-TXN-ALIAS-001")
    expected["matches"]["exact_match"] += 1  # via ALIAS:strip_pl rule

    # --- 6. Missing settlement ---------------------------------------------
    i_row("TXN-MISS-001", 777.00, "2020-12-05T08:00:00Z")
    expected["exceptions"].append({
        "exception_type": "missing_settlement", "reference": "TXN-MISS-001",
    })

    # --- 7. Unknown provider transaction ------------------------------------
    p_row("PRV-ORPHAN", 4242.42, "2020-12-06T08:00:00Z")
    expected["exceptions"].append({
        "exception_type": "unknown_provider_transaction",
        "reference": "PRV-ORPHAN",
    })
    expected["exceptions"].append({
        "exception_type": "unknown_provider_transaction",
        "reference": "PRV-DUP (first row)",  # second row is the duplicate
    })

    # --- 8. Failed internal: no settlement expected, no exception -----------
    i_row("TXN-FAIL-001", 100.00, "2020-12-07T08:00:00Z", status="failed")

    # --- 9. Fallback: same amount+day+currency, unrelated reference ---------
    # expected net of 3333.33 = 3283.33; provider must report the net.
    i_row("TXN-FB-001", 3333.33, "2020-12-08T12:00:00Z")
    p_row("SET-UNREL", 3283.33, "2020-12-08T12:00:00Z")
    expected["matches"]["potential_match"] = 1
    expected["exceptions"].append({
        "exception_type": "potential_match", "reference": "TXN-FB-001",
    })

    # --- 10. Provider duplicate ----------------------------------------------
    p_row("PRV-DUP", 888.88, "2020-12-09T08:00:00Z")
    p_row("PRV-DUP", 888.88, "2020-12-09T08:00:00Z")
    expected["exceptions"].append({
        "exception_type": "duplicate_provider_record", "reference": "PRV-DUP",
    })

    with (args.out / "internal.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=INTERNAL_HEADER)
        writer.writeheader()
        writer.writerows(internal)
    with (args.out / "provider.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PROVIDER_HEADER)
        writer.writeheader()
        writer.writerows(provider)
    with (args.out / "expected.json").open("w") as f:
        json.dump(expected, f, indent=2)

    print(f"Wrote {len(internal)} internal + {len(provider)} provider rows "
          f"to {args.out}/")
    print(f"Expected: {json.dumps(expected['matches'])}, "
          f"{len(expected['exceptions'])} exceptions")


if __name__ == "__main__":
    main()

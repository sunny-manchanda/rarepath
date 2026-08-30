"""Run the condition classifier against the variant B page-50 fixture."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from normalizer import classify_conditions  # noqa: E402
from schemas import ConditionTier  # noqa: E402


FIXTURE_PATH = (
    REPOSITORY_ROOT
    / "data"
    / "fixtures"
    / "ctgov_sma_variant_b_page50_raw.json"
)


def verify_classifier_rules() -> None:
    """Stop early if exact matching or precedence rules are broken."""

    assert classify_conditions(
        ["  “Spinal Muscular Atrophy (SMA).”  "]
    ) is ConditionTier.CONFIRMED
    assert classify_conditions(
        ["Spinal and Bulbar Muscular Atrophy"]
    ) is ConditionTier.UNRELATED
    assert classify_conditions(["SMA", "SBMA"]) is ConditionTier.UNRELATED
    assert classify_conditions(["SMA", "ALS"]) is ConditionTier.CONFIRMED


def main() -> None:
    verify_classifier_rules()

    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    rows: list[tuple[str, ConditionTier, list[str]]] = []
    totals: Counter[ConditionTier] = Counter()

    for study in payload.get("studies", []):
        protocol = study.get("protocolSection", {})
        nct_id = protocol.get("identificationModule", {}).get(
            "nctId", "MISSING_NCT_ID"
        )
        conditions = protocol.get("conditionsModule", {}).get("conditions", [])
        tier = classify_conditions(conditions)
        rows.append((nct_id, tier, conditions))
        totals[tier] += 1

    print(f"{'NCT ID':<14} | {'TIER':<11} | CONDITIONS")
    print(f"{'-' * 14}-+-{'-' * 11}-+-{'-' * 60}")
    for nct_id, tier, conditions in rows:
        condition_list = json.dumps(conditions, ensure_ascii=False)
        print(f"{nct_id:<14} | {tier.value:<11} | {condition_list}")

    print("\nTotals")
    print("------")
    for tier in ConditionTier:
        print(f"{tier.value:<11}: {totals[tier]}")
    print(f"{'ALL':<11}: {len(rows)}")


if __name__ == "__main__":
    main()

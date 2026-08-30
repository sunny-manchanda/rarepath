"""Exercise the offline ClinicalTrials.gov parser and condition gate."""

from __future__ import annotations

import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from gates.condition_gate import apply_condition_gate  # noqa: E402
from schemas import ConditionTier  # noqa: E402
from tools.ctgov import (  # noqa: E402
    age_input_to_days,
    build_query,
    fetch_studies,
    parse_studies,
    years_to_days,
)


def display_source_age(value: str | None) -> str:
    """Make an absent source field visible in the printed table."""

    return value if value is not None else "<absent>"


def main() -> None:
    assert years_to_days(1) == 365
    assert age_input_to_days(2, "years") == 730
    assert age_input_to_days(6, "months") == 180

    url = build_query("spinal muscular atrophy")
    raw_payload = fetch_studies(url)
    trials = parse_studies(raw_payload)
    confirmed, related, unrelated, counts = apply_condition_gate(trials)

    print("Tier counts")
    print("-----------")
    for tier in ConditionTier:
        print(f"{tier.value:<11}: {counts[tier]}")
    print(f"{'ALL':<11}: {len(trials)}")

    raw_ages_by_nct_id: dict[str, tuple[str | None, str | None]] = {}
    for raw_study in raw_payload.get("studies", []):
        protocol = raw_study.get("protocolSection", {})
        nct_id = protocol.get("identificationModule", {}).get("nctId")
        eligibility = protocol.get("eligibilityModule", {})
        if nct_id is not None:
            raw_ages_by_nct_id[nct_id] = (
                eligibility.get("minimumAge"),
                eligibility.get("maximumAge"),
            )

    print("\nParsed age ranges")
    print("-----------------")
    print(
        f"{'NCT ID':<14} | {'MIN ORIGINAL':<14} | {'MIN DAYS':<10} | "
        f"{'MAX ORIGINAL':<14} | {'MAX DAYS':<10}"
    )
    print(
        f"{'-' * 14}-+-{'-' * 14}-+-{'-' * 10}-+-"
        f"{'-' * 14}-+-{'-' * 10}"
    )
    for trial in trials:
        raw_minimum, raw_maximum = raw_ages_by_nct_id[trial.nct_id]
        print(
            f"{trial.nct_id:<14} | "
            f"{display_source_age(raw_minimum):<14} | "
            f"{str(trial.minimum_age_days):<10} | "
            f"{display_source_age(raw_maximum):<14} | "
            f"{str(trial.maximum_age_days):<10}"
        )

    assert len(confirmed) + len(related) + len(unrelated) == len(trials)


if __name__ == "__main__":
    main()

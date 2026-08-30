"""Run all structured eligibility gates for three example patient cases."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from gates.condition_gate import apply_condition_gate  # noqa: E402
from gates.eligibility_gates import apply_all_gates  # noqa: E402
from schemas import ConditionTier, PatientCase, TrialRecord  # noqa: E402
from tools.ctgov import (  # noqa: E402
    age_input_to_days,
    build_query,
    fetch_studies,
    parse_studies,
)


PATIENT_CASES = {
    "A": PatientCase(
        disease_term="Spinal Muscular Atrophy",
        age_days=age_input_to_days(34, "years"),
        sex="MALE",
        country="United States",
        prior_therapies=[],
    ),
    "B": PatientCase(
        disease_term="Spinal Muscular Atrophy",
        age_days=age_input_to_days(3, "months"),
        sex="FEMALE",
        country="Canada",
        prior_therapies=[],
    ),
    "C": PatientCase(
        disease_term="Spinal Muscular Atrophy",
        age_days=age_input_to_days(12, "years"),
        sex="MALE",
        country="",
        prior_therapies=[],
    ),
}


def format_source_value(value: object) -> str:
    """Render source evidence without losing lists, dictionaries, or nulls."""

    return json.dumps(value, ensure_ascii=False, default=str)


def run_case(
    case_name: str,
    case: PatientCase,
    confirmed_trials: list[TrialRecord],
) -> Counter[str]:
    """Print every gate result and return overall verdict totals."""

    print(
        f"\nCase {case_name}: sex={case.sex!r}, age_days={case.age_days}, "
        f"country={case.country!r}"
    )
    print(
        f"{'NCT ID':<12} | {'VERDICT':<12} | {'GATE':<12} | "
        f"{'OUTCOME':<14} | {'SOURCE FIELD':<36} | SOURCE VALUE | REASON"
    )
    print(
        f"{'-' * 12}-+-{'-' * 12}-+-{'-' * 12}-+-{'-' * 14}-+-"
        f"{'-' * 36}-+-{'-' * 20}-+-{'-' * 60}"
    )

    totals: Counter[str] = Counter()
    for trial in confirmed_trials:
        gate_results, verdict = apply_all_gates(trial, case)
        totals[verdict] += 1
        for result in gate_results:
            print(
                f"{trial.nct_id:<12} | {verdict:<12} | "
                f"{result.gate_name:<12} | {result.outcome.value:<14} | "
                f"{result.source_field:<36} | "
                f"{format_source_value(result.source_value)} | "
                f"{result.reason}"
            )

    print(f"\nCase {case_name} verdict totals")
    print(f"{'PASSED':<12}: {totals['PASSED']}")
    print(f"{'NEEDS_REVIEW':<12}: {totals['NEEDS_REVIEW']}")
    print(f"{'FAILED':<12}: {totals['FAILED']}")
    print(f"{'ALL':<12}: {sum(totals.values())}")
    return totals


def main() -> None:
    query_url = build_query("spinal muscular atrophy")
    raw_payload = fetch_studies(query_url)
    trials = parse_studies(raw_payload)
    confirmed, _, _, condition_counts = apply_condition_gate(trials)

    print(f"Confirmed trials entering eligibility gates: {len(confirmed)}")
    assert len(confirmed) == condition_counts[ConditionTier.CONFIRMED]

    for case_name, case in PATIENT_CASES.items():
        totals = run_case(case_name, case, confirmed)
        assert sum(totals.values()) == len(confirmed)


if __name__ == "__main__":
    main()

"""Build requirement matrices for patient case A and three trials."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from matrix.requirement_matrix import build_matrix  # noqa: E402
from schemas import FactCategory, PatientCase, TrialRecord  # noqa: E402
from tools.ctgov import (  # noqa: E402
    age_input_to_days,
    build_query,
    fetch_studies,
    parse_studies,
)


TARGET_TRIAL_ID = "NCT07190300"
OTHER_TRIAL_ID = "NCT06321965"

PATIENT_CASE_A = PatientCase(
    disease_term="Spinal Muscular Atrophy",
    age_days=age_input_to_days(34, "years"),
    sex="MALE",
    country="United States",
    prior_therapies=[],
)


def _truncate(text: str, limit: int = 80) -> str:
    """Make multi-line criterion text fit in one readable table cell."""

    single_line = " ".join(text.split())
    if len(single_line) <= limit:
        return single_line
    return single_line[: limit - 3] + "..."


def _select_trials(trials: list[TrialRecord]) -> list[TrialRecord]:
    """Choose the shortest eligibility text, the named trial, and one SMA trial."""

    by_id = {trial.nct_id: trial for trial in trials}
    shortest = min(trials, key=lambda trial: len(trial.eligibility_criteria_raw))
    selected = [shortest, by_id[TARGET_TRIAL_ID], by_id[OTHER_TRIAL_ID]]
    if len({trial.nct_id for trial in selected}) != 3:
        raise ValueError("The three Block 5 test trials must be distinct")
    return selected


def _print_totals(totals: Counter[FactCategory]) -> None:
    """Print every observed category in the enum's stable order."""

    print("\nCategory totals")
    for category in FactCategory:
        if totals[category]:
            print(f"{category.value:<28}: {totals[category]}")
    print(f"{'ALL':<28}: {sum(totals.values())}")


def main() -> None:
    """Run the requested Block 5 demonstration against saved trial data."""

    # Clinical criteria contain symbols such as ≥, so make Windows consoles
    # use the same UTF-8 encoding as the source fixture.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    query_url = build_query("spinal muscular atrophy")
    raw_payload = fetch_studies(query_url)
    trials = parse_studies(raw_payload)
    selected_trials = _select_trials(trials)
    totals: Counter[FactCategory] = Counter()

    print(
        "Shortest means the trial with the fewest characters in its raw "
        "eligibility text."
    )
    for trial in selected_trials:
        findings = build_matrix(trial, PATIENT_CASE_A)
        print(f"\n{trial.nct_id}: {trial.title}")
        print(
            f"{'CRITERION (80 chars)':<80} | {'CATEGORY':<28} | "
            f"{'GATE':<5} | PRESENT"
        )
        print(f"{'-' * 80}-+-{'-' * 28}-+-{'-' * 5}-+-{'-' * 7}")
        for finding in findings:
            totals[finding.fact_category] += 1
            print(
                f"{_truncate(finding.criterion.text):<80} | "
                f"{finding.fact_category.value:<28} | "
                f"{str(finding.covered_by_structured_gate):<5} | "
                f"{finding.present_in_case}"
            )

    _print_totals(totals)


if __name__ == "__main__":
    main()

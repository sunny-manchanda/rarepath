"""Parse criteria for all confirmed trials and report their structure."""

from __future__ import annotations

import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from gates.condition_gate import apply_condition_gate  # noqa: E402
from parsers.criteria_parser import (  # noqa: E402
    get_unplaced_lines,
    parse_criteria,
)
from tools.ctgov import build_query, fetch_studies, parse_studies  # noqa: E402


def main() -> None:
    """Run the parser against the offline fixture and print count checks."""

    query_url = build_query("spinal muscular atrophy")
    trials = parse_studies(fetch_studies(query_url))
    confirmed, _, _, _ = apply_condition_gate(trials)
    assert len(confirmed) == 29

    rows: list[tuple[str, int, int, int, int, list[str]]] = []
    totals = {
        "inclusion": 0,
        "exclusion": 0,
        "top_level": 0,
        "nested": 0,
        "unplaced": 0,
    }

    for trial in confirmed:
        criteria = parse_criteria(trial)
        unplaced = get_unplaced_lines(trial.nct_id)
        inclusion_count = sum(
            criterion.section == "INCLUSION" for criterion in criteria
        )
        exclusion_count = sum(
            criterion.section == "EXCLUSION" for criterion in criteria
        )
        top_level_count = sum(
            criterion.parent_index is None for criterion in criteria
        )
        nested_count = len(criteria) - top_level_count

        # These checks make broken links or skipped indexes stop the test loudly.
        assert [criterion.index for criterion in criteria] == list(
            range(len(criteria))
        )
        assert all(
            criterion.parent_index is None
            or 0 <= criterion.parent_index < criterion.index
            for criterion in criteria
        )

        rows.append(
            (
                trial.nct_id,
                inclusion_count,
                exclusion_count,
                top_level_count,
                nested_count,
                unplaced,
            )
        )
        totals["inclusion"] += inclusion_count
        totals["exclusion"] += exclusion_count
        totals["top_level"] += top_level_count
        totals["nested"] += nested_count
        totals["unplaced"] += len(unplaced)

    print(f"Confirmed trials parsed: {len(confirmed)}")
    print(
        f"{'TRIAL ID':<12} | {'INCLUSION':>9} | {'EXCLUSION':>9} | "
        f"{'TOP-LEVEL':>9} | {'NESTED':>6} | UNPLACED LINES"
    )
    print(
        f"{'-' * 12}-+-{'-' * 9}-+-{'-' * 9}-+-{'-' * 9}-+-"
        f"{'-' * 6}-+-{'-' * 40}"
    )
    for trial_id, inclusion, exclusion, top_level, nested, unplaced in rows:
        unplaced_display = (
            json.dumps(unplaced, ensure_ascii=False) if unplaced else "-"
        )
        print(
            f"{trial_id:<12} | {inclusion:>9} | {exclusion:>9} | "
            f"{top_level:>9} | {nested:>6} | {unplaced_display}"
        )

    print("\nTotals")
    print(f"Trials:          {len(confirmed)}")
    print(f"Inclusion:       {totals['inclusion']}")
    print(f"Exclusion:       {totals['exclusion']}")
    print(f"Top-level:       {totals['top_level']}")
    print(f"Nested:          {totals['nested']}")
    print(f"All criteria:    {totals['top_level'] + totals['nested']}")
    print(f"Unplaced lines:  {totals['unplaced']}")


if __name__ == "__main__":
    main()

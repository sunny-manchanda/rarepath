"""Demonstrate Block 6 persistence, branching, and human review."""

from __future__ import annotations

import json
import os
import sys
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

# The saved classifier cache is still used.  Disabling uncached live model calls
# makes this fixture-first demonstration deterministic and safe to run offline.
os.environ["FIREWORKS_API_KEY"] = ""

from graph import graph, thread_config  # noqa: E402
from langgraph.types import Command  # noqa: E402
from tools.ctgov import age_input_to_days  # noqa: E402


CASE_A = {
    "disease_term": "Spinal Muscular Atrophy",
    "age_days": age_input_to_days(34, "years"),
    "sex": "MALE",
    "country": "United States",
    "prior_therapies": [],
}

CASE_B = {
    "disease_term": "Spinal Muscular Atrophy",
    "age_days": age_input_to_days(3, "months"),
    "sex": "FEMALE",
    "country": "Canada",
    "prior_therapies": [],
}


def _json_default(value: Any) -> Any:
    """Make LangGraph/Pydantic objects readable in the printed demonstration."""

    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "_asdict"):
        return value._asdict()
    if hasattr(value, "value"):
        return value.value
    return str(value)


def print_result(label: str, state: dict[str, Any]) -> None:
    """Print both the short audit trail and the complete resulting state."""

    print(f"\n{'=' * 80}\n{label}\n{'=' * 80}")
    print("AUDIT LOG")
    print(json.dumps(state.get("audit_log", []), indent=2, default=_json_default))
    print("STATE")
    print(json.dumps(state, indent=2, ensure_ascii=False, default=_json_default))


def run_reviewed_case(
    label: str,
    case: dict[str, Any],
    country: str,
    decision: str,
) -> None:
    """Start a fresh thread, show its pause, then resume the same saved thread."""

    config = thread_config(f"block6-{label.lower()}-{uuid4()}")
    paused = graph.invoke(
        {"case": case, "search_countries": [country]},
        config=config,
    )
    print_result(f"{label} — paused for human review", paused)
    assert "__interrupt__" in paused

    resumed = graph.invoke(Command(resume=decision), config=config)
    print_result(f"{label} — resumed with {decision!r}", resumed)
    if decision == "approve":
        assert resumed["brief"]
        assert resumed["audit_log"][-1].step == "brief_generator"
    else:
        assert resumed["brief"] is None
        assert resumed["audit_log"][-1].step == "human_review"


def run_case_b_canada() -> None:
    """Run case B with an empty saved result and prove the no-trial route."""

    config = thread_config(f"block6-c-{uuid4()}")
    config["configurable"]["fixture_path"] = str(
        REPOSITORY_ROOT / "data" / "fixtures" / "ctgov_empty_raw.json"
    )
    paused = graph.invoke(
        {"case": CASE_B, "search_countries": ["Canada"]},
        config=config,
    )
    print_result("C — case B, Canada", paused)
    assert "__interrupt__" in paused

    steps = [entry.step for entry in paused["audit_log"]]
    assert not paused["confirmed_trials"]
    assert "eligibility_gates" not in steps
    assert "criteria_matrix" not in steps
    assert steps[-1] == "country_connector"


def run_missing_case() -> None:
    """Omit sex and prove that intake is the only node allowed to run."""

    incomplete_case = {
        "disease_term": "Spinal Muscular Atrophy",
        "age_days": age_input_to_days(34, "years"),
        "country": "United States",
        "prior_therapies": [],
    }
    config = thread_config(f"block6-d-{uuid4()}")
    stopped = graph.invoke({"case": incomplete_case}, config=config)
    print_result("D — missing mandatory field", stopped)
    assert "Missing mandatory fields: sex" in stopped["error"]
    assert [entry.step for entry in stopped["audit_log"]] == [
        "intake_validator"
    ]
    assert stopped["all_trials"] == []


def main() -> None:
    """Run the four requested independent, SQLite-backed graph threads."""

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    run_reviewed_case("A", CASE_A, "United States", "approve")
    run_reviewed_case("B", CASE_A, "United States", "reject")
    run_case_b_canada()
    run_missing_case()


if __name__ == "__main__":
    main()

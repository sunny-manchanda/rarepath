"""Run the requested Block 7 connector questions and jurisdiction guard."""

from __future__ import annotations

import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from connectors import connector_for_country  # noqa: E402
from connectors.base import NOT_STATED  # noqa: E402


def show(label: str, result: object) -> None:
    print(f"\n{label}\n{'-' * len(label)}")
    print(json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False))


def main() -> None:
    question_one = "Who initiates a single-patient request?"
    us_initiator = connector_for_country("United States", "United States").answer(
        question_one
    )
    canada_initiator = connector_for_country("Canada", "Canada").answer(
        question_one
    )
    show("1A. US — who initiates?", us_initiator)
    show("1B. Canada — who initiates?", canada_initiator)
    assert us_initiator.claims and canada_initiator.claims

    question_two = "Can the manufacturer refuse to supply?"
    us_supply = connector_for_country("United States", "United States").answer(
        question_two
    )
    canada_supply = connector_for_country("Canada", "Canada").answer(question_two)
    show("2A. US — can manufacturer refuse?", us_supply)
    show("2B. Canada — can manufacturer refuse?", canada_supply)
    assert us_supply.answer == NOT_STATED
    assert canada_supply.claims

    refused = connector_for_country("Canada", "United States").answer(
        "What is the Health Canada route?"
    )
    show("3. US patient requesting Health Canada", refused)
    assert refused.refused
    assert "Canada" in refused.answer
    assert "United States" in refused.answer


if __name__ == "__main__":
    main()


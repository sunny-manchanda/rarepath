"""Save comparable ClinicalTrials.gov SMA query variants as raw fixtures."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_ENDPOINT = "https://clinicaltrials.gov/api/v2/studies"
COMMON_PARAMETERS = {
    "format": "json",
    "query.term": "AREA[StudyType]INTERVENTIONAL",
    "filter.overallStatus": "RECRUITING",
    "pageSize": "20",
    "countTotal": "true",
}
VARIANTS = {
    "a": {"query.cond": "spinal muscular atrophy"},
    "b": {"query.cond": '"spinal muscular atrophy"'},
    "c": {"filter.advanced": 'AREA[ConditionSearch]"spinal muscular atrophy"'},
    "d": {"filter.advanced": 'AREA[Condition]"spinal muscular atrophy"'},
}
CONDITION_PATTERN = re.compile(r"\b(?:spinal muscular atrophy|SMA)\b", re.IGNORECASE)


def condition_list_match_count(payload: dict[str, object]) -> int:
    """Count first-page studies whose submitted conditions name SMA."""
    count = 0
    for study in payload.get("studies", []):
        conditions = (
            study.get("protocolSection", {})
            .get("conditionsModule", {})
            .get("conditions", [])
        )
        if any(CONDITION_PATTERN.search(condition) for condition in conditions):
            count += 1
    return count


def main() -> None:
    repository_root = Path(__file__).resolve().parent.parent
    fixture_directory = repository_root / "data" / "fixtures"
    fixture_directory.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, object] = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "variants": {},
    }

    for variant, variant_parameters in VARIANTS.items():
        parameters = COMMON_PARAMETERS | variant_parameters
        request_url = f"{API_ENDPOINT}?{urlencode(parameters)}"
        request = Request(
            request_url,
            headers={"User-Agent": "rarepath-clinical-trials-fixture/1.0"},
        )
        with urlopen(request, timeout=30) as response:
            raw_response = response.read()
            final_request_url = response.geturl()

        raw_path = fixture_directory / f"ctgov_sma_variant_{variant}_raw.json"
        raw_path.write_bytes(raw_response)
        payload = json.loads(raw_response)
        metadata["variants"][variant] = {
            "request_url": final_request_url,
            "raw_fixture": raw_path.name,
            "total_count": payload.get("totalCount"),
            "returned_count": len(payload.get("studies", [])),
            "condition_list_match_count": condition_list_match_count(payload),
        }
        print(
            f"{variant.upper()}: saved {len(payload.get('studies', []))} studies; "
            f"totalCount={payload.get('totalCount', 'not provided')}; "
            f"condition-list matches={condition_list_match_count(payload)}"
        )

    metadata_path = fixture_directory / "ctgov_sma_variants_meta.json"
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Metadata: {metadata_path}")


if __name__ == "__main__":
    main()

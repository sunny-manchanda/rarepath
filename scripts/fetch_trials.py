"""Fetch one page of recruiting interventional SMA studies.

This script uses only Python's standard library, so it does not require any
packages to be installed first.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_ENDPOINT = "https://clinicaltrials.gov/api/v2/studies"
QUERY_PARAMETERS = {
    "format": "json",
    "query.cond": "spinal muscular atrophy",
    "query.term": "AREA[StudyType]INTERVENTIONAL",
    "filter.overallStatus": "RECRUITING",
    "pageSize": "20",
    "countTotal": "true",
}


def main() -> None:
    repository_root = Path(__file__).resolve().parent.parent
    fixture_directory = repository_root / "data" / "fixtures"
    fixture_directory.mkdir(parents=True, exist_ok=True)

    request_url = f"{API_ENDPOINT}?{urlencode(QUERY_PARAMETERS)}"
    request = Request(
        request_url,
        headers={"User-Agent": "rarepath-clinical-trials-fixture/1.0"},
    )

    with urlopen(request, timeout=30) as response:
        raw_response = response.read()
        final_request_url = response.geturl()

    retrieved_at = datetime.now(timezone.utc).isoformat()
    (fixture_directory / "ctgov_sma_raw.json").write_bytes(raw_response)

    metadata = {
        "request_url": final_request_url,
        "retrieved_at": retrieved_at,
    }
    (fixture_directory / "ctgov_sma_meta.json").write_text(
        json.dumps(metadata, indent=2) + "\n",
        encoding="utf-8",
    )

    # Parse only for a friendly completion message. The raw saved response is
    # exactly the byte sequence returned by ClinicalTrials.gov.
    payload = json.loads(raw_response)
    print(f"Saved {len(payload.get('studies', []))} studies.")
    print(f"Total matching studies: {payload.get('totalCount', 'not provided')}")
    print(f"Raw response: {fixture_directory / 'ctgov_sma_raw.json'}")
    print(f"Metadata: {fixture_directory / 'ctgov_sma_meta.json'}")


if __name__ == "__main__":
    main()

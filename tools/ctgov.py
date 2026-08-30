"""Offline-first access to ClinicalTrials.gov v2 study data."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from schemas import TrialRecord


API_ENDPOINT = "https://clinicaltrials.gov/api/v2/studies"
REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FIXTURE_PATH = (
    REPOSITORY_ROOT
    / "data"
    / "fixtures"
    / "ctgov_sma_variant_b_page50_raw.json"
)

_AGE_PATTERN = re.compile(
    r"^\s*(?P<quantity>\d+)\s+"
    r"(?P<unit>day|days|week|weeks|month|months|year|years)\s*$",
    re.IGNORECASE,
)


def build_query(
    disease_term: str,
    recruiting_only: bool = True,
    interventional_only: bool = True,
    page_size: int = 50,
) -> str:
    """Build the quoted-phrase (variant B) ClinicalTrials.gov v2 URL."""

    disease_term = disease_term.strip()
    if not disease_term:
        raise ValueError("disease_term cannot be empty")
    if page_size < 1:
        raise ValueError("page_size must be at least 1")

    parameters: dict[str, str] = {
        "format": "json",
        "query.cond": f'"{disease_term}"',
    }
    if interventional_only:
        parameters["query.term"] = "AREA[StudyType]INTERVENTIONAL"
    if recruiting_only:
        parameters["filter.overallStatus"] = "RECRUITING"
    parameters["pageSize"] = str(page_size)
    parameters["countTotal"] = "true"

    return f"{API_ENDPOINT}?{urlencode(parameters)}"


def fetch_studies(
    url: str,
    use_fixture: bool = True,
    fixture_path: str | Path = DEFAULT_FIXTURE_PATH,
) -> dict[str, Any]:
    """Load saved JSON by default; access the network only when explicitly asked."""

    if use_fixture:
        path = Path(fixture_path)
        return json.loads(path.read_text(encoding="utf-8"))

    request = Request(
        url,
        headers={"User-Agent": "rarepath-clinical-trials/1.0"},
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def years_to_days(years: int) -> int:
    """Convert a whole-number age in years using the parser's 365-day year."""

    if isinstance(years, bool) or not isinstance(years, int):
        raise TypeError("years must be a whole number")
    if years < 0:
        raise ValueError("years cannot be negative")
    return years * 365


def age_input_to_days(value: int, unit: str) -> int:
    """Convert a user-entered age to the project's whole-day representation."""

    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("age must be a whole number")
    if value < 0:
        raise ValueError("age cannot be negative")

    normalized_unit = unit.strip().casefold()
    if normalized_unit in {"year", "years"}:
        return years_to_days(value)
    if normalized_unit in {"month", "months"}:
        return value * 30
    if normalized_unit in {"day", "days"}:
        return value
    raise ValueError("age unit must be days, months, or years")


def _age_to_days(age_value: str | None) -> int | None:
    """Convert a ClinicalTrials.gov age string to whole days."""

    if age_value is None:
        return None

    match = _AGE_PATTERN.fullmatch(age_value)
    if match is None:
        raise ValueError(f"unsupported age value: {age_value!r}")

    quantity = int(match.group("quantity"))
    unit = match.group("unit").casefold()
    if unit.startswith("day"):
        return quantity
    if unit.startswith("week"):
        return quantity * 7
    if unit.startswith("month"):
        return quantity * 30
    return years_to_days(quantity)


def _as_payload(raw_json: dict[str, Any] | str | bytes) -> dict[str, Any]:
    """Accept already-decoded JSON or a raw JSON string/byte sequence."""

    if isinstance(raw_json, bytes):
        raw_json = raw_json.decode("utf-8")
    if isinstance(raw_json, str):
        payload = json.loads(raw_json)
    elif isinstance(raw_json, dict):
        payload = raw_json
    else:
        raise TypeError("raw_json must be a dictionary, string, or bytes")

    if not isinstance(payload, dict):
        raise TypeError("the top-level ClinicalTrials.gov JSON must be an object")
    return payload


def parse_studies(
    raw_json: dict[str, Any] | str | bytes,
) -> list[TrialRecord]:
    """Map ClinicalTrials.gov records to TrialRecord without silent omissions."""

    payload = _as_payload(raw_json)
    parsed_trials: list[TrialRecord] = []
    parse_errors: list[tuple[str, Exception]] = []

    for index, raw_study in enumerate(payload.get("studies", []), start=1):
        nct_id = f"record #{index}"

        try:
            if not isinstance(raw_study, dict):
                raise TypeError("study entry must be a JSON object")

            protocol = raw_study["protocolSection"]
            identification = protocol["identificationModule"]
            nct_id = identification.get("nctId", nct_id)
            status = protocol["statusModule"]
            design = protocol["designModule"]
            conditions = protocol["conditionsModule"]
            eligibility = protocol["eligibilityModule"]
            locations = protocol.get("contactsLocationsModule", {}).get(
                "locations", []
            )
            countries = list(
                dict.fromkeys(
                    location["country"]
                    for location in locations
                    if location.get("country")
                )
            )

            parsed_trials.append(
                TrialRecord(
                    nct_id=identification["nctId"],
                    title=identification["briefTitle"],
                    overall_status=status["overallStatus"],
                    conditions=conditions["conditions"],
                    study_type=design["studyType"],
                    minimum_age_days=_age_to_days(
                        eligibility.get("minimumAge")
                    ),
                    maximum_age_days=_age_to_days(
                        eligibility.get("maximumAge")
                    ),
                    sex=eligibility["sex"],
                    countries=countries,
                    eligibility_criteria_raw=eligibility[
                        "eligibilityCriteria"
                    ],
                    last_update_date=status["lastUpdatePostDateStruct"]["date"],
                )
            )
        except Exception as error:
            print(
                f"Failed to parse {nct_id}: {error}",
                file=sys.stderr,
            )
            parse_errors.append((nct_id, error))

    if parse_errors:
        failed_ids = ", ".join(nct_id for nct_id, _ in parse_errors)
        raise ValueError(
            f"Could not parse {len(parse_errors)} study record(s): {failed_ids}"
        )

    return parsed_trials

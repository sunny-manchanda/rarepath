"""Classify one trial criterion without exposing any patient information."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from dotenv import load_dotenv

from schemas import FactCategory


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = REPOSITORY_ROOT / ".env"
CACHE_PATH = (
    REPOSITORY_ROOT / "data" / "cache" / "criterion_classifications.json"
)
FIREWORKS_URL = "https://api.fireworks.ai/inference/v1/chat/completions"
FIREWORKS_MODEL = "accounts/fireworks/models/gpt-oss-120b"

SYSTEM_PROMPT = """Name only which category of fact this criterion requires.
Do NOT assess eligibility. Do NOT infer anything about any patient.
If the criterion is ambiguous or requires more than one category, return UNCLEAR.
Return JSON with one field named category, whose value is exactly one of:
AGE, SEX, DIAGNOSIS_CONFIRMATION, GENETIC_VARIANT, PRIOR_THERAPY,
ORGAN_FUNCTION, PERFORMANCE_STATUS, LAB_VALUE, COMORBIDITY,
CONCOMITANT_MEDICATION, PREGNANCY_CONTRACEPTION, FUNCTIONAL_ABILITY,
ANTHROPOMETRIC, CONSENT_COMPLIANCE, OTHER, UNCLEAR."""


def _criterion_hash(criterion_text: str) -> str:
    """Create a stable cache key without putting criterion text in the key."""

    return hashlib.sha256(criterion_text.encode("utf-8")).hexdigest()


def _load_cache() -> dict[str, str]:
    """Read usable cache entries, treating a missing or damaged file as empty."""

    try:
        payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {
        key: value
        for key, value in payload.items()
        if isinstance(key, str) and isinstance(value, str)
    }


def _save_cache(cache: dict[str, str]) -> None:
    """Write the complete cache atomically so interruption cannot corrupt it."""

    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = CACHE_PATH.with_suffix(".tmp")
        temporary_path.write_text(
            json.dumps(cache, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(CACHE_PATH)
    except OSError:
        # Classification should still work if the cache is temporarily unwritable.
        return


def _response_schema() -> dict[str, Any]:
    """Describe the only JSON shape Fireworks is allowed to return."""

    return {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": [category.value for category in FactCategory],
            }
        },
        "required": ["category"],
        "additionalProperties": False,
    }


def _request_classification(
    criterion_text: str,
    api_key: str,
) -> FactCategory | None:
    """Make one Fireworks request and reject any malformed response."""

    request_body = {
        "model": os.getenv("FIREWORKS_MODEL", FIREWORKS_MODEL),
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": criterion_text},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "criterion_fact_category",
                "schema": _response_schema(),
            },
        },
        "temperature": 0,
        "max_tokens": 256,
        "reasoning_effort": "low",
    }
    request = Request(
        FIREWORKS_URL,
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=30) as response:
            response_body = json.loads(response.read().decode("utf-8"))
        content = response_body["choices"][0]["message"]["content"]
        structured_content = json.loads(content)
        if set(structured_content) != {"category"}:
            return None
        return FactCategory(structured_content["category"])
    except (OSError, KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
        return None


def classify_criterion(criterion_text: str) -> FactCategory:
    """Classify one criterion, retrying once and never raising to the caller."""

    if not isinstance(criterion_text, str) or not criterion_text.strip():
        return FactCategory.UNCLEAR

    try:
        cache_key = _criterion_hash(criterion_text)
        cache = _load_cache()
        cached_value = cache.get(cache_key)
        if cached_value is not None:
            try:
                return FactCategory(cached_value)
            except ValueError:
                # An invalid cache entry is ignored instead of being guessed at.
                pass

        load_dotenv(dotenv_path=ENV_PATH)
        api_key = os.getenv("FIREWORKS_API_KEY")
        if not api_key:
            return FactCategory.UNCLEAR

        # Two total attempts: the initial request and the one allowed retry.
        for _ in range(2):
            category = _request_classification(criterion_text, api_key)
            if category is not None:
                cache[cache_key] = category.value
                _save_cache(cache)
                return category
    except Exception:
        # This boundary guarantees a bad response, cache, or environment cannot
        # stop the screening pipeline.
        return FactCategory.UNCLEAR

    return FactCategory.UNCLEAR

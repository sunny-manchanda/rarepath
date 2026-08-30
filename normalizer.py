"""Curated condition-name normalization for spinal muscular atrophy trials."""

from __future__ import annotations

import re
import unicodedata

from schemas import ConditionTier


# Exact names and common aliases for spinal muscular atrophy.
ACCEPT_TERMS: list[str] = [
    "Spinal Muscular Atrophy",
    "SMA",
    "Muscular Atrophy, Spinal",
    "SMA - Spinal Muscular Atrophy",
    "5q Spinal Muscular Atrophy",
    "Spinal Amyotrophy",
    "Spinal Muscular Atrophies of Childhood",
    "Spinal Muscular Atrophy 1",
    "Spinal Muscular Atrophy Type 1",
    "Spinal Muscular Atrophy Type I",
    "Spinal Muscular Atrophy Type 2",
    "Spinal Muscular Atrophy Type II",
    "Spinal Muscular Atrophy Type 3",
    "Spinal Muscular Atrophy Type III",
    "Spinal Muscular Atrophy Type 4",
    "Spinal Muscular Atrophy Type IV",
    "Infantile Spinal Muscular Atrophy",
    "Spinal Muscular Atrophy, Infantile",
    "Muscular Atrophy, Spinal, Infantile",
    "Werdnig-Hoffmann Disease",
    "Juvenile Spinal Muscular Atrophy",
    "Spinal Muscular Atrophy, Juvenile",
    "Muscular Atrophy, Spinal, Juvenile",
    "Kugelberg-Welander Disease",
]


# Similar-looking names that refer to a different disease.
REJECT_TERMS: list[str] = [
    "Spinal and Bulbar Muscular Atrophy",
    "SBMA",
    "Kennedy Disease",
]


# Other neuromuscular diseases that are relevant, but are not SMA.
RELATED_TERMS: list[str] = [
    "Duchenne",
    "Duchenne Muscular Dystrophy",
    "Muscular Dystrophy, Duchenne",
    "DMD",
    "Facioscapulohumeral Muscular Dystrophy",
    "Fascioscapulohumeral Muscular Dystrophy",
    "FSHD",
    "Charcot-Marie-Tooth",
    "Charcot-Marie-Tooth Disease",
    "Charcot Marie Tooth Disease",
    "CMT",
    "Amyotrophic Lateral Sclerosis",
    "ALS",
    "Limb-Girdle Muscular Dystrophy",
    "Limb Girdle Muscular Dystrophy",
    "LGMD",
    "Myotonic Dystrophy",
    "Pompe",
    "Pompe Disease",
    "Myasthenia Gravis",
    "Neuromuscular Diseases",
    "Muscular Dystrophy",
    "Muscular Dystrophies",
]


_PARENTHETICAL_SUFFIX = re.compile(r"(?<=\w)\s*\([^()]*\)\s*$")


def _strip_surrounding_punctuation(
    value: str, *, preserve_parentheses: bool = False
) -> str:
    """Remove punctuation at the edges while preserving internal wording."""

    value = value.strip()
    while (
        value
        and unicodedata.category(value[0]).startswith("P")
        and not (preserve_parentheses and value[0] in "()")
    ):
        value = value[1:].lstrip()
    while (
        value
        and unicodedata.category(value[-1]).startswith("P")
        and not (preserve_parentheses and value[-1] in "()")
    ):
        value = value[:-1].rstrip()
    return value


def _normalize_condition(value: str) -> str:
    """Apply safe cleanup before an exact, case-insensitive comparison."""

    value = _strip_surrounding_punctuation(value, preserve_parentheses=True)
    while True:
        without_suffix = _PARENTHETICAL_SUFFIX.sub("", value)
        if without_suffix == value:
            break
        value = _strip_surrounding_punctuation(
            without_suffix, preserve_parentheses=True
        )

    value = _strip_surrounding_punctuation(value)
    value = " ".join(value.split())
    return value.casefold()


_ACCEPT_KEYS = frozenset(_normalize_condition(term) for term in ACCEPT_TERMS)
_REJECT_KEYS = frozenset(_normalize_condition(term) for term in REJECT_TERMS)
_RELATED_KEYS = frozenset(_normalize_condition(term) for term in RELATED_TERMS)


def classify_conditions(conditions: list[str]) -> ConditionTier:
    """Classify condition names using exact matches and explicit precedence."""

    normalized_conditions = {
        normalized
        for condition in conditions
        if (normalized := _normalize_condition(condition))
    }

    if normalized_conditions & _REJECT_KEYS:
        return ConditionTier.UNRELATED
    if normalized_conditions & _ACCEPT_KEYS:
        return ConditionTier.CONFIRMED
    if normalized_conditions & _RELATED_KEYS:
        return ConditionTier.RELATED
    return ConditionTier.UNRELATED

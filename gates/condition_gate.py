"""Separate trials by their curated condition classification."""

from __future__ import annotations

from normalizer import classify_conditions
from schemas import ConditionTier, TrialRecord


ConditionGateOutput = tuple[
    list[TrialRecord],
    list[TrialRecord],
    list[TrialRecord],
    dict[ConditionTier, int],
]


def apply_condition_gate(trials: list[TrialRecord]) -> ConditionGateOutput:
    """Return confirmed, related, and unrelated trials plus tier counts."""

    confirmed: list[TrialRecord] = []
    related: list[TrialRecord] = []
    unrelated: list[TrialRecord] = []

    for trial in trials:
        tier = classify_conditions(trial.conditions)
        if tier is ConditionTier.CONFIRMED:
            confirmed.append(trial)
        elif tier is ConditionTier.RELATED:
            related.append(trial)
        else:
            unrelated.append(trial)

    counts = {
        ConditionTier.CONFIRMED: len(confirmed),
        ConditionTier.RELATED: len(related),
        ConditionTier.UNRELATED: len(unrelated),
    }
    return confirmed, related, unrelated, counts

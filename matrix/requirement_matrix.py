"""Build an auditable patient-fact requirement matrix for one trial."""

from __future__ import annotations

from typing import Any

from classify.criterion_classifier import classify_criterion
from parsers.criteria_parser import parse_criteria
from schemas import CriterionFinding, FactCategory, PatientCase, TrialRecord


# Only categories backed by a dedicated PatientCase field appear here.
CATEGORY_FIELDS: dict[FactCategory, tuple[str, ...]] = {
    FactCategory.AGE: ("age_days",),
    FactCategory.SEX: ("sex",),
    FactCategory.DIAGNOSIS_CONFIRMATION: ("disease_term",),
    FactCategory.GENETIC_VARIANT: ("gene", "variant"),
    FactCategory.PRIOR_THERAPY: ("prior_therapies",),
}


def _is_populated(value: Any) -> bool:
    """Check whether a field contains data without interpreting its meaning."""

    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _fact_presence(
    case: PatientCase,
    category: FactCategory,
) -> tuple[bool | None, tuple[str, ...]]:
    """Return plain field presence, or None when the schema has no such field."""

    field_names = CATEGORY_FIELDS.get(category)
    if field_names is None:
        return None, ()
    return any(_is_populated(getattr(case, name)) for name in field_names), field_names


def _rationale(
    category: FactCategory,
    covered: bool,
    present: bool | None,
    field_names: tuple[str, ...],
) -> str:
    """Explain the mechanical result in one short sentence."""

    if present is None:
        return f"PatientCase has no dedicated field for {category.value}."

    fields = " or ".join(field_names)
    state = "populated" if present else "not populated"
    gate_note = " and the structured gate covers it" if covered else ""
    return f"PatientCase field {fields} is {state}{gate_note}."


def build_matrix(
    trial: TrialRecord,
    case: PatientCase,
) -> list[CriterionFinding]:
    """Parse, classify, and field-check every criterion in one trial."""

    findings: list[CriterionFinding] = []
    for criterion in parse_criteria(trial):
        category = classify_criterion(criterion.text)
        covered = category in {FactCategory.AGE, FactCategory.SEX}
        present, field_names = _fact_presence(case, category)
        findings.append(
            CriterionFinding(
                criterion=criterion,
                fact_category=category,
                covered_by_structured_gate=covered,
                present_in_case=present,
                rationale=_rationale(category, covered, present, field_names),
            )
        )
    return findings

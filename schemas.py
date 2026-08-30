"""Validated data shapes used by the RarePath screening pipeline."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel


class PatientCase(BaseModel):
    """Patient information needed to search and screen clinical trials."""

    disease_term: str
    age_days: int
    sex: str
    country: str
    gene: str | None = None
    variant: str | None = None
    prior_therapies: list[str]
    notes: str | None = None


class TrialRecord(BaseModel):
    """Normalized fields used when evaluating a ClinicalTrials.gov study."""

    nct_id: str
    title: str
    overall_status: str
    conditions: list[str]
    study_type: str
    minimum_age_days: int | None = None
    maximum_age_days: int | None = None
    sex: str
    countries: list[str]
    eligibility_criteria_raw: str
    last_update_date: str


class ConditionTier(str, Enum):
    """How closely a trial's named conditions match the target disease."""

    CONFIRMED = "CONFIRMED"
    RELATED = "RELATED"
    UNRELATED = "UNRELATED"


class GateOutcome(str, Enum):
    """The possible result of one eligibility screening check."""

    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    OUT_OF_COUNTRY = "OUT_OF_COUNTRY"


class GateResult(BaseModel):
    """An auditable result from one eligibility screening check."""

    gate_name: str
    outcome: GateOutcome
    reason: str
    source_field: str
    source_value: Any


class Criterion(BaseModel):
    """One inclusion or exclusion rule extracted from a trial record."""

    trial_id: str
    section: Literal["INCLUSION", "EXCLUSION"]
    text: str
    index: int
    parent_index: int | None = None
    had_marker: bool


class FactCategory(str, Enum):
    """The kind of patient fact needed to evaluate one criterion."""

    AGE = "AGE"
    SEX = "SEX"
    DIAGNOSIS_CONFIRMATION = "DIAGNOSIS_CONFIRMATION"
    GENETIC_VARIANT = "GENETIC_VARIANT"
    PRIOR_THERAPY = "PRIOR_THERAPY"
    ORGAN_FUNCTION = "ORGAN_FUNCTION"
    PERFORMANCE_STATUS = "PERFORMANCE_STATUS"
    LAB_VALUE = "LAB_VALUE"
    COMORBIDITY = "COMORBIDITY"
    CONCOMITANT_MEDICATION = "CONCOMITANT_MEDICATION"
    PREGNANCY_CONTRACEPTION = "PREGNANCY_CONTRACEPTION"
    FUNCTIONAL_ABILITY = "FUNCTIONAL_ABILITY"
    ANTHROPOMETRIC = "ANTHROPOMETRIC"
    CONSENT_COMPLIANCE = "CONSENT_COMPLIANCE"
    OTHER = "OTHER"
    UNCLEAR = "UNCLEAR"


class CriterionFinding(BaseModel):
    """What one trial criterion requires and whether the case supplies it."""

    criterion: Criterion
    fact_category: FactCategory
    covered_by_structured_gate: bool
    present_in_case: bool | None
    rationale: str

"""Auditable structured-field eligibility checks for one patient and trial."""

from __future__ import annotations

from typing import Literal

from schemas import GateOutcome, GateResult, PatientCase, TrialRecord


OverallVerdict = Literal["FAILED", "NEEDS_REVIEW", "PASSED"]


def _is_empty(value: object) -> bool:
    """Treat None and blank text as missing structured data."""

    return value is None or (isinstance(value, str) and not value.strip())


def recruitment_gate(trial: TrialRecord, case: PatientCase) -> GateResult:
    """Check whether the trial's structured status is RECRUITING."""

    del case  # This gate does not need a patient-specific value.
    status = getattr(trial, "overall_status", None)
    if _is_empty(status):
        outcome = GateOutcome.UNKNOWN
        reason = (
            "Trial overall_status is empty, so it cannot be compared with "
            "the required value RECRUITING."
        )
    elif str(status).strip().casefold() == "recruiting":
        outcome = GateOutcome.PASS
        reason = (
            f"Trial overall_status is {status!r}, which matches the required "
            "value 'RECRUITING'."
        )
    else:
        outcome = GateOutcome.FAIL
        reason = (
            f"Trial overall_status is {status!r}, which does not match the "
            "required value 'RECRUITING'."
        )
    return GateResult(
        gate_name="recruitment",
        outcome=outcome,
        reason=reason,
        source_field="overall_status",
        source_value=status,
    )


def study_type_gate(trial: TrialRecord, case: PatientCase) -> GateResult:
    """Check whether the trial's structured type is INTERVENTIONAL."""

    del case  # This gate does not need a patient-specific value.
    study_type = getattr(trial, "study_type", None)
    if _is_empty(study_type):
        outcome = GateOutcome.UNKNOWN
        reason = (
            "Trial study_type is empty, so it cannot be compared with the "
            "required value INTERVENTIONAL."
        )
    elif str(study_type).strip().casefold() == "interventional":
        outcome = GateOutcome.PASS
        reason = (
            f"Trial study_type is {study_type!r}, which matches the required "
            "value 'INTERVENTIONAL'."
        )
    else:
        outcome = GateOutcome.FAIL
        reason = (
            f"Trial study_type is {study_type!r}, which does not match the "
            "required value 'INTERVENTIONAL'."
        )
    return GateResult(
        gate_name="study_type",
        outcome=outcome,
        reason=reason,
        source_field="study_type",
        source_value=study_type,
    )


def country_gate(trial: TrialRecord, case: PatientCase) -> GateResult:
    """Check whether a trial site country matches the patient's country."""

    countries = getattr(trial, "countries", None)
    patient_country = getattr(case, "country", None)
    if _is_empty(patient_country):
        return GateResult(
            gate_name="country",
            outcome=GateOutcome.UNKNOWN,
            reason=(
                f"Patient country is {patient_country!r}, so it cannot be "
                f"compared with trial countries {countries!r}."
            ),
            source_field="country",
            source_value=patient_country,
        )
    if not countries:
        outcome = GateOutcome.UNKNOWN
        reason = (
            f"Patient country is {patient_country!r}, but trial countries are "
            "empty."
        )
    else:
        normalized_patient_country = str(patient_country).strip().casefold()
        normalized_countries = {
            str(country).strip().casefold() for country in countries
        }
        if normalized_patient_country in normalized_countries:
            outcome = GateOutcome.PASS
            reason = (
                f"Patient country {patient_country!r} appears in trial "
                f"countries {countries!r}."
            )
        else:
            outcome = GateOutcome.OUT_OF_COUNTRY
            reason = (
                f"Patient country {patient_country!r} does not appear in trial "
                f"countries {countries!r}, so the trial is out of country."
            )
    return GateResult(
        gate_name="country",
        outcome=outcome,
        reason=reason,
        source_field="countries",
        source_value=countries,
    )


def sex_gate(trial: TrialRecord, case: PatientCase) -> GateResult:
    """Check the trial's structured sex eligibility against the patient."""

    trial_sex = getattr(trial, "sex", None)
    patient_sex = getattr(case, "sex", None)
    if _is_empty(trial_sex) or _is_empty(patient_sex):
        outcome = GateOutcome.UNKNOWN
        reason = (
            f"Patient sex is {patient_sex!r} and trial sex is {trial_sex!r}, "
            "so the comparison cannot be completed because one value is empty."
        )
    else:
        normalized_trial_sex = str(trial_sex).strip().casefold()
        normalized_patient_sex = str(patient_sex).strip().casefold()
        if normalized_trial_sex == "all" or (
            normalized_trial_sex == normalized_patient_sex
        ):
            outcome = GateOutcome.PASS
            reason = (
                f"Patient sex {patient_sex!r} is allowed by trial sex "
                f"{trial_sex!r}."
            )
        else:
            outcome = GateOutcome.FAIL
            reason = (
                f"Patient sex {patient_sex!r} does not match trial sex "
                f"{trial_sex!r}."
            )
    return GateResult(
        gate_name="sex",
        outcome=outcome,
        reason=reason,
        source_field="sex",
        source_value=trial_sex,
    )


def age_gate(trial: TrialRecord, case: PatientCase) -> GateResult:
    """Check age using structured day bounds without reading free text."""

    patient_age = getattr(case, "age_days", None)
    minimum_age = getattr(trial, "minimum_age_days", None)
    maximum_age = getattr(trial, "maximum_age_days", None)

    if patient_age is None:
        return GateResult(
            gate_name="age",
            outcome=GateOutcome.UNKNOWN,
            reason=(
                f"Patient age_days is {patient_age!r}, so it cannot be compared "
                f"with minimum_age_days {minimum_age!r} and maximum_age_days "
                f"{maximum_age!r}."
            ),
            source_field="age_days",
            source_value=patient_age,
        )

    if minimum_age is not None and patient_age < minimum_age:
        return GateResult(
            gate_name="age",
            outcome=GateOutcome.FAIL,
            reason=(
                f"Patient age_days {patient_age} is below trial "
                f"minimum_age_days {minimum_age}."
            ),
            source_field="minimum_age_days",
            source_value=minimum_age,
        )

    if maximum_age is not None and patient_age > maximum_age:
        return GateResult(
            gate_name="age",
            outcome=GateOutcome.FAIL,
            reason=(
                f"Patient age_days {patient_age} is above trial "
                f"maximum_age_days {maximum_age}."
            ),
            source_field="maximum_age_days",
            source_value=maximum_age,
        )

    if minimum_age is None or maximum_age is None:
        missing_field = (
            "minimum_age_days" if minimum_age is None else "maximum_age_days"
        )
        missing_value = minimum_age if minimum_age is None else maximum_age
        return GateResult(
            gate_name="age",
            outcome=GateOutcome.UNKNOWN,
            reason=(
                f"Patient age_days is {patient_age}, minimum_age_days is "
                f"{minimum_age!r}, and maximum_age_days is {maximum_age!r}; "
                f"the structured {missing_field} field is empty and the "
                "written criteria may contain a boundary."
            ),
            source_field=missing_field,
            source_value=missing_value,
        )

    return GateResult(
        gate_name="age",
        outcome=GateOutcome.PASS,
        reason=(
            f"Patient age_days {patient_age} is between trial minimum_age_days "
            f"{minimum_age} and maximum_age_days {maximum_age}, inclusive."
        ),
        source_field="minimum_age_days, maximum_age_days",
        source_value={
            "minimum_age_days": minimum_age,
            "maximum_age_days": maximum_age,
        },
    )


def apply_all_gates(
    trial: TrialRecord, case: PatientCase
) -> tuple[list[GateResult], OverallVerdict]:
    """Run all five gates and combine their outcomes into one verdict."""

    results = [
        recruitment_gate(trial, case),
        study_type_gate(trial, case),
        country_gate(trial, case),
        sex_gate(trial, case),
        age_gate(trial, case),
    ]
    outcomes = {result.outcome for result in results}
    if GateOutcome.FAIL in outcomes:
        verdict: OverallVerdict = "FAILED"
    elif (
        GateOutcome.UNKNOWN in outcomes
        or GateOutcome.OUT_OF_COUNTRY in outcomes
    ):
        verdict = "NEEDS_REVIEW"
    else:
        verdict = "PASSED"
    return results, verdict

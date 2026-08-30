"""LangGraph orchestration for the RarePath trial-screening workflow.

This module deliberately contains detailed comments because the graph is the
"traffic controller" for Blocks 1-5.  It does not replace their medical-data
logic; it calls the functions those blocks already provide.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field, ValidationError

from connectors import ConnectorAnswer, connector_for_country
from connectors.base import NOT_STATED
from gates.condition_gate import apply_condition_gate
from gates.eligibility_gates import OverallVerdict, apply_all_gates
from matrix.requirement_matrix import build_matrix
from normalizer import ACCEPT_TERMS, classify_conditions
from schemas import (
    ConditionTier,
    CriterionFinding,
    GateResult,
    PatientCase,
    TrialRecord,
)
from tools.ctgov import build_query, fetch_studies, parse_studies


REPOSITORY_ROOT = Path(__file__).resolve().parent
CHECKPOINT_PATH = REPOSITORY_ROOT / "data" / "block6_checkpoints.sqlite"

# A LangGraph recursion limit is a maximum number of graph steps for one
# invocation.  The request_more route intentionally makes a loop, so this is a
# safety fuse if a caller keeps requesting more without eventually deciding.
RECURSION_LIMIT = 20

MANDATORY_CASE_FIELDS = (
    "disease_term",
    "age_days",
    "sex",
    "country",
    "prior_therapies",
)

# PatientCase itself does not ask for these fields.  Rejecting them here makes
# the privacy boundary explicit even if a caller adds extra dictionary keys.
DIRECT_IDENTIFIER_KEYS = {
    "address",
    "date_of_birth",
    "dob",
    "email",
    "first_name",
    "full_name",
    "last_name",
    "medical_record_number",
    "mrn",
    "name",
    "national_id",
    "passport_number",
    "patient_id",
    "phone",
    "phone_number",
    "postal_code",
    "social_security_number",
    "ssn",
    "street_address",
    "zip_code",
}
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?\d[\d ()-]{7,}\d)(?!\d)")


class AuditEntry(BaseModel):
    """One durable note saying which node finished and when it finished."""

    step: str
    timestamp: str


class TrialGateEvaluation(BaseModel):
    """All five structured gate results and their combined trial verdict."""

    trial_id: str
    results: list[GateResult]
    verdict: OverallVerdict


class GraphState(BaseModel):
    """The shared case folder carried from node to node.

    A node reads this model and returns a dictionary containing only the fields
    it changed.  LangGraph merges those updates into the folder before following
    the next edge.
    """

    # This stays raw until intake_validator so an incomplete case can reach the
    # friendly validation node rather than failing before the graph starts.
    case: dict[str, Any]
    search_countries: list[str] = Field(default_factory=list)
    normalized_terms: list[str] = Field(default_factory=list)
    all_trials: list[TrialRecord] = Field(default_factory=list)
    confirmed_trials: list[TrialRecord] = Field(default_factory=list)
    related_trials: list[TrialRecord] = Field(default_factory=list)
    excluded_count: int = 0
    gate_results: dict[str, TrialGateEvaluation] = Field(default_factory=dict)
    matrix: dict[str, list[CriterionFinding]] = Field(default_factory=dict)
    connector_result: ConnectorAnswer | None = None
    human_decision: Literal["approve", "reject", "request_more"] | None = None
    brief: str | None = None
    audit_log: list[AuditEntry] = Field(default_factory=list)
    error: str | None = None


def _audit(state: GraphState, step: str) -> list[AuditEntry]:
    """Return a new audit list with one UTC timestamp appended."""

    entry = AuditEntry(
        step=step,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    return [*state.audit_log, entry]


def _is_missing(value: Any) -> bool:
    """A missing key, None, or blank string is missing; an empty list is valid."""

    return value is None or (isinstance(value, str) and not value.strip())


def _identifier_key_paths(value: Any, path: str = "case") -> list[str]:
    """Find forbidden identifier field names, including inside nested objects."""

    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if str(key).strip().casefold() in DIRECT_IDENTIFIER_KEYS:
                found.append(child_path)
            found.extend(_identifier_key_paths(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_identifier_key_paths(child, f"{path}[{index}]"))
    return found


def _identifier_patterns(case_data: dict[str, Any]) -> list[str]:
    """Catch common email-address and phone-number shapes in free-text notes."""

    notes = case_data.get("notes")
    if not isinstance(notes, str):
        return []

    found: list[str] = []
    if EMAIL_PATTERN.search(notes):
        found.append("email-like text in case.notes")
    if PHONE_PATTERN.search(notes):
        found.append("phone-like text in case.notes")
    return found


def _patient_case(state: GraphState) -> PatientCase:
    """Return the strict case model after intake has made it safe to use."""

    return PatientCase.model_validate(state.case)


def intake_validator(state: GraphState) -> dict[str, Any]:
    """Validate required fields and stop direct identifiers at the boundary."""

    case_data = state.case
    missing = [
        field_name
        for field_name in MANDATORY_CASE_FIELDS
        if field_name not in case_data or _is_missing(case_data[field_name])
    ]
    identifiers = [
        *_identifier_key_paths(case_data),
        *_identifier_patterns(case_data),
    ]
    problems: list[str] = []

    if missing:
        problems.append(f"Missing mandatory fields: {', '.join(missing)}")
    if identifiers:
        problems.append(
            "Direct identifiers are not allowed: " + ", ".join(identifiers)
        )

    if not missing and not identifiers:
        try:
            validated = PatientCase.model_validate(case_data)
            if validated.age_days < 0:
                problems.append("age_days must be zero or greater")
        except ValidationError as validation_error:
            problems.append(f"Invalid case: {validation_error}")

    countries = state.search_countries
    if not countries and not missing and not problems:
        countries = [str(case_data["country"]).strip()]

    return {
        "search_countries": countries,
        # LangGraph validates defaults when it constructs GraphState, but an
        # untouched default is not automatically included in the final output
        # dictionary.  Returning every field here makes the persisted public
        # state complete even when a later branch never writes that field.
        "normalized_terms": state.normalized_terms,
        "all_trials": state.all_trials,
        "confirmed_trials": state.confirmed_trials,
        "related_trials": state.related_trials,
        "excluded_count": state.excluded_count,
        "gate_results": state.gate_results,
        "matrix": state.matrix,
        "connector_result": state.connector_result,
        "human_decision": state.human_decision,
        "brief": state.brief,
        "error": "; ".join(problems) if problems else None,
        "audit_log": _audit(state, "intake_validator"),
    }


def disease_normalizer(state: GraphState) -> dict[str, Any]:
    """Expand a recognized SMA name into Block 1's curated search aliases."""

    disease_term = str(state.case["disease_term"]).strip()
    if classify_conditions([disease_term]) is ConditionTier.CONFIRMED:
        # dict.fromkeys removes duplicates while preserving a useful search
        # order: what the user typed first, then the curated aliases.
        terms = list(dict.fromkeys([disease_term, *ACCEPT_TERMS]))
    else:
        terms = [disease_term]

    return {
        "normalized_terms": terms,
        "audit_log": _audit(state, "disease_normalizer"),
    }


def trial_retrieval(
    state: GraphState,
    config: RunnableConfig,
) -> dict[str, Any]:
    """Load the saved ClinicalTrials.gov fixture and normalize its records."""

    # build_query records what the equivalent live request would be.  The
    # default use_fixture=True means fetch_studies reads the repository fixture
    # and does not make a network request.
    primary_term = state.normalized_terms[0]
    query_url = build_query(primary_term)
    fixture_path = config.get("configurable", {}).get("fixture_path")
    fetch_options: dict[str, Any] = {"use_fixture": True}
    if fixture_path:
        # A configurable fixture is useful for deterministic route tests.  It
        # changes only the saved input data, never the fixture-first behavior.
        fetch_options["fixture_path"] = fixture_path
    raw_payload = fetch_studies(query_url, **fetch_options)
    trials = parse_studies(raw_payload)
    return {
        "all_trials": trials,
        "audit_log": _audit(state, "trial_retrieval"),
    }


def condition_gate(state: GraphState) -> dict[str, Any]:
    """Apply Block 2's confirmed/related/unrelated three-tier condition gate."""

    confirmed, related, unrelated, _counts = apply_condition_gate(
        state.all_trials
    )
    return {
        "confirmed_trials": confirmed,
        "related_trials": related,
        "excluded_count": len(unrelated),
        "audit_log": _audit(state, "condition_gate"),
    }


def eligibility_gates(state: GraphState) -> dict[str, Any]:
    """Run Block 3's recruitment, type, country, sex, and age gates."""

    case = _patient_case(state)
    evaluations: dict[str, TrialGateEvaluation] = {}
    for trial in state.confirmed_trials:
        results, verdict = apply_all_gates(trial, case)
        evaluations[trial.nct_id] = TrialGateEvaluation(
            trial_id=trial.nct_id,
            results=results,
            verdict=verdict,
        )
    return {
        "gate_results": evaluations,
        "audit_log": _audit(state, "eligibility_gates"),
    }


def criteria_matrix(state: GraphState) -> dict[str, Any]:
    """Parse and classify every written criterion using Blocks 4 and 5."""

    case = _patient_case(state)
    matrices = {
        trial.nct_id: build_matrix(trial, case)
        for trial in state.confirmed_trials
    }
    return {
        "matrix": matrices,
        "audit_log": _audit(state, "criteria_matrix"),
    }


def country_connector(
    state: GraphState,
    config: RunnableConfig,
) -> dict[str, Any]:
    """Ask only the requested country's connector for grounded pathway text."""

    countries = state.search_countries or [str(state.case["country"])]
    requested_country = countries[0]
    patient_country = str(state.case["country"])
    question = config.get("configurable", {}).get(
        "pathway_question",
        "Who initiates a single-patient request?",
    )
    try:
        connector = connector_for_country(requested_country, patient_country)
        result = connector.answer(question)
    except ValueError:
        # Only U.S. and Canadian connectors exist in Block 7.  An unsupported
        # country produces an explicit abstention rather than guessed guidance.
        result = ConnectorAnswer(
            requested_jurisdiction=requested_country,
            patient_search_country=patient_country,
            question=question,
            answer=NOT_STATED,
        )
    return {
        "connector_result": result,
        "audit_log": _audit(state, "country_connector"),
    }


def _review_summary(state: GraphState) -> dict[str, Any]:
    """Build the small, JSON-safe payload shown to the human reviewer."""

    verdict_counts = Counter(
        evaluation.verdict for evaluation in state.gate_results.values()
    )
    missing_facts = sum(
        finding.present_in_case is not True
        for findings in state.matrix.values()
        for finding in findings
    )
    return {
        "message": "Review the screening summary and choose a decision.",
        "counts_by_verdict": {
            verdict: verdict_counts[verdict]
            for verdict in ("PASSED", "NEEDS_REVIEW", "FAILED")
        },
        "missing_facts": missing_facts,
        "choices": ["approve", "reject", "request_more"],
    }


def human_review(state: GraphState) -> dict[str, Any]:
    """Pause durably and receive the reviewer decision when the thread resumes."""

    # interrupt() saves the thread through the SQLite checkpointer and returns
    # its payload to the caller.  On resume, Command(resume="approve") makes
    # this same call return the string "approve" and the node can finish.
    decision = interrupt(_review_summary(state))
    if decision not in {"approve", "reject", "request_more"}:
        raise ValueError(
            "Human decision must be approve, reject, or request_more"
        )
    return {
        "human_decision": decision,
        "audit_log": _audit(state, "human_review"),
    }


def brief_generator(state: GraphState) -> dict[str, Any]:
    """Create the complete Markdown brief; reachable only after approval."""

    verdict_counts = Counter(
        evaluation.verdict for evaluation in state.gate_results.values()
    )
    missing_categories = sorted(
        {
            finding.fact_category.value
            for findings in state.matrix.values()
            for finding in findings
            if finding.present_in_case is not True
        }
    )
    generated_at = datetime.now(timezone.utc).isoformat()
    case = _patient_case(state)
    therapies = ", ".join(case.prior_therapies) or "None reported"

    lines = [
        "# RarePath case brief",
        "",
        f"**Generated:** {generated_at}",
        "",
        "## De-identified case summary",
        "",
        f"- Disease term: {case.disease_term}",
        f"- Age: {case.age_days} days",
        f"- Sex: {case.sex}",
        f"- Search country: {case.country}",
        f"- Gene: {case.gene or 'Not provided'}",
        f"- Variant: {case.variant or 'Not provided'}",
        f"- Prior therapies: {therapies}",
        "",
        "No name, date of birth, contact details, hospital, or medical record "
        "number is included in this brief.",
        "",
        "## Retrieval summary",
        "",
        f"- Confirmed trials: {len(state.confirmed_trials)}",
        f"- Related trials: {len(state.related_trials)}",
        f"- Excluded as unrelated conditions: {state.excluded_count}",
        f"- Verdicts: {verdict_counts['PASSED']} passed, "
        f"{verdict_counts['NEEDS_REVIEW']} need review, "
        f"{verdict_counts['FAILED']} failed",
        "",
        "## Trial shortlist",
        "",
    ]
    if state.confirmed_trials:
        for trial in state.confirmed_trials:
            evaluation = state.gate_results.get(trial.nct_id)
            verdict = evaluation.verdict if evaluation else "NOT SCREENED"
            lines.append(f"- **{trial.nct_id} — {trial.title}**: {verdict}")
    else:
        lines.append("- No condition-confirmed trials were retrieved.")

    lines.extend(["", "## Missing-facts checklist", ""])
    if missing_categories:
        lines.extend(f"- [ ] {category}" for category in missing_categories)
    else:
        lines.append("- [x] No missing fact categories identified.")

    lines.extend(["", "## Country pathway", ""])
    if state.connector_result is None:
        lines.append(NOT_STATED)
    else:
        lines.extend(
            [
                f"**Question:** {state.connector_result.question}",
                "",
                f"**Answer:** {state.connector_result.answer}",
            ]
        )
        if state.connector_result.claims:
            lines.extend(["", "### Citations", ""])
            for claim_number, grounded_claim in enumerate(
                state.connector_result.claims, start=1
            ):
                citation = grounded_claim.citation
                lines.extend(
                    [
                        f"{claim_number}. Source: {citation.source}",
                        f"   - Title: {citation.title}",
                        f"   - URL: {citation.url}",
                        f"   - Retrieved: {citation.retrieved_date}",
                        f"   - Exact quoted sentence: “{citation.exact_quoted_sentence}”",
                    ]
                )

    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "- Trial retrieval uses the saved ClinicalTrials.gov fixture and may "
            "not reflect later registry changes.",
            "- Structured gates use only the fields shown and do not interpret the "
            "complete clinical record.",
            "- The information-requirement matrix identifies needed facts; it does "
            "not decide whether a criterion is satisfied.",
            "- Country-pathway answers are limited to the locally indexed official "
            "guidance and its recorded retrieval date.",
            "- Missing, unclear, or uncategorized facts require human review.",
            "",
            "## Disclaimer",
            "",
            "This is decision support only. It does not determine trial eligibility "
            "and does not provide medical advice.",
        ]
    )
    return {
        "brief": "\n".join(lines),
        "audit_log": _audit(state, "brief_generator"),
    }


def _after_intake(state: GraphState) -> Literal["disease_normalizer", "__end__"]:
    """Stop on any intake error; otherwise begin disease normalization."""

    return END if state.error else "disease_normalizer"


def _after_condition(
    state: GraphState,
) -> Literal["eligibility_gates", "country_connector"]:
    """Use the short no-trial route when there is nothing to screen."""

    if not state.confirmed_trials:
        return "country_connector"
    return "eligibility_gates"


def _after_human(
    state: GraphState,
) -> Literal["brief_generator", "criteria_matrix", "__end__"]:
    """Map the three review decisions to their requested destinations."""

    if state.human_decision == "approve":
        return "brief_generator"
    if state.human_decision == "request_more":
        return "criteria_matrix"
    return END


def build_graph(checkpointer: SqliteSaver):
    """Connect nodes with edges, then compile them into an executable graph."""

    # StateGraph is the blueprint.  Registering a node gives a Python function
    # a stable step name; adding an edge draws an allowed arrow between steps.
    builder = StateGraph(GraphState)
    builder.add_node("intake_validator", intake_validator)
    builder.add_node("disease_normalizer", disease_normalizer)
    builder.add_node("trial_retrieval", trial_retrieval)
    builder.add_node("condition_gate", condition_gate)
    builder.add_node("eligibility_gates", eligibility_gates)
    builder.add_node("criteria_matrix", criteria_matrix)
    builder.add_node("country_connector", country_connector)
    builder.add_node("human_review", human_review)
    builder.add_node("brief_generator", brief_generator)

    builder.add_edge(START, "intake_validator")
    builder.add_conditional_edges("intake_validator", _after_intake)
    builder.add_edge("disease_normalizer", "trial_retrieval")
    builder.add_edge("trial_retrieval", "condition_gate")
    builder.add_conditional_edges("condition_gate", _after_condition)
    builder.add_edge("eligibility_gates", "criteria_matrix")
    builder.add_edge("criteria_matrix", "country_connector")
    builder.add_edge("country_connector", "human_review")
    builder.add_conditional_edges("human_review", _after_human)
    builder.add_edge("brief_generator", END)

    # Compiling turns the blueprint into the runnable object.  Supplying the
    # SQLite checkpointer is what makes interrupt/resume survive separate calls.
    return builder.compile(checkpointer=checkpointer)


def thread_config(thread_id: str) -> dict[str, Any]:
    """Build the required persistent thread pointer plus the loop safety limit."""

    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
    }


# SQLite is a small database stored in one local file.  Reopening this module in
# a later Python process points LangGraph at the same saved threads.
CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
_checkpoint_connection = sqlite3.connect(
    CHECKPOINT_PATH,
    check_same_thread=False,
)
# Checkpoints contain our Pydantic models.  Naming the exact local types the
# serializer may reconstruct avoids a broad deserialization permission.
_allowed_checkpoint_types = [
    ("connectors.base", "ConnectorAnswer"),
    ("connectors.base", "GroundedClaim"),
    ("connectors.base", "SourceCitation"),
    ("graph", "AuditEntry"),
    ("graph", "TrialGateEvaluation"),
    ("schemas", "Criterion"),
    ("schemas", "CriterionFinding"),
    ("schemas", "FactCategory"),
    ("schemas", "GateOutcome"),
    ("schemas", "GateResult"),
    ("schemas", "TrialRecord"),
]
_checkpoint_serializer = JsonPlusSerializer(
    allowed_msgpack_modules=_allowed_checkpoint_types
)
checkpointer = SqliteSaver(
    _checkpoint_connection,
    serde=_checkpoint_serializer,
)
graph = build_graph(checkpointer)

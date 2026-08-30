"""Streamlit interface for the checkpointed RarePath workflow.

Start it with:
    streamlit run app.py

Streamlit reruns this Python file after each click. Values placed in
`st.session_state` survive those reruns, which is why the graph thread ID and
the latest checkpointed result live there.
"""

from __future__ import annotations

import json
import re
from enum import Enum
from typing import Any
from uuid import uuid4

import streamlit as st
from langgraph.types import Command
from pydantic import BaseModel

from connectors.base import NOT_STATED
from graph import graph, thread_config
from tools.ctgov import age_input_to_days


st.set_page_config(
    page_title="RarePath",
    page_icon="🧭",
    layout="wide",
)


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field whether LangGraph returned a Pydantic model or dictionary."""

    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _display_value(value: Any) -> str:
    """Make lists, dictionaries, enums, and nulls readable in a table cell."""

    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, Enum):
        value = value.value
    if value is None:
        return "Not provided"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _prior_therapy_list(raw_value: str) -> list[str]:
    """Turn comma- or line-separated therapy names into a clean list."""

    return [
        item.strip()
        for item in re.split(r"[,\n]", raw_value)
        if item.strip()
    ]


def _start_graph(case: dict[str, Any]) -> None:
    """Create a new durable thread and run it until LangGraph interrupts."""

    thread_id = str(uuid4())
    st.session_state.thread_id = thread_id
    st.session_state.run_error = None
    config = thread_config(thread_id)
    config["configurable"]["pathway_question"] = (
        "Who initiates a single-patient request?"
    )
    try:
        with st.spinner("Retrieving trials and official country guidance…"):
            st.session_state.graph_state = graph.invoke(
                {"case": case, "search_countries": [case["country"]]},
                config=config,
            )
    except Exception as error:  # Show a usable error instead of a blank page.
        st.session_state.graph_state = None
        st.session_state.run_error = str(error)


def _resume_graph(decision: str) -> None:
    """Continue the saved thread with one human-review decision."""

    thread_id = st.session_state.get("thread_id")
    if not thread_id:
        st.session_state.run_error = "No saved graph thread is available."
        return
    st.session_state.run_error = None
    try:
        with st.spinner("Resuming the saved review…"):
            st.session_state.graph_state = graph.invoke(
                Command(resume=decision),
                config=thread_config(thread_id),
            )
    except Exception as error:
        st.session_state.run_error = str(error)


def render_intake() -> None:
    """Render only de-identified clinical inputs—never identifier fields."""

    st.header("Intake")
    st.info(
        "No identifying information is collected. Do not enter names, dates of "
        "birth, contact details, hospitals, or record numbers."
    )
    with st.form("intake_form"):
        disease_term = st.text_input(
            "Disease term",
            value="Spinal Muscular Atrophy",
        )
        age_column, unit_column = st.columns([2, 1])
        with age_column:
            age = st.number_input("Age", min_value=0, value=34, step=1)
        with unit_column:
            age_unit = st.selectbox("Age unit", ("years", "months"))

        sex_column, country_column = st.columns(2)
        with sex_column:
            sex = st.selectbox("Sex", ("FEMALE", "MALE"))
        with country_column:
            country = st.selectbox("Country", ("United States", "Canada"))

        gene_column, variant_column = st.columns(2)
        with gene_column:
            gene = st.text_input("Gene (optional)")
        with variant_column:
            variant = st.text_input("Variant (optional)")

        prior_therapies = st.text_area(
            "Prior therapies (optional)",
            help="Separate therapy names with commas or new lines.",
        )
        notes = st.text_area(
            "Notes (optional — clinical details only, no identifiers)",
            help=(
                "Do not include a name, birth date, phone, email, hospital, "
                "address, or medical record number."
            ),
        )
        submitted = st.form_submit_button(
            "Run screening",
            type="primary",
            width="stretch",
        )

    if submitted:
        case = {
            "disease_term": disease_term.strip(),
            "age_days": age_input_to_days(int(age), age_unit),
            "sex": sex,
            "country": country,
            "gene": gene.strip() or None,
            "variant": variant.strip() or None,
            "prior_therapies": _prior_therapy_list(prior_therapies),
            "notes": notes.strip() or None,
        }
        _start_graph(case)
        st.rerun()


def render_retrieval_summary(state: dict[str, Any]) -> None:
    """Keep all three condition tiers visible, including excluded trials."""

    st.subheader("1. Retrieval summary")
    columns = st.columns(3)
    columns[0].metric("Confirmed", len(state.get("confirmed_trials", [])))
    columns[1].metric("Related", len(state.get("related_trials", [])))
    columns[2].metric("Excluded", state.get("excluded_count", 0))
    st.caption(
        "Excluded trials were filtered out because their listed conditions were "
        "classified as unrelated to the target disease."
    )


def render_trial_shortlist(state: dict[str, Any]) -> None:
    """Show every confirmed trial and every underlying structured gate result."""

    st.subheader("2. Trial shortlist")
    trials = state.get("confirmed_trials", [])
    gate_evaluations = state.get("gate_results", {})
    if not trials:
        st.info("No condition-confirmed trials were retrieved.")
        return

    for trial in trials:
        trial_id = _field(trial, "nct_id")
        evaluation = gate_evaluations.get(trial_id)
        verdict = _field(evaluation, "verdict", "NOT SCREENED")
        with st.expander(
            f"{trial_id} · {_field(trial, 'title')} — {verdict}",
            expanded=False,
        ):
            rows = []
            for gate in _field(evaluation, "results", []):
                rows.append(
                    {
                        "Gate": _field(gate, "gate_name"),
                        "Outcome": _display_value(_field(gate, "outcome")),
                        "Reason": _field(gate, "reason"),
                        "Source field": _field(gate, "source_field"),
                        "Source value": _display_value(
                            _field(gate, "source_value")
                        ),
                    }
                )
            st.dataframe(rows, width="stretch", hide_index=True)


def render_matrix(state: dict[str, Any]) -> None:
    """Render requirements for one selected confirmed trial without judging it."""

    st.subheader("3. Information-requirement matrix")
    st.markdown(
        "**This shows which facts each criterion requires. It does NOT assess "
        "eligibility.**"
    )
    trials = state.get("confirmed_trials", [])
    if not trials:
        st.info("There is no confirmed trial with criteria to display.")
        st.markdown("#### Missing facts")
        st.write("No trial criteria were available to identify missing facts.")
        return

    trial_labels = {
        _field(trial, "nct_id"): (
            f"{_field(trial, 'nct_id')} — {_field(trial, 'title')}"
        )
        for trial in trials
    }
    selected_id = st.selectbox(
        "Selected trial",
        options=list(trial_labels),
        format_func=lambda trial_id: trial_labels[trial_id],
    )
    findings = state.get("matrix", {}).get(selected_id, [])
    rows = []
    missing_categories: set[str] = set()
    for finding in findings:
        criterion = _field(finding, "criterion")
        category = _display_value(_field(finding, "fact_category"))
        present = _field(finding, "present_in_case")
        rows.append(
            {
                "Criterion": _field(criterion, "text"),
                "Section": _field(criterion, "section"),
                "Fact category": category,
                "Covered by structured gate": _field(
                    finding, "covered_by_structured_gate"
                ),
                "Fact present in case": present,
            }
        )
        if present is not True:
            missing_categories.add(category)
    st.dataframe(rows, width="stretch", hide_index=True)

    st.markdown("#### Missing facts")
    if missing_categories:
        st.markdown(
            "\n".join(
                f"- [ ] {category}" for category in sorted(missing_categories)
            )
        )
    else:
        st.success("No missing fact categories were identified for this trial.")


def render_country_pathway(state: dict[str, Any]) -> None:
    """Show the connector's answer and every required citation field."""

    st.subheader("4. Country pathway")
    result = state.get("connector_result")
    if result is None:
        st.warning(NOT_STATED)
        return

    question = _field(result, "question")
    answer = _field(result, "answer", NOT_STATED)
    st.caption(f"Question: {question}")
    if _field(result, "refused", False):
        st.error(answer)
    elif answer == NOT_STATED:
        st.warning(f"**{NOT_STATED}**")
    else:
        st.markdown(f"**Answer:** {answer}")

    for number, claim in enumerate(_field(result, "claims", []), start=1):
        citation = _field(claim, "citation")
        st.markdown(f"##### Claim {number}")
        st.write(_field(claim, "claim"))
        st.write(f"Source: {_field(citation, 'source')}")
        st.markdown(
            f"URL: [{_field(citation, 'url')}]({_field(citation, 'url')})"
        )
        st.write(f"Retrieved: {_field(citation, 'retrieved_date')}")
        st.markdown(
            f"> Exact quoted sentence: “{_field(citation, 'exact_quoted_sentence')}”"
        )


def render_human_review(state: dict[str, Any]) -> None:
    """Resume the same checkpoint with exactly one of three review decisions."""

    if "__interrupt__" not in state:
        if state.get("human_decision") == "reject":
            st.warning("This screening was rejected. No brief was generated.")
        return

    st.header("Human review")
    interrupts = state.get("__interrupt__", [])
    if interrupts:
        payload = _field(interrupts[0], "value", interrupts[0])
        counts = _field(payload, "counts_by_verdict", {})
        st.write(
            "Verdicts — "
            f"passed: {counts.get('PASSED', 0)}, "
            f"needs review: {counts.get('NEEDS_REVIEW', 0)}, "
            f"failed: {counts.get('FAILED', 0)}"
        )
        st.write(f"Missing facts: {_field(payload, 'missing_facts', 0)}")

    approve_column, reject_column, more_column = st.columns(3)
    if approve_column.button("Approve", type="primary", width="stretch"):
        _resume_graph("approve")
        st.rerun()
    if reject_column.button("Reject", width="stretch"):
        _resume_graph("reject")
        st.rerun()
    if more_column.button("Request more evidence", width="stretch"):
        _resume_graph("request_more")
        st.rerun()


def render_brief(state: dict[str, Any]) -> None:
    """Display and download the approval-only Markdown brief."""

    brief = state.get("brief")
    if not brief:
        return
    st.header("Approved case brief")
    st.markdown(brief)
    thread_id = st.session_state.get("thread_id", "case")
    st.download_button(
        "Download brief as Markdown",
        data=brief,
        file_name=f"rarepath_case_brief_{thread_id[:8]}.md",
        mime="text/markdown",
        width="stretch",
    )


def render_results(state: dict[str, Any]) -> None:
    """Render the four requested result sections in a stable order."""

    st.header("Results")
    render_retrieval_summary(state)
    render_trial_shortlist(state)
    render_matrix(state)
    render_country_pathway(state)


def main() -> None:
    st.title("RarePath")
    st.caption(
        "De-identified clinical-trial screening and official country-pathway "
        "decision support"
    )
    render_intake()

    if st.session_state.get("run_error"):
        st.error(st.session_state.run_error)

    state = st.session_state.get("graph_state")
    if state:
        if state.get("error"):
            st.error(state["error"])
            return
        render_results(state)
        render_human_review(state)
        render_brief(state)


if __name__ == "__main__":
    main()

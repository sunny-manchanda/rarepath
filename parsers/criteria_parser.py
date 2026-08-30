"""Parse free-text trial eligibility criteria without dropping content."""

from __future__ import annotations

import re
from typing import Literal

from schemas import Criterion, TrialRecord


Section = Literal["INCLUSION", "EXCLUSION"]

# The fixture mostly uses plain or "Key" headers. It also contains cohort-
# specific inclusion headers, so those are accepted without changing the
# meaning of the INCLUSION/EXCLUSION section stored in Criterion.
SECTION_HEADER_RE = re.compile(
    r"^\s*(?:(?:key|cohort\s+\w+)\s+)?"
    r"(?P<section>inclusion|exclusion)\s+criteria\b\s*:?[ \t]*"
    r"(?P<trailing>.*)$",
    re.IGNORECASE,
)

# A backslash before a star or dash is also accepted because ClinicalTrials.gov
# sometimes returns Markdown-escaped bullets such as "\- item".
CRITERION_MARKER_RE = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?P<marker>\\?[*-]|\d+\.|[ivxlcdm]+[\)\]]|\([ivxlcdm]+\))"
    r"[ \t]*(?P<text>.*)$",
    re.IGNORECASE,
)


# parse_criteria has the requested list-only return type. This small report
# store lets callers inspect text that could not safely be assigned a section.
_UNPLACED_LINES_BY_TRIAL: dict[str, list[str]] = {}


def get_unplaced_lines(trial_id: str) -> list[str]:
    """Return a copy of the most recent unplaced-line report for a trial."""

    return list(_UNPLACED_LINES_BY_TRIAL.get(trial_id, []))


def _indent_width(whitespace: str) -> int:
    """Turn leading spaces and tabs into a comparable indentation width."""

    return len(whitespace.expandtabs(4))


def parse_criteria(trial: TrialRecord) -> list[Criterion]:
    """Split one trial's raw eligibility text into auditable criteria."""

    criteria: list[Criterion] = []
    unplaced: list[str] = []
    current_section: Section | None = None
    last_criterion_index: int | None = None
    # Each item is (indentation width, criterion index). It lets a dedented
    # bullet return to the correct parent level instead of becoming a child.
    nesting_stack: list[tuple[int, int]] = []

    def add_criterion(
        *,
        section: Section,
        text: str,
        had_marker: bool,
        indent: int = 0,
    ) -> None:
        nonlocal last_criterion_index

        parent_index: int | None = None
        if had_marker:
            while nesting_stack and nesting_stack[-1][0] >= indent:
                nesting_stack.pop()
            if nesting_stack:
                parent_index = nesting_stack[-1][1]

        criterion_index = len(criteria)
        criteria.append(
            Criterion(
                trial_id=trial.nct_id,
                section=section,
                text=text.strip(),
                index=criterion_index,
                parent_index=parent_index,
                had_marker=had_marker,
            )
        )
        last_criterion_index = criterion_index

        if had_marker:
            nesting_stack.append((indent, criterion_index))
        else:
            nesting_stack.clear()

    raw_text = trial.eligibility_criteria_raw or ""
    for line_number, raw_line in enumerate(raw_text.splitlines(), start=1):
        # Blank lines only separate blocks; they contain no criterion text.
        if not raw_line.strip():
            continue

        header_match = SECTION_HEADER_RE.match(raw_line)
        if header_match:
            current_section = header_match.group("section").upper()  # type: ignore[assignment]
            last_criterion_index = None
            nesting_stack.clear()

            trailing_text = header_match.group("trailing").strip()
            if trailing_text:
                add_criterion(
                    section=current_section,
                    text=trailing_text,
                    had_marker=False,
                )
            continue

        marker_match = CRITERION_MARKER_RE.match(raw_line)
        if marker_match and current_section is not None:
            add_criterion(
                section=current_section,
                text=marker_match.group("text"),
                had_marker=True,
                indent=_indent_width(marker_match.group("indent")),
            )
            continue

        if current_section is not None and last_criterion_index is not None:
            continuation = raw_line.strip()
            existing_text = criteria[last_criterion_index].text
            criteria[last_criterion_index].text = (
                f"{existing_text}\n{continuation}" if existing_text else continuation
            )
            continue

        report = f"line {line_number}: {raw_line}"
        unplaced.append(report)
        print(f"UNPLACED {trial.nct_id} {report}")

    _UNPLACED_LINES_BY_TRIAL[trial.nct_id] = unplaced
    return criteria

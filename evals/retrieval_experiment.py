"""Compare dense, sparse, and hybrid retrieval on ten fixed questions."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from rag.search_guidance import (  # noqa: E402
    SearchResult,
    dense_search,
    hybrid_search,
    sparse_search,
)


RESULTS_PATH = REPOSITORY_ROOT / "evals" / "retrieval_experiment_results.md"


@dataclass(frozen=True)
class ExperimentQuery:
    query: str
    query_type: str
    jurisdiction: str
    expected_file: str


QUERIES = [
    ExperimentQuery(
        "Form FDA 3926",
        "literal identifier",
        "United States",
        "us_fda_single_patient_expanded_access_request.md",
    ),
    ExperimentQuery(
        "EA eRequest",
        "literal identifier",
        "United States",
        "us_fda_expanded_access_information_for_physicians.md",
    ),
    ExperimentQuery(
        "C.08.010(1)(a)",
        "literal identifier",
        "Canada",
        "canada_special_access_program_guidance.md",
    ),
    ExperimentQuery(
        "Letter of Authorization",
        "literal identifier",
        "Canada",
        "canada_special_access_program_guidance.md",
    ),
    ExperimentQuery(
        "21 CFR 312",
        "literal identifier",
        "United States",
        "us_fda_expanded_access_information_for_physicians.md",
    ),
    ExperimentQuery(
        "who can ask for an unapproved medicine for a single patient",
        "semantic paraphrase",
        "Canada",
        "canada_request_drug_special_access_program.md",
    ),
    ExperimentQuery(
        "can the company refuse to supply the drug",
        "semantic paraphrase",
        "Canada",
        "canada_special_access_program_guidance.md",
    ),
    ExperimentQuery(
        "does an ethics committee have to approve this",
        "semantic paraphrase",
        "United States",
        "us_fda_single_patient_expanded_access_request.md",
    ),
    ExperimentQuery(
        "how do I submit a request in an emergency",
        "semantic paraphrase",
        "United States",
        "us_fda_single_patient_expanded_access_request.md",
    ),
    ExperimentQuery(
        "what does the regulator actually authorise",
        "semantic paraphrase",
        "Canada",
        "canada_special_access_program_guidance.md",
    ),
]


def _labels(results: list[SearchResult]) -> str:
    """Show each returned source file and its zero-based chunk number."""

    return ", ".join(
        f"{result.metadata['source_file']}#{result.metadata['chunk_index']}"
        for result in results
    )


def _hit(results: list[SearchResult], expected_file: str) -> bool:
    return any(
        result.metadata["source_file"] == expected_file for result in results[:3]
    )


def run_experiment() -> list[dict[str, object]]:
    """Execute all 30 searches and keep both rankings and hit judgments."""

    rows: list[dict[str, object]] = []
    for item in QUERIES:
        dense = dense_search(item.query, item.jurisdiction, 3)
        sparse = sparse_search(item.query, item.jurisdiction, 3)
        hybrid = hybrid_search(item.query, item.jurisdiction, 3)
        rows.append(
            {
                "item": item,
                "dense": dense,
                "sparse": sparse,
                "hybrid": hybrid,
                "dense_hit": _hit(dense, item.expected_file),
                "sparse_hit": _hit(sparse, item.expected_file),
                "hybrid_hit": _hit(hybrid, item.expected_file),
            }
        )
    return rows


def _yes_no(value: object) -> str:
    return "yes" if value else "no"


def print_table(rows: list[dict[str, object]]) -> None:
    """Print the requested compact hit table and the returned chunk details."""

    print(
        f"{'QUERY':<62} | {'TYPE':<19} | DENSE | SPARSE | HYBRID"
    )
    print(f"{'-' * 62}-+-{'-' * 19}-+-{'-' * 5}-+-{'-' * 6}-+-{'-' * 6}")
    for row in rows:
        item = row["item"]
        assert isinstance(item, ExperimentQuery)
        print(
            f"{item.query:<62} | {item.query_type:<19} | "
            f"{_yes_no(row['dense_hit']):<5} | "
            f"{_yes_no(row['sparse_hit']):<6} | "
            f"{_yes_no(row['hybrid_hit']):<6}"
        )

    print("\nTop-three file/chunk results")
    print("----------------------------")
    for row in rows:
        item = row["item"]
        assert isinstance(item, ExperimentQuery)
        print(f"\n{item.query} [{item.jurisdiction}]")
        for method in ("dense", "sparse", "hybrid"):
            results = row[method]
            assert isinstance(results, list)
            print(f"  {method:<6}: {_labels(results)}")


def save_markdown(rows: list[dict[str, object]]) -> None:
    """Write a durable report with a summary table and all top-three results."""

    lines = [
        "# Guidance retrieval experiment",
        "",
        "A hit means the expected source file appeared in the top three. All "
        "ranking happened after jurisdiction filtering.",
        "",
        "| Query | Query type | Dense hit | Sparse hit | Hybrid hit |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        item = row["item"]
        assert isinstance(item, ExperimentQuery)
        escaped_query = item.query.replace("|", "\\|")
        lines.append(
            f"| {escaped_query} | {item.query_type} | "
            f"{_yes_no(row['dense_hit'])} | {_yes_no(row['sparse_hit'])} | "
            f"{_yes_no(row['hybrid_hit'])} |"
        )

    lines.extend(["", "## Top-three results", ""])
    for row in rows:
        item = row["item"]
        assert isinstance(item, ExperimentQuery)
        lines.extend(
            [
                f"### {item.query}",
                "",
                f"- Query type: {item.query_type}",
                f"- Jurisdiction: {item.jurisdiction}",
                f"- Expected source: `{item.expected_file}`",
            ]
        )
        for method in ("dense", "sparse", "hybrid"):
            results = row[method]
            assert isinstance(results, list)
            lines.append(f"- {method.title()}: `{_labels(results)}`")
        lines.append("")

    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows = run_experiment()
    print_table(rows)
    save_markdown(rows)
    print(f"\nSaved Markdown report to {RESULTS_PATH}")


if __name__ == "__main__":
    main()


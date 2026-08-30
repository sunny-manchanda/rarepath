"""Shared contract and safety rules for country-specific connectors."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from rag.search_guidance import SearchResult, hybrid_search


NOT_STATED = "not stated in the available guidance"


class SourceCitation(BaseModel):
    """The complete provenance required for one exact source sentence."""

    source: str
    title: str
    url: str
    retrieved_date: str
    exact_quoted_sentence: str
    source_file: str
    chunk_id: str


class GroundedClaim(BaseModel):
    """One answer claim paired directly with the sentence that supports it."""

    claim: str
    citation: SourceCitation


class ConnectorAnswer(BaseModel):
    """Stable result shape returned by every jurisdiction connector."""

    requested_jurisdiction: str
    patient_search_country: str
    question: str
    answer: str
    claims: list[GroundedClaim] = Field(default_factory=list)
    refused: bool = False


@dataclass(frozen=True)
class EvidenceRule:
    """Safe instructions for locating an explicit sentence for one intent."""

    retrieval_query: str
    required_phrases: tuple[str, ...]


def _canonical_country(country: str) -> str:
    normalized = country.strip().casefold()
    if normalized in {"united states", "united states of america", "us", "usa"}:
        return "United States"
    if normalized == "canada":
        return "Canada"
    return country.strip()


def _normalize_text(text: str) -> str:
    return " ".join(text.casefold().split())


def _sentences(text: str) -> list[str]:
    """Split excerpts without rewriting them, so returned quotes remain exact."""

    pieces = re.split(r"(?<=[.!?])\s+(?=(?:[*_\[(]*[A-Z]))", text)
    return [piece.strip() for piece in pieces if piece.strip()]


class GuidanceConnector(ABC):
    """Contract: jurisdiction guard, retrieve locally, quote or abstain."""

    jurisdiction: ClassVar[str]

    def __init__(self, patient_search_country: str) -> None:
        self.patient_search_country = patient_search_country

    @abstractmethod
    def evidence_rule(self, question: str) -> EvidenceRule | None:
        """Return explicit evidence requirements for a supported question."""

    def _guard_refusal(self, question: str) -> ConnectorAnswer | None:
        patient_country = _canonical_country(self.patient_search_country)
        if patient_country == self.jurisdiction:
            return None
        return ConnectorAnswer(
            requested_jurisdiction=self.jurisdiction,
            patient_search_country=patient_country,
            question=question,
            answer=(
                f"Refused: requested connector country is {self.jurisdiction}, "
                f"but the patient's search country is {patient_country}."
            ),
            refused=True,
        )

    def _find_sentence(
        self,
        hits: list[SearchResult],
        phrases: tuple[str, ...],
    ) -> tuple[str, SearchResult] | None:
        normalized_phrases = tuple(_normalize_text(phrase) for phrase in phrases)
        for hit in hits:
            for sentence in _sentences(hit.text):
                normalized_sentence = _normalize_text(sentence)
                if any(phrase in normalized_sentence for phrase in normalized_phrases):
                    return sentence, hit
        return None

    def answer(self, question: str) -> ConnectorAnswer:
        """Answer only from an explicit same-jurisdiction source sentence."""

        refusal = self._guard_refusal(question)
        if refusal is not None:
            return refusal

        rule = self.evidence_rule(question)
        if rule is None:
            return ConnectorAnswer(
                requested_jurisdiction=self.jurisdiction,
                patient_search_country=_canonical_country(
                    self.patient_search_country
                ),
                question=question,
                answer=NOT_STATED,
            )

        hits = hybrid_search(rule.retrieval_query, self.jurisdiction, k=8)
        evidence = self._find_sentence(hits, rule.required_phrases)
        if evidence is None:
            return ConnectorAnswer(
                requested_jurisdiction=self.jurisdiction,
                patient_search_country=_canonical_country(
                    self.patient_search_country
                ),
                question=question,
                answer=NOT_STATED,
            )

        sentence, hit = evidence
        metadata = hit.metadata
        citation = SourceCitation(
            source=metadata["source"],
            title=metadata["title"],
            url=metadata["url"],
            retrieved_date=metadata["retrieved_date"],
            exact_quoted_sentence=sentence,
            source_file=metadata["source_file"],
            chunk_id=hit.chunk_id,
        )
        # The claim is the exact sentence itself.  That removes any opportunity
        # for the connector to add an unsupported interpretation.
        claim = GroundedClaim(claim=sentence, citation=citation)
        return ConnectorAnswer(
            requested_jurisdiction=self.jurisdiction,
            patient_search_country=_canonical_country(
                self.patient_search_country
            ),
            question=question,
            answer=sentence,
            claims=[claim],
        )


def question_intent(question: str) -> Literal["initiator", "manufacturer"] | None:
    """Recognize only the two pathway intents currently covered by Block 7."""

    normalized = _normalize_text(question)
    if ("who" in normalized or "initiat" in normalized) and (
        "request" in normalized or "ask" in normalized
    ):
        return "initiator"
    if "manufacturer" in normalized or "company" in normalized:
        if any(word in normalized for word in ("refuse", "supply", "provide")):
            return "manufacturer"
    return None


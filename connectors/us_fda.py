"""United States connector, restricted to FDA guidance in the local index."""

from __future__ import annotations

from connectors.base import EvidenceRule, GuidanceConnector, question_intent


class USFDAConnector(GuidanceConnector):
    jurisdiction = "United States"

    def evidence_rule(self, question: str) -> EvidenceRule | None:
        intent = question_intent(question)
        if intent == "initiator":
            return EvidenceRule(
                retrieval_query=(
                    "physician submits a Single Patient Expanded Access request "
                    "for an individual patient"
                ),
                required_phrases=(
                    "when a physician wants to submit a single patient expanded access request",
                    "the treating physician is the sponsor of the expanded access ind application",
                ),
            )
        if intent == "manufacturer":
            # FDA text says the physician must ensure willingness, but these
            # phrases require a direct statement about a right to refuse.  If
            # none is retrieved, the connector must abstain rather than infer.
            return EvidenceRule(
                retrieval_query=(
                    "manufacturer refuse decline no obligation final decision "
                    "supply investigational drug expanded access"
                ),
                required_phrases=(
                    "manufacturer may refuse",
                    "manufacturer can refuse",
                    "manufacturer is under no obligation",
                    "manufacturer has the final decision",
                    "cannot compel a manufacturer",
                ),
            )
        return None


"""Canada connector, restricted to Health Canada guidance in the local index."""

from __future__ import annotations

from connectors.base import EvidenceRule, GuidanceConnector, question_intent


class CanadaHealthConnector(GuidanceConnector):
    jurisdiction = "Canada"

    def evidence_rule(self, question: str) -> EvidenceRule | None:
        intent = question_intent(question)
        if intent == "initiator":
            return EvidenceRule(
                retrieval_query=(
                    "health or dental practitioner can request a drug through "
                    "the Special Access Program for a patient"
                ),
                required_phrases=(
                    "if you're a health or dental practitioner, you can request a drug",
                    "practitioners initiating requests on behalf of their patients",
                ),
            )
        if intent == "manufacturer":
            return EvidenceRule(
                retrieval_query=(
                    "manufacturer final decision whether drug supplied no obligation "
                    "Health Canada cannot compel"
                ),
                required_phrases=(
                    "manufacturers still have the final decision on whether the drug will be supplied",
                    "a manufacturer is under no obligation to sell an unauthorized drug",
                ),
            )
        return None


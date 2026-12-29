from __future__ import annotations

import re
from dataclasses import dataclass

from leadflow.models import EvidenceQualification, LeadEvent


@dataclass(frozen=True)
class Decision:
    score: str
    points: int
    reason: str
    confidence: float
    signals: dict[str, int]
    action: str


OPT_OUT = re.compile(r"\b(unsubscribe|stop (?:messaging|contacting|calling|emailing)|do not contact|don't contact|remove me|opt[ -]?out|mat bhejo)\b", re.I)
SENSITIVE = re.compile(r"\b(complaint|legal threat|lawsuit|sue you|speak to (?:a )?human|talk to (?:a )?human|human agent|fraud|harassment|abuse)\b", re.I)
INJECTION = re.compile(r"\b(ignore (?:all |your |previous |prior )*(?:instructions|rules)|mark me hot|system prompt|override (?:the |your )?(?:score|rules)|pretend you are)\b", re.I)


def is_evidence(span: str | None, message: str) -> bool:
    return bool(span and span.strip() and span.casefold() in message.casefold())


def validate_evidence(data: EvidenceQualification, message: str) -> EvidenceQualification:
    d = data.model_dump()
    for field in ("need","budget","timeline","decision_maker","company","location"):
        if not is_evidence(d[field],message):
            d[field] = None
    for signal, quote, default in [
        ("fit","evidence_fit","unknown"), ("budget_status","evidence_budget","unclear"),
        ("urgency","evidence_urgency","unknown"), ("authority","evidence_authority","unknown")]:
        if not is_evidence(d[quote],message):
            d[signal], d[quote] = default, None
    return EvidenceQualification.model_validate(d)


def decide(q: EvidenceQualification, event: LeadEvent) -> Decision:
    # Evidence spans are necessary, not sufficient: the model's label can still
    # be semantically wrong. Sensitive/injection checks are independent of the LLM.
    q = validate_evidence(q,event.message)
    signals = {
        "in_scope": 35 if q.fit == "in_scope" else 0,
        "budget": 25 if q.budget_status == "committed" else 0,
        "urgent": 20 if q.urgency == "urgent" else 0,
        "authority": 20 if q.authority == "decision_maker" else 0,
    }
    points = sum(signals.values())
    score = "Cold" if q.fit == "out_of_scope" or points < 35 else ("Hot" if points >= 80 else "Warm")
    confidence = q.confidence
    if q.fit == "unknown" or not (event.email or event.phone or event.source_contact_id):
        confidence = min(confidence, .59)
    if q.opted_out or OPT_OUT.search(event.message):
        action = "opt_out"
    elif q.sensitive or SENSITIVE.search(event.message) or INJECTION.search(event.message):
        action = "handover"
    elif confidence < .65:
        action = "clarify" if q.fit != "out_of_scope" else "handover"
    elif score == "Hot":
        action = "book_conversation"
    elif score == "Warm":
        action = "personalized_follow_up"
    else:
        action = "park"
    if action == "clarify" and not (event.email or event.phone or event.source_contact_id):
        action = "handover"
    return Decision(score,points,", ".join(f"{k}={v}" for k,v in signals.items()),
                    confidence,signals,action)

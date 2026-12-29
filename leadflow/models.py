from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Status(StrEnum):
    NEW = "new"
    QUALIFYING = "qualifying"
    SCORED = "scored"
    FOLLOW_UP_SENT = "follow_up_sent"
    HANDED_OVER = "handed_over"
    CLOSED = "closed"
    OPTED_OUT = "opted_out"


class LeadEvent(BaseModel):
    """Normalized, validated boundary between source adapters and the workflow."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: Literal["instagram", "website"]
    event_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=8000)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=32)
    source_contact_id: str | None = Field(default=None, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip().casefold()
        if value.count("@") != 1 or not all(value.split("@")):
            raise ValueError("Invalid email")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if not value:
            return None
        digits = "".join(c for c in value if c.isascii() and c.isdigit())
        if not 7 <= len(digits) <= 15:
            raise ValueError("Invalid phone; use country code")
        return "+" + digits


class Qualification(BaseModel):
    """The future LLM boundary. Unknown values stay null rather than invented."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    need: str | None = Field(default=None, max_length=1000)
    budget: str | None = Field(default=None, max_length=160)
    timeline: str | None = Field(default=None, max_length=160)
    decision_maker: str | None = Field(default=None, max_length=160)
    company: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=160)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=2)
    confidence: float = Field(ge=0, le=1)
    sensitive: bool = False
    opted_out: bool = False


class EvidenceQualification(BaseModel):
    """All strings must be verbatim evidence from the enquiry; null = unknown.

    The model extracts facts and flags; deterministic code makes routing decisions.
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    need: str | None
    budget: str | None
    timeline: str | None
    decision_maker: str | None
    company: str | None
    location: str | None
    fit: Literal["in_scope", "out_of_scope", "unknown"]
    budget_status: Literal["committed", "unclear", "none"]
    urgency: Literal["urgent", "flexible", "unknown"]
    authority: Literal["decision_maker", "not_decision_maker", "unknown"]
    evidence_fit: str | None
    evidence_budget: str | None
    evidence_urgency: str | None
    evidence_authority: str | None
    sensitive: bool
    opted_out: bool
    confidence: float = Field(ge=0, le=1)

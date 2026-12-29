from __future__ import annotations

from typing import Any
from leadflow.models import LeadEvent


def normalize_instagram(payload: dict[str, Any]) -> LeadEvent:
    """Synthetic DM payload, not a real Meta API contract."""
    sender = payload.get("sender", {})
    return LeadEvent(
        source="instagram",
        event_id=payload["id"],
        message=payload["text"],
        email=sender.get("email"),
        phone=sender.get("phone"),
        source_contact_id=sender.get("id"),
    )


def normalize_website(payload: dict[str, Any]) -> LeadEvent:
    """Synthetic web form payload."""
    contact = payload.get("contact", {})
    return LeadEvent(
        source="website",
        event_id=payload["submission_id"],
        message=payload["enquiry"],
        email=contact.get("email"),
        phone=contact.get("phone"),
        source_contact_id=contact.get("id"),
    )

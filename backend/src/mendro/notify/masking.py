"""Recipient masking helper for logs, audit records, and error summaries (Phase T8-6)."""

from __future__ import annotations

import re

_DIGITS_RE = re.compile(r"\D+")


def mask_recipient(channel: str, recipient: str) -> str:
    """Mask an email address or phone number before logging or persisting errors."""
    cleaned = recipient.strip()
    if channel == "email":
        if "@" not in cleaned:
            return "***"
        local, domain = cleaned.split("@", 1)
        if not local or not domain:
            return "***"
        return f"{local[0]}***@{domain}"
    if channel == "whatsapp":
        digits = _DIGITS_RE.sub("", cleaned)
        if len(digits) < 4:
            return "***"
        return f"***{digits[-4:]}"
    return "***"

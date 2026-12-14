"""Credential-safe rendering for monitor error text."""

from __future__ import annotations

import re

_SECRET_PATTERN = re.compile(
    r"(?i)\b(apikey|api[_-]?key|token|secret|client[_-]?secret|"
    r"password|passwd|key)=([^\s&,;]+)"
)
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")


def redact_error_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = _SECRET_PATTERN.sub(r"\1=***", value)
    text = _BEARER_PATTERN.sub("Bearer ***", text)
    text = " ".join(text.split())
    if len(text) > 240:
        text = text[:237] + "..."
    return text


__all__ = ["redact_error_text"]

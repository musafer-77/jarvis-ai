"""Credential-safe text rendering shared by logs, CLI and dashboard."""

from __future__ import annotations

import os
import re

_LABEL_BODY = (
    r"[A-Za-z0-9_-]*"
    r"(?:authorization|api[_-]?key|token|secret|password|passwd|passphrase|pin|otp)"
    r"[A-Za-z0-9_-]*"
    r"|(?:[A-Za-z0-9]+[_-])?key"
)
_LABELLED_SECRET = re.compile(
    r"(?i)(?<![A-Za-z0-9])("
    + _LABEL_BODY
    + r")\s*[:=]\s*([^\s&,;]+)"
)
_QUOTED_LABEL_SECRET = re.compile(
    r"(?i)([\"'])("
    + _LABEL_BODY
    + r")\1\s*:\s*([\"'])([^\"']*)\3"
)
_AUTHORIZATION = re.compile(
    r"(?i)\bAuthorization\b\s*[:=]\s*"
    r"(?:(?:Bearer|Basic|Digest)\s+)?[^\s&,;]+"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
    r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)
_JWT = re.compile(
    r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
)
_TELEGRAM = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b")
_TOKEN_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED]"),
    (
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
        "[REDACTED]",
    ),
    (
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
        "[REDACTED]",
    ),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "[REDACTED]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_SECRET_ENV_TOKENS = {
    "KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "PASSWD",
    "CREDENTIAL",
    "CREDENTIALS",
}
_MIN_ENV_SECRET = 8


def redact_text(
    value: str,
    *,
    limit: int | None = 240,
    preserve_newlines: bool = False,
) -> str:
    """Redact common secrets and optionally cap the result length."""
    if not isinstance(value, str):
        raise TypeError("redact_text expects a string.")
    if limit is not None and (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit < 4
    ):
        raise ValueError("redaction limit must be at least 4 or None.")

    text = _PRIVATE_KEY.sub("[REDACTED PRIVATE KEY]", value)
    text = _AUTHORIZATION.sub("Authorization=***", text)
    text = _QUOTED_LABEL_SECRET.sub(
        r'\1\2\1: "[REDACTED]"',
        text,
    )
    text = _LABELLED_SECRET.sub(r"\1=***", text)
    text = _BEARER.sub("Bearer ***", text)
    for pattern, replacement in _TOKEN_PATTERNS:
        text = pattern.sub(replacement, text)
    text = _JWT.sub("[REDACTED JWT]", text)
    text = _TELEGRAM.sub("[REDACTED TELEGRAM TOKEN]", text)
    for secret in _secret_env_values():
        text = text.replace(secret, "[REDACTED]")
    text = _CARD.sub(_redact_card, text)
    if preserve_newlines:
        text = "\n".join(" ".join(line.split()) for line in text.split("\n"))
    else:
        text = " ".join(text.split())
    if limit is not None and len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


def redact_error_text(
    value: str | None,
    *,
    limit: int = 240,
) -> str | None:
    """Redact optional error text while preserving ``None``."""
    if value is None:
        return None
    return redact_text(value, limit=limit)


def _secret_env_values() -> list[str]:
    values: set[str] = set()
    for name, value in os.environ.items():
        if len(value) < _MIN_ENV_SECRET:
            continue
        normalized = re.sub(r"[^A-Z0-9]", "", name.upper())
        if any(token in normalized for token in _SECRET_ENV_TOKENS):
            values.add(value)
    return sorted(values, key=len, reverse=True)


def _redact_card(match: re.Match[str]) -> str:
    digits = "".join(ch for ch in match.group(0) if ch.isdigit())
    if _luhn_valid(digits):
        return "[REDACTED CARD]"
    return match.group(0)


def _luhn_valid(digits: str) -> bool:
    total = 0
    parity = len(digits) % 2
    for index, char in enumerate(digits):
        number = ord(char) - 48
        if index % 2 == parity:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


__all__ = ["redact_error_text", "redact_text"]

"""Shared local-security seams for JARVIS."""

from jarvis_ext.security.hostguard import (
    HostGuardError,
    validate_dashboard_request,
)
from jarvis_ext.security.redaction import redact_error_text, redact_text
from jarvis_ext.security.untrusted import (
    DEFAULT_UNTRUSTED_LIMIT,
    MAX_UNTRUSTED_LIMIT,
    MIN_UNTRUSTED_LIMIT,
    UntrustedText,
    wrap_untrusted,
)

__all__ = [
    "DEFAULT_UNTRUSTED_LIMIT",
    "HostGuardError",
    "MAX_UNTRUSTED_LIMIT",
    "MIN_UNTRUSTED_LIMIT",
    "UntrustedText",
    "redact_error_text",
    "redact_text",
    "validate_dashboard_request",
    "wrap_untrusted",
]

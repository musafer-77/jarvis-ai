"""Shared local-security seams for JARVIS."""

from jarvis_ext.security.hostguard import (
    HostGuardError,
    validate_dashboard_request,
)
from jarvis_ext.security.redaction import redact_error_text, redact_text

__all__ = [
    "HostGuardError",
    "redact_error_text",
    "redact_text",
    "validate_dashboard_request",
]

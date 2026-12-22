"""Loopback Host/Origin validation for the local dashboard."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlsplit

_LOCAL_NAMES = {"localhost"}
_LOOPBACK_ADDRESSES = {"127.0.0.1", "::1"}


class HostGuardError(ValueError):
    """Raised when a dashboard request is not from the local origin."""


def validate_dashboard_request(
    headers: Mapping[str, str],
    *,
    host: str,
    port: int,
    require_origin: bool = False,
) -> None:
    """Reject foreign Host or Origin headers before serving dashboard data."""
    if (
        isinstance(port, bool)
        or not isinstance(port, int)
        or not 1 <= port <= 65535
    ):
        raise ValueError("dashboard port must be between 1 and 65535.")

    host_header = headers.get("Host")
    if not _allowed_host(host_header, host=host, port=port):
        raise HostGuardError("dashboard Host must be loopback.")

    origin = headers.get("Origin")
    if origin is None:
        if require_origin:
            raise HostGuardError(
                "dashboard Origin is required for local POST requests."
            )
        return
    if not _allowed_origin(origin, host=host, port=port):
        raise HostGuardError(
            "dashboard Origin must be loopback and same-port."
        )


def _allowed_host(
    value: str | None,
    *,
    host: str,
    port: int,
) -> bool:
    if value is None:
        return False
    parsed = _parse_host_port(value)
    if parsed is None:
        return False
    name, request_port = parsed
    if request_port is None:
        if port != 80:
            return False
    elif request_port != port:
        return False
    return _allowed_name(name, host=host)


def _allowed_origin(value: str, *, host: str, port: int) -> bool:
    try:
        parts = urlsplit(value)
        origin_port = parts.port
        hostname = parts.hostname
    except ValueError:
        return False
    if parts.scheme != "http":
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.path:
        return False
    if parts.query or parts.fragment:
        return False
    if origin_port is None:
        origin_port = 80
    if origin_port != port:
        return False
    if hostname is None:
        return False
    return _allowed_name(hostname.lower(), host=host)


def _allowed_name(name: str, *, host: str) -> bool:
    normalized = name.lower()
    return (
        normalized in _LOCAL_NAMES
        or normalized in _LOOPBACK_ADDRESSES
        or normalized == host.lower()
    )


def _parse_host_port(value: str) -> tuple[str, int | None] | None:
    raw = value.strip()
    if not raw or any(char in raw for char in "/?#"):
        return None
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            return None
        name = raw[1:end]
        rest = raw[end + 1 :]
        if not rest:
            return _validated_host(name, None)
        if not rest.startswith(":"):
            return None
        return _validated_host(name, rest[1:])
    if raw.count(":") > 1:
        return None
    name, separator, port_text = raw.partition(":")
    if separator:
        return _validated_host(name, port_text)
    return _validated_host(name, None)


def _validated_host(
    name: str,
    port_text: str | None,
) -> tuple[str, int | None] | None:
    if not name:
        return None
    if port_text is None:
        return name.lower(), None
    if not port_text.isdigit():
        return None
    port = int(port_text)
    if not 1 <= port <= 65535:
        return None
    return name.lower(), port


__all__ = ["HostGuardError", "validate_dashboard_request"]

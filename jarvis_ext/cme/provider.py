"""Loopback-only transport to the local CME market-data service."""

from __future__ import annotations

import http.client
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from jarvis_ext.cme.errors import CmeProviderError
from jarvis_ext.cme.types import (
    CME_DEFAULT_BASE_URL,
    CME_DEFAULT_MAX_RESPONSE_BYTES,
    CME_DEFAULT_TIMEOUT_SECONDS,
)
from jarvis_ext.security.redaction import redact_text

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_ALLOWED_PATHS = frozenset({"/gold", "/fedwatch", "/sofr-curve"})
_MAX_TIMEOUT_SECONDS = 60
_MIN_RESPONSE_BYTES = 1024
_MAX_RESPONSE_BYTES = 20_000_000


def validate_cme_base_url(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("CME base_url must be a non-empty string.")
    text = value.strip()
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise ValueError("CME base_url is not a valid URL.") from exc
    if parts.scheme.lower() != "http":
        raise ValueError("CME base_url must use http.")
    if parts.username is not None or parts.password is not None:
        raise ValueError("CME base_url must not include credentials.")
    host = (parts.hostname or "").lower()
    if host not in _ALLOWED_HOSTS:
        raise ValueError(
            "CME base_url must target a loopback host "
            "(127.0.0.1, localhost, or ::1)."
        )
    if parts.query or parts.fragment:
        raise ValueError("CME base_url must not include a query or fragment.")
    if parts.path not in ("", "/"):
        raise ValueError("CME base_url must not include a path.")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("CME base_url port must be between 1 and 65535.")
    host_text = f"[{host}]" if ":" in host else host
    netloc = f"{host_text}:{port}" if port is not None else host_text
    return f"http://{netloc}"


def _positive_int(value: object, name: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return value


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalCmeProvider:
    """Read fixed JSON endpoints from the local cookie-backed CME service."""

    def __init__(
        self,
        base_url: str = CME_DEFAULT_BASE_URL,
        *,
        timeout_seconds: int = CME_DEFAULT_TIMEOUT_SECONDS,
        max_response_bytes: int = CME_DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        self.base_url = validate_cme_base_url(base_url)
        self.timeout_seconds = _positive_int(
            timeout_seconds, "timeout_seconds", 1, _MAX_TIMEOUT_SECONDS
        )
        self.max_response_bytes = _positive_int(
            max_response_bytes,
            "max_response_bytes",
            _MIN_RESPONSE_BYTES,
            _MAX_RESPONSE_BYTES,
        )
        self._opener = build_opener(
            ProxyHandler({}),
            _NoRedirectHandler(),
        )

    def get_json(self, path: str) -> object:
        if path not in _ALLOWED_PATHS:
            raise CmeProviderError("unsupported CME service endpoint.")
        request = Request(
            self.base_url + path,
            headers={
                "Accept": "application/json",
                "User-Agent": "JARVIS/0.1 (+local CME context)",
            },
            method="GET",
        )
        try:
            with self._opener.open(
                request, timeout=self.timeout_seconds
            ) as response:
                status = response.status
                if status != 200:
                    raise CmeProviderError(
                        f"local CME service returned HTTP {status} for {path}."
                    )
                payload = response.read(self.max_response_bytes + 1)
        except HTTPError as exc:
            raise CmeProviderError(
                f"local CME service returned HTTP {exc.code} for {path}."
            ) from exc
        except (URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            reason = getattr(exc, "reason", None) or exc
            message = redact_text(
                f"local CME service request failed for {path}: {reason}",
                limit=240,
            )
            raise CmeProviderError(message) from exc
        if len(payload) > self.max_response_bytes:
            raise CmeProviderError(
                f"local CME service response for {path} exceeded "
                f"{self.max_response_bytes} bytes."
            )
        try:
            text = payload.decode("utf-8")
            return json.loads(text)
        except (UnicodeDecodeError, ValueError) as exc:
            raise CmeProviderError(
                f"local CME service returned invalid JSON for {path}."
            ) from exc


__all__ = [
    "LocalCmeProvider",
    "validate_cme_base_url",
]

"""Loopback HTTP server for the local JARVIS dashboard."""

from __future__ import annotations

import ipaddress
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from jarvis_ext.security import (
    HostGuardError,
    redact_text,
    validate_dashboard_request,
)
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.types import DashboardData, DashboardError

_CSS_PATH = Path(__file__).with_name("static") / "dashboard.css"
_JS_PATH = Path(__file__).with_name("static") / "dashboard.js"
_CACHE_SECONDS = 20.0
_LOGGER = logging.getLogger(__name__)


class DashboardServer:
    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
        refresh_seconds: float = _CACHE_SECONDS,
        loader: Callable[[], DashboardData] = load_dashboard,
    ) -> None:
        if host == "localhost":
            bind_host = "127.0.0.1"
        else:
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                raise ValueError(
                    "dashboard host must be a loopback address."
                ) from None
            if not address.is_loopback or address.version != 4:
                raise ValueError(
                    "dashboard host must be an IPv4 loopback address."
                )
            bind_host = str(address)
        if (
            isinstance(port, bool)
            or not isinstance(port, int)
            or not 0 <= port <= 65535
        ):
            raise ValueError("dashboard port must be between 0 and 65535.")
        if (
            isinstance(refresh_seconds, bool)
            or not isinstance(refresh_seconds, (int, float))
            or refresh_seconds < 0
        ):
            raise ValueError("dashboard refresh interval must be non-negative.")
        self.host = bind_host
        self.requested_port = port
        self.refresh_seconds = float(refresh_seconds)
        self._loader = loader
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cache: DashboardData | None = None
        self._cache_at = 0.0
        self._css: bytes | None = None
        self._js: bytes | None = None

    @property
    def port(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])
        return self.requested_port

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def data(self) -> DashboardData:
        with self._lock:
            now = time.monotonic()
            if (
                self._cache is None
                or now - self._cache_at >= self.refresh_seconds
            ):
                self._cache = self._loader()
                self._cache_at = now
            return self._cache

    def stylesheet(self) -> bytes:
        with self._lock:
            if self._css is None:
                self._css = _CSS_PATH.read_bytes()
            return self._css

    def script(self) -> bytes:
        with self._lock:
            if self._js is None:
                self._js = _JS_PATH.read_bytes()
            return self._js

    def bind(self) -> DashboardServer:
        if self._httpd is None:
            self._httpd = self._make_server()
        return self

    def start(self) -> DashboardServer:
        if self._thread is not None:
            return self
        httpd = self.bind()._httpd
        assert httpd is not None
        self._thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="jarvis-dashboard",
            daemon=True,
        )
        self._thread.start()
        return self

    def serve_forever(self) -> None:
        httpd = self.bind()._httpd
        assert httpd is not None
        try:
            httpd.serve_forever(poll_interval=0.25)
        finally:
            httpd.server_close()

    def shutdown(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()

    def close(self) -> None:
        self.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._httpd is not None:
            self._httpd.server_close()
        self._thread = None
        self._httpd = None

    def _make_server(self) -> ThreadingHTTPServer:
        if self._httpd is not None:
            raise DashboardError("dashboard server is already running.")
        httpd = ThreadingHTTPServer(
            (self.host, self.requested_port),
            _DashboardHandler,
        )
        httpd.daemon_threads = True
        httpd.dashboard = self  # type: ignore[attr-defined]
        return httpd


class _DashboardHandler(BaseHTTPRequestHandler):
    server_version = "JARVISDashboard/0.1"
    sys_version = ""

    def do_GET(self) -> None:
        dashboard = self._dashboard()
        try:
            validate_dashboard_request(
                self.headers,
                host=dashboard.host,
                port=dashboard.port,
            )
        except HostGuardError:
            self._send_problem(403, "Forbidden.")
            return
        parts = urlsplit(self.path)
        path = parts.path
        if path in ("/", "/index.html"):
            self._send_dashboard(_parse_window(parts.query))
        elif path == "/api/dashboard.json":
            self._send_json()
        elif path == "/static/dashboard.css":
            self._send_css()
        elif path == "/static/dashboard.js":
            self._send_js()
        elif path == "/healthz":
            self._send_bytes(
                200,
                "application/json; charset=utf-8",
                b'{"status":"ok"}',
                cache="no-store",
            )
        else:
            self._send_not_found()

    def _send_dashboard(self, snapshot_window: int | None) -> None:
        try:
            body = render_dashboard(
                self._dashboard().data(),
                snapshot_window=snapshot_window,
            ).encode("utf-8")
        except DashboardError as exc:
            self._send_problem(503, str(exc))
            return
        except Exception:
            _LOGGER.exception("dashboard render failed")
            self._send_problem(503, "Dashboard data is unavailable.")
            return
        self._send_bytes(
            200,
            "text/html; charset=utf-8",
            body,
            cache="no-store",
        )

    def _send_json(self) -> None:
        try:
            payload = self._dashboard().data().to_dict()
        except DashboardError as exc:
            self._send_problem(503, str(exc))
            return
        except Exception:
            _LOGGER.exception("dashboard JSON failed")
            self._send_problem(503, "Dashboard data is unavailable.")
            return
        body = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        self._send_bytes(
            200,
            "application/json; charset=utf-8",
            body,
            cache="no-store",
        )

    def _send_css(self) -> None:
        try:
            body = self._dashboard().stylesheet()
        except OSError:
            _LOGGER.exception("dashboard stylesheet missing")
            self._send_problem(500, "Stylesheet is unavailable.")
            return
        self._send_bytes(
            200,
            "text/css; charset=utf-8",
            body,
            cache="public, max-age=300",
        )

    def _send_js(self) -> None:
        try:
            body = self._dashboard().script()
        except OSError:
            _LOGGER.exception("dashboard script missing")
            self._send_problem(500, "Script is unavailable.")
            return
        self._send_bytes(
            200,
            "text/javascript; charset=utf-8",
            body,
            cache="public, max-age=300",
        )

    def _send_not_found(self) -> None:
        self._send_bytes(
            404,
            "text/plain; charset=utf-8",
            b"Not found.\n",
            cache="no-store",
        )

    def _send_problem(self, status: int, message: str) -> None:
        body = (redact_text(message).rstrip() + "\n").encode(
            "utf-8",
            errors="replace",
        )
        self._send_bytes(
            status,
            "text/plain; charset=utf-8",
            body,
            cache="no-store",
        )

    def _dashboard(self) -> DashboardServer:
        return self.server.dashboard  # type: ignore[attr-defined, no-any-return]

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        *,
        cache: str,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; script-src 'self'; "
            "img-src 'self' data:; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'",
        )
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def log_message(self, format: str, *args: object) -> None:
        return


def _parse_window(query: str) -> int | None:
    values = parse_qs(query).get("window")
    if not values:
        return None
    raw = values[0].strip().lower()
    if raw == "all":
        return 0
    if raw in ("12", "24", "48"):
        return int(raw)
    return None


__all__ = ["DashboardServer"]

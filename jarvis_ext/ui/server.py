"""Loopback HTTP server for the local JARVIS dashboard."""

from __future__ import annotations

import ipaddress
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Literal
from urllib.parse import parse_qs, urlsplit

from jarvis_ext.security import (
    HostGuardError,
    redact_text,
    validate_dashboard_request,
)
from jarvis_ext.ui.approvals import (
    MAX_APPROVAL_BODY_BYTES,
    ApprovalActionConflictError,
    ApprovalActionDisabledError,
    ApprovalActionNotFoundError,
    ApprovalActionUnavailableError,
    ApprovalActionValidationError,
    ApprovalActions,
    DashboardApprovalService,
    validate_approval_id,
)
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.memory import (
    MAX_MEMORY_BODY_BYTES,
    DashboardMemoryService,
    MemoryActionConflictError,
    MemoryActionDisabledError,
    MemoryActionNotFoundError,
    MemoryActionUnavailableError,
    MemoryActionValidationError,
    MemoryActions,
    validate_memory_id,
)
from jarvis_ext.ui.permissions import (
    MAX_PERMISSION_BODY_BYTES,
    DashboardPermissionService,
    PermissionActionDisabledError,
    PermissionActionNotFoundError,
    PermissionActionUnavailableError,
    PermissionActionValidationError,
    PermissionActions,
    validate_permission_key,
)
from jarvis_ext.ui.qa import (
    MAX_BODY_BYTES,
    MAX_QUESTION_CHARS,
    QaBusyError,
    QaError,
    QaQuestionError,
    QaService,
    QaUnavailableError,
    SnapshotQaService,
)
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.transcripts import (
    MAX_TRANSCRIPT_BODY_BYTES,
    DashboardTranscriptService,
    TranscriptActionDisabledError,
    TranscriptActionNotFoundError,
    TranscriptActionUnavailableError,
    TranscriptActionValidationError,
    TranscriptActions,
    validate_transcript_id,
)
from jarvis_ext.ui.types import DashboardData, DashboardError

_CSS_PATH = Path(__file__).with_name("static") / "dashboard.css"
_JS_PATH = Path(__file__).with_name("static") / "dashboard.js"
_CACHE_SECONDS = 20.0
_LOGGER = logging.getLogger(__name__)
_POST_ONLY_PATHS = frozenset(
    {
        "/api/qa",
        "/api/companion/approval/approve",
        "/api/companion/approval/deny",
        "/api/companion/approval/list",
        "/api/companion/memory/add",
        "/api/companion/memory/delete",
        "/api/companion/memory/list",
        "/api/companion/permission/list",
        "/api/companion/permission/revoke",
        "/api/companion/transcript/delete",
        "/api/companion/transcript/list",
        "/api/companion/transcript/search",
    }
)



class DashboardServer:
    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
        refresh_seconds: float = _CACHE_SECONDS,
        loader: Callable[[], DashboardData] = load_dashboard,
        qa: QaService | None = None,
        memory: MemoryActions | None = None,
        transcripts: TranscriptActions | None = None,
        approvals: ApprovalActions | None = None,
        permissions: PermissionActions | None = None,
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
        self._qa = qa
        self._memory = memory
        self._transcripts = transcripts
        self._approvals = approvals
        self._permissions = permissions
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

    def qa_service(self) -> QaService:
        with self._lock:
            if self._qa is None:
                self._qa = SnapshotQaService()
            return self._qa

    def memory_service(self) -> MemoryActions:
        with self._lock:
            if self._memory is None:
                self._memory = DashboardMemoryService()
            return self._memory

    def transcript_service(self) -> TranscriptActions:
        with self._lock:
            if self._transcripts is None:
                self._transcripts = DashboardTranscriptService()
            return self._transcripts

    def approval_service(self) -> ApprovalActions:
        with self._lock:
            if self._approvals is None:
                self._approvals = DashboardApprovalService()
            return self._approvals

    def permission_service(self) -> PermissionActions:
        with self._lock:
            if self._permissions is None:
                self._permissions = DashboardPermissionService()
            return self._permissions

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
        elif path in _POST_ONLY_PATHS:
            self._send_method_not_allowed()
        else:
            self._send_not_found()

    def do_POST(self) -> None:  # noqa: N802
        self._body_consumed = False
        dashboard = self._dashboard()
        try:
            validate_dashboard_request(
                self.headers,
                host=dashboard.host,
                port=dashboard.port,
                require_origin=True,
            )
        except HostGuardError:
            self._send_problem(403, "Forbidden.")
            return
        path = urlsplit(self.path).path
        if path == "/api/qa":
            self._handle_qa_post(dashboard)
        elif path == "/api/companion/approval/list":
            self._handle_approval_list_post(dashboard)
        elif path == "/api/companion/approval/approve":
            self._handle_approval_decision_post(
                dashboard,
                decision="approve",
            )
        elif path == "/api/companion/approval/deny":
            self._handle_approval_decision_post(
                dashboard,
                decision="deny",
            )
        elif path == "/api/companion/memory/add":
            self._handle_memory_add_post(dashboard)
        elif path == "/api/companion/memory/delete":
            self._handle_memory_delete_post(dashboard)
        elif path == "/api/companion/memory/list":
            self._handle_memory_list_post(dashboard)
        elif path == "/api/companion/permission/list":
            self._handle_permission_list_post(dashboard)
        elif path == "/api/companion/permission/revoke":
            self._handle_permission_revoke_post(dashboard)
        elif path == "/api/companion/transcript/list":
            self._handle_transcript_list_post(dashboard)
        elif path == "/api/companion/transcript/search":
            self._handle_transcript_search_post(dashboard)
        elif path == "/api/companion/transcript/delete":
            self._handle_transcript_delete_post(dashboard)
        else:
            self._send_not_found()

    def _handle_qa_post(self, dashboard: DashboardServer) -> None:
        payload = self._read_post_json(
            marker="qa",
            max_body=MAX_BODY_BYTES,
            too_large_message="Question request is too large.",
            read_error_message="Question request could not be read.",
        )
        if payload is None:
            return
        if set(payload) != {"question"}:
            self._send_problem(
                400,
                'Request body must contain only "question".',
            )
            return
        question = payload.get("question")
        if not isinstance(question, str):
            self._send_problem(400, "question must be text.")
            return
        if not question.strip():
            self._send_problem(400, "question must not be empty.")
            return
        if len(question) > MAX_QUESTION_CHARS:
            self._send_problem(
                400,
                f"question must be {MAX_QUESTION_CHARS} characters or fewer.",
            )
            return
        try:
            answer = dashboard.qa_service().ask(question)
        except QaQuestionError as exc:
            self._send_problem(400, str(exc))
            return
        except QaBusyError as exc:
            self._send_problem(429, str(exc))
            return
        except QaUnavailableError as exc:
            self._send_problem(503, str(exc))
            return
        except QaError:
            self._send_problem(503, "Snapshot Q&A is unavailable.")
            return
        except Exception:
            _LOGGER.error("snapshot Q&A failed")
            self._send_problem(503, "Snapshot Q&A is unavailable.")
            return
        self._send_json_payload(answer.to_dict())

    def _handle_approval_list_post(self, dashboard: DashboardServer) -> None:
        payload = self._read_approval_json("companion-approval-list")
        if payload is None:
            return
        if payload:
            self._send_problem(
                400,
                "Request body must be an empty JSON object.",
            )
            return

        def list_approvals() -> dict[str, object]:
            return dashboard.approval_service().list().to_dict()

        self._send_approval_result(list_approvals)

    def _handle_approval_decision_post(
        self,
        dashboard: DashboardServer,
        *,
        decision: Literal["approve", "deny"],
    ) -> None:
        payload = self._read_approval_json(f"companion-approval-{decision}")
        if payload is None:
            return
        if set(payload) != {"id"}:
            self._send_problem(
                400,
                'Request body must contain only "id".',
            )
            return
        try:
            approval_id = validate_approval_id(payload.get("id"))
        except ApprovalActionValidationError as exc:
            self._send_problem(400, str(exc))
            return

        def decide_approval() -> dict[str, object]:
            service = dashboard.approval_service()
            action = (
                service.approve(approval_id)
                if decision == "approve"
                else service.deny(approval_id)
            )
            return {"approval": action.to_dict()}

        self._send_approval_result(decide_approval)

    def _handle_memory_add_post(self, dashboard: DashboardServer) -> None:
        payload = self._read_memory_json("companion-memory-add")
        if payload is None:
            return
        if "content" not in payload or not set(payload) <= {
            "content",
            "kind",
            "tags",
        }:
            self._send_problem(
                400,
                'Request body must contain "content" and only optionally '
                '"kind" and "tags".',
            )
            return
        content = payload.get("content")
        if not isinstance(content, str):
            self._send_problem(400, "content must be text.")
            return
        kind = payload.get("kind", "fact")
        if not isinstance(kind, str):
            self._send_problem(400, "kind must be text.")
            return
        raw_tags = payload.get("tags", [])
        if not isinstance(raw_tags, list) or any(
            not isinstance(tag, str) for tag in raw_tags
        ):
            self._send_problem(400, "tags must be a list of text.")
            return
        tags = tuple(raw_tags)

        def add_memory() -> dict[str, object]:
            entry = dashboard.memory_service().add(
                content,
                kind=kind,
                tags=tags,
            )
            return {"memory": entry.to_dict()}

        self._send_memory_result(add_memory)

    def _handle_memory_delete_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_memory_json("companion-memory-delete")
        if payload is None:
            return
        if set(payload) != {"id"}:
            self._send_problem(
                400,
                'Request body must contain only "id".',
            )
            return
        try:
            memory_id = validate_memory_id(payload.get("id"))
        except MemoryActionValidationError as exc:
            self._send_problem(400, str(exc))
            return

        def delete_memory() -> dict[str, object]:
            deleted_id = dashboard.memory_service().delete(memory_id)
            return {"deleted": True, "id": deleted_id}

        self._send_memory_result(delete_memory)

    def _handle_memory_list_post(self, dashboard: DashboardServer) -> None:
        payload = self._read_memory_json("companion-memory-list")
        if payload is None:
            return
        if payload:
            self._send_problem(
                400,
                "Request body must be an empty JSON object.",
            )
            return

        def list_memories() -> dict[str, object]:
            return dashboard.memory_service().list().to_dict()

        self._send_memory_result(list_memories)

    def _handle_permission_list_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_permission_json("companion-permission-list")
        if payload is None:
            return
        if payload:
            self._send_problem(
                400,
                "Request body must be an empty JSON object.",
            )
            return

        def list_permissions() -> dict[str, object]:
            return dashboard.permission_service().list().to_dict()

        self._send_permission_result(list_permissions)

    def _handle_permission_revoke_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_permission_json("companion-permission-revoke")
        if payload is None:
            return
        if set(payload) != {"permission_key"}:
            self._send_problem(
                400,
                'Request body must contain only "permission_key".',
            )
            return
        try:
            permission_key = validate_permission_key(
                payload.get("permission_key")
            )
        except PermissionActionValidationError as exc:
            self._send_problem(400, str(exc))
            return

        def revoke_permission() -> dict[str, object]:
            revoked = dashboard.permission_service().revoke(permission_key)
            return {"revoked": True, "permission_key": revoked}

        self._send_permission_result(revoke_permission)

    def _handle_transcript_list_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_transcript_json("companion-transcript-list")
        if payload is None:
            return
        if payload:
            self._send_problem(
                400,
                "Request body must be an empty JSON object.",
            )
            return

        def list_transcripts() -> dict[str, object]:
            return dashboard.transcript_service().list().to_dict()

        self._send_transcript_result(list_transcripts)

    def _handle_transcript_search_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_transcript_json("companion-transcript-search")
        if payload is None:
            return
        if set(payload) != {"query"}:
            self._send_problem(
                400,
                'Request body must contain only "query".',
            )
            return
        query = payload.get("query")
        if not isinstance(query, str):
            self._send_problem(400, "query must be text.")
            return

        def search_transcripts() -> dict[str, object]:
            return dashboard.transcript_service().search(query).to_dict()

        self._send_transcript_result(search_transcripts)

    def _handle_transcript_delete_post(
        self,
        dashboard: DashboardServer,
    ) -> None:
        payload = self._read_transcript_json("companion-transcript-delete")
        if payload is None:
            return
        if set(payload) != {"id"}:
            self._send_problem(
                400,
                'Request body must contain only "id".',
            )
            return
        try:
            transcript_id = validate_transcript_id(payload.get("id"))
        except TranscriptActionValidationError as exc:
            self._send_problem(400, str(exc))
            return

        def delete_transcript() -> dict[str, object]:
            deleted_id = dashboard.transcript_service().delete(
                transcript_id
            )
            return {"deleted": True, "id": deleted_id}

        self._send_transcript_result(delete_transcript)

    def _read_approval_json(self, marker: str) -> dict[str, object] | None:
        return self._read_post_json(
            marker=marker,
            max_body=MAX_APPROVAL_BODY_BYTES,
            too_large_message="Companion approval request is too large.",
            read_error_message=(
                "Companion approval request could not be read."
            ),
        )

    def _read_memory_json(self, marker: str) -> dict[str, object] | None:
        return self._read_post_json(
            marker=marker,
            max_body=MAX_MEMORY_BODY_BYTES,
            too_large_message="Companion memory request is too large.",
            read_error_message=(
                "Companion memory request could not be read."
            ),
        )

    def _read_permission_json(
        self,
        marker: str,
    ) -> dict[str, object] | None:
        return self._read_post_json(
            marker=marker,
            max_body=MAX_PERMISSION_BODY_BYTES,
            too_large_message="Companion permission request is too large.",
            read_error_message=(
                "Companion permission request could not be read."
            ),
        )

    def _read_transcript_json(self, marker: str) -> dict[str, object] | None:
        return self._read_post_json(
            marker=marker,
            max_body=MAX_TRANSCRIPT_BODY_BYTES,
            too_large_message="Companion transcript request is too large.",
            read_error_message=(
                "Companion transcript request could not be read."
            ),
        )

    def _read_post_json(
        self,
        *,
        marker: str,
        max_body: int,
        too_large_message: str,
        read_error_message: str,
    ) -> dict[str, object] | None:
        if self.headers.get("X-JARVIS-Request") != marker:
            self._send_problem(403, "Forbidden.")
            return None
        if not _valid_json_content_type(
            self.headers.get("Content-Type")
        ):
            self._send_problem(
                415,
                "Content-Type must be application/json.",
            )
            return None
        if self.headers.get("Transfer-Encoding") is not None:
            self._send_problem(400, "Transfer-Encoding is not allowed.")
            return None
        if self.headers.get("Content-Encoding") is not None:
            self._send_problem(415, "Content-Encoding is not supported.")
            return None
        length = _content_length(self.headers)
        if length is None:
            self._send_problem(400, "Content-Length is required.")
            return None
        if length > max_body:
            self._send_problem(413, too_large_message)
            return None
        try:
            body = self.rfile.read(length)
        except OSError:
            self._send_problem(400, read_error_message)
            return None
        self._body_consumed = True
        if len(body) != length:
            self._send_problem(400, read_error_message)
            return None
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._send_problem(
                400,
                "Request body must be valid UTF-8 JSON.",
            )
            return None
        if not isinstance(payload, dict):
            self._send_problem(
                400,
                "Request body must be a JSON object.",
            )
            return None
        return payload

    def _send_approval_result(
        self,
        action: Callable[[], dict[str, object]],
    ) -> None:
        self._send_action_result(
            action,
            errors=(
                (ApprovalActionDisabledError, 403, None),
                (ApprovalActionValidationError, 400, None),
                (ApprovalActionConflictError, 409, None),
                (ApprovalActionNotFoundError, 404, None),
                (
                    ApprovalActionUnavailableError,
                    503,
                    "Companion approvals are unavailable.",
                ),
            ),
            log_message="companion approval action failed",
            unavailable_message="Companion approvals are unavailable.",
        )

    def _send_permission_result(
        self,
        action: Callable[[], dict[str, object]],
    ) -> None:
        self._send_action_result(
            action,
            errors=(
                (PermissionActionDisabledError, 403, None),
                (PermissionActionValidationError, 400, None),
                (PermissionActionNotFoundError, 404, None),
                (
                    PermissionActionUnavailableError,
                    503,
                    "Companion permissions are unavailable.",
                ),
            ),
            log_message="companion permission action failed",
            unavailable_message="Companion permissions are unavailable.",
        )

    def _send_memory_result(
        self,
        action: Callable[[], dict[str, object]],
    ) -> None:
        self._send_action_result(
            action,
            errors=(
                (MemoryActionDisabledError, 403, None),
                (MemoryActionValidationError, 400, None),
                (MemoryActionConflictError, 409, None),
                (MemoryActionNotFoundError, 404, None),
                (
                    MemoryActionUnavailableError,
                    503,
                    "Companion memory is unavailable.",
                ),
            ),
            log_message="companion memory action failed",
            unavailable_message="Companion memory is unavailable.",
        )

    def _send_transcript_result(
        self,
        action: Callable[[], dict[str, object]],
    ) -> None:
        self._send_action_result(
            action,
            errors=(
                (TranscriptActionDisabledError, 403, None),
                (TranscriptActionValidationError, 400, None),
                (TranscriptActionNotFoundError, 404, None),
                (
                    TranscriptActionUnavailableError,
                    503,
                    "Companion transcripts are unavailable.",
                ),
            ),
            log_message="companion transcript action failed",
            unavailable_message="Companion transcripts are unavailable.",
        )

    def _send_action_result(
        self,
        action: Callable[[], dict[str, object]],
        *,
        errors: tuple[tuple[type[Exception], int, str | None], ...],
        log_message: str,
        unavailable_message: str,
    ) -> None:
        try:
            payload = action()
        except Exception as exc:
            for error_type, status, message in errors:
                if isinstance(exc, error_type):
                    self._send_problem(
                        status,
                        message if message is not None else str(exc),
                    )
                    return
            _LOGGER.error("%s", log_message)
            self._send_problem(503, unavailable_message)
            return
        self._send_json_payload(payload)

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
        self._send_json_payload(payload)

    def _send_json_payload(self, payload: dict[str, object]) -> None:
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

    def _drain_pending_body(self) -> None:
        if self.command != "POST" or getattr(
            self, "_body_consumed", False
        ):
            return
        self._body_consumed = True
        length = _content_length(self.headers)
        unusable_framing = (
            self.headers.get("Transfer-Encoding") is not None
            or length is None
            or length > MAX_BODY_BYTES
        )
        if unusable_framing:
            remaining = MAX_BODY_BYTES
        elif length:
            remaining = length
        else:
            return
        try:
            deadline = time.monotonic() + 0.1
            reader = self.rfile.read
            if unusable_framing:
                reader = getattr(self.rfile, "read1", reader)
            while remaining > 0:
                timeout = min(0.1, deadline - time.monotonic())
                if timeout <= 0:
                    break
                self.connection.settimeout(timeout)
                chunk = reader(min(remaining, 8192))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            return

    def _send_not_found(self) -> None:
        self._drain_pending_body()
        self._send_bytes(
            404,
            "text/plain; charset=utf-8",
            b"Not found.\n",
            cache="no-store",
        )

    def _send_method_not_allowed(self) -> None:
        self._send_bytes(
            405,
            "text/plain; charset=utf-8",
            b"Method not allowed.\n",
            cache="no-store",
            extra_headers={"Allow": "POST"},
        )

    def _send_problem(self, status: int, message: str) -> None:
        self._drain_pending_body()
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
        extra_headers: dict[str, str] | None = None,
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
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'",
        )
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def log_message(self, format: str, *args: object) -> None:
        return


def _content_length(headers: object) -> int | None:
    get_all = getattr(headers, "get_all", None)
    if callable(get_all):
        values = get_all("Content-Length")
        if values is None:
            return None
    else:
        value = getattr(headers, "get", lambda _name: None)(
            "Content-Length"
        )
        values = [] if value is None else [value]
    if len(values) != 1:
        return None
    raw = str(values[0]).strip()
    if not raw.isdigit():
        return None
    return int(raw)


def _valid_json_content_type(value: str | None) -> bool:
    if not isinstance(value, str):
        return False
    parts = [part.strip() for part in value.split(";")]
    if not parts or parts[0].lower() != "application/json":
        return False
    seen_charset = False
    for param in parts[1:]:
        if not param:
            return False
        name, separator, raw = param.partition("=")
        if not separator or name.strip().lower() != "charset":
            return False
        if seen_charset:
            return False
        seen_charset = True
        if raw.strip().strip('"').lower() != "utf-8":
            return False
    return True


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

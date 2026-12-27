from __future__ import annotations

import http.client
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from jarvis_ext.alerts import AlertStateStore
from jarvis_ext.companion import (
    ActionRequest,
    ApprovalAction,
    ApprovalStore,
    CompanionConfig,
    CompanionService,
    MAX_ACTION_ID,
)
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.approvals import (
    APPROVAL_LIST_LIMIT,
    MAX_APPROVAL_BODY_BYTES,
    ApprovalActionConflictError,
    ApprovalActionDisabledError,
    ApprovalActionNotFoundError,
    ApprovalActionUnavailableError,
    ApprovalActionValidationError,
    ApprovalListResult,
    DashboardApprovalService,
    validate_approval_id,
    validate_approval_remember,
)
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.permissions import DashboardPermissionService
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer

NOW = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)
_ALLOWLIST = (
    ("draft_message", "low"),
    ("send_digest", "medium"),
    ("deploy", "high"),
)


class FakeClock:
    def __init__(self, value: datetime = NOW) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value

    def advance(self, *, hours: float = 0, minutes: float = 0) -> datetime:
        self.value = self.value + timedelta(hours=hours, minutes=minutes)
        return self.value


def _write_config(
    path: Path,
    *,
    enabled: bool = True,
    allowlist: tuple[tuple[str, str], ...] = _ALLOWLIST,
) -> Path:
    lines = [
        "[companion]",
        f"enabled = {str(enabled).lower()}",
        "voice = false",
    ]
    if allowlist:
        lines.append("[companion.allowlist]")
        lines.extend(f"{action} = '{tier}'" for action, tier in allowlist)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _approval_path(tmp_path: Path) -> Path:
    return tmp_path / "dashboard-approvals.sqlite3"


def _request(
    action_type: str = "draft_message",
    *,
    key: str = "draft_message:digest",
    summary: str = "Draft the morning digest",
    payload: dict[str, object] | None = None,
) -> ActionRequest:
    return ActionRequest(
        action_type=action_type,
        permission_key=key,
        summary=summary,
        payload=payload if payload is not None else {"channel": "local"},
    )


def _service(clock: FakeClock, path: Path) -> CompanionService:
    return CompanionService(
        CompanionConfig(enabled=True, allowlist=_ALLOWLIST),
        store=ApprovalStore(path),
        now=clock,
    )


def _seed(
    path: Path,
    clock: FakeClock,
    requests: list[ActionRequest],
    *,
    advance_minutes: int = 0,
) -> list[ApprovalAction]:
    service = _service(clock, path)
    actions: list[ApprovalAction] = []
    for index, request in enumerate(requests):
        if index and advance_minutes:
            clock.advance(minutes=advance_minutes)
        submission = service.submit(request)
        assert submission.action is not None
        actions.append(submission.action)
    return actions


def test_service_disabled_gating_creates_no_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(
        tmp_path / "disabled.toml",
        enabled=False,
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=FakeClock(),
    )
    with pytest.raises(ApprovalActionDisabledError):
        service.list()
    with pytest.raises(ApprovalActionDisabledError):
        service.approve(1)
    with pytest.raises(ApprovalActionDisabledError):
        service.deny(1)
    assert not approval_db.exists()


def test_service_absent_database_reads_and_decisions_are_read_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardApprovalService(
        config_path=config_path,
        now=FakeClock(),
    )

    result = service.list()

    assert result.approvals == ()
    assert result.total == 0
    assert result.limit == APPROVAL_LIST_LIMIT
    with pytest.raises(ApprovalActionNotFoundError):
        service.approve(1)
    with pytest.raises(ApprovalActionNotFoundError):
        service.deny(1)
    assert not approval_db.exists()


def test_service_list_approve_deny_round_trip_and_redaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(
                summary="Draft Authorization: Bearer abcdefghijklmnop",
                payload={
                    "channel": "local",
                    "note": "token=abcdefghijklmnop",
                },
            ),
            _request(
                "send_digest",
                key="send_digest:weekly",
                summary="Send the weekly digest",
            ),
        ],
        advance_minutes=5,
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    listed = service.list()

    assert listed.total == 2
    assert listed.limit == APPROVAL_LIST_LIMIT
    assert [item.id for item in listed.approvals] == [
        actions[0].id,
        actions[1].id,
    ]
    first = listed.approvals[0]
    assert "abcdefghijklmnop" not in first.summary
    assert "abcdefghijklmnop" not in json.dumps(first.payload)
    assert first.payload["channel"] == "local"
    assert listed.approvals[1].summary == "Send the weekly digest"

    approved = service.approve(actions[0].id)
    assert approved.status == "approved"
    assert approved.decided_at == "2026-12-26T08:05:00+00:00"
    denied = service.deny(actions[1].id)
    assert denied.status == "denied"
    assert service.list().total == 0
    store = ApprovalStore(approval_db)
    assert store.list_permissions() == ()
    events = store.events()
    assert "permission_remembered" not in [event.event for event in events]

    with pytest.raises(ApprovalActionConflictError):
        service.approve(actions[0].id)
    with pytest.raises(ApprovalActionConflictError):
        service.deny(actions[0].id)
    with pytest.raises(ApprovalActionNotFoundError):
        service.approve(999)


def test_service_list_is_bounded_to_soonest_expiring(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(summary=f"Pending request {index}")
            for index in range(APPROVAL_LIST_LIMIT + 5)
        ],
        advance_minutes=1,
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    result = service.list()

    assert result.total == APPROVAL_LIST_LIMIT + 5
    assert len(result.approvals) == APPROVAL_LIST_LIMIT
    assert result.limit == APPROVAL_LIST_LIMIT
    assert result.approvals[0].id == actions[0].id
    assert result.approvals[-1].id == actions[APPROVAL_LIST_LIMIT - 1].id


def test_service_approve_revalidates_allowlist_and_deny_still_works(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(
                "send_digest",
                key="send_digest:weekly",
                summary="Send the weekly digest",
            )
        ],
    )
    narrowed = _write_config(
        tmp_path / "narrowed.toml",
        allowlist=(("draft_message", "low"),),
    )
    service = DashboardApprovalService(
        config_path=narrowed,
        now=clock,
    )

    listed = service.list()
    assert [item.id for item in listed.approvals] == [actions[0].id]
    with pytest.raises(ApprovalActionConflictError, match="cannot be approved"):
        service.approve(actions[0].id)
    denied = service.deny(actions[0].id)
    assert denied.status == "denied"


def test_service_expired_actions_are_hidden_and_cannot_be_decided(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(approval_db, clock, [_request()])
    clock.advance(hours=25)
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    result = service.list()

    assert result.approvals == ()
    assert result.total == 0
    with pytest.raises(ApprovalActionConflictError, match="expired"):
        service.approve(actions[0].id)
    with pytest.raises(ApprovalActionConflictError, match="expired"):
        service.deny(actions[0].id)


def test_service_validation_and_unavailable_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardApprovalService(
        config_path=config_path,
        now=FakeClock(),
    )

    assert validate_approval_id(MAX_ACTION_ID) == MAX_ACTION_ID
    for bad_id in (
        0,
        -1,
        True,
        "1",
        None,
        MAX_ACTION_ID + 1,
        10**30,
    ):
        with pytest.raises(ApprovalActionValidationError):
            validate_approval_id(bad_id)
    with pytest.raises(ApprovalActionValidationError):
        service.approve(0)
    with pytest.raises(ApprovalActionValidationError):
        service.deny(True)
    with pytest.raises(ApprovalActionValidationError):
        service.approve(MAX_ACTION_ID + 1)
    with pytest.raises(ApprovalActionValidationError):
        service.deny(MAX_ACTION_ID + 1)

    bad_config = tmp_path / "bad.toml"
    bad_config.write_text("[companion\nenabled = maybe\n", encoding="utf-8")
    with pytest.raises(ApprovalActionUnavailableError):
        DashboardApprovalService(
            config_path=bad_config,
            now=FakeClock(),
        ).list()

    monkeypatch.setenv("JARVIS_COMPANION_DB", str(tmp_path))
    with pytest.raises(ApprovalActionUnavailableError):
        DashboardApprovalService(
            config_path=config_path,
            now=FakeClock(),
        ).list()


def test_service_corrupt_stored_payload_maps_to_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    _seed(approval_db, clock, [_request()])
    raw = sqlite3.connect(approval_db)
    try:
        raw.execute(
            "UPDATE approval_actions SET payload_json = 'not-json'"
        )
        raw.commit()
    finally:
        raw.close()
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    with pytest.raises(ApprovalActionUnavailableError):
        service.list()


def _load(tmp_path: Path, config_path: Path, *, companion_loader=None):
    return load_dashboard(
        config_path=config_path,
        history_store=SnapshotStore(tmp_path / "history.sqlite3"),
        alert_store=AlertStateStore(tmp_path / "alerts.sqlite3"),
        monitor_state_store=MonitorStateStore(tmp_path / "monitor.sqlite3"),
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
        cb_reserves_loader=lambda: None,
        cross_currency_loader=lambda: (),
        drivers_loader=lambda: (),
        forecast_scorecard_loader=lambda: None,
        companion_loader=companion_loader,
    )


def test_dashboard_default_load_omits_approvals_panel_and_content(
    tmp_path: Path,
) -> None:
    config_path = _write_config(
        tmp_path / "jarvis.toml",
        enabled=False,
    )
    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload = data.to_dict()

    assert "data-approvals" not in html
    assert "Companion approvals" not in html
    assert "Show pending approvals" not in html
    assert payload["companion"]["enabled"] is False
    assert "approvals" not in payload["companion"]


def test_dashboard_enabled_approvals_panel_is_on_demand_and_content_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    _seed(
        approval_db,
        FakeClock(),
        [
            _request(
                summary="PRIVATE-APPROVAL-SUMMARY",
                payload={"secret": "PRIVATE-APPROVAL-PAYLOAD"},
            )
        ],
    )

    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload_json = json.dumps(data.to_dict())

    assert data.companion is not None
    assert data.companion.enabled is True
    assert data.companion.pending == 1
    assert "PRIVATE-APPROVAL-SUMMARY" not in html
    assert "PRIVATE-APPROVAL-PAYLOAD" not in html
    assert "PRIVATE-APPROVAL-SUMMARY" not in payload_json
    assert "PRIVATE-APPROVAL-PAYLOAD" not in payload_json
    assert "data-approvals" in html
    assert "data-approval-list" in html
    assert "data-approval-entries hidden" in html
    assert "Show pending approvals" in html
    assert "Pending approval content is fetched only when you request it." in html
    assert (
        "low/medium decisions can be remembered here and revoked in "
        "Companion permissions." in html
    )
    assert "<form" not in html.lower()
    assert 'method="post"' not in html.lower()


def test_dashboard_assets_wire_guarded_approval_actions() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.js"
    ).read_text(encoding="utf-8")
    styles = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")

    for path in (
        "/api/companion/approval/list",
        "/api/companion/approval/approve",
        "/api/companion/approval/deny",
    ):
        assert path in script
    for marker in (
        "companion-approval-list",
        "companion-approval-approve",
        "companion-approval-deny",
    ):
        assert marker in script
    assert "setupApprovalActions" in script
    assert "requestDashboardAction" in script
    assert "setupAutoRefresh(shouldPause)" in script
    assert "new AbortController()" in script
    assert "textContent" in script
    assert "innerHTML" not in script
    assert "Confirm approve" in script
    assert "Confirm deny" in script
    assert "data-approval-approve-id" in script
    assert "data-approval-deny-id" in script
    assert "data-approval-remember-id" in script
    assert "data-approval-remember-locked" in script
    assert "Remember decision" in script
    assert "Remember selection changed." in script
    assert "remember: true" in script
    assert "approval-remember" in script
    assert ".approval-actions" in styles
    assert ".approval-entry" in styles
    assert ".approval-approve" in styles
    assert ".approval-deny" in styles
    assert ".approval-remember" in styles
    assert ".approval-payload" in styles


class _StubApprovals:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.listed = 0
        self.approved: list[int] = []
        self.denied: list[int] = []
        self.remembered: list[tuple[str, int, bool]] = []

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error

    def _action(self, *, action_id: int, status: str) -> ApprovalAction:
        return ApprovalAction(
            id=action_id,
            action_type="draft_message",
            tier="low",
            permission_key="draft_message:digest",
            summary="Draft the morning digest",
            payload={"channel": "local"},
            status=status,  # type: ignore[arg-type]
            created_at="2026-12-26T08:00:00+00:00",
            expires_at="2026-12-27T08:00:00+00:00",
            decided_at=(
                "2026-12-26T08:05:00+00:00"
                if status in ("approved", "denied")
                else None
            ),
        )

    def list(self) -> ApprovalListResult:
        self._raise()
        self.listed += 1
        action = self._action(action_id=3, status="pending")
        return ApprovalListResult(approvals=(action,), total=1)

    def approve(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        self._raise()
        self.approved.append(approval_id)
        self.remembered.append(("approve", approval_id, remember))
        return self._action(action_id=approval_id, status="approved")

    def deny(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        self._raise()
        self.denied.append(approval_id)
        self.remembered.append(("deny", approval_id, remember))
        return self._action(action_id=approval_id, status="denied")


def _no_dashboard() -> Any:
    raise AssertionError(
        "dashboard data must not load for approval actions"
    )


@contextmanager
def _server(approvals: _StubApprovals | Any | None, *, permissions: Any | None = None):
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=_no_dashboard,
        approvals=approvals,
        permissions=permissions,
    ).start()
    try:
        yield server
    finally:
        server.close()


def _request_http(
    server: DashboardServer,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, http.client.HTTPMessage, bytes]:
    connection = http.client.HTTPConnection(
        "127.0.0.1",
        server.port,
        timeout=5.0,
    )
    try:
        connection.putrequest(
            method,
            path,
            skip_host=True,
            skip_accept_encoding=True,
        )
        for name, value in (headers or {}).items():
            connection.putheader(name, value)
        connection.endheaders()
        if body:
            connection.send(body)
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def _headers(
    server: DashboardServer,
    body: bytes,
    *,
    marker: str = "companion-approval-list",
    origin: str | None = None,
    host: str | None = None,
) -> dict[str, str]:
    return {
        "Host": host if host is not None else f"127.0.0.1:{server.port}",
        "Origin": (
            origin
            if origin is not None
            else f"http://127.0.0.1:{server.port}"
        ),
        "X-JARVIS-Request": marker,
        "Content-Type": "application/json",
        "Content-Length": str(len(body)),
    }


def _post_approval(
    server: DashboardServer,
    path: str,
    marker: str,
    payload: object,
    *,
    headers: dict[str, str | None] | None = None,
) -> tuple[int, http.client.HTTPMessage, bytes]:
    body = json.dumps(payload).encode("utf-8")
    request_headers = _headers(server, body, marker=marker)
    if headers is not None:
        for name, value in headers.items():
            if value is None:
                request_headers.pop(name, None)
            else:
                request_headers[name] = value
    return _request_http(
        server,
        "POST",
        path,
        headers=request_headers,
        body=body,
    )


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        ("/api/companion/approval/list", "companion-approval-list", {}),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 1},
        ),
    ],
)
@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"Origin": None}, 403),
        ({"Origin": "http://example.com"}, 403),
        ({"Origin": "null"}, 403),
        ({"Host": "example.com"}, 403),
        ({"X-JARVIS-Request": None}, 403),
        ({"X-JARVIS-Request": "companion-memory-list"}, 403),
        ({"Content-Type": "text/plain"}, 415),
        ({"Transfer-Encoding": "chunked"}, 400),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": None}, 400),
    ],
)
def test_server_approval_routes_reject_guard_violations(
    path: str,
    marker: str,
    payload: object,
    override: dict[str, str | None],
    expected: int,
) -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        status, _, _ = _post_approval(
            server,
            path,
            marker,
            payload,
            headers=override,
        )
    assert status == expected
    assert stub.listed == 0
    assert stub.approved == []
    assert stub.denied == []


def test_server_approval_routes_reject_oversized_bodies() -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        body = b"x" * (MAX_APPROVAL_BODY_BYTES + 1)
        headers = _headers(
            server,
            body,
            marker="companion-approval-approve",
        )
        status, _, response = _request_http(
            server,
            "POST",
            "/api/companion/approval/approve",
            headers=headers,
            body=body,
        )
    assert status == 413
    assert b"too large" in response
    assert stub.approved == []


def test_server_approval_routes_method_and_unknown_path_boundaries() -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        host = f"127.0.0.1:{server.port}"
        for path in (
            "/api/companion/approval/list",
            "/api/companion/approval/approve",
            "/api/companion/approval/deny",
        ):
            status, headers, body = _request_http(
                server,
                "GET",
                path,
                headers={"Host": host},
            )
            assert status == 405
            assert headers["Allow"] == "POST"
            assert body == b"Method not allowed.\n"
        body = b"{}"
        for path in (
            "/api/companion/approval/remember",
            "/api/companion/approval/permissions",
            "/api/companion/approval/revoke",
            "/api/companion/approval/submit",
        ):
            status, _, _ = _request_http(
                server,
                "POST",
                path,
                headers=_headers(
                    server,
                    body,
                    marker="companion-approval-list",
                ),
                body=body,
            )
            assert status == 404
    assert stub.listed == 0
    assert stub.approved == []
    assert stub.denied == []


def test_server_approval_list_and_decision_success_shapes_and_headers() -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        list_status, list_headers, list_body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        approve_status, approve_headers, approve_body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 9},
        )
        deny_status, deny_headers, deny_body = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 10},
        )
    assert list_status == 200
    assert list_headers["Content-Type"] == "application/json; charset=utf-8"
    assert list_headers["Cache-Control"] == "no-store"
    assert list_headers["X-Content-Type-Options"] == "nosniff"
    assert list_headers["X-Frame-Options"] == "DENY"
    assert "form-action 'none'" in list_headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in list_headers
    listed = json.loads(list_body)
    assert listed["total"] == 1
    assert listed["limit"] == APPROVAL_LIST_LIMIT
    assert listed["approvals"][0]["id"] == 3
    assert listed["approvals"][0]["summary"] == "Draft the morning digest"
    assert listed["approvals"][0]["payload"] == {"channel": "local"}
    assert stub.listed == 1
    assert approve_status == 200
    assert approve_headers["Cache-Control"] == "no-store"
    approval = json.loads(approve_body)["approval"]
    assert approval["id"] == 9
    assert approval["status"] == "approved"
    assert stub.approved == [9]
    assert deny_status == 200
    assert deny_headers["Cache-Control"] == "no-store"
    denied = json.loads(deny_body)["approval"]
    assert denied["id"] == 10
    assert denied["status"] == "denied"
    assert stub.denied == [10]
    assert stub.remembered == [
        ("approve", 9, False),
        ("deny", 10, False),
    ]


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        (
            "/api/companion/approval/list",
            "companion-approval-list",
            {"limit": 1},
        ),
        (
            "/api/companion/approval/list",
            "companion-approval-list",
            {"remember": True},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 0},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": True},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": "1"},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": MAX_ACTION_ID + 1},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1, "extra": 1},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1, "remember": "yes"},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1, "remember": 1},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1, "remember": None},
        ),
        (
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1, "remember": True, "extra": 1},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 0},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": True},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": "1"},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": MAX_ACTION_ID + 1},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 1, "extra": 1},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 1, "remember": "yes"},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 1, "remember": 0},
        ),
        (
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 1, "extra": True},
        ),
    ],
)
def test_server_approval_routes_reject_invalid_payload_shapes(
    path: str,
    marker: str,
    payload: object,
) -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        status, _, body = _post_approval(server, path, marker, payload)
    assert status == 400
    assert body.endswith(b"\n")
    assert stub.listed == 0
    assert stub.approved == []
    assert stub.denied == []


def test_server_approval_routes_reject_invalid_json_and_non_object() -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        headers = _headers(
            server,
            b"not-json",
            marker="companion-approval-list",
        )
        status, _, body = _request_http(
            server,
            "POST",
            "/api/companion/approval/list",
            headers=headers,
            body=b"not-json",
        )
        assert status == 400
        assert b"valid UTF-8 JSON" in body
        headers = _headers(
            server,
            b"[]",
            marker="companion-approval-list",
        )
        status, _, body = _request_http(
            server,
            "POST",
            "/api/companion/approval/list",
            headers=headers,
            body=b"[]",
        )
        assert status == 400
        assert b"JSON object" in body
    assert stub.listed == 0


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            ApprovalActionDisabledError(
                "Companion approval actions are disabled."
            ),
            403,
        ),
        (ApprovalActionValidationError("bad input"), 400),
        (ApprovalActionConflictError("already decided"), 409),
        (ApprovalActionNotFoundError("not found"), 404),
        (ApprovalActionUnavailableError("unavailable"), 503),
    ],
)
def test_server_approval_error_mapping(
    error: Exception,
    expected: int,
) -> None:
    stub = _StubApprovals(error=error)
    with _server(stub) as server:
        status, headers, body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1},
        )
    assert status == expected
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert body.endswith(b"\n")


def test_server_approval_unexpected_error_is_generic_and_redacted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stub = _StubApprovals(
        error=RuntimeError("Authorization: Bearer secretvalue12345")
    )
    with caplog.at_level(logging.ERROR):
        with _server(stub) as server:
            status, _, body = _post_approval(
                server,
                "/api/companion/approval/list",
                "companion-approval-list",
                {},
            )
    assert status == 503
    assert b"secretvalue12345" not in body
    assert b"Companion approvals are unavailable." in body
    assert "secretvalue12345" not in caplog.text


def test_server_approval_real_service_rejects_out_of_range_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    clock = FakeClock()
    config = _write_config(tmp_path / "enabled.toml")
    actions = _seed(approval_db, clock, [_request()])

    with _server(
        DashboardApprovalService(config_path=config, now=clock)
    ) as server:
        for path, marker in (
            ("/api/companion/approval/approve", "companion-approval-approve"),
            ("/api/companion/approval/deny", "companion-approval-deny"),
        ):
            status, headers, body = _post_approval(
                server,
                path,
                marker,
                {"id": 10**30},
            )
            assert status == 400
            assert headers["Cache-Control"] == "no-store"
            assert body.endswith(b"\n")

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        assert status == 200
        listed = json.loads(body)
        assert listed["total"] == 1
        assert listed["approvals"][0]["id"] == actions[0].id
        assert listed["approvals"][0]["status"] == "pending"


def test_server_approval_real_service_disabled_and_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    clock = FakeClock()
    disabled_config = _write_config(
        tmp_path / "disabled.toml",
        enabled=False,
    )
    with _server(
        DashboardApprovalService(
            config_path=disabled_config,
            now=clock,
        )
    ) as server:
        status, _, body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        assert status == 403
        assert b"disabled" in body
        status, _, body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 1},
        )
        assert status == 403
        assert not approval_db.exists()

    config = _write_config(tmp_path / "enabled.toml")
    actions = _seed(
        approval_db,
        clock,
        [
            _request(
                summary="Draft Authorization: Bearer abcdefghijklmnop",
            ),
            _request(
                "send_digest",
                key="send_digest:weekly",
                summary="Send the weekly digest",
            ),
        ],
        advance_minutes=1,
    )
    with _server(
        DashboardApprovalService(config_path=config, now=clock)
    ) as server:
        status, _, body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        assert status == 200
        listed = json.loads(body)
        assert listed["total"] == 2
        assert "abcdefghijklmnop" not in json.dumps(listed)
        assert [item["id"] for item in listed["approvals"]] == [
            actions[0].id,
            actions[1].id,
        ]

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": actions[0].id},
        )
        assert status == 200
        assert json.loads(body)["approval"]["status"] == "approved"

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": actions[0].id},
        )
        assert status == 409
        assert b"cannot be approved" in body

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": actions[1].id},
        )
        assert status == 200
        assert json.loads(body)["approval"]["status"] == "denied"

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": actions[1].id},
        )
        assert status == 409
        assert b"cannot be denied" in body

        status, _, _ = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 999999},
        )
        assert status == 404
        status, _, body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        assert status == 200
        assert json.loads(body)["total"] == 0
    assert ApprovalStore(approval_db).list_permissions() == ()


def test_service_approve_deny_with_remember_saves_permissions_and_audit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(),
            _request(
                "send_digest",
                key="send_digest:weekly",
                summary="Send the weekly digest",
            ),
        ],
        advance_minutes=1,
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    approved = service.approve(actions[0].id, remember=True)
    denied = service.deny(actions[1].id, remember=True)

    assert approved.status == "approved"
    assert denied.status == "denied"
    store = ApprovalStore(approval_db)
    remembered = {
        item.permission_key: item for item in store.list_permissions()
    }
    assert set(remembered) == {
        "draft_message:digest",
        "send_digest:weekly",
    }
    assert remembered["draft_message:digest"].decision == "allow"
    assert remembered["draft_message:digest"].tier == "low"
    assert remembered["send_digest:weekly"].decision == "deny"
    assert remembered["send_digest:weekly"].tier == "medium"
    events = [
        event
        for event in store.events()
        if event.event == "permission_remembered"
    ]
    assert len(events) == 2
    assert {
        event.detail["permission_key"] for event in events
    } == set(remembered)


def test_service_remember_rejects_non_rememberable_tier_without_side_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(
                "deploy",
                key="deploy:release",
                summary="Deploy the release",
            )
        ],
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    with pytest.raises(
        ApprovalActionValidationError,
        match="only low and medium",
    ):
        service.approve(actions[0].id, remember=True)
    with pytest.raises(
        ApprovalActionValidationError,
        match="only low and medium",
    ):
        service.deny(actions[0].id, remember=True)

    store = ApprovalStore(approval_db)
    assert store.list_permissions() == ()
    assert "permission_remembered" not in [
        event.event for event in store.events()
    ]
    pending = service.list()
    assert [item.id for item in pending.approvals] == [actions[0].id]


def test_service_remember_validation_rejects_non_booleans_before_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(approval_db, clock, [_request()])
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    assert validate_approval_remember(True) is True
    assert validate_approval_remember(False) is False
    for bad in (1, 0, "true", None, [], {}):
        with pytest.raises(ApprovalActionValidationError):
            validate_approval_remember(bad)
        with pytest.raises(ApprovalActionValidationError):
            service.approve(actions[0].id, remember=bad)  # type: ignore[arg-type]
        with pytest.raises(ApprovalActionValidationError):
            service.deny(actions[0].id, remember=bad)  # type: ignore[arg-type]

    missing_db = tmp_path / "missing-approvals.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(missing_db))
    read_only = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )
    with pytest.raises(ApprovalActionValidationError):
        read_only.approve(1, remember="yes")  # type: ignore[arg-type]
    assert not missing_db.exists()
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    assert [item.id for item in service.list().approvals] == [
        actions[0].id
    ]
    assert ApprovalStore(approval_db).list_permissions() == ()


def test_service_remember_failures_write_no_permission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    actions = _seed(
        approval_db,
        clock,
        [
            _request(),
            _request(
                key="draft_message:other",
                summary="Draft the other digest",
            ),
        ],
        advance_minutes=1,
    )
    service = DashboardApprovalService(
        config_path=config_path,
        now=clock,
    )

    service.approve(actions[0].id, remember=True)
    with pytest.raises(ApprovalActionConflictError):
        service.approve(actions[0].id, remember=True)
    with pytest.raises(ApprovalActionConflictError):
        service.deny(actions[0].id, remember=True)
    clock.advance(hours=25)
    with pytest.raises(ApprovalActionConflictError, match="expired"):
        service.approve(actions[1].id, remember=True)
    with pytest.raises(ApprovalActionConflictError, match="expired"):
        service.deny(actions[1].id, remember=True)
    with pytest.raises(ApprovalActionNotFoundError):
        service.approve(999, remember=True)
    with pytest.raises(ApprovalActionNotFoundError):
        service.deny(999, remember=True)

    assert [
        item.permission_key
        for item in ApprovalStore(approval_db).list_permissions()
    ] == ["draft_message:digest"]


def test_server_approval_decision_routes_forward_remember_flag() -> None:
    stub = _StubApprovals()
    with _server(stub) as server:
        approve_status, _, approve_body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": 11, "remember": True},
        )
        deny_status, _, deny_body = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 12, "remember": True},
        )
        explicit_false_status, _, _ = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": 13, "remember": False},
        )
    assert approve_status == 200
    assert json.loads(approve_body)["approval"]["status"] == "approved"
    assert deny_status == 200
    assert json.loads(deny_body)["approval"]["status"] == "denied"
    assert explicit_false_status == 200
    assert stub.remembered == [
        ("approve", 11, True),
        ("deny", 12, True),
        ("deny", 13, False),
    ]


def test_server_approval_remember_round_trip_through_permission_routes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    clock = FakeClock()
    config = _write_config(tmp_path / "enabled.toml")
    actions = _seed(
        approval_db,
        clock,
        [
            _request(),
            _request(
                "send_digest",
                key="send_digest:weekly",
                summary="Send the weekly digest",
            ),
            _request(
                "deploy",
                key="deploy:release",
                summary="Deploy the release",
            ),
        ],
        advance_minutes=1,
    )
    approvals = DashboardApprovalService(config_path=config, now=clock)
    permissions = DashboardPermissionService(
        config_path=config,
        now=clock,
    )
    with _server(approvals, permissions=permissions) as server:
        status, _, body = _post_approval(
            server,
            "/api/companion/approval/approve",
            "companion-approval-approve",
            {"id": actions[0].id, "remember": True},
        )
        assert status == 200
        assert json.loads(body)["approval"]["status"] == "approved"

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/deny",
            "companion-approval-deny",
            {"id": actions[1].id, "remember": True},
        )
        assert status == 200
        assert json.loads(body)["approval"]["status"] == "denied"

        for path, marker in (
            ("/api/companion/approval/approve", "companion-approval-approve"),
            ("/api/companion/approval/deny", "companion-approval-deny"),
        ):
            status, _, body = _post_approval(
                server,
                path,
                marker,
                {"id": actions[2].id, "remember": True},
            )
            assert status == 400
            assert b"only low and medium" in body

        status, _, body = _post_approval(
            server,
            "/api/companion/approval/list",
            "companion-approval-list",
            {},
        )
        assert status == 200
        pending = json.loads(body)
        assert pending["total"] == 1
        assert [item["id"] for item in pending["approvals"]] == [
            actions[2].id
        ]

        status, headers, body = _post_approval(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        assert status == 200
        assert headers["Cache-Control"] == "no-store"
        listed = json.loads(body)
        assert listed["total"] == 2
        by_key = {
            item["permission_key"]: item
            for item in listed["permissions"]
        }
        assert set(by_key) == {
            "draft_message:digest",
            "send_digest:weekly",
        }
        assert by_key["draft_message:digest"]["decision"] == "allow"
        assert by_key["send_digest:weekly"]["decision"] == "deny"
        assert "deploy:release" not in json.dumps(listed)

        status, _, body = _post_approval(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
        )
        assert status == 200
        assert json.loads(body) == {
            "revoked": True,
            "permission_key": "draft_message:digest",
        }

        status, _, body = _post_approval(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        assert status == 200
        after = json.loads(body)
        assert after["total"] == 1
        assert [item["permission_key"] for item in after["permissions"]] == [
            "send_digest:weekly"
        ]
    stored = ApprovalStore(approval_db).list_permissions()
    assert [item.permission_key for item in stored] == [
        "send_digest:weekly"
    ]

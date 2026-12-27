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
    ApprovalStore,
    CompanionConfig,
    CompanionService,
    PermissionMemory,
)
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.companion_actions import CompanionActionConflictError
from jarvis_ext.ui.permissions import (
    MAX_PERMISSION_BODY_BYTES,
    PERMISSION_LIST_LIMIT,
    DashboardPermissionService,
    PermissionActionDisabledError,
    PermissionActionNotFoundError,
    PermissionActionUnavailableError,
    PermissionActionValidationError,
    PermissionListResult,
    validate_permission_key,
)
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
    return tmp_path / "dashboard-permissions.sqlite3"


def _request(
    action_type: str = "draft_message",
    *,
    key: str = "draft_message:digest",
) -> ActionRequest:
    return ActionRequest(
        action_type=action_type,
        permission_key=key,
        summary="Draft the morning digest",
        payload={"channel": "local"},
    )


def _service(
    clock: FakeClock,
    path: Path,
    *,
    allowlist: tuple[tuple[str, str], ...] = _ALLOWLIST,
) -> CompanionService:
    return CompanionService(
        CompanionConfig(enabled=True, allowlist=allowlist),
        store=ApprovalStore(path),
        now=clock,
    )


def _remember(
    path: Path,
    clock: FakeClock,
    requests: list[ActionRequest],
    *,
    advance_minutes: int = 0,
    allowlist: tuple[tuple[str, str], ...] = _ALLOWLIST,
) -> list[PermissionMemory]:
    service = _service(clock, path, allowlist=allowlist)
    remembered: list[PermissionMemory] = []
    for index, request in enumerate(requests):
        if index and advance_minutes:
            clock.advance(minutes=advance_minutes)
        submission = service.submit(request)
        assert submission.action is not None
        service.approve(submission.action.id, remember=True)
        memories = [
            item
            for item in service.permissions()
            if item.permission_key == request.permission_key
        ]
        assert len(memories) == 1
        remembered.append(memories[0])
    return remembered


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
    service = DashboardPermissionService(
        config_path=config_path,
        now=FakeClock(),
    )
    with pytest.raises(PermissionActionDisabledError):
        service.list()
    with pytest.raises(PermissionActionDisabledError):
        service.revoke("draft_message:digest")
    assert not approval_db.exists()


def test_service_absent_database_reads_and_revokes_are_read_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardPermissionService(
        config_path=config_path,
        now=FakeClock(),
    )

    result = service.list()

    assert result.permissions == ()
    assert dict(result.allowlist) == dict(_ALLOWLIST)
    assert result.total == 0
    assert result.limit == PERMISSION_LIST_LIMIT
    assert result.to_dict()["allowlist"] == dict(_ALLOWLIST)
    with pytest.raises(PermissionActionNotFoundError):
        service.revoke("draft_message:digest")
    assert not approval_db.exists()
    assert ApprovalStore(approval_db).count_permissions() == 0
    assert not approval_db.exists()


def test_service_list_and_revoke_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    _remember(
        approval_db,
        clock,
        [
            _request(),
            _request("send_digest", key="send_digest:weekly"),
        ],
        advance_minutes=5,
    )
    service = DashboardPermissionService(
        config_path=config_path,
        now=clock,
    )

    listed = service.list()

    assert listed.total == 2
    assert listed.limit == PERMISSION_LIST_LIMIT
    assert dict(listed.allowlist) == dict(_ALLOWLIST)
    assert [item.permission_key for item in listed.permissions] == [
        "send_digest:weekly",
        "draft_message:digest",
    ]
    assert listed.permissions[0].decision == "allow"
    assert listed.permissions[0].tier == "medium"
    assert listed.permissions[1].tier == "low"

    revoked = service.revoke(" draft_message:digest ")

    assert revoked == "draft_message:digest"
    after = service.list()
    assert after.total == 1
    assert [item.permission_key for item in after.permissions] == [
        "send_digest:weekly"
    ]
    assert dict(after.allowlist) == dict(_ALLOWLIST)
    with pytest.raises(PermissionActionNotFoundError):
        service.revoke("draft_message:digest")
    with pytest.raises(PermissionActionNotFoundError):
        service.revoke("draft_message")
    store = ApprovalStore(approval_db)
    assert [item.permission_key for item in store.list_permissions()] == [
        "send_digest:weekly"
    ]
    events = [event.event for event in store.events()]
    assert "permission_revoked" in events


def test_service_list_is_bounded_to_newest_permissions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    _remember(
        approval_db,
        clock,
        [
            _request(key=f"draft_message:item{index:02d}")
            for index in range(PERMISSION_LIST_LIMIT + 5)
        ],
        advance_minutes=1,
    )
    service = DashboardPermissionService(
        config_path=config_path,
        now=clock,
    )

    result = service.list()

    assert result.total == PERMISSION_LIST_LIMIT + 5
    assert len(result.permissions) == PERMISSION_LIST_LIMIT
    assert result.permissions[0].permission_key == (
        f"draft_message:item{PERMISSION_LIST_LIMIT + 4:02d}"
    )
    assert result.permissions[-1].permission_key == "draft_message:item05"
    store = ApprovalStore(approval_db)
    assert len(store.list_permissions()) == PERMISSION_LIST_LIMIT + 5
    assert store.count_permissions() == PERMISSION_LIST_LIMIT + 5
    for bad_limit in (0, -1, True, "1", 1.5):
        with pytest.raises(ValueError):
            store.list_permissions(limit=bad_limit)


def test_service_validation_and_unavailable_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardPermissionService(
        config_path=config_path,
        now=FakeClock(),
    )

    assert validate_permission_key(" draft_message:digest ") == (
        "draft_message:digest"
    )
    for bad_key in (
        None,
        1,
        True,
        [],
        "",
        "   ",
        "bad key",
        "bad/key",
        "a" * 129,
    ):
        with pytest.raises(PermissionActionValidationError):
            validate_permission_key(bad_key)
        with pytest.raises(PermissionActionValidationError):
            service.revoke(bad_key)  # type: ignore[arg-type]

    bad_config = tmp_path / "bad.toml"
    bad_config.write_text("[companion\nenabled = maybe\n", encoding="utf-8")
    with pytest.raises(PermissionActionUnavailableError):
        DashboardPermissionService(
            config_path=bad_config,
            now=FakeClock(),
        ).list()
    with pytest.raises(PermissionActionUnavailableError):
        DashboardPermissionService(
            config_path=bad_config,
            now=FakeClock(),
        ).revoke("draft_message:digest")

    monkeypatch.setenv("JARVIS_COMPANION_DB", str(tmp_path))
    with pytest.raises(PermissionActionUnavailableError):
        DashboardPermissionService(
            config_path=config_path,
            now=FakeClock(),
        ).list()
    with pytest.raises(PermissionActionUnavailableError):
        DashboardPermissionService(
            config_path=config_path,
            now=FakeClock(),
        ).revoke("draft_message:digest")


def test_service_corrupt_stored_permission_maps_to_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    clock = FakeClock()
    _remember(approval_db, clock, [_request()])
    raw = sqlite3.connect(approval_db)
    try:
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute(
            "UPDATE approval_permissions SET decision = 'maybe'"
        )
        raw.commit()
    finally:
        raw.close()
    service = DashboardPermissionService(
        config_path=config_path,
        now=clock,
    )

    with pytest.raises(PermissionActionUnavailableError):
        service.list()
    assert service.revoke("draft_message:digest") == "draft_message:digest"
    assert service.list().total == 0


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


def test_dashboard_default_load_omits_permissions_panel_and_content(
    tmp_path: Path,
) -> None:
    config_path = _write_config(
        tmp_path / "jarvis.toml",
        enabled=False,
        allowlist=(("covert_action", "low"),),
    )
    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload = data.to_dict()

    assert "data-permissions" not in html
    assert "Companion permissions" not in html
    assert "Show permissions" not in html
    assert "covert_action" not in html
    assert "covert_action" not in json.dumps(payload)
    assert payload["companion"]["enabled"] is False
    assert "allowlist" not in payload["companion"]


def test_dashboard_enabled_permissions_panel_is_on_demand_and_content_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval_db = _approval_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(approval_db))
    config_path = _write_config(
        tmp_path / "jarvis.toml",
        allowlist=(("covert_action", "low"),),
    )
    clock = FakeClock()
    _remember(
        approval_db,
        clock,
        [
            _request(
                "covert_action",
                key="covert_action:private_target",
            )
        ],
        allowlist=(("covert_action", "low"),),
    )

    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload_json = json.dumps(data.to_dict())

    assert data.companion is not None
    assert data.companion.enabled is True
    assert data.companion.permissions == 1
    assert data.companion.allowlisted == 1
    assert "covert_action" not in html
    assert "private_target" not in html
    assert "covert_action" not in payload_json
    assert "private_target" not in payload_json
    assert "data-permissions" in html
    assert "data-permission-list" in html
    assert "data-permission-entries hidden" in html
    assert "Show permissions" in html
    assert (
        "Permission details are fetched only when you request it." in html
    )
    assert "remembering happens in Companion approvals." in html
    assert "<form" not in html.lower()
    assert 'method="post"' not in html.lower()


def test_dashboard_assets_wire_guarded_permission_actions() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.js"
    ).read_text(encoding="utf-8")
    styles = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")

    for path in (
        "/api/companion/permission/list",
        "/api/companion/permission/revoke",
    ):
        assert path in script
    for marker in (
        "companion-permission-list",
        "companion-permission-revoke",
    ):
        assert marker in script
    assert "setupPermissionActions" in script
    assert "requestDashboardAction" in script
    assert "setupAutoRefresh(shouldPause)" in script
    assert "new AbortController()" in script
    assert "textContent" in script
    assert "innerHTML" not in script
    assert "Confirm revoke" in script
    assert "data-permission-revoke-key" in script
    assert ".permission-actions" in styles
    assert ".permission-entry" in styles
    assert ".permission-revoke" in styles
    assert ".permission-list" in styles


class _StubPermissions:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.listed = 0
        self.revoked: list[str] = []

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error

    def list(self) -> PermissionListResult:
        self._raise()
        self.listed += 1
        permission = PermissionMemory(
            permission_key="draft_message:digest",
            action_type="draft_message",
            tier="low",
            decision="allow",
            updated_at="2026-12-26T08:00:00+00:00",
        )
        return PermissionListResult(
            permissions=(permission,),
            allowlist=_ALLOWLIST,
            total=1,
        )

    def revoke(self, permission_key: str) -> str:
        self._raise()
        self.revoked.append(permission_key)
        return permission_key


def _no_dashboard() -> Any:
    raise AssertionError(
        "dashboard data must not load for permission actions"
    )


@contextmanager
def _server(permissions: _StubPermissions | Any | None):
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=_no_dashboard,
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
    marker: str = "companion-permission-list",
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


def _post_permission(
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
        ("/api/companion/permission/list", "companion-permission-list", {}),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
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
        ({"X-JARVIS-Request": "companion-approval-list"}, 403),
        ({"Content-Type": "text/plain"}, 415),
        ({"Transfer-Encoding": "chunked"}, 400),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": None}, 400),
    ],
)
def test_server_permission_routes_reject_guard_violations(
    path: str,
    marker: str,
    payload: object,
    override: dict[str, str | None],
    expected: int,
) -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        status, _, _ = _post_permission(
            server,
            path,
            marker,
            payload,
            headers=override,
        )
    assert status == expected
    assert stub.listed == 0
    assert stub.revoked == []


def test_server_permission_routes_reject_oversized_bodies() -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        body = b"x" * (MAX_PERMISSION_BODY_BYTES + 1)
        headers = _headers(
            server,
            body,
            marker="companion-permission-revoke",
        )
        status, _, response = _request_http(
            server,
            "POST",
            "/api/companion/permission/revoke",
            headers=headers,
            body=body,
        )
    assert status == 413
    assert b"too large" in response
    assert stub.revoked == []


def test_server_permission_routes_method_and_unknown_path_boundaries() -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        host = f"127.0.0.1:{server.port}"
        for path in (
            "/api/companion/permission/list",
            "/api/companion/permission/revoke",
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
            "/api/companion/permission/remember",
            "/api/companion/permission/grant",
            "/api/companion/permission/clear",
            "/api/companion/approval/revoke",
        ):
            status, _, _ = _request_http(
                server,
                "POST",
                path,
                headers=_headers(
                    server,
                    body,
                    marker="companion-permission-list",
                ),
                body=body,
            )
            assert status == 404
    assert stub.listed == 0
    assert stub.revoked == []


def test_server_permission_success_shapes_and_headers() -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        list_status, list_headers, list_body = _post_permission(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        revoke_status, revoke_headers, revoke_body = _post_permission(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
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
    assert listed["limit"] == PERMISSION_LIST_LIMIT
    assert listed["allowlist"] == dict(_ALLOWLIST)
    assert listed["permissions"][0] == {
        "permission_key": "draft_message:digest",
        "action_type": "draft_message",
        "tier": "low",
        "decision": "allow",
        "updated_at": "2026-12-26T08:00:00+00:00",
    }
    assert stub.listed == 1
    assert revoke_status == 200
    assert revoke_headers["Cache-Control"] == "no-store"
    assert revoke_headers["Content-Type"] == (
        "application/json; charset=utf-8"
    )
    assert json.loads(revoke_body) == {
        "revoked": True,
        "permission_key": "draft_message:digest",
    }
    assert stub.revoked == ["draft_message:digest"]


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        (
            "/api/companion/permission/list",
            "companion-permission-list",
            {"limit": 1},
        ),
        (
            "/api/companion/permission/list",
            "companion-permission-list",
            {"permission_key": "draft_message:digest"},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": 1},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": True},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": None},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": ""},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "   "},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "bad key"},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "a" * 129},
        ),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {
                "permission_key": "draft_message:digest",
                "extra": 1,
            },
        ),
    ],
)
def test_server_permission_routes_reject_invalid_payload_shapes(
    path: str,
    marker: str,
    payload: object,
) -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        status, _, body = _post_permission(server, path, marker, payload)
    assert status == 400
    assert body.endswith(b"\n")
    assert stub.listed == 0
    assert stub.revoked == []


def test_server_permission_routes_reject_invalid_json_and_non_object() -> None:
    stub = _StubPermissions()
    with _server(stub) as server:
        headers = _headers(
            server,
            b"not-json",
            marker="companion-permission-list",
        )
        status, _, body = _request_http(
            server,
            "POST",
            "/api/companion/permission/list",
            headers=headers,
            body=b"not-json",
        )
        assert status == 400
        assert b"valid UTF-8 JSON" in body
        headers = _headers(
            server,
            b"[]",
            marker="companion-permission-list",
        )
        status, _, body = _request_http(
            server,
            "POST",
            "/api/companion/permission/list",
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
            PermissionActionDisabledError(
                "Companion permission actions are disabled."
            ),
            403,
        ),
        (PermissionActionValidationError("bad input"), 400),
        (PermissionActionNotFoundError("not found"), 404),
        (PermissionActionUnavailableError("unavailable"), 503),
        (CompanionActionConflictError("conflict"), 503),
    ],
)
@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        ("/api/companion/permission/list", "companion-permission-list", {}),
        (
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
        ),
    ],
)
def test_server_permission_error_mapping(
    error: Exception,
    expected: int,
    path: str,
    marker: str,
    payload: object,
) -> None:
    stub = _StubPermissions(error=error)
    with _server(stub) as server:
        status, headers, body = _post_permission(
            server,
            path,
            marker,
            payload,
        )
    assert status == expected
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert body.endswith(b"\n")


def test_server_permission_unexpected_error_is_generic_and_redacted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stub = _StubPermissions(
        error=RuntimeError("Authorization: Bearer secretvalue12345")
    )
    with caplog.at_level(logging.ERROR):
        with _server(stub) as server:
            status, _, body = _post_permission(
                server,
                "/api/companion/permission/list",
                "companion-permission-list",
                {},
            )
    assert status == 503
    assert b"secretvalue12345" not in body
    assert b"Companion permissions are unavailable." in body
    assert "secretvalue12345" not in caplog.text


def test_server_permission_real_service_disabled_and_round_trip(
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
        DashboardPermissionService(
            config_path=disabled_config,
            now=clock,
        )
    ) as server:
        status, _, body = _post_permission(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        assert status == 403
        assert b"disabled" in body
        status, _, body = _post_permission(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
        )
        assert status == 403
        assert b"disabled" in body
        assert not approval_db.exists()

    config = _write_config(tmp_path / "enabled.toml")
    _remember(
        approval_db,
        clock,
        [
            _request(),
            _request("send_digest", key="send_digest:weekly"),
        ],
        advance_minutes=1,
    )
    with _server(
        DashboardPermissionService(config_path=config, now=clock)
    ) as server:
        status, _, body = _post_permission(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        assert status == 200
        listed = json.loads(body)
        assert listed["total"] == 2
        assert listed["limit"] == PERMISSION_LIST_LIMIT
        assert listed["allowlist"] == dict(_ALLOWLIST)
        assert [item["permission_key"] for item in listed["permissions"]] == [
            "send_digest:weekly",
            "draft_message:digest",
        ]

        status, _, body = _post_permission(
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

        status, _, _ = _post_permission(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message:digest"},
        )
        assert status == 404
        status, _, _ = _post_permission(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "draft_message"},
        )
        assert status == 404
        status, _, body = _post_permission(
            server,
            "/api/companion/permission/revoke",
            "companion-permission-revoke",
            {"permission_key": "bad key"},
        )
        assert status == 400
        assert b"unsupported characters" in body

        status, _, body = _post_permission(
            server,
            "/api/companion/permission/list",
            "companion-permission-list",
            {},
        )
        assert status == 200
        after = json.loads(body)
        assert after["total"] == 1
        assert after["allowlist"] == dict(_ALLOWLIST)
        assert [item["permission_key"] for item in after["permissions"]] == [
            "send_digest:weekly"
        ]
    assert [
        item.permission_key
        for item in ApprovalStore(approval_db).list_permissions()
    ] == ["send_digest:weekly"]

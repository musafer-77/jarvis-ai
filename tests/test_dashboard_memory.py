from __future__ import annotations

import http.client
import json
import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from jarvis_ext.alerts import AlertStateStore
from jarvis_ext.companion import (
    CompanionConfig,
    CompanionMemoryService,
    MAX_CONTENT_CHARS,
    MAX_TAGS,
    MemoryEntry,
)
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.memory import (
    MAX_MEMORY_BODY_BYTES,
    MEMORY_LIST_LIMIT,
    DashboardMemoryService,
    MemoryActionConflictError,
    MemoryActionDisabledError,
    MemoryActionNotFoundError,
    MemoryActionUnavailableError,
    MemoryActionValidationError,
    MemoryListResult,
)
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer

NOW = datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)


def _write_config(
    path: Path,
    *,
    enabled: bool = True,
    memory: bool = True,
) -> Path:
    path.write_text(
        "[companion]\n"
        f"enabled = {str(enabled).lower()}\n"
        f"memory = {str(memory).lower()}\n",
        encoding="utf-8",
    )
    return path


def _memory_path(tmp_path: Path) -> Path:
    return tmp_path / "dashboard-memory.sqlite3"


def test_service_disabled_gating_creates_no_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    for enabled, memory in ((False, False), (False, True), (True, False)):
        config_path = _write_config(
            tmp_path / f"disabled-{enabled}-{memory}.toml",
            enabled=enabled,
            memory=memory,
        )
        service = DashboardMemoryService(config_path=config_path)
        with pytest.raises(MemoryActionDisabledError):
            service.list()
        with pytest.raises(MemoryActionDisabledError):
            service.add("Lives in Lisbon")
        with pytest.raises(MemoryActionDisabledError):
            service.delete(1)
        assert not memory_db.exists()


def test_service_absent_database_list_and_delete_are_read_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardMemoryService(config_path=config_path)

    result = service.list()

    assert result.entries == ()
    assert result.total == 0
    assert result.limit == MEMORY_LIST_LIMIT
    with pytest.raises(MemoryActionNotFoundError):
        service.delete(1)
    assert not memory_db.exists()


def test_service_add_list_delete_round_trip_and_redaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardMemoryService(config_path=config_path)

    first = service.add(
        "Authorization: Bearer abcdefghijklmnopqrstuvwx",
        tags=("secret",),
    )
    second = service.add(
        "Likes green tea",
        kind="preference",
        tags=("drinks",),
    )

    assert "abcdefghijklmnopqrstuvwx" not in first.content
    assert first.tags == ("secret",)
    assert second.kind == "preference"
    listed = service.list()
    assert [entry.id for entry in listed.entries] == [second.id, first.id]
    assert listed.total == 2
    assert listed.entries[0].content == "Likes green tea"
    assert service.delete(first.id) == first.id
    after = service.list()
    assert [entry.id for entry in after.entries] == [second.id]
    assert after.total == 1
    with pytest.raises(MemoryActionNotFoundError):
        service.delete(first.id)


def test_service_list_is_bounded_to_newest_entries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardMemoryService(config_path=config_path)
    for index in range(MEMORY_LIST_LIMIT + 5):
        service.add(f"Memory number {index}")

    result = service.list()

    assert result.total == MEMORY_LIST_LIMIT + 5
    assert len(result.entries) == MEMORY_LIST_LIMIT
    assert result.limit == MEMORY_LIST_LIMIT
    assert result.entries[0].content == f"Memory number {MEMORY_LIST_LIMIT + 4}"
    assert result.entries[-1].content == "Memory number 5"


def test_service_validation_conflict_and_unavailable_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardMemoryService(config_path=config_path)

    with pytest.raises(MemoryActionValidationError):
        service.add("   ")
    with pytest.raises(MemoryActionValidationError):
        service.add("x" * (MAX_CONTENT_CHARS + 1))
    with pytest.raises(MemoryActionValidationError):
        service.add("Lives in Lisbon", kind="command")
    with pytest.raises(MemoryActionValidationError):
        service.add("Lives in Lisbon", tags=("t",) * (MAX_TAGS + 1))
    with pytest.raises(MemoryActionValidationError):
        service.add("Lives in Lisbon", tags="home")  # type: ignore[arg-type]
    with pytest.raises(MemoryActionValidationError):
        service.delete(0)

    service.add("Lives in Lisbon")
    with pytest.raises(MemoryActionConflictError):
        service.add("Lives in Lisbon")

    bad_config = tmp_path / "bad.toml"
    bad_config.write_text("[companion\nenabled = maybe\n", encoding="utf-8")
    with pytest.raises(MemoryActionUnavailableError):
        DashboardMemoryService(config_path=bad_config).list()

    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(tmp_path))
    with pytest.raises(MemoryActionUnavailableError):
        DashboardMemoryService(config_path=config_path).list()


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


def test_dashboard_default_load_omits_memory_panel_and_content(
    tmp_path: Path,
) -> None:
    config_path = _write_config(
        tmp_path / "jarvis.toml", enabled=False, memory=False
    )
    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload = data.to_dict()

    assert "data-memory" not in html
    assert "Companion memory" not in html
    assert "Show saved memories" not in html
    assert payload["companion"]["memory"] is False
    assert payload["companion"]["memory_count"] is None
    assert "memories" not in payload["companion"]


def test_dashboard_enabled_memory_panel_is_on_demand_and_content_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    CompanionMemoryService(
        CompanionConfig(enabled=True, memory=True)
    ).add("PRIVATE-MEMORY-CONTENT")

    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload_json = json.dumps(data.to_dict())

    assert data.companion is not None
    assert data.companion.memory is True
    assert data.companion.memory_count == 1
    assert "PRIVATE-MEMORY-CONTENT" not in html
    assert "PRIVATE-MEMORY-CONTENT" not in payload_json
    assert "data-memory" in html
    assert "data-memory-add" in html
    assert "data-memory-list" in html
    assert "data-memory-content" in html
    assert "Show saved memories" in html
    assert "Newest 50 only; clear-all stays CLI-only." in html
    assert 'maxlength="1000"' in html
    assert "data-memory-entries hidden" in html
    assert "<form" not in html.lower()
    assert 'method="post"' not in html.lower()


def test_dashboard_assets_wire_guarded_memory_actions() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (root / "jarvis_ext" / "ui" / "static" / "dashboard.js").read_text(
        encoding="utf-8"
    )
    styles = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")

    for path in (
        "/api/companion/memory/list",
        "/api/companion/memory/add",
        "/api/companion/memory/delete",
    ):
        assert path in script
    for marker in (
        "companion-memory-list",
        "companion-memory-add",
        "companion-memory-delete",
    ):
        assert marker in script
    assert "setupMemoryActions" in script
    assert "setupAutoRefresh(shouldPause)" in script
    assert "new AbortController()" in script
    assert "textContent" in script
    assert "innerHTML" not in script
    assert "Confirm delete" in script
    assert "data-memory-delete-id" in script
    assert ".memory-actions" in styles
    assert ".memory-entry" in styles
    assert ".memory-delete" in styles


class _StubMemory:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.added: list[tuple[str, str, tuple[str, ...]]] = []
        self.deleted: list[int] = []
        self.listed = 0

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error

    def add(self, content: str, *, kind: str = "fact", tags=()):
        self._raise()
        tag_tuple = tuple(tags)
        self.added.append((content, kind, tag_tuple))
        return MemoryEntry(
            id=7,
            namespace="companion-memory",
            kind=kind,  # type: ignore[arg-type]
            content=content,
            tags=tag_tuple,
            created_at="2026-12-25T08:00:00+00:00",
        )

    def delete(self, memory_id: int) -> int:
        self._raise()
        self.deleted.append(memory_id)
        return memory_id

    def list(self) -> MemoryListResult:
        self._raise()
        self.listed += 1
        entry = MemoryEntry(
            id=3,
            namespace="companion-memory",
            kind="fact",
            content="Lives in Lisbon",
            tags=("home",),
            created_at="2026-12-25T08:00:00+00:00",
        )
        return MemoryListResult(entries=(entry,), total=1)


def _no_dashboard() -> Any:
    raise AssertionError("dashboard data must not load for memory actions")


@contextmanager
def _server(memory: _StubMemory | Any | None):
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=_no_dashboard,
        memory=memory,
    ).start()
    try:
        yield server
    finally:
        server.close()


def _request(
    server: DashboardServer,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, http.client.HTTPMessage, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5.0)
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
    marker: str = "companion-memory-add",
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


def _post_memory(
    server: DashboardServer,
    path: str,
    marker: str,
    payload: object,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[int, http.client.HTTPMessage, bytes]:
    body = json.dumps(payload).encode("utf-8")
    request_headers = _headers(server, body, marker=marker)
    if headers is not None:
        for name, value in headers.items():
            if value is None:
                request_headers.pop(name, None)
            else:
                request_headers[name] = value
    return _request(
        server,
        "POST",
        path,
        headers=request_headers,
        body=body,
    )


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        ("/api/companion/memory/add", "companion-memory-add", {"content": "x"}),
        ("/api/companion/memory/delete", "companion-memory-delete", {"id": 1}),
        ("/api/companion/memory/list", "companion-memory-list", {}),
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
        ({"X-JARVIS-Request": "qa"}, 403),
        ({"Content-Type": "text/plain"}, 415),
        ({"Transfer-Encoding": "chunked"}, 400),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": None}, 400),
    ],
)
def test_server_memory_routes_reject_guard_violations(
    path: str,
    marker: str,
    payload: object,
    override: dict[str, str | None],
    expected: int,
) -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        status, _, _ = _post_memory(
            server,
            path,
            marker,
            payload,
            headers=override,
        )
    assert status == expected
    assert stub.added == []
    assert stub.deleted == []
    assert stub.listed == 0


def test_server_memory_routes_reject_oversized_bodies() -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        body = b"x" * (MAX_MEMORY_BODY_BYTES + 1)
        headers = _headers(server, body, marker="companion-memory-add")
        status, _, response = _request(
            server,
            "POST",
            "/api/companion/memory/add",
            headers=headers,
            body=body,
        )
    assert status == 413
    assert b"too large" in response
    assert stub.added == []


def test_server_memory_routes_method_and_unknown_path_boundaries() -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        host = f"127.0.0.1:{server.port}"
        for path in (
            "/api/companion/memory/add",
            "/api/companion/memory/delete",
            "/api/companion/memory/list",
        ):
            status, headers, body = _request(
                server,
                "GET",
                path,
                headers={"Host": host},
            )
            assert status == 405
            assert headers["Allow"] == "POST"
            assert body == b"Method not allowed.\n"
        body = b"{}"
        status, _, _ = _request(
            server,
            "POST",
            "/api/companion/memory/clear",
            headers=_headers(
                server, body, marker="companion-memory-list"
            ),
            body=body,
        )
    assert status == 404
    assert stub.listed == 0


def test_server_memory_add_success_shape_and_headers() -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        status, headers, body = _post_memory(
            server,
            "/api/companion/memory/add",
            "companion-memory-add",
            {
                "content": "Likes green tea",
                "kind": "preference",
                "tags": ["drinks"],
            },
        )
    assert status == 200
    assert stub.added == [
        ("Likes green tea", "preference", ("drinks",))
    ]
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert "form-action 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    payload = json.loads(body.decode("utf-8"))
    assert payload["memory"]["id"] == 7
    assert payload["memory"]["content"] == "Likes green tea"
    assert payload["memory"]["kind"] == "preference"
    assert payload["memory"]["tags"] == ["drinks"]


def test_server_memory_delete_and_list_success_shapes() -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        delete_status, delete_headers, delete_body = _post_memory(
            server,
            "/api/companion/memory/delete",
            "companion-memory-delete",
            {"id": 9},
        )
        list_status, list_headers, list_body = _post_memory(
            server,
            "/api/companion/memory/list",
            "companion-memory-list",
            {},
        )
    assert delete_status == 200
    assert delete_headers["Cache-Control"] == "no-store"
    assert json.loads(delete_body) == {"deleted": True, "id": 9}
    assert stub.deleted == [9]
    assert list_status == 200
    assert list_headers["Cache-Control"] == "no-store"
    payload = json.loads(list_body)
    assert payload["total"] == 1
    assert payload["limit"] == MEMORY_LIST_LIMIT
    assert payload["memories"][0]["id"] == 3
    assert payload["memories"][0]["content"] == "Lives in Lisbon"
    assert stub.listed == 1


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        ("/api/companion/memory/add", "companion-memory-add", {}),
        (
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": 1},
        ),
        (
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "x", "kind": 1},
        ),
        (
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "x", "tags": "home"},
        ),
        (
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "x", "tags": [1]},
        ),
        (
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "x", "extra": True},
        ),
        ("/api/companion/memory/delete", "companion-memory-delete", {}),
        ("/api/companion/memory/delete", "companion-memory-delete", {"id": 0}),
        ("/api/companion/memory/delete", "companion-memory-delete", {"id": True}),
        ("/api/companion/memory/delete", "companion-memory-delete", {"id": "1"}),
        ("/api/companion/memory/delete", "companion-memory-delete", {"id": 1, "x": 1}),
        ("/api/companion/memory/list", "companion-memory-list", {"limit": 1}),
    ],
)
def test_server_memory_routes_reject_invalid_payload_shapes(
    path: str,
    marker: str,
    payload: object,
) -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        status, _, body = _post_memory(server, path, marker, payload)
    assert status == 400
    assert body.endswith(b"\n")
    assert stub.added == []
    assert stub.deleted == []
    assert stub.listed == 0


def test_server_memory_routes_reject_invalid_json_and_non_object() -> None:
    stub = _StubMemory()
    with _server(stub) as server:
        headers = _headers(
            server, b"not-json", marker="companion-memory-list"
        )
        status, _, body = _request(
            server,
            "POST",
            "/api/companion/memory/list",
            headers=headers,
            body=b"not-json",
        )
        assert status == 400
        assert b"valid UTF-8 JSON" in body
        headers = _headers(
            server, b"[]", marker="companion-memory-list"
        )
        status, _, body = _request(
            server,
            "POST",
            "/api/companion/memory/list",
            headers=headers,
            body=b"[]",
        )
        assert status == 400
        assert b"JSON object" in body
    assert stub.listed == 0


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (MemoryActionDisabledError("Companion memory actions are disabled."), 403),
        (MemoryActionValidationError("bad input"), 400),
        (MemoryActionConflictError("already exists"), 409),
        (MemoryActionNotFoundError("not found"), 404),
        (MemoryActionUnavailableError("unavailable"), 503),
    ],
)
def test_server_memory_error_mapping(error: Exception, expected: int) -> None:
    stub = _StubMemory(error=error)
    with _server(stub) as server:
        status, headers, body = _post_memory(
            server,
            "/api/companion/memory/list",
            "companion-memory-list",
            {},
        )
    assert status == expected
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert body.endswith(b"\n")


def test_server_memory_unexpected_error_is_generic_and_redacted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stub = _StubMemory(
        error=RuntimeError("Authorization: Bearer secretvalue12345")
    )
    with caplog.at_level(logging.ERROR):
        with _server(stub) as server:
            status, _, body = _post_memory(
                server,
                "/api/companion/memory/list",
                "companion-memory-list",
                {},
            )
    assert status == 503
    assert b"secretvalue12345" not in body
    assert b"Companion memory is unavailable." in body
    assert "secretvalue12345" not in caplog.text


def test_server_memory_real_service_disabled_and_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory_db = _memory_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_db))
    disabled_config = _write_config(
        tmp_path / "disabled.toml",
        enabled=False,
        memory=False,
    )
    with _server(
        DashboardMemoryService(config_path=disabled_config)
    ) as server:
        status, _, body = _post_memory(
            server,
            "/api/companion/memory/list",
            "companion-memory-list",
            {},
        )
    assert status == 403
    assert b"disabled" in body
    assert not memory_db.exists()

    config = _write_config(tmp_path / "enabled.toml")
    with _server(DashboardMemoryService(config_path=config)) as server:
        status, _, body = _post_memory(
            server,
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "Lives in Lisbon", "tags": ["home"]},
        )
        assert status == 200
        entry_id = json.loads(body)["memory"]["id"]

        status, _, _ = _post_memory(
            server,
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "Lives in Lisbon"},
        )
        assert status == 409

        status, _, _ = _post_memory(
            server,
            "/api/companion/memory/add",
            "companion-memory-add",
            {"content": "   "},
        )
        assert status == 400

        status, _, _ = _post_memory(
            server,
            "/api/companion/memory/delete",
            "companion-memory-delete",
            {"id": 999999},
        )
        assert status == 404

        status, _, body = _post_memory(
            server,
            "/api/companion/memory/list",
            "companion-memory-list",
            {},
        )
        assert status == 200
        listed = json.loads(body)
        assert listed["total"] == 1
        assert [item["id"] for item in listed["memories"]] == [entry_id]

        status, _, body = _post_memory(
            server,
            "/api/companion/memory/delete",
            "companion-memory-delete",
            {"id": entry_id},
        )
        assert status == 200
        assert json.loads(body) == {"deleted": True, "id": entry_id}

        status, _, body = _post_memory(
            server,
            "/api/companion/memory/list",
            "companion-memory-list",
            {},
        )
        assert status == 200
        assert json.loads(body)["total"] == 0

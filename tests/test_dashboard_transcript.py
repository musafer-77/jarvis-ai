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
    CompanionTranscriptService,
    MAX_QUERY_CHARS,
    MAX_SEARCH_LIMIT,
    TranscriptEntry,
)
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer
from jarvis_ext.ui.companion_actions import CompanionActionConflictError
from jarvis_ext.ui.transcripts import (
    MAX_TRANSCRIPT_BODY_BYTES,
    TRANSCRIPT_LIST_LIMIT,
    TRANSCRIPT_SEARCH_LIMIT,
    DashboardTranscriptService,
    TranscriptActionDisabledError,
    TranscriptActionNotFoundError,
    TranscriptActionUnavailableError,
    TranscriptActionValidationError,
    TranscriptListResult,
    TranscriptSearchResult,
)

NOW = datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)


def _write_config(
    path: Path,
    *,
    enabled: bool = True,
    transcripts: bool = True,
) -> Path:
    path.write_text(
        "[companion]\n"
        f"enabled = {str(enabled).lower()}\n"
        f"transcripts = {str(transcripts).lower()}\n",
        encoding="utf-8",
    )
    return path


def _transcript_path(tmp_path: Path) -> Path:
    return tmp_path / "dashboard-transcripts.sqlite3"


def test_service_disabled_gating_creates_no_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    cases = (
        (False, False),
        (False, True),
        (True, False),
    )
    for enabled, transcripts in cases:
        config_path = _write_config(
            tmp_path / f"disabled-{enabled}-{transcripts}.toml",
            enabled=enabled,
            transcripts=transcripts,
        )
        service = DashboardTranscriptService(config_path=config_path)
        with pytest.raises(TranscriptActionDisabledError):
            service.list()
        with pytest.raises(TranscriptActionDisabledError):
            service.search("gold")
        with pytest.raises(TranscriptActionDisabledError):
            service.delete(1)
        assert not transcript_db.exists()


def test_service_absent_database_list_search_and_delete_are_read_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardTranscriptService(config_path=config_path)

    listed = service.list()
    searched = service.search("gold")

    assert listed.entries == ()
    assert listed.total == 0
    assert listed.limit == TRANSCRIPT_LIST_LIMIT
    assert searched.entries == ()
    assert searched.limit == TRANSCRIPT_SEARCH_LIMIT
    with pytest.raises(TranscriptActionNotFoundError):
        service.delete(1)
    assert not transcript_db.exists()


def test_service_list_search_delete_round_trip_and_redaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    recorder = CompanionTranscriptService(
        CompanionConfig(enabled=True, transcripts=True)
    )
    first = recorder.record(
        "Explain gold bias Authorization: Bearer abcdefghijklmnopqrstuvwx",
        "Gold remains range-bound.",
        agent="technical",
        route="keyword:gold",
    )
    second = recorder.record(
        "What is the macro setup?",
        "Rates are the main driver.",
        agent="usd_rates",
        route="keyword:macro",
    )
    service = DashboardTranscriptService(config_path=config_path)

    listed = service.list()
    assert [entry.id for entry in listed.entries] == [second.id, first.id]
    assert listed.total == 2
    assert "abcdefghijklmnopqrstuvwx" not in listed.entries[1].user_text
    assert "Authorization=***" in listed.entries[1].user_text

    searched = service.search("GOLD RANGE")
    assert [entry.id for entry in searched.entries] == [first.id]
    assert service.search("gold rates").entries == ()

    assert service.delete(first.id) == first.id
    after = service.list()
    assert [entry.id for entry in after.entries] == [second.id]
    assert after.total == 1
    with pytest.raises(TranscriptActionNotFoundError):
        service.delete(first.id)


def test_service_list_and_search_are_bounded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    recorder = CompanionTranscriptService(
        CompanionConfig(enabled=True, transcripts=True)
    )
    for index in range(TRANSCRIPT_LIST_LIMIT + 5):
        recorder.record(
            f"gold question {index}",
            "gold answer",
            agent="technical",
            route="explicit",
        )
    service = DashboardTranscriptService(config_path=config_path)

    listed = service.list()
    searched = service.search("gold")

    assert listed.total == TRANSCRIPT_LIST_LIMIT + 5
    assert len(listed.entries) == TRANSCRIPT_LIST_LIMIT
    assert listed.entries[0].user_text == (
        f"gold question {TRANSCRIPT_LIST_LIMIT + 4}"
    )
    assert listed.entries[-1].user_text == "gold question 5"
    assert len(searched.entries) == TRANSCRIPT_LIST_LIMIT
    assert searched.limit == MAX_SEARCH_LIMIT
    assert searched.entries[0].user_text == (
        f"gold question {TRANSCRIPT_LIST_LIMIT + 4}"
    )


def test_service_validation_and_unavailable_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    service = DashboardTranscriptService(config_path=config_path)

    with pytest.raises(TranscriptActionValidationError):
        service.search("   ")
    with pytest.raises(TranscriptActionValidationError):
        service.search("q" * (MAX_QUERY_CHARS + 1))
    with pytest.raises(TranscriptActionValidationError):
        service.search(" ".join(f"term{i}" for i in range(9)))
    with pytest.raises(TranscriptActionValidationError):
        service.delete(0)
    with pytest.raises(TranscriptActionValidationError):
        service.search(123)  # type: ignore[arg-type]

    bad_config = tmp_path / "bad.toml"
    bad_config.write_text("[companion\nenabled = maybe\n", encoding="utf-8")
    with pytest.raises(TranscriptActionUnavailableError):
        DashboardTranscriptService(config_path=bad_config).list()

    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(tmp_path))
    with pytest.raises(TranscriptActionUnavailableError):
        DashboardTranscriptService(config_path=config_path).list()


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


def test_dashboard_default_load_omits_transcript_panel_and_content(
    tmp_path: Path,
) -> None:
    config_path = _write_config(
        tmp_path / "jarvis.toml",
        enabled=False,
        transcripts=False,
    )
    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload = data.to_dict()

    assert "data-transcripts" not in html
    assert "Companion transcripts" not in html
    assert "Show newest transcripts" not in html
    assert payload["companion"]["transcripts"] is False
    assert payload["companion"]["transcript_count"] is None
    assert "transcript_entries" not in payload["companion"]


def test_dashboard_enabled_transcript_panel_is_on_demand_and_content_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    config_path = _write_config(tmp_path / "jarvis.toml")
    CompanionTranscriptService(
        CompanionConfig(enabled=True, transcripts=True)
    ).record(
        "PRIVATE-TRANSCRIPT-QUESTION",
        "PRIVATE-TRANSCRIPT-ANSWER",
        agent="technical",
        route="keyword:gold",
    )

    data = _load(tmp_path, config_path)
    html = render_dashboard(data)
    payload_json = json.dumps(data.to_dict())

    assert data.companion is not None
    assert data.companion.transcripts is True
    assert data.companion.transcript_count == 1
    assert "PRIVATE-TRANSCRIPT-QUESTION" not in html
    assert "PRIVATE-TRANSCRIPT-QUESTION" not in payload_json
    assert "PRIVATE-TRANSCRIPT-ANSWER" not in html
    assert "PRIVATE-TRANSCRIPT-ANSWER" not in payload_json
    assert "data-transcripts" in html
    assert "data-transcript-query" in html
    assert "data-transcript-search" in html
    assert "data-transcript-list" in html
    assert "Show newest transcripts" in html
    assert "search returns up to 50. Clear-all stays CLI-only." in html
    assert 'maxlength="200"' in html
    assert "data-transcript-entries hidden" in html
    assert "<form" not in html.lower()
    assert 'method="post"' not in html.lower()


def test_dashboard_assets_wire_guarded_transcript_actions() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.js"
    ).read_text(encoding="utf-8")
    styles = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")

    for path in (
        "/api/companion/transcript/list",
        "/api/companion/transcript/search",
        "/api/companion/transcript/delete",
    ):
        assert path in script
    for marker in (
        "companion-transcript-list",
        "companion-transcript-search",
        "companion-transcript-delete",
    ):
        assert marker in script
    assert "setupTranscriptActions" in script
    assert "requestDashboardAction" in script
    assert "bindConfirmDelete" in script
    assert "setupAutoRefresh(shouldPause)" in script
    assert "new AbortController()" in script
    assert "textContent" in script
    assert "innerHTML" not in script
    assert "Confirm delete" in script
    assert "data-transcript-delete-id" in script
    assert ".transcript-actions" in styles
    assert ".transcript-entry" in styles
    assert ".transcript-delete" in styles
    assert ".transcript-text" in styles


class _StubTranscripts:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.queries: list[str] = []
        self.deleted: list[int] = []
        self.listed = 0

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error

    def list(self) -> TranscriptListResult:
        self._raise()
        self.listed += 1
        entry = TranscriptEntry(
            id=3,
            user_text="hello",
            assistant_text="grounded answer",
            agent="technical",
            route="explicit",
            created_at="2026-12-25T08:00:00+00:00",
        )
        return TranscriptListResult(entries=(entry,), total=1)

    def search(self, query: str) -> TranscriptSearchResult:
        self._raise()
        self.queries.append(query)
        entry = TranscriptEntry(
            id=4,
            user_text="gold question",
            assistant_text="gold answer",
            agent="technical",
            route="keyword:gold",
            created_at="2026-12-25T08:00:00+00:00",
        )
        return TranscriptSearchResult(entries=(entry,))

    def delete(self, transcript_id: int) -> int:
        self._raise()
        self.deleted.append(transcript_id)
        return transcript_id


def _no_dashboard() -> Any:
    raise AssertionError(
        "dashboard data must not load for transcript actions"
    )


@contextmanager
def _server(transcripts: _StubTranscripts | Any | None):
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=_no_dashboard,
        transcripts=transcripts,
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
    marker: str = "companion-transcript-list",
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


def _post_transcript(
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
        ("/api/companion/transcript/list", "companion-transcript-list", {}),
        (
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "gold"},
        ),
        (
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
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
def test_server_transcript_routes_reject_guard_violations(
    path: str,
    marker: str,
    payload: object,
    override: dict[str, str | None],
    expected: int,
) -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        status, _, _ = _post_transcript(
            server,
            path,
            marker,
            payload,
            headers=override,
        )
    assert status == expected
    assert stub.queries == []
    assert stub.deleted == []
    assert stub.listed == 0


def test_server_transcript_routes_reject_oversized_bodies() -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        body = b"x" * (MAX_TRANSCRIPT_BODY_BYTES + 1)
        headers = _headers(
            server,
            body,
            marker="companion-transcript-search",
        )
        status, _, response = _request(
            server,
            "POST",
            "/api/companion/transcript/search",
            headers=headers,
            body=body,
        )
    assert status == 413
    assert b"too large" in response
    assert stub.queries == []


def test_server_transcript_routes_method_and_unknown_path_boundaries() -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        host = f"127.0.0.1:{server.port}"
        for path in (
            "/api/companion/transcript/list",
            "/api/companion/transcript/search",
            "/api/companion/transcript/delete",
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
        for path in (
            "/api/companion/transcript/clear",
            "/api/companion/transcript/add",
        ):
            status, _, _ = _request(
                server,
                "POST",
                path,
                headers=_headers(
                    server,
                    body,
                    marker="companion-transcript-list",
                ),
                body=body,
            )
            assert status == 404
    assert stub.listed == 0
    assert stub.queries == []
    assert stub.deleted == []


def test_server_transcript_list_and_search_success_shapes_and_headers() -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        list_status, list_headers, list_body = _post_transcript(
            server,
            "/api/companion/transcript/list",
            "companion-transcript-list",
            {},
        )
        search_status, search_headers, search_body = _post_transcript(
            server,
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "gold bias"},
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
    assert listed["limit"] == TRANSCRIPT_LIST_LIMIT
    assert listed["transcripts"][0]["id"] == 3
    assert listed["transcripts"][0]["user_text"] == "hello"
    assert listed["transcripts"][0]["assistant_text"] == "grounded answer"
    assert stub.listed == 1
    assert search_status == 200
    assert search_headers["Cache-Control"] == "no-store"
    searched = json.loads(search_body)
    assert searched["limit"] == TRANSCRIPT_SEARCH_LIMIT
    assert searched["transcripts"][0]["id"] == 4
    assert stub.queries == ["gold bias"]


def test_server_transcript_delete_success_shape_and_headers() -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        status, headers, body = _post_transcript(
            server,
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": 9},
        )
    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert json.loads(body) == {"deleted": True, "id": 9}
    assert stub.deleted == [9]


@pytest.mark.parametrize(
    ("path", "marker", "payload"),
    [
        ("/api/companion/transcript/list", "companion-transcript-list", {"limit": 1}),
        ("/api/companion/transcript/search", "companion-transcript-search", {}),
        (
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": 1},
        ),
        (
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": None},
        ),
        (
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "gold", "extra": True},
        ),
        ("/api/companion/transcript/delete", "companion-transcript-delete", {}),
        (
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": 0},
        ),
        (
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": True},
        ),
        (
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": "1"},
        ),
        (
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": 1, "x": 1},
        ),
    ],
)
def test_server_transcript_routes_reject_invalid_payload_shapes(
    path: str,
    marker: str,
    payload: object,
) -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        status, _, body = _post_transcript(server, path, marker, payload)
    assert status == 400
    assert body.endswith(b"\n")
    assert stub.queries == []
    assert stub.deleted == []
    assert stub.listed == 0


def test_server_transcript_routes_reject_invalid_json_and_non_object() -> None:
    stub = _StubTranscripts()
    with _server(stub) as server:
        headers = _headers(
            server,
            b"not-json",
            marker="companion-transcript-list",
        )
        status, _, body = _request(
            server,
            "POST",
            "/api/companion/transcript/list",
            headers=headers,
            body=b"not-json",
        )
        assert status == 400
        assert b"valid UTF-8 JSON" in body
        headers = _headers(
            server,
            b"[]",
            marker="companion-transcript-list",
        )
        status, _, body = _request(
            server,
            "POST",
            "/api/companion/transcript/list",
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
            TranscriptActionDisabledError(
                "Companion transcript actions are disabled."
            ),
            403,
        ),
        (TranscriptActionValidationError("bad input"), 400),
        (TranscriptActionNotFoundError("not found"), 404),
        (TranscriptActionUnavailableError("unavailable"), 503),
        (CompanionActionConflictError("conflict"), 503),
    ],
)
def test_server_transcript_error_mapping(
    error: Exception,
    expected: int,
) -> None:
    stub = _StubTranscripts(error=error)
    with _server(stub) as server:
        status, headers, body = _post_transcript(
            server,
            "/api/companion/transcript/list",
            "companion-transcript-list",
            {},
        )
    assert status == expected
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert body.endswith(b"\n")


def test_server_transcript_unexpected_error_is_generic_and_redacted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stub = _StubTranscripts(
        error=RuntimeError("Authorization: Bearer secretvalue12345")
    )
    with caplog.at_level(logging.ERROR):
        with _server(stub) as server:
            status, _, body = _post_transcript(
                server,
                "/api/companion/transcript/search",
                "companion-transcript-search",
                {"query": "gold"},
            )
    assert status == 503
    assert b"secretvalue12345" not in body
    assert b"Companion transcripts are unavailable." in body
    assert "secretvalue12345" not in caplog.text


def test_server_transcript_real_service_disabled_and_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcript_db = _transcript_path(tmp_path)
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(transcript_db))
    disabled_config = _write_config(
        tmp_path / "disabled.toml",
        enabled=False,
        transcripts=False,
    )
    with _server(
        DashboardTranscriptService(config_path=disabled_config)
    ) as server:
        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/list",
            "companion-transcript-list",
            {},
        )
    assert status == 403
    assert b"disabled" in body
    assert not transcript_db.exists()

    recorder = CompanionTranscriptService(
        CompanionConfig(enabled=True, transcripts=True)
    )
    expected = recorder.record(
        "Explain gold bias",
        "Gold remains range-bound.",
        agent="technical",
        route="keyword:gold",
    )
    recorder.record(
        "What is the macro setup?",
        "Rates are the main driver.",
        agent="usd_rates",
        route="keyword:macro",
    )
    config = _write_config(tmp_path / "enabled.toml")
    with _server(DashboardTranscriptService(config_path=config)) as server:
        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/list",
            "companion-transcript-list",
            {},
        )
        assert status == 200
        listed = json.loads(body)
        assert listed["total"] == 2
        assert listed["transcripts"][0]["id"] == expected.id + 1
        assert listed["transcripts"][1]["user_text"] == "Explain gold bias"

        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "GOLD RANGE"},
        )
        assert status == 200
        searched = json.loads(body)
        assert [item["id"] for item in searched["transcripts"]] == [
            expected.id
        ]

        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "nothing-matches"},
        )
        assert status == 200
        assert json.loads(body)["transcripts"] == []

        status, _, _ = _post_transcript(
            server,
            "/api/companion/transcript/search",
            "companion-transcript-search",
            {"query": "   "},
        )
        assert status == 400

        status, _, _ = _post_transcript(
            server,
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": 999999},
        )
        assert status == 404

        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/delete",
            "companion-transcript-delete",
            {"id": expected.id},
        )
        assert status == 200
        assert json.loads(body) == {"deleted": True, "id": expected.id}

        status, _, body = _post_transcript(
            server,
            "/api/companion/transcript/list",
            "companion-transcript-list",
            {},
        )
        assert status == 200
        assert json.loads(body)["total"] == 1

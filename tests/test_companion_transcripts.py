from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.companion import (
    CompanionConfig,
    CompanionError,
    CompanionTranscriptService,
    default_transcript_path,
    load_companion_config,
    render_transcript,
    render_transcripts,
    transcript_json,
    transcripts_json,
)
from jarvis_ext.companion.transcripts import (
    MAX_AGENT_CHARS,
    MAX_ASSISTANT_CHARS,
    MAX_LIST_LIMIT,
    MAX_QUERY_CHARS,
    MAX_ROUTE_CHARS,
    MAX_SEARCH_LIMIT,
    MAX_TRANSCRIPTS,
    MAX_USER_CHARS,
    TRANSCRIPT_SCHEMA_VERSION,
    TranscriptEntry,
)


class FakeClock:
    def __init__(
        self,
        value: datetime = datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc),
    ) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def _service(
    monkeypatch: pytest.MonkeyPatch,
    path: Path,
    **overrides: object,
) -> tuple[CompanionTranscriptService, FakeClock, Path]:
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(path))
    values: dict[str, object] = {"enabled": True, "transcripts": True}
    values.update(overrides)
    clock = FakeClock()
    service = CompanionTranscriptService(
        CompanionConfig(**values),  # type: ignore[arg-type]
        now=clock,
    )
    return service, clock, path


def _audit_rows(path: Path) -> list[tuple[object, ...]]:
    conn = sqlite3.connect(path)
    try:
        return list(
            conn.execute(
                "SELECT transcript_id, event, detail_json FROM transcript_events "
                "ORDER BY id ASC"
            ).fetchall()
        )
    finally:
        conn.close()


def _write_transcript_config(
    path: Path,
    *,
    enabled: bool = True,
    transcripts: bool = True,
) -> None:
    path.write_text(
        "[companion]\n"
        f"enabled = {str(enabled).lower()}\n"
        f"stt = {str(enabled).lower()}\n"
        f"transcripts = {str(transcripts).lower()}\n",
        encoding="utf-8",
    )


def test_transcript_config_defaults_profiles_and_validation(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_companion_config(root / "config" / "jarvis.toml")
    bonsai = load_companion_config(root / "config" / "jarvis.bonsai.toml")
    assert base == bonsai
    assert base.transcripts is False
    assert base.transcript_db_path is None

    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "transcripts = true\n"
        "transcript_db_path = 'C:/tmp/companion-transcripts.sqlite3'\n",
        encoding="utf-8",
    )
    config = load_companion_config(path)
    assert config.transcripts is True
    assert config.transcript_db_path == (
        "C:/tmp/companion-transcripts.sqlite3"
    )
    assert config.to_dict()["transcripts"] is True
    assert config.to_dict()["transcript_db_path"] == (
        "C:/tmp/companion-transcripts.sqlite3"
    )

    bad_type = tmp_path / "bad-type.toml"
    bad_type.write_text(
        "[companion]\ntranscripts = 'yes'\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="transcripts must be a boolean"):
        load_companion_config(bad_type)

    bad_path = tmp_path / "bad-path.toml"
    bad_path.write_text(
        "[companion]\ntranscript_db_path = 7\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="transcript_db_path"):
        load_companion_config(bad_path)

    with pytest.raises(ValueError, match="transcripts must be a boolean"):
        CompanionConfig(transcripts="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="transcript_db_path"):
        CompanionConfig(transcript_db_path="")


def test_transcript_paths_reject_repo_sentinel_and_collisions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = tmp_path / "transcripts.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(target))
    assert default_transcript_path() == target.resolve()
    with pytest.raises(CompanionError, match="empty"):
        default_transcript_path("   ")
    with pytest.raises(CompanionError, match="memory"):
        default_transcript_path(":memory:")

    repo_path = (
        Path(__file__).resolve().parents[1] / "companion-transcripts.sqlite3"
    )
    with pytest.raises(CompanionError, match="repository"):
        default_transcript_path(repo_path)
    with pytest.raises(CompanionError, match="repository"):
        CompanionTranscriptService(
            CompanionConfig(
                enabled=True,
                transcripts=True,
                transcript_db_path=str(repo_path),
            )
        )
    with pytest.raises(CompanionError, match="memory"):
        CompanionTranscriptService(
            CompanionConfig(
                enabled=True,
                transcripts=True,
                transcript_db_path=":memory:",
            )
        )

    shared = tmp_path / "shared.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(shared))
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(shared))
    with pytest.raises(CompanionError, match="separate"):
        CompanionTranscriptService(
            CompanionConfig(enabled=True, transcripts=True)
        )
    with pytest.raises(CompanionError, match="separate"):
        CompanionTranscriptService(
            CompanionConfig(
                enabled=True,
                transcripts=True,
                db_path=str(shared),
                transcript_db_path=str(shared),
            )
        )

    memory_shared = tmp_path / "memory-shared.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(memory_shared))
    monkeypatch.setenv(
        "JARVIS_COMPANION_TRANSCRIPT_DB", str(memory_shared)
    )
    with pytest.raises(CompanionError, match="separate"):
        CompanionTranscriptService(
            CompanionConfig(enabled=True, transcripts=True)
        )
    with pytest.raises(CompanionError, match="separate"):
        CompanionTranscriptService(
            CompanionConfig(
                enabled=True,
                transcripts=True,
                memory_db_path=str(memory_shared),
                transcript_db_path=str(memory_shared),
            )
        )
    assert not shared.exists()
    assert not memory_shared.exists()


def test_transcript_disabled_gates_every_operation_without_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    for overrides in (
        {"enabled": False, "transcripts": True},
        {"enabled": True, "transcripts": False},
        {"enabled": False, "transcripts": False},
    ):
        path = tmp_path / "disabled.sqlite3"
        service, _, _ = _service(monkeypatch, path, **overrides)
        calls = (
            lambda: service.record(
                "hello",
                "answer",
                agent="technical",
                route="explicit",
            ),
            lambda: service.count(),
            lambda: service.list(),
            lambda: service.search("hello"),
            lambda: service.delete(1),
            lambda: service.clear(),
        )
        for call in calls:
            with pytest.raises(CompanionError, match="disabled"):
                call()
        assert not path.exists()
        assert not path.parent.exists() or list(
            path.parent.glob("disabled.sqlite3*")
        ) == []


def test_transcript_reads_and_noop_deletes_do_not_create_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "missing" / "transcripts.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    assert service.count() == 0
    assert service.list() == ()
    assert service.search("anything") == ()
    assert service.delete(1) is False
    assert service.clear() == 0
    assert not path.exists()
    assert not path.parent.exists()

    entry = service.record(
        "hello",
        "grounded answer",
        agent="technical",
        route="explicit",
    )
    assert entry.id == 1
    assert path.exists()


def test_transcript_record_list_search_delete_clear_and_audit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "nested" / "transcripts.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    first = service.record(
        "Explain gold bias ﬁne",
        "Gold remains range-bound.",
        agent="technical",
        route="keyword:gold",
    )
    assert first.id == 1
    assert first.user_text == "Explain gold bias ﬁne"
    assert first.assistant_text == "Gold remains range-bound."
    assert first.agent == "technical"
    assert first.route == "keyword:gold"
    assert first.created_at == "2026-12-21T08:00:00+00:00"
    second = service.record(
        "What is the macro setup?",
        "Rates are the main driver.",
        agent="usd_rates",
        route="keyword:macro",
    )
    assert second.id == 2

    assert service.count() == 2
    assert service.list() == (second, first)
    assert service.list(limit=1) == (second,)
    assert service.search("GOLD RANGE") == (first,)
    assert service.search("gold rates") == ()
    assert service.search("rates") == (second,)
    assert service.search("MACRO driver", limit=1) == (second,)
    assert service.search("gold", limit=1) == (first,)
    assert service.search("fine") == (first,)

    assert service.delete(2) is True
    assert service.delete(2) is False
    assert service.count() == 1
    assert service.clear() == 1
    assert service.list() == ()
    assert service.clear() == 0

    events = _audit_rows(path)
    assert [row[1] for row in events] == [
        "transcript_saved",
        "transcript_saved",
        "transcript_deleted",
        "transcript_cleared",
    ]
    assert events[0][0] == 1
    assert events[0][2] == '{"agent":"technical","pruned":0}'
    assert events[1][2] == '{"agent":"usd_rates","pruned":0}'
    assert events[3][2] == '{"count":1}'
    assert all(
        "gold" not in str(row[2]).lower()
        and "range" not in str(row[2]).lower()
        and "macro" not in str(row[2]).lower()
        for row in events
    )


def test_transcript_bounds_validation_and_limits(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service, clock, _ = _service(monkeypatch, tmp_path / "transcripts.sqlite3")
    for value in ("", "   ", "\n\t"):
        with pytest.raises(CompanionError, match="empty"):
            service.record(
                value, "answer", agent="technical", route="explicit"
            )
        with pytest.raises(CompanionError, match="empty"):
            service.record(
                "hello", value, agent="technical", route="explicit"
            )
        with pytest.raises(CompanionError, match="empty"):
            service.record(
                "hello", "answer", agent=value, route="explicit"
            )
        with pytest.raises(CompanionError, match="empty"):
            service.record(
                "hello", "answer", agent="technical", route=value
            )
    with pytest.raises(CompanionError, match="exceeds"):
        service.record(
            "x" * (MAX_USER_CHARS + 1),
            "answer",
            agent="technical",
            route="explicit",
        )
    with pytest.raises(CompanionError, match="exceeds"):
        service.record(
            "hello",
            "x" * (MAX_ASSISTANT_CHARS + 1),
            agent="technical",
            route="explicit",
        )
    with pytest.raises(CompanionError, match="exceeds"):
        service.record(
            "hello",
            "answer",
            agent="x" * (MAX_AGENT_CHARS + 1),
            route="explicit",
        )
    with pytest.raises(CompanionError, match="exceeds"):
        service.record(
            "hello",
            "answer",
            agent="technical",
            route="x" * (MAX_ROUTE_CHARS + 1),
        )
    with pytest.raises(ValueError, match="string"):
        service.record(
            123, "answer", agent="technical", route="explicit"
        )  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="string"):
        service.record(
            "hello", 123, agent="technical", route="explicit"
        )  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="string"):
        service.record(
            "hello", "answer", agent=123, route="explicit"
        )  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="string"):
        service.record(
            "hello", "answer", agent="technical", route=123
        )  # type: ignore[arg-type]

    for query in ("", "   "):
        with pytest.raises(ValueError, match="empty"):
            service.search(query)
    with pytest.raises(ValueError, match="string"):
        service.search(123)  # type: ignore[arg-type]
    with pytest.raises(CompanionError, match="query exceeds"):
        service.search("q" * (MAX_QUERY_CHARS + 1))
    with pytest.raises(CompanionError, match="query exceeds"):
        service.search("a" + (" " * MAX_QUERY_CHARS))
    with pytest.raises(CompanionError, match="query exceeds"):
        service.search("ß" * (MAX_QUERY_CHARS // 2 + 1))
    with pytest.raises(CompanionError, match="at most"):
        service.search(" ".join(f"term{i}" for i in range(9)))

    for invalid_limit in (0, -1, True, MAX_SEARCH_LIMIT + 1):
        with pytest.raises(ValueError, match="search limit"):
            service.search("hello", limit=invalid_limit)
    for invalid_limit in (0, -1, True, MAX_LIST_LIMIT + 1):
        with pytest.raises(ValueError, match="list limit"):
            service.list(limit=invalid_limit)
    for invalid_id in (0, -1, True, "1"):
        with pytest.raises(ValueError, match="transcript_id"):
            service.delete(invalid_id)  # type: ignore[arg-type]

    with pytest.raises(CompanionError, match="clock"):
        CompanionTranscriptService(
            CompanionConfig(enabled=True, transcripts=True),
            now=lambda: "now",  # type: ignore[arg-type,return-value]
        ).record(
            "hello",
            "answer",
            agent="technical",
            route="explicit",
        )

    clock.value = datetime(2026, 12, 21, 8, 0)
    normalized = service.record(
        "hello", "answer", agent="technical", route="explicit"
    )
    assert normalized.created_at == "2026-12-21T08:00:00+00:00"


def test_transcript_redacts_content_and_never_audits_payloads(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "transcripts.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    secret = "Authorization: Bearer supersecret123"
    api_key = "sk-abcdefghijklmnopqrstuvwx"
    entry = service.record(
        f"Note {secret}",
        f"Answer {api_key}",
        agent="technical",
        route="explicit",
    )
    assert "supersecret123" not in entry.user_text
    assert "sk-abcdef" not in entry.assistant_text
    assert "Authorization=***" in entry.user_text
    assert "[REDACTED]" in entry.assistant_text
    assert "supersecret123" not in render_transcript(entry)
    assert "sk-abcdef" not in render_transcript(entry)
    assert "supersecret123" not in json.dumps(entry.to_dict())
    assert "sk-abcdef" not in json.dumps(entry.to_dict())

    events = _audit_rows(path)
    assert events == [
        (1, "transcript_saved", '{"agent":"technical","pruned":0}'),
    ]
    assert "supersecret123" not in str(events)
    assert "sk-abcdef" not in str(events)
    assert "explicit" not in str(events)

    with pytest.raises(CompanionError, match="exceeds") as exc_info:
        service.record(
            "Password=do-not-echo " + ("x" * MAX_USER_CHARS),
            "answer",
            agent="technical",
            route="explicit",
        )
    assert "do-not-echo" not in str(exc_info.value)


def test_transcript_rolling_retention_prunes_oldest(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "rolling.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    for index in range(MAX_TRANSCRIPTS):
        service.record(
            f"user {index}",
            f"answer {index}",
            agent="technical",
            route="explicit",
        )
    assert service.count() == MAX_TRANSCRIPTS
    latest = service.record(
        f"user {MAX_TRANSCRIPTS}",
        f"answer {MAX_TRANSCRIPTS}",
        agent="technical",
        route="explicit",
    )
    assert latest.id == MAX_TRANSCRIPTS + 1
    assert service.count() == MAX_TRANSCRIPTS
    assert service.list(limit=1) == (latest,)
    conn = sqlite3.connect(path)
    try:
        bounds = conn.execute(
            "SELECT MIN(id), MAX(id), COUNT(*) FROM transcripts"
        ).fetchone()
    finally:
        conn.close()
    assert bounds == (2, MAX_TRANSCRIPTS + 1, MAX_TRANSCRIPTS)
    assert service.search("user 500") == (latest,)
    detail = json.loads(str(_audit_rows(path)[-1][2]))
    assert detail == {"agent": "technical", "pruned": 1}


def test_transcript_renderers_schema_and_absent_table(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "transcripts.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    assert render_transcripts(()) == "No companion transcripts."
    assert (
        render_transcripts((), empty="No matching companion transcripts.")
        == "No matching companion transcripts."
    )
    entry = service.record(
        "hello",
        "grounded answer",
        agent="technical",
        route="explicit",
    )
    assert isinstance(entry, TranscriptEntry)
    rendered = render_transcripts((entry,))
    assert "Companion transcripts (1):" in rendered
    assert "Transcript #1" in rendered
    assert "agent=technical" in rendered
    assert "route=explicit" in rendered
    assert "user: hello" in rendered
    assert "assistant: grounded answer" in rendered
    assert transcript_json(entry) == entry.to_dict()
    assert transcripts_json((entry,)) == {
        "count": 1,
        "transcripts": [entry.to_dict()],
    }

    conn = sqlite3.connect(path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    assert version == TRANSCRIPT_SCHEMA_VERSION

    absent = tmp_path / "empty.sqlite3"
    sqlite3.connect(absent).close()
    absent_service, _, _ = _service(monkeypatch, absent)
    assert absent_service.count() == 0
    assert absent_service.list() == ()
    assert absent_service.delete(1) is False
    assert absent_service.clear() == 0
    with pytest.raises(CompanionError, match="not initialized"):
        absent_service.validate()
    with pytest.raises(CompanionError, match="not initialized"):
        absent_service.record(
            "hello",
            "answer",
            agent="technical",
            route="explicit",
        )
    conn = sqlite3.connect(absent)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert (
            conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
            == []
        )
    finally:
        conn.close()

    bad_path = tmp_path / "bad-schema.sqlite3"
    conn = sqlite3.connect(bad_path)
    try:
        conn.execute("PRAGMA user_version = 99")
        conn.commit()
    finally:
        conn.close()
    bad, _, _ = _service(monkeypatch, bad_path)
    with pytest.raises(CompanionError, match="schema version 99"):
        bad.validate()
    with pytest.raises(CompanionError, match="schema version 99"):
        bad.list()
    with pytest.raises(CompanionError, match="schema version 99"):
        bad.record(
            "hello",
            "answer",
            agent="technical",
            route="explicit",
        )

    missing_tables = tmp_path / "missing-tables.sqlite3"
    conn = sqlite3.connect(missing_tables)
    try:
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
    finally:
        conn.close()
    missing, _, _ = _service(monkeypatch, missing_tables)
    with pytest.raises(CompanionError, match="missing required tables"):
        missing.validate()
    with pytest.raises(CompanionError, match="missing required tables"):
        missing.clear()


def test_transcript_rejects_unrelated_existing_database_without_mutation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "unrelated.sqlite3"
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE notes (value TEXT NOT NULL)")
        conn.execute("INSERT INTO notes (value) VALUES ('keep me')")
        conn.commit()
    finally:
        conn.close()
    service, _, _ = _service(monkeypatch, path)
    calls = (
        lambda: service.validate(),
        lambda: service.record(
            "hello",
            "answer",
            agent="technical",
            route="explicit",
        ),
        service.count,
        service.list,
        lambda: service.search("hello"),
        lambda: service.delete(1),
        service.clear,
    )
    for call in calls:
        with pytest.raises(CompanionError, match="existing database"):
            call()
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert (
            conn.execute("PRAGMA journal_mode").fetchone()[0].lower()
            == "delete"
        )
        assert conn.execute("SELECT value FROM notes").fetchall() == [
            ("keep me",)
        ]
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    finally:
        conn.close()
    assert tables == {"notes"}


def test_cli_transcript_commands_status_and_disabled_gating(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "cli-transcripts.sqlite3"
    config_path = tmp_path / "jarvis.toml"
    _write_transcript_config(config_path)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("JARVIS_COMPANION_TRANSCRIPT_DB", str(db_path))

    assert cli.main(["companion", "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["transcripts"] is True
    assert status["transcript_database_present"] is False
    assert status["transcript_count"] == 0
    assert not db_path.exists()
    assert cli.main(["companion", "status"]) == 0
    output = capsys.readouterr().out
    assert "Transcripts: enabled" in output
    assert "Transcript entries: 0" in output
    assert "Transcript database: absent" in output
    assert not db_path.exists()

    assert cli.main(["companion", "transcript", "list"]) == 0
    assert "No companion transcripts." in capsys.readouterr().out
    assert not db_path.exists()

    service = CompanionTranscriptService(
        CompanionConfig(
            enabled=True,
            transcripts=True,
            transcript_db_path=str(db_path),
        )
    )
    service.record(
        "Likes green tea",
        "Noted the preference.",
        agent="technical",
        route="explicit",
    )
    service.record(
        "What is the gold trend?",
        "Gold is range-bound.",
        agent="technical",
        route="keyword:gold",
    )

    assert cli.main(["companion", "transcript", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 2
    assert [item["id"] for item in listed["transcripts"]] == [2, 1]

    assert cli.main(["companion", "transcript", "list"]) == 0
    text = capsys.readouterr().out
    assert "Companion transcripts (2):" in text
    assert "Transcript #2" in text

    assert (
        cli.main(
            [
                "companion",
                "transcript",
                "search",
                "gold",
                "range",
                "--json",
            ]
        )
        == 0
    )
    found = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in found["transcripts"]] == [2]

    assert (
        cli.main(["companion", "transcript", "search", "nothing"]) == 0
    )
    assert "No matching companion transcripts." in capsys.readouterr().out

    assert (
        cli.main(["companion", "transcript", "delete", "1", "--json"]) == 0
    )
    assert json.loads(capsys.readouterr().out) == {
        "deleted": True,
        "id": 1,
    }
    assert cli.main(["companion", "transcript", "delete", "1"]) == 0
    assert "was not found" in capsys.readouterr().out

    assert cli.main(["companion", "transcript", "clear"]) == 1
    assert "--yes" in capsys.readouterr().err
    assert len(_audit_rows(db_path)) >= 2

    assert (
        cli.main(
            ["companion", "transcript", "clear", "--yes", "--json"]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {"cleared": 1}
    assert cli.main(["companion", "transcript", "clear", "--yes"]) == 0
    assert "Cleared 0 companion transcripts." in capsys.readouterr().out

    assert cli.main(["companion", "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["transcript_database_present"] is True
    assert status["transcript_count"] == 0

    _write_transcript_config(config_path, enabled=True, transcripts=False)
    assert cli.main(["companion", "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["transcripts"] is False
    assert status["transcript_database_present"] is True
    assert status["transcript_count"] is None

    disabled_db = tmp_path / "disabled-transcripts.sqlite3"
    _write_transcript_config(config_path, enabled=True, transcripts=False)
    monkeypatch.setenv(
        "JARVIS_COMPANION_TRANSCRIPT_DB", str(disabled_db)
    )
    assert cli.main(["companion", "transcript", "list"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert cli.main(["companion", "transcript", "search", "gold"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert cli.main(["companion", "transcript", "clear", "--yes"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert not disabled_db.exists()

    assert cli.main(["companion", "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["transcripts"] is False
    assert status["transcript_count"] is None
    assert not disabled_db.exists()

    _write_transcript_config(config_path, enabled=False, transcripts=True)
    assert cli.main(["companion", "transcript", "list"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert not disabled_db.exists()

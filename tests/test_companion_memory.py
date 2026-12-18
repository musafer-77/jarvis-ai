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
    CompanionMemoryService,
    MAX_CONTENT_CHARS,
    MAX_ENTRIES,
    MAX_LIST_LIMIT,
    MAX_QUERY_CHARS,
    MAX_SEARCH_LIMIT,
    MAX_TAGS,
    MAX_TAG_CHARS,
    MEMORY_NAMESPACE,
    MEMORY_SCHEMA_VERSION,
    MemoryEntry,
    default_memory_path,
    load_companion_config,
    memories_json,
    render_memories,
    render_memory,
)


class FakeClock:
    def __init__(
        self,
        value: datetime = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc),
    ) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def _service(
    monkeypatch: pytest.MonkeyPatch,
    path: Path,
    **overrides: object,
) -> tuple[CompanionMemoryService, FakeClock, Path]:
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(path))
    values: dict[str, object] = {"enabled": True, "memory": True}
    values.update(overrides)
    clock = FakeClock()
    service = CompanionMemoryService(
        CompanionConfig(**values),  # type: ignore[arg-type]
        now=clock,
    )
    return service, clock, path


def test_memory_count_is_gated_and_read_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    disabled = CompanionMemoryService(
        CompanionConfig(enabled=True, memory=False)
    )
    with pytest.raises(CompanionError, match="disabled"):
        disabled.count()

    service, _, path = _service(
        monkeypatch, tmp_path / "count-memory.sqlite3"
    )
    assert service.count() == 0
    assert not path.exists()
    service.add("Lives in Lisbon", tags=("home",))
    service.add("Likes green tea", kind="preference")
    assert service.count() == 2
    assert path.exists()


def test_memory_count_handles_absent_table(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "empty-memory.sqlite3"
    sqlite3.connect(path).close()
    service, _, _ = _service(monkeypatch, path)
    assert service.count() == 0


def _audit_rows(path: Path) -> list[tuple[object, ...]]:
    conn = sqlite3.connect(path)
    try:
        return list(
            conn.execute(
                "SELECT memory_id, event, detail_json FROM memory_events "
                "ORDER BY id ASC"
            ).fetchall()
        )
    finally:
        conn.close()


def _write_memory_config(
    path: Path,
    *,
    enabled: bool = True,
    memory: bool = True,
) -> None:
    path.write_text(
        "[companion]\n"
        f"enabled = {str(enabled).lower()}\n"
        f"memory = {str(memory).lower()}\n",
        encoding="utf-8",
    )


def test_memory_config_defaults_profiles_and_validation(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_companion_config(root / "config" / "jarvis.toml")
    bonsai = load_companion_config(root / "config" / "jarvis.bonsai.toml")
    assert base == bonsai
    assert base.memory is False
    assert base.memory_db_path is None

    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "memory = true\n"
        "memory_db_path = 'C:/tmp/companion-memory.sqlite3'\n",
        encoding="utf-8",
    )
    config = load_companion_config(path)
    assert config.memory is True
    assert config.memory_db_path == "C:/tmp/companion-memory.sqlite3"
    assert config.to_dict()["memory"] is True
    assert config.to_dict()["memory_db_path"] == (
        "C:/tmp/companion-memory.sqlite3"
    )

    bad_type = tmp_path / "bad-type.toml"
    bad_type.write_text(
        "[companion]\nmemory = 'yes'\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="memory must be a boolean"):
        load_companion_config(bad_type)

    bad_path = tmp_path / "bad-path.toml"
    bad_path.write_text(
        "[companion]\nmemory_db_path = 7\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="memory_db_path"):
        load_companion_config(bad_path)

    with pytest.raises(ValueError, match="memory must be a boolean"):
        CompanionConfig(memory="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="memory_db_path"):
        CompanionConfig(memory_db_path="")


def test_memory_paths_reject_repository_and_memory_sentinel(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = tmp_path / "memory.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(target))
    assert default_memory_path() == target.resolve()
    with pytest.raises(CompanionError, match="empty"):
        default_memory_path("   ")
    with pytest.raises(CompanionError, match="memory"):
        default_memory_path(":memory:")

    repo_path = (
        Path(__file__).resolve().parents[1] / "companion-memory.sqlite3"
    )
    with pytest.raises(CompanionError, match="repository"):
        default_memory_path(repo_path)
    with pytest.raises(CompanionError, match="repository"):
        CompanionMemoryService(
            CompanionConfig(
                enabled=True,
                memory=True,
                memory_db_path=str(repo_path),
            )
        )
    with pytest.raises(CompanionError, match="memory"):
        CompanionMemoryService(
            CompanionConfig(
                enabled=True,
                memory=True,
                memory_db_path=":memory:",
            )
        )

    collision = tmp_path / "shared.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(collision))
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(collision))
    with pytest.raises(CompanionError, match="separate"):
        CompanionMemoryService(
            CompanionConfig(enabled=True, memory=True)
        )
    with pytest.raises(CompanionError, match="separate"):
        CompanionMemoryService(
            CompanionConfig(
                enabled=True,
                memory=True,
                db_path=str(collision),
                memory_db_path=str(collision),
            )
        )
    assert not collision.exists()


def test_memory_disabled_gates_every_operation_without_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    for overrides in (
        {"enabled": False, "memory": True},
        {"enabled": True, "memory": False},
        {"enabled": False, "memory": False},
    ):
        path = tmp_path / "disabled.sqlite3"
        service, _, _ = _service(monkeypatch, path, **overrides)
        calls = (
            lambda: service.add("Lives in Lisbon"),
            lambda: service.get(1),
            lambda: service.list(),
            lambda: service.search("Lisbon"),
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


def test_memory_reads_and_noop_deletes_do_not_create_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "missing" / "memory.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    assert service.get(1) is None
    assert service.list() == ()
    assert service.search("anything") == ()
    assert service.delete(1) is False
    assert service.clear() == 0
    assert not path.exists()
    assert not path.parent.exists()

    entry = service.add("Lives in Lisbon")
    assert entry.id == 1
    assert path.exists()


def test_memory_crud_list_search_tags_and_duplicates(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "nested" / "memory.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    first = service.add(
        "Prefers oat milk in coffee",
        kind="preference",
        tags=["Drink", "morning", "drink", "C++", "Café"],
    )
    assert first.id == 1
    assert first.namespace == MEMORY_NAMESPACE
    assert first.kind == "preference"
    assert first.content == "Prefers oat milk in coffee"
    assert first.tags == ("C++", "Café", "Drink", "morning")
    assert first.created_at == "2026-12-17T08:00:00+00:00"
    second = service.add("Lives in Lisbon ﬁne", tags=["home"])
    assert second.id == 2
    assert second.content == "Lives in Lisbon ﬁne"

    assert service.get(1) == first
    assert service.get(99) is None
    assert service.list() == (second, first)
    assert service.list(kind="preference") == (first,)
    assert service.list(kind="fact") == (second,)
    assert service.list(limit=1) == (second,)

    assert service.search("OAT COFFEE") == (first,)
    assert service.search("coffee lisbon") == ()
    assert service.search("drink") == (first,)
    assert service.search("lisbon", kind="fact") == (second,)
    assert service.search("lisbon", kind="preference") == ()
    assert service.search("HOME", limit=1) == (second,)
    assert service.search_any("coffee lisbon") == (second, first)
    assert service.search_any("oat coffee") == (first,)
    assert service.search_any("lisbon", kind="fact") == (second,)
    assert service.search_any("lisbon", kind="preference") == ()
    assert service.search_any("HOME", limit=1) == (second,)

    with pytest.raises(CompanionError, match="already exists"):
        service.add(
            "prefers   oat milk in coffee",
            kind="preference",
            tags=["other"],
        )
    assert len(service.list()) == 2

    same_text_fact = service.add(
        "Prefers oat milk in coffee", kind="fact"
    )
    assert same_text_fact.id == 3

    assert service.delete(2) is True
    assert service.delete(2) is False
    assert service.get(2) is None
    assert service.clear() == 2
    assert service.list() == ()
    assert service.clear() == 0

    events = _audit_rows(path)
    assert [row[1] for row in events] == [
        "memory_added",
        "memory_added",
        "memory_added",
        "memory_deleted",
        "memory_cleared",
    ]
    assert events[-1][2] == '{"count":2}'
    assert all(
        "Lisbon" not in str(row[2])
        and "oat milk" not in str(row[2])
        and "home" not in str(row[2])
        for row in events
    )


def test_memory_bounds_validation_and_entry_limit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service, _, _ = _service(monkeypatch, tmp_path / "memory.sqlite3")
    for content in ("", "   ", "\n\t"):
        with pytest.raises(CompanionError, match="empty"):
            service.add(content)
    with pytest.raises(CompanionError, match="exceeds"):
        service.add("x" * (MAX_CONTENT_CHARS + 1))
    with pytest.raises(ValueError, match="string"):
        service.add(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="kind"):
        service.add("Lives in Lisbon", kind="note")  # type: ignore[arg-type]

    with pytest.raises(CompanionError, match="at most"):
        service.add("Tagged", tags=[f"tag{i}" for i in range(MAX_TAGS + 1)])
    with pytest.raises(ValueError, match="iterable"):
        service.add("Tagged", tags="tag")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="strings"):
        service.add("Tagged", tags=[1])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="empty"):
        service.add("Tagged", tags=["   "])
    with pytest.raises(CompanionError, match="tag exceeds"):
        service.add("Tagged", tags=["t" * (MAX_TAG_CHARS + 1)])

    for query in ("", "   "):
        with pytest.raises(ValueError, match="empty"):
            service.search(query)
    with pytest.raises(ValueError, match="string"):
        service.search(123)  # type: ignore[arg-type]
    with pytest.raises(CompanionError, match="query exceeds"):
        service.search("q" * (MAX_QUERY_CHARS + 1))
    with pytest.raises(CompanionError, match="at most"):
        service.search(" ".join(f"term{i}" for i in range(9)))

    for invalid_limit in (0, -1, True, MAX_SEARCH_LIMIT + 1):
        with pytest.raises(ValueError, match="search limit"):
            service.search("Lisbon", limit=invalid_limit)
    for invalid_limit in (0, True, MAX_LIST_LIMIT + 1):
        with pytest.raises(ValueError, match="list limit"):
            service.list(limit=invalid_limit)
    for invalid_id in (0, -1, True, "1"):
        with pytest.raises(ValueError, match="memory_id"):
            service.get(invalid_id)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="memory_id"):
            service.delete(invalid_id)  # type: ignore[arg-type]

    for index in range(MAX_ENTRIES):
        service.add(f"durable fact {index}")
    with pytest.raises(CompanionError, match="limit"):
        service.add("one too many")
    assert service.delete(1) is True
    assert service.add("room again").id > MAX_ENTRIES


def test_memory_redacts_content_and_never_audits_payloads(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "memory.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    secret = "Authorization: Bearer supersecret123"
    api_key = "sk-abcdefghijklmnopqrstuvwx"
    entry = service.add(
        f"Note {secret} and key {api_key}",
        tags=["private"],
    )
    assert "supersecret123" not in entry.content
    assert "sk-abcdef" not in entry.content
    assert "Authorization=***" in entry.content
    assert "[REDACTED]" in entry.content
    assert "supersecret123" not in render_memory(entry)
    assert "sk-abcdef" not in render_memory(entry)
    assert "supersecret123" not in json.dumps(entry.to_dict())
    assert "sk-abcdef" not in json.dumps(entry.to_dict())

    events = _audit_rows(path)
    assert events == [
        (1, "memory_added", '{"kind":"fact","tag_count":1}'),
    ]
    assert "supersecret123" not in str(events)
    assert "sk-abcdef" not in str(events)
    assert "private" not in str(events)

    with pytest.raises(CompanionError, match="exceeds") as exc_info:
        service.add("Password=do-not-echo " + ("x" * MAX_CONTENT_CHARS))
    assert "do-not-echo" not in str(exc_info.value)


def test_memory_renderers_and_schema_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "memory.sqlite3"
    service, _, _ = _service(monkeypatch, path)
    assert render_memories(()) == "No companion memories."
    assert (
        render_memories((), empty="No matching companion memories.")
        == "No matching companion memories."
    )
    entry = service.add("Lives in Lisbon", kind="fact", tags=["home"])
    assert isinstance(entry, MemoryEntry)
    rendered = render_memories((entry,))
    assert "Companion memories (1):" in rendered
    assert "Memory #1 [fact]" in rendered
    assert "tags=home" in rendered
    assert "Lives in Lisbon" in rendered
    assert memories_json((entry,)) == {
        "count": 1,
        "memories": [entry.to_dict()],
    }

    bad_path = tmp_path / "bad-schema.sqlite3"
    conn = sqlite3.connect(bad_path)
    try:
        conn.execute("PRAGMA user_version = 99")
        conn.commit()
    finally:
        conn.close()
    bad, _, _ = _service(monkeypatch, bad_path)
    with pytest.raises(CompanionError, match="schema version 99"):
        bad.list()
    with pytest.raises(CompanionError, match="schema version 99"):
        bad.add("Lives in Lisbon")

    conn = sqlite3.connect(path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    assert version == MEMORY_SCHEMA_VERSION


def test_cli_memory_commands_and_disabled_gating(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "cli-memory.sqlite3"
    config_path = tmp_path / "jarvis.toml"
    _write_memory_config(config_path)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(db_path))

    assert cli.main(["companion", "status", "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["enabled"] is True
    assert status["memory"] is True
    assert status["memory_database_present"] is False
    assert status["memory_count"] == 0
    assert not db_path.exists()
    assert cli.main(["companion", "status"]) == 0
    output = capsys.readouterr().out
    assert "Memory: enabled" in output
    assert "Memory entries: 0" in output
    assert not db_path.exists()

    assert cli.main(["companion", "memory", "list"]) == 0
    assert "No companion memories." in capsys.readouterr().out
    assert not db_path.exists()

    assert (
        cli.main(
            [
                "companion",
                "memory",
                "add",
                "Likes",
                "green",
                "tea",
                "--kind",
                "preference",
                "--tag",
                "drink",
                "--json",
            ]
        )
        == 0
    )
    added = json.loads(capsys.readouterr().out)
    assert added["memory"]["id"] == 1
    assert added["memory"]["kind"] == "preference"
    assert added["memory"]["tags"] == ["drink"]
    assert db_path.exists()

    assert (
        cli.main(
            [
                "companion",
                "memory",
                "add",
                "Lives in Lisbon",
                "--tag",
                "home",
            ]
        )
        == 0
    )
    text = capsys.readouterr().out
    assert "Added companion memory." in text
    assert "Memory #2 [fact]" in text

    assert cli.main(["companion", "memory", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 2
    assert [item["id"] for item in listed["memories"]] == [2, 1]

    assert (
        cli.main(
            [
                "companion",
                "memory",
                "list",
                "--kind",
                "preference",
                "--format",
                "json",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["count"] == 1

    assert (
        cli.main(
            ["companion", "memory", "search", "green", "tea", "--json"]
        )
        == 0
    )
    found = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in found["memories"]] == [1]

    assert cli.main(["companion", "memory", "search", "nothing"]) == 0
    assert "No matching companion memories." in capsys.readouterr().out

    assert cli.main(["companion", "memory", "delete", "1", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "deleted": True,
        "id": 1,
    }
    assert cli.main(["companion", "memory", "delete", "1"]) == 0
    assert "was not found" in capsys.readouterr().out

    assert cli.main(["companion", "memory", "clear"]) == 1
    assert "--yes" in capsys.readouterr().err
    assert len(_audit_rows(db_path)) >= 2

    assert cli.main(["companion", "memory", "clear", "--yes", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"cleared": 1}
    assert cli.main(["companion", "memory", "clear", "--yes"]) == 0
    assert "Cleared 0 companion memories." in capsys.readouterr().out

    disabled_db = tmp_path / "disabled-memory.sqlite3"
    _write_memory_config(config_path, enabled=True, memory=False)
    monkeypatch.setenv("JARVIS_COMPANION_MEMORY_DB", str(disabled_db))
    assert cli.main(["companion", "memory", "list"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert cli.main(["companion", "memory", "add", "Nope"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert cli.main(["companion", "memory", "clear", "--yes"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert not disabled_db.exists()

    assert cli.main(["companion", "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["memory"] is False

    _write_memory_config(config_path, enabled=False, memory=True)
    assert cli.main(["companion", "memory", "list"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert not disabled_db.exists()

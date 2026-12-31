from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.history import (
    HistoryError,
    HistoryParameters,
    SnapshotHistoryRecord,
    SnapshotStore,
    compare_snapshots,
    default_history_path,
    detect_changes,
    payload_sha256,
    record_from_snapshot,
)


def _record(**overrides: object) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": None,
        "recorded_at": "2026-12-03T00:00:00+00:00",
        "generated_at": "2026-12-03T00:00:00+00:00",
        "rules_version": "gold_snapshot_v5",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "trending_up",
        "close": 2500.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 1,
        "reaction_events": 1,
        "payload_sha256": "hash",
        "payload_json": "{}",
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


def test_store_saves_and_lists_latest_first(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")

    first, first_created = store.save(_record(payload_sha256="one"))
    second, second_created = store.save(
        _record(
            generated_at="2026-12-04T00:00:00+00:00",
            payload_sha256="two",
        )
    )

    assert first_created is True
    assert second_created is True
    assert first.id == 1
    assert second.id == 2
    records = store.list()
    assert [record.id for record in records] == [2, 1]
    assert store.latest().id == 2
    assert store.previous(second.id).id == 1


def test_store_deduplicates_payload_hash(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    record = _record(payload_sha256="same")

    saved, created = store.save(record)
    duplicate, duplicate_created = store.save(record)

    assert created is True
    assert duplicate_created is False
    assert duplicate.id == saved.id
    assert store.count() == 1


def test_store_prunes_to_retention(tmp_path) -> None:
    store = SnapshotStore(
        tmp_path / "history.sqlite3",
        HistoryParameters(retention=2),
    )

    for index in range(3):
        store.save(_record(payload_sha256=f"hash-{index}"))

    assert store.count() == 2
    assert [record.id for record in store.list()] == [3, 2]


def test_store_filters_by_symbol_and_interval(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    store.save(_record(payload_sha256="gold"))
    store.save(
        _record(
            symbol="XAG/USD",
            interval="1day",
            payload_sha256="silver",
        )
    )

    assert store.latest(symbol="XAU/USD").id == 1
    assert store.latest(symbol="XAG/USD").id == 2
    assert store.latest(interval="4h") is None
    assert store.previous(2, symbol="XAU/USD").id == 1


def test_store_reads_missing_database_without_creating(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)

    assert store.list() == ()
    assert store.latest() is None
    assert store.count() == 0
    assert path.exists() is False


def test_store_rejects_corrupt_database(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    path.write_bytes(b"not a sqlite database")

    with pytest.raises(HistoryError):
        SnapshotStore(path).list()


def test_store_rejects_unknown_schema_version(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA user_version = 99")
    connection.close()

    with pytest.raises(HistoryError, match="schema version 99"):
        SnapshotStore(path).save(_record())


def test_store_rejects_invalid_limit(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")

    with pytest.raises(ValueError):
        store.list(limit=0)
    with pytest.raises(ValueError):
        store.previous(True)


def test_detect_changes_reports_decision_fields() -> None:
    previous = _record()
    current = replace(
        previous,
        rules_version="gold_snapshot_v6",
        symbol="XAG/USD",
        interval="4h",
        bias="sell_bias",
        confidence="low",
        regime="trending_down",
        event_risk_level="imminent",
        event_blackout=True,
        missing_count=2,
        warning_count=3,
        surprise_events=2,
        reaction_events=0,
    )

    changes = detect_changes(previous, current)
    fields = {change.field for change in changes}
    severities = {change.field: change.severity for change in changes}

    assert fields == {
        "rules_version",
        "symbol",
        "interval",
        "bias",
        "confidence",
        "regime",
        "event_risk_level",
        "event_blackout",
        "missing_count",
        "warning_count",
        "surprise_events",
        "reaction_events",
    }
    assert severities["bias"] == "high"
    assert severities["confidence"] == "medium"
    assert severities["warning_count"] == "low"


def test_detect_changes_returns_empty_for_identical_records() -> None:
    assert detect_changes(_record(), _record()) == ()


def test_store_get_returns_saved_record_and_missing(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    saved, _ = store.save(_record(payload_sha256="one"))

    assert store.get(saved.id) == saved
    assert store.get(99) is None


def test_store_get_rejects_invalid_ids_without_creating_database(
    tmp_path,
) -> None:
    path = tmp_path / "missing.sqlite3"
    store = SnapshotStore(path)

    for bad in (0, -1, True, 1 << 63):
        with pytest.raises(ValueError):
            store.get(bad)  # type: ignore[arg-type]
    assert store.get(5) is None
    assert path.exists() is False


def test_compare_snapshots_reports_close_delta_and_changes() -> None:
    base = _record(close=2500.0)
    current = replace(
        base,
        id=2,
        close=2550.0,
        bias="sell_bias",
        warning_count=2,
    )

    comparison = compare_snapshots(base, current)

    assert comparison.base is base
    assert comparison.current is current
    assert comparison.close_delta == pytest.approx(50.0)
    assert comparison.close_change_pct == pytest.approx(2.0)
    assert {change.field for change in comparison.changes} == {
        "bias",
        "warning_count",
    }
    payload = comparison.to_dict()
    assert payload["base"]["close"] == 2500.0
    assert payload["current"]["close"] == 2550.0
    assert payload["close_delta"] == pytest.approx(50.0)
    assert payload["close_change_pct"] == pytest.approx(2.0)
    assert len(payload["changes"]) == 2


def test_compare_snapshots_handles_zero_base_close() -> None:
    comparison = compare_snapshots(
        _record(close=0.0),
        _record(close=10.0),
    )

    assert comparison.close_delta == pytest.approx(10.0)
    assert comparison.close_change_pct is None


def test_history_cli_compare_json_and_text(
    monkeypatch, capsys, tmp_path
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(path))
    store = SnapshotStore(path)
    first, _ = store.save(_record(payload_sha256="one", close=2500.0))
    second, _ = store.save(
        _record(
            payload_sha256="two",
            generated_at="2026-12-04T00:00:00+00:00",
            close=2550.0,
            bias="sell_bias",
        )
    )

    code = main(["history", "--compare", str(first.id), "--json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert [record["id"] for record in payload["records"]] == [
        second.id,
        first.id,
    ]
    assert [change["field"] for change in payload["changes"]] == ["bias"]
    comparison = payload["comparison"]
    assert comparison["base"]["id"] == first.id
    assert comparison["current"]["id"] == second.id
    assert comparison["close_delta"] == pytest.approx(50.0)
    assert comparison["close_change_pct"] == pytest.approx(2.0)
    assert [change["field"] for change in comparison["changes"]] == ["bias"]

    code = main(["history", "--compare", str(first.id)])

    assert code == 0
    text = capsys.readouterr().out
    assert (
        f"Compared with snapshot #{first.id} (latest #{second.id})" in text
    )
    assert "Bias changed from buy_bias to sell_bias. [high]" in text


def test_history_cli_without_compare_omits_comparison(
    monkeypatch, capsys, tmp_path
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(path))
    store = SnapshotStore(path)
    store.save(_record(payload_sha256="one"))
    store.save(_record(payload_sha256="two"))

    code = main(["history", "--json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert "comparison" not in payload


def test_history_cli_compare_rejects_missing_and_invalid_id(
    monkeypatch, capsys, tmp_path
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(path))
    store = SnapshotStore(path)
    store.save(_record(payload_sha256="one"))

    code = main(["history", "--compare", "99"])

    assert code == 1
    assert "snapshot #99 was not found" in capsys.readouterr().err

    code = main(["history", "--compare", "0"])

    assert code == 1
    assert "positive integer" in capsys.readouterr().err

    code = main(["history", "--compare", str(1 << 63)])

    assert code == 1
    assert "out of range" in capsys.readouterr().err


def test_default_history_path_honors_override(monkeypatch, tmp_path) -> None:
    path = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(path))

    assert default_history_path() == path


def test_default_history_path_uses_openjarvis_data_dir(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.delenv("JARVIS_SNAPSHOT_DB", raising=False)
    monkeypatch.setattr(
        "openjarvis.core.paths.get_data_dir", lambda: tmp_path
    )

    assert default_history_path() == (
        tmp_path / "snapshot_history.sqlite3"
    ).resolve()


def test_default_history_path_rejects_repository(monkeypatch) -> None:
    monkeypatch.setenv(
        "JARVIS_SNAPSHOT_DB",
        str(Path.cwd() / "snapshot_history.sqlite3"),
    )

    with pytest.raises(HistoryError, match="inside the repository"):
        default_history_path()


@dataclass(frozen=True)
class _Technical:
    regime: str
    close: float
    change_pct: float | None


@dataclass(frozen=True)
class _EventRisk:
    level: str
    blackout: bool


@dataclass(frozen=True)
class _Quality:
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _Reaction:
    status: str


@dataclass(frozen=True)
class _SurpriseEvent:
    reaction: _Reaction | None


@dataclass(frozen=True)
class _SurpriseContext:
    events: tuple[_SurpriseEvent, ...]


@dataclass(frozen=True)
class _Snapshot:
    symbol: str
    interval: str
    generated_at: str
    rules_version: str
    bias: str
    confidence: str
    technical: _Technical
    event_risk: _EventRisk
    missing: tuple[str, ...]
    quality: _Quality
    surprise_context: _SurpriseContext


def test_record_from_snapshot_extracts_summary_and_payload() -> None:
    snapshot = _Snapshot(
        symbol="XAU/USD",
        interval="1day",
        generated_at="2026-12-03T00:00:00+00:00",
        rules_version="gold_snapshot_v5",
        bias="buy_bias",
        confidence="high",
        technical=_Technical("trending_up", 2500.0, 0.5),
        event_risk=_EventRisk("elevated", True),
        missing=("DXY",),
        quality=_Quality(("calendar unavailable",)),
        surprise_context=_SurpriseContext(
            (
                _SurpriseEvent(_Reaction("complete")),
                _SurpriseEvent(None),
            )
        ),
    )

    record = record_from_snapshot(
        snapshot, recorded_at="2026-12-03T01:00:00+00:00"
    )

    assert record.recorded_at == "2026-12-03T01:00:00+00:00"
    assert record.regime == "trending_up"
    assert record.event_risk_level == "elevated"
    assert record.event_blackout is True
    assert record.missing_count == 1
    assert record.warning_count == 1
    assert record.surprise_events == 2
    assert record.reaction_events == 1
    assert record.payload_sha256 == payload_sha256(record.payload_json)
    assert json.loads(record.payload_json)["technical"]["close"] == 2500.0

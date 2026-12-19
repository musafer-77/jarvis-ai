from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest

from jarvis_ext.history.records import payload_sha256

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "purge_fred.py"

_SNAPSHOT_COLUMNS = (
    "recorded_at",
    "generated_at",
    "rules_version",
    "symbol",
    "interval",
    "bias",
    "confidence",
    "regime",
    "close",
    "change_pct",
    "event_risk_level",
    "event_blackout",
    "missing_count",
    "warning_count",
    "surprise_events",
    "reaction_events",
    "payload_sha256",
    "payload_json",
)

_OUTCOME_COLUMNS = (
    "snapshot_id",
    "payload_sha256",
    "symbol",
    "interval",
    "generated_at",
    "baseline_date",
    "horizon_days",
    "status",
    "target_date",
    "baseline_close",
    "target_close",
    "return_pct",
    "bias",
    "confidence",
    "regime",
    "event_risk_level",
    "source",
    "error",
    "computed_at",
)


def _load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("purge_fred", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def purge() -> ModuleType:
    return _load_module()


def _fred_payload(*, tag: str = "one") -> dict[str, object]:
    return {
        "generated_at": "2026-12-18T19:00:20+00:00",
        "bias": "no_clear_direction",
        "sources": ["twelve_data", "yahoo_macro", "fred_macro", "biquote"],
        "macro": [
            {"key": "DXY", "source": "yahoo_macro", "price": 106.3},
            {"key": "US2Y", "source": "fred_macro", "price": 4.71},
            {"key": "US10Y", "source": "fred_macro", "price": 4.9},
        ],
        "evidence": [
            {"factor": "trend", "stance": "neutral", "detail": "Sideways."},
            {
                "factor": "dxy",
                "stance": "bearish",
                "detail": "DXY proxy 106.30 rose.",
            },
            {
                "factor": "us10y",
                "stance": "bearish",
                "detail": "US10Y 4.90% (+6.0 bps 1d).",
            },
            {
                "factor": "us2y",
                "stance": "neutral",
                "detail": "US2Y 4.71% (+4.0 bps 1d).",
            },
        ],
        "explanation": {
            "supports": [
                "DXY proxy 106.30 rose.",
                "US10Y 4.90% (+6.0 bps 1d); threshold +/-4.0 bps.",
            ],
            "contradicts": ["US10Y moved with gold."],
            "could_change": [
                "A reversal in DXY or US2Y/US10Y against the current gold move.",
                "A confirmed breakout.",
            ],
            "watch_next": ["DXY direction and US2Y/US10Y yield changes."],
            "note": tag,
        },
        "contradictions": [
            "Gold and US10Y moved in the same direction.",
            "Gold closed near resistance.",
        ],
        "missing": [],
        "quality": {"macro_complete": True},
    }


def _create_db(path: Path, payloads: list[dict[str, object]]) -> list[tuple[int, str]]:
    connection = sqlite3.connect(str(path))
    connection.execute(
        """
        CREATE TABLE snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recorded_at TEXT NOT NULL,
            generated_at TEXT NOT NULL,
            rules_version TEXT NOT NULL,
            symbol TEXT NOT NULL,
            interval TEXT NOT NULL,
            bias TEXT NOT NULL,
            confidence TEXT NOT NULL,
            regime TEXT NOT NULL,
            close REAL NOT NULL,
            change_pct REAL,
            event_risk_level TEXT,
            event_blackout INTEGER NOT NULL,
            missing_count INTEGER NOT NULL,
            warning_count INTEGER NOT NULL,
            surprise_events INTEGER NOT NULL,
            reaction_events INTEGER NOT NULL,
            payload_sha256 TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE snapshot_outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER NOT NULL,
            payload_sha256 TEXT NOT NULL,
            symbol TEXT NOT NULL,
            interval TEXT NOT NULL,
            generated_at TEXT NOT NULL,
            baseline_date TEXT,
            horizon_days INTEGER NOT NULL,
            status TEXT NOT NULL,
            target_date TEXT,
            baseline_close REAL NOT NULL,
            target_close REAL,
            return_pct REAL,
            bias TEXT NOT NULL,
            confidence TEXT NOT NULL,
            regime TEXT NOT NULL,
            event_risk_level TEXT,
            source TEXT,
            error TEXT,
            computed_at TEXT NOT NULL,
            UNIQUE(snapshot_id, horizon_days)
        )
        """
    )
    inserted: list[tuple[int, str]] = []
    for payload in payloads:
        payload_json = json.dumps(
            payload, ensure_ascii=True, sort_keys=True, default=str
        )
        digest = payload_sha256(payload_json)
        snapshot_values = (
            "2026-12-18T19:00:30+00:00",
            "2026-12-18T19:00:20+00:00",
            "gold_snapshot_v6",
            "XAU/USD",
            "1day",
            "no_clear_direction",
            "low",
            "range",
            4000.0,
            0.1,
            "low",
            0,
            0,
            0,
            0,
            0,
            digest,
            payload_json,
        )
        cursor = connection.execute(
            f"INSERT INTO snapshots ({', '.join(_SNAPSHOT_COLUMNS)}) "
            f"VALUES ({', '.join('?' for _ in _SNAPSHOT_COLUMNS)})",
            snapshot_values,
        )
        snapshot_id = int(cursor.lastrowid)
        inserted.append((snapshot_id, digest))
        for horizon in (1, 5):
            outcome_values = (
                snapshot_id,
                digest,
                "XAU/USD",
                "1day",
                "2026-12-18T19:00:20+00:00",
                "2026-12-18",
                horizon,
                "pending",
                None,
                4000.0,
                None,
                None,
                "no_clear_direction",
                "low",
                "range",
                "low",
                None,
                None,
                "2026-12-18T19:00:30+00:00",
            )
            connection.execute(
                f"INSERT INTO snapshot_outcomes ({', '.join(_OUTCOME_COLUMNS)}) "
                f"VALUES ({', '.join('?' for _ in _OUTCOME_COLUMNS)})",
                outcome_values,
            )
    connection.commit()
    connection.close()
    return inserted


def _log_text() -> str:
    return (
        "2026-12-19T01:00:00Z monitor run\n"
        "US2Y: 4.79% (-7.0 bps) source=fred_macro as_of=2026-12-04\n"
        "US10Y: 4.90% (+6.0 bps) source=fred_macro as_of=2026-12-17\n"
        "sources: twelve_data, yahoo_macro, fred_macro, Forexlive\n"
        "saved snapshot #150\n"
        "legend: FRED series retired\n"
        "tail line\n"
    )


def test_scrub_payload_removes_fred_content_and_keeps_the_rest(
    purge: ModuleType,
) -> None:
    payload = _fred_payload()
    original = json.dumps(payload, sort_keys=True)
    scrubbed, stats = purge.scrub_payload(payload)

    assert json.dumps(payload, sort_keys=True) == original
    assert scrubbed["macro"] == [
        {"key": "DXY", "source": "yahoo_macro", "price": 106.3}
    ]
    assert scrubbed["sources"] == ["twelve_data", "yahoo_macro", "biquote"]
    assert [entry["factor"] for entry in scrubbed["evidence"]] == ["trend", "dxy"]
    explanation = scrubbed["explanation"]
    assert explanation["supports"] == ["DXY proxy 106.30 rose."]
    assert explanation["contradicts"] == []
    assert explanation["could_change"] == ["A confirmed breakout."]
    assert explanation["watch_next"] == []
    assert explanation["note"] == "one"
    assert scrubbed["contradictions"] == ["Gold closed near resistance."]
    assert scrubbed["quality"] == {"macro_complete": True}
    assert stats == {
        "macro_entries_removed": 2,
        "sources_removed": 1,
        "evidence_removed": 2,
        "strings_removed": 5,
    }
    serialized = json.dumps(scrubbed, sort_keys=True)
    assert "US10Y" not in serialized
    assert "US2Y" not in serialized
    assert "fred_macro" not in serialized.lower()


def test_scrub_payload_rejects_non_object(purge: ModuleType) -> None:
    with pytest.raises(purge.PurgeError):
        purge.scrub_payload([])  # type: ignore[arg-type]


def test_purge_history_dry_run_then_apply_updates_hashes(
    purge: ModuleType, tmp_path: Path
) -> None:
    db_path = tmp_path / "snapshot_history.sqlite3"
    inserted = _create_db(db_path, [_fred_payload(tag="one")])
    snapshot_id, old_hash = inserted[0]

    dry = purge.purge_history(db_path, apply=False)
    assert dry["present"] is True
    assert dry["applied"] is False
    assert dry["snapshots"] == 1
    assert dry["snapshots_changed"] == 1
    assert dry["outcomes_updated"] == 2
    assert dry["macro_entries_removed"] == 2

    connection = sqlite3.connect(str(db_path))
    stored_hash, stored_json = connection.execute(
        "SELECT payload_sha256, payload_json FROM snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    assert stored_hash == old_hash
    assert "fred_macro" in stored_json
    connection.close()

    applied = purge.purge_history(db_path, apply=True)
    assert applied["applied"] is True
    assert applied["snapshots_changed"] == 1
    assert applied["outcomes_updated"] == 2

    connection = sqlite3.connect(str(db_path))
    new_hash, new_json = connection.execute(
        "SELECT payload_sha256, payload_json FROM snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    outcome_hashes = {
        row[0]
        for row in connection.execute(
            "SELECT payload_sha256 FROM snapshot_outcomes WHERE snapshot_id = ?",
            (snapshot_id,),
        )
    }
    count = connection.execute("SELECT COUNT(*) FROM snapshot_outcomes").fetchone()[0]
    connection.close()

    assert new_hash != old_hash
    assert new_hash == payload_sha256(new_json)
    assert outcome_hashes == {new_hash}
    assert count == 2
    assert "US10Y" not in new_json
    assert "US2Y" not in new_json
    assert "fred_macro" not in new_json.lower()

    second = purge.purge_history(db_path, apply=True)
    assert second["snapshots_changed"] == 0
    assert second["outcomes_updated"] == 0


def test_purge_history_collision_rolls_back(
    purge: ModuleType, tmp_path: Path
) -> None:
    db_path = tmp_path / "snapshot_history.sqlite3"
    first = _fred_payload(tag="same")
    second = _fred_payload(tag="same")
    second["evidence"] = [
        *second["evidence"][:2],
        {
            "factor": "us10y",
            "stance": "pullback",
            "detail": "US10Y 4.85% (+5.0 bps 1d).",
        },
        second["evidence"][3],
    ]
    inserted = _create_db(db_path, [first, second])

    with pytest.raises(purge.PurgeError, match="hash collision"):
        purge.purge_history(db_path, apply=True)

    connection = sqlite3.connect(str(db_path))
    rows = connection.execute(
        "SELECT id, payload_sha256, payload_json FROM snapshots ORDER BY id"
    ).fetchall()
    connection.close()
    assert [(row[0], row[1]) for row in rows] == inserted
    assert all("fred_macro" in row[2] for row in rows)


def test_purge_history_reports_absent_db_and_leaves_clean_rows(
    purge: ModuleType, tmp_path: Path
) -> None:
    missing = purge.purge_history(tmp_path / "absent.sqlite3", apply=False)
    assert missing["present"] is False
    assert missing["snapshots_changed"] == 0

    db_path = tmp_path / "snapshot_history.sqlite3"
    clean_payload = {
        "generated_at": "2026-12-18T19:00:20+00:00",
        "macro": [{"key": "DXY", "source": "yahoo_macro", "price": 106.3}],
        "sources": ["twelve_data", "yahoo_macro"],
    }
    inserted = _create_db(db_path, [clean_payload])
    result = purge.purge_history(db_path, apply=True)
    assert result["snapshots"] == 1
    assert result["snapshots_changed"] == 0
    connection = sqlite3.connect(str(db_path))
    stored = connection.execute(
        "SELECT payload_sha256 FROM snapshots WHERE id = ?", (inserted[0][0],)
    ).fetchone()[0]
    connection.close()
    assert stored == inserted[0][1]


def test_scrub_log_text_drops_fred_lines_and_source_tokens(
    purge: ModuleType,
) -> None:
    cleaned, counts = purge.scrub_log_text(_log_text())
    lines = cleaned.splitlines()
    assert lines == [
        "2026-12-19T01:00:00Z monitor run",
        "sources: twelve_data, yahoo_macro, Forexlive",
        "saved snapshot #150",
        "tail line",
    ]
    assert counts == {"dropped": 3, "tokens_removed": 1}
    assert "fred" not in cleaned.lower()


def test_purge_log_dry_run_then_apply(purge: ModuleType, tmp_path: Path) -> None:
    log_path = tmp_path / "scheduled-tasks.log"
    original = _log_text()
    log_path.write_text(original, encoding="utf-8")

    dry = purge.purge_log(log_path, apply=False)
    assert dry["applied"] is False
    assert dry["present"] is True
    assert dry["lines"] == 7
    assert dry["lines_kept"] == 4
    assert dry["dropped"] == 3
    assert log_path.read_text(encoding="utf-8") == original

    applied = purge.purge_log(log_path, apply=True)
    assert applied["applied"] is True
    assert applied["dropped"] == 3
    assert log_path.read_text(encoding="utf-8") == (
        "2026-12-19T01:00:00Z monitor run\n"
        "sources: twelve_data, yahoo_macro, Forexlive\n"
        "saved snapshot #150\n"
        "tail line\n"
    )
    assert purge.purge_log(tmp_path / "absent.log", apply=True)["present"] is False


def test_cli_wires_defaults_and_dry_run(
    purge: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "snapshot_history.sqlite3"
    _create_db(db_path, [_fred_payload()])
    log_path = tmp_path / "scheduled-tasks.log"
    log_path.write_text(_log_text(), encoding="utf-8")

    exit_code = purge.main(
        [],
        history_default=lambda: db_path,
        log_default=lambda: log_path,
    )
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "mode=dry-run" in output
    assert "snapshots_changed=1" in output
    assert "dropped=3" in output
    assert "fred_macro" in log_path.read_text(encoding="utf-8")

    exit_code = purge.main(
        ["--apply", "--history", str(db_path), "--log", str(log_path)],
        history_default=lambda: tmp_path / "ignored.sqlite3",
        log_default=lambda: tmp_path / "ignored.log",
    )
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "mode=apply" in output
    assert "fred_macro" not in log_path.read_text(encoding="utf-8").lower()
    connection = sqlite3.connect(str(db_path))
    payloads = [row[0] for row in connection.execute("SELECT payload_json FROM snapshots")]
    connection.close()
    assert all("fred" not in payload.lower() for payload in payloads)

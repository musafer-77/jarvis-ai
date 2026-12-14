from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.history import SnapshotHistoryRecord, SnapshotStore
from jarvis_ext.review import (
    analyze_sensitivity,
    render_sensitivity_report,
    sensitivity_report_json,
)


def _macro(
    *,
    dxy_percent: float | None = 0.19,
    yield_bps: float | None = 1.0,
) -> list[dict[str, object]]:
    return [
        {
            "key": "DXY",
            "price": 105.7,
            "percent_change": dxy_percent,
            "change": 0.2,
            "previous_close": 105.5,
        },
        {
            "key": "US10Y",
            "price": 4.93,
            "change_bps": yield_bps,
            "change": 0.01,
            "previous_close": 4.92,
        },
    ]


def _payload(
    *,
    bias: str = "wait",
    confidence: str = "low",
    reason: str = "",
    gold_change: float | None = 0.04,
    dxy_percent: float | None = 0.19,
    yield_bps: float | None = 1.0,
    macro: bool = True,
    usable: bool = True,
    available: bool = True,
    blackout: bool = False,
    weekly_alignment: str = "neutral",
) -> dict[str, object]:
    return {
        "bias": bias,
        "confidence": confidence,
        "decision_reason": reason,
        "missing": [],
        "technical": {
            "change_pct": gold_change,
            "data_quality": {"usable": usable},
            "volatility": "normal",
            "regime": "consolidation",
            "trend_strength": "none",
        },
        "event_risk": {"available": available, "blackout": blackout},
        "weekly_context": {"alignment": weekly_alignment},
        "macro": _macro(
            dxy_percent=dxy_percent,
            yield_bps=yield_bps,
        )
        if macro
        else [],
    }


def _record(
    payload: dict[str, object],
    *,
    record_id: int | None = 1,
    payload_sha256: str = "hash",
    event_blackout: bool = False,
) -> SnapshotHistoryRecord:
    return SnapshotHistoryRecord(
        id=record_id,
        recorded_at="2026-12-01T00:00:00+00:00",
        generated_at="2026-12-01T00:00:00+00:00",
        rules_version="gold_snapshot_v5",
        symbol="XAU/USD",
        interval="1day",
        bias=str(payload.get("bias", "wait")),
        confidence=str(payload.get("confidence", "low")),
        regime="consolidation",
        close=100.0,
        change_pct=0.5,
        event_risk_level="low",
        event_blackout=event_blackout,
        missing_count=0,
        warning_count=0,
        surprise_events=0,
        reaction_events=0,
        payload_sha256=payload_sha256,
        payload_json=json.dumps(payload),
    )


def test_analyze_sensitivity_classifies_blockers() -> None:
    records = [
        _record(
            _payload(
                bias="buy_bias",
                confidence="high",
                reason="Strong bullish trend with 3 independent technical "
                "confirmations.",
            ),
            record_id=1,
        ),
        _record(
            _payload(
                bias="no_clear_direction",
                reason="Technical evidence is weak or neutral; no "
                "directional setup is confirmed.",
            ),
            record_id=2,
        ),
        _record(
            _payload(
                reason="A required macro input moved with Gold, which "
                "contradicts the usual inverse relationship.",
            ),
            record_id=3,
        ),
        _record(
            _payload(
                blackout=True,
                reason="High-impact USD event within 30 minutes.",
            ),
            record_id=4,
            event_blackout=True,
        ),
    ]

    report = analyze_sensitivity(records)

    assert report.directional == 1
    assert report.non_directional == 3
    assert report.near_misses == 2
    assert report.replayable_near_misses == 1
    assert dict(report.sensitivity_classes) == {
        "directional": 1,
        "post_ta_parameter": 1,
        "technical_threshold": 1,
        "operational": 1,
    }
    rows = {row.snapshot_id: row for row in report.snapshots}
    assert rows[1].near_miss is False
    assert rows[2].sensitivity_class == "technical_threshold"
    assert rows[2].near_miss is True
    assert rows[2].replayable is False
    assert "technical_directional" in rows[2].failed_gates
    assert rows[3].sensitivity_class == "post_ta_parameter"
    assert rows[3].replayable is True
    assert rows[4].sensitivity_class == "operational"
    assert rows[4].near_miss is False
    assert dict(report.blocking_gates)["technical_directional"] == 3


def test_analyze_sensitivity_reports_threshold_headroom() -> None:
    report = analyze_sensitivity(
        [_record(_payload(), record_id=9)]
    )

    parameters = {item.parameter: item for item in report.parameters}
    gold = parameters["gold_move_pct"]
    assert gold.threshold == 0.05
    assert gold.observed == 1
    assert gold.near_threshold == 1
    assert gold.near_snapshot_ids == (9,)
    assert gold.median_ratio == pytest.approx(0.8)

    dxy = parameters["dxy_move_pct"]
    assert dxy.threshold == 0.2
    assert dxy.near_threshold == 1
    assert dxy.median_ratio == pytest.approx(0.95)

    yields = parameters["yield_move_bps"]
    assert yields.threshold == 4.0
    assert yields.far_from_threshold == 1
    assert yields.median_ratio == pytest.approx(0.25)


def test_analyze_sensitivity_handles_missing_inputs() -> None:
    payload = _payload(macro=False, gold_change=None)
    report = analyze_sensitivity([_record(payload, record_id=1)])

    assert all(item.observed == 0 for item in report.parameters)
    assert all(item.median_ratio is None for item in report.parameters)
    assert report.warnings == ()


def test_analyze_sensitivity_handles_malformed_payload() -> None:
    malformed = replace(
        _record(_payload(), record_id=1, payload_sha256="bad"),
        payload_json="not-json",
    )

    report = analyze_sensitivity([malformed])

    assert report.snapshots[0].sensitivity_class == "operational"
    assert report.warnings == (
        "Snapshot #1 payload could not be parsed.",
    )
    assert all(item.observed == 0 for item in report.parameters)


def test_render_sensitivity_report_is_descriptive() -> None:
    report = analyze_sensitivity(
        [
            _record(
                _payload(
                    bias="no_clear_direction",
                    reason="Technical evidence is weak or neutral; no "
                    "directional setup is confirmed.",
                ),
                record_id=2,
            )
        ]
    )

    text = render_sensitivity_report(report)

    assert "Decision sensitivity: 1 snapshots" in text
    assert "Near-miss candidates: 1; replayable from saved payload: 0" in text
    assert "Technical threshold candidate: 1" in text
    assert "Gold move threshold 0.05" in text
    assert "Near-miss snapshots:" in text
    assert "#2 " in text
    assert "Limitations:" in text


def test_sensitivity_report_json_shape() -> None:
    report = analyze_sensitivity(
        [_record(_payload(bias="buy_bias", confidence="high"), record_id=7)]
    )

    payload = sensitivity_report_json(report)

    assert payload["total"] == 1
    assert payload["directional"] == 1
    assert payload["near_misses"] == 0
    assert payload["snapshots"][0]["snapshot_id"] == 7
    assert payload["blocking_gates"] == []
    assert payload["sensitivity_classes"] == {"directional": 1}
    assert payload["parameters"][0]["parameter"] == "gold_move_pct"
    assert payload["limitations"]


def test_review_sensitivity_cli_is_read_only(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save(
        _record(
            _payload(
                bias="no_clear_direction",
                reason="Technical evidence is weak or neutral; no "
                "directional setup is confirmed.",
            ),
            record_id=None,
            payload_sha256="cli",
        )
    )
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )

    def _fail() -> None:
        raise AssertionError("sensitivity must not construct a provider")

    monkeypatch.setattr("jarvis_ext.data.get_price_provider", _fail)
    args = SimpleNamespace(json=True, format="text", limit=100)

    assert cli._cmd_review_sensitivity(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total"] == 1
    assert payload["snapshots"][0]["snapshot_id"] == 1
    assert payload["near_misses"] == 1
    assert store.count() == 1
    assert store.count_outcomes() == 0


def test_review_sensitivity_cli_text_and_empty(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save(
        _record(
            _payload(bias="buy_bias", confidence="high"),
            record_id=None,
            payload_sha256="text",
        )
    )
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(json=False, format="text", limit=100)

    assert cli._cmd_review_sensitivity(args) == 0
    assert "Decision sensitivity: 1 snapshots" in capsys.readouterr().out

    path.unlink()
    assert cli._cmd_review_sensitivity(args) == 0
    assert "No saved snapshots to analyze." in capsys.readouterr().out
    assert not path.exists()


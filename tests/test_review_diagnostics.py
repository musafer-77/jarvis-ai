from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.history import SnapshotHistoryRecord, SnapshotStore
from jarvis_ext.review import (
    classify_block,
    diagnose_snapshots,
    diagnostics_report_json,
    render_diagnostics_report,
)


def _payload(
    *,
    bias: str = "wait",
    confidence: str = "low",
    reason: str = "",
    usable: bool = True,
    available: bool = True,
    blackout: bool = False,
    missing: list[str] | None = None,
    volatility: str = "normal",
    regime: str = "consolidation",
    trend_strength: str = "none",
    weekly_alignment: str = "neutral",
) -> dict[str, object]:
    return {
        "bias": bias,
        "confidence": confidence,
        "decision_reason": reason,
        "missing": [] if missing is None else missing,
        "technical": {
            "data_quality": {"usable": usable},
            "volatility": volatility,
            "regime": regime,
            "trend_strength": trend_strength,
        },
        "event_risk": {"available": available, "blackout": blackout},
        "weekly_context": {"alignment": weekly_alignment},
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


@pytest.mark.parametrize(
    ("payload", "bias", "reason", "blackout", "expected"),
    [
        (_payload(bias="buy_bias"), "buy_bias", "", False, "directional"),
        (
            _payload(usable=False),
            "wait",
            "Gold data is not usable: stale.",
            False,
            "data_quality",
        ),
        (
            _payload(available=False),
            "wait",
            "Calendar unavailable.",
            False,
            "calendar_unavailable",
        ),
        (
            _payload(blackout=True),
            "wait",
            "High-impact USD event within 30 minutes.",
            False,
            "event_blackout",
        ),
        (
            _payload(missing=["DXY"]),
            "wait",
            "Required macro data is missing: DXY.",
            False,
            "missing_macro",
        ),
        (
            _payload(),
            "wait",
            "A required macro input moved with Gold, which contradicts "
            "the usual inverse relationship.",
            False,
            "macro_inverse_conflict",
        ),
        (
            _payload(),
            "wait",
            "Volatility is extreme; directional conviction is unsafe.",
            False,
            "volatility_extreme",
        ),
        (
            _payload(),
            "wait",
            "Volatility is elevated without a strong trend; the market "
            "regime is chaotic.",
            False,
            "chaotic_regime",
        ),
        (
            _payload(),
            "wait",
            "Technical evidence is mixed: bullish and bearish "
            "confirmations are both present.",
            False,
            "technical_conflict",
        ),
        (
            _payload(),
            "wait",
            "The trend is strongly bullish, but independent technical "
            "confirmation is insufficient.",
            False,
            "technical_weak",
        ),
        (
            _payload(),
            "no_clear_direction",
            "Technical evidence is weak or neutral; no directional setup "
            "is confirmed.",
            False,
            "technical_neutral",
        ),
        (
            _payload(weekly_alignment="opposes"),
            "wait",
            "Weekly trend is strongly bearish, against the daily bullish "
            "setup.",
            False,
            "weekly_veto",
        ),
        (
            _payload(),
            "wait",
            "DXY or US10Y contradicts the bullish technical setup.",
            False,
            "macro_contradiction",
        ),
        (
            _payload(),
            "wait",
            "The bullish technical setup lacks DXY or US10Y confirmation.",
            False,
            "macro_unconfirmed",
        ),
        (_payload(), "wait", "A brand new decision reason.", False, "other"),
    ],
)
def test_classify_block_categories(
    payload: dict[str, object],
    bias: str,
    reason: str,
    blackout: bool,
    expected: str,
) -> None:
    assert (
        classify_block(
            payload,
            bias=bias,
            reason=reason,
            event_blackout=blackout,
        )
        == expected
    )


def test_classify_calendar_unavailable_from_reason_without_field() -> None:
    payload = _payload()
    payload.pop("event_risk")

    assert (
        classify_block(
            payload,
            bias="wait",
            reason="Economic calendar is unavailable; directional bias is "
            "disabled.",
        )
        == "calendar_unavailable"
    )


def test_technical_gate_passes_for_macro_blocked_strong_setup() -> None:
    record = _record(
        _payload(
            reason="DXY or US10Y contradicts the bullish technical setup.",
            weekly_alignment="confirms",
        )
    )

    report = diagnose_snapshots([record])
    gates = {gate.gate: gate for gate in report.gates}

    assert gates["technical_directional"].passed == 1
    assert gates["directional_call"].passed == 0


def test_diagnose_snapshots_counts_blocks_and_gates() -> None:
    records = [
        _record(
            _payload(
                bias="no_clear_direction",
                reason="Technical evidence is weak or neutral; no "
                "directional setup is confirmed.",
            ),
            record_id=1,
        ),
        _record(
            _payload(
                reason="A required macro input moved with Gold, which "
                "contradicts the usual inverse relationship.",
            ),
            record_id=2,
        ),
        _record(
            _payload(
                blackout=True,
                reason="High-impact USD event within 30 minutes.",
            ),
            record_id=3,
            event_blackout=True,
        ),
        _record(
            _payload(
                missing=["DXY"],
                reason="Required macro data is missing: DXY.",
            ),
            record_id=4,
        ),
        _record(
            _payload(
                bias="buy_bias",
                confidence="high",
                reason="Strong bullish trend with 3 independent technical "
                "confirmations.",
                weekly_alignment="confirms",
            ),
            record_id=5,
        ),
    ]

    report = diagnose_snapshots(records)

    assert len(report.snapshots) == 5
    assert dict(report.biases) == {
        "buy_bias": 1,
        "wait": 3,
        "no_clear_direction": 1,
    }
    assert dict(report.confidence) == {"high": 1, "low": 4}
    assert dict(report.blocks) == {
        "directional": 1,
        "event_blackout": 1,
        "macro_inverse_conflict": 1,
        "missing_macro": 1,
        "technical_neutral": 1,
    }
    gates = {gate.gate: gate for gate in report.gates}
    assert gates["gold_data_usable"].passed == 5
    assert gates["calendar_available"].passed == 5
    assert gates["no_event_blackout"].passed == 4
    assert gates["required_macro_present"].passed == 4
    assert gates["no_macro_inverse_conflict"].passed == 4
    assert gates["volatility_safe"].passed == 5
    assert gates["technical_directional"].passed == 1
    assert gates["weekly_not_opposed"].passed == 5
    assert gates["directional_call"].passed == 1
    assert report.unknown_reasons == ()
    assert report.warnings == ()


def test_diagnose_empty_report_is_safe() -> None:
    report = diagnose_snapshots([])

    assert report.snapshots == ()
    assert report.blocks == ()
    assert [gate.total for gate in report.gates] == [0] * 9
    payload = diagnostics_report_json(report)
    assert payload["gates"][0]["pass_rate"] is None


def test_diagnose_handles_malformed_and_unknown_reasons() -> None:
    malformed = replace(
        _record(_payload(), record_id=1, payload_sha256="bad"),
        payload_json="not-json",
    )
    unknown = _record(
        _payload(reason="A brand new decision reason."),
        record_id=2,
        payload_sha256="unknown",
    )

    report = diagnose_snapshots([malformed, unknown])

    assert [row.primary_block for row in report.snapshots] == [
        "other",
        "other",
    ]
    assert report.unknown_reasons == ("A brand new decision reason.",)
    assert len(report.warnings) == 2


def test_render_diagnostics_report_is_descriptive() -> None:
    records = [
        _record(
            _payload(
                bias="no_clear_direction",
                reason="Technical evidence is weak or neutral; no "
                "directional setup is confirmed.",
            ),
            record_id=1,
        ),
        _record(
            _payload(bias="buy_bias", confidence="high"),
            record_id=2,
        ),
    ]

    text = render_diagnostics_report(diagnose_snapshots(records))

    assert "Decision diagnostics: 2 snapshots" in text
    assert "Biases: buy_bias 1, no_clear_direction 1" in text
    assert "Primary blockers:" in text
    assert "technical neutral: 1" in text
    assert "Decision gates:" in text
    assert "Technical direction confirmed: 1/2 (50.0%)" in text
    assert "Recent snapshots:" in text
    assert "#1 " in text and "technical neutral" in text


def test_diagnostics_report_json_shape() -> None:
    report = diagnose_snapshots(
        [_record(_payload(bias="buy_bias", confidence="high"), record_id=7)]
    )

    payload = diagnostics_report_json(report)

    assert set(payload) == {
        "biases",
        "blocks",
        "confidence",
        "gates",
        "snapshots",
        "unknown_reasons",
        "warnings",
    }
    assert payload["snapshots"][0]["snapshot_id"] == 7
    assert payload["snapshots"][0]["primary_block"] == "directional"
    assert payload["biases"] == {"buy_bias": 1}
    assert payload["gates"][6]["label"] == "Technical direction confirmed"
    assert payload["gates"][6]["passed"] == 1


def test_review_diagnostics_cli_is_read_only(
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
        raise AssertionError("diagnostics must not construct a provider")

    monkeypatch.setattr("jarvis_ext.data.get_price_provider", _fail)
    args = SimpleNamespace(json=True, format="text", limit=100)

    assert cli._cmd_review_diagnostics(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["snapshots"][0]["snapshot_id"] == 1
    assert payload["blocks"] == {"technical_neutral": 1}
    assert store.count() == 1
    assert store.count_outcomes() == 0


def test_review_diagnostics_cli_text(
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

    assert cli._cmd_review_diagnostics(args) == 0
    out = capsys.readouterr().out
    assert "Decision diagnostics: 1 snapshots" in out
    assert "directional: 1" in out


def test_review_diagnostics_cli_reports_no_snapshots(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(json=False, format="text", limit=100)

    assert cli._cmd_review_diagnostics(args) == 0
    assert "No saved snapshots to diagnose." in capsys.readouterr().out
    assert not path.exists()


def test_review_diagnostics_cli_empty_json(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(json=True, format="text", limit=100)

    assert cli._cmd_review_diagnostics(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["snapshots"] == []
    assert payload["gates"][0]["pass_rate"] is None
    assert not path.exists()

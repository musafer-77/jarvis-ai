from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.alerts import (
    AlertParameters,
    AlertPolicy,
    AlertService,
    AlertStateStore,
    build_sinks,
)
from jarvis_ext.forecast import Scorecard, ScorecardSlice
from jarvis_ext.history import SnapshotHistoryRecord, SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.signals import (
    CONTEXT_ONLY_NOTICE,
    MAX_ALERT_CONFLICTS,
    MAX_CONFLICTS,
    ConvergenceInput,
    build_convergence_alert,
    convergence_json,
    evaluate_convergence,
    render_convergence,
)
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.render import render_dashboard

NOW = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)


def _convergent_input(**overrides: object) -> ConvergenceInput:
    values: dict[str, object] = {
        "symbol": "XAU/USD",
        "as_of": "2026-12-09T07:30:00+00:00",
        "price_change_pct": 0.5,
        "technical_regime": "bullish_trend",
        "weekly_alignment": "confirms",
        "four_hour_alignment": "neutral",
        "dxy_percent_change": -0.2,
        "us10y_change_bps": -2.5,
        "us2y_change_bps": -1.0,
        "cot_available": True,
        "cot_net_change": 1000,
        "news_available": True,
        "news_categories": ("gold", "macro"),
        "surprise_available": True,
        "surprise_directions": ("above", "in_line"),
        "cb_reserves_available": True,
        "cb_reserves_state": "ok",
        "cross_currency_available": True,
        "cross_currency_state": "stale",
        "drivers_available": True,
        "drivers_state": "ok",
    }
    values.update(overrides)
    return ConvergenceInput(**values)  # type: ignore[arg-type]


def test_convergence_is_deterministic_and_context_only() -> None:
    first = evaluate_convergence(_convergent_input())
    second = evaluate_convergence(
        _convergent_input(price_change_pct=1.5, dxy_percent_change=-0.9)
    )
    assert first.context_only is True
    assert first.notice == CONTEXT_ONLY_NOTICE
    assert first.conflicts == ()
    assert first.dedupe_key == second.dedupe_key
    assert first.summary == second.summary
    directions = {item.key: item.direction for item in first.observations}
    assert directions["price_change"] == "upward"
    assert directions["technical_regime"] == "upward"
    assert directions["macro_dxy"] == "upward"
    assert directions["macro_us10y"] == "upward"
    assert directions["macro_us2y"] == "upward"
    assert directions["weekly_context"] == "upward"
    assert directions["four_hour_context"] == "neutral"
    assert directions["cot_positioning"] == "upward"
    assert directions["news_coverage"] == "neutral"
    assert directions["release_surprises"] == "neutral"
    assert directions["gold_cb_reserves"] == "neutral"
    assert directions["gold_cross_currency"] == "neutral"
    assert directions["gold_drivers"] == "neutral"
    assert first.missing == ()

    payload = convergence_json(first)
    for banned in ("score", "probability", "confidence", "buy", "sell"):
        assert banned not in payload
    rendered = render_convergence(first).upper()
    for banned in ("BUY", "SELL", "PROBABILITY", "CONFIDENCE"):
        assert banned not in rendered
    assert "CONTEXT ONLY" in rendered


def test_missing_components_are_not_converted_to_neutral() -> None:
    report = evaluate_convergence(ConvergenceInput(as_of=None))
    assert report.observations == ()
    assert report.conflicts == ()
    assert len(report.missing) == 13
    assert "no local context components are available" in report.summary
    assert build_convergence_alert(report) is None
    rendered = render_convergence(report)
    assert "Observations:" not in rendered
    assert "Missing context:" in rendered


def test_inverse_macro_inputs_and_conflicts_are_surfaced() -> None:
    inverse = evaluate_convergence(
        _convergent_input(
            dxy_percent_change=0.4,
            us10y_change_bps=3.0,
            us2y_change_bps=0.0,
        )
    )
    directions = {item.key: item.direction for item in inverse.observations}
    assert directions["macro_dxy"] == "downward"
    assert directions["macro_us10y"] == "downward"
    assert directions["macro_us2y"] == "neutral"
    assert inverse.conflicts
    assert any(
        set(conflict.components) == {"price_change", "macro_dxy"}
        for conflict in inverse.conflicts
    )
    assert "surfaced rather than averaged" in inverse.summary
    assert "Conflicts:" in render_convergence(inverse)


def test_alignment_requires_a_directional_anchor() -> None:
    neutral = evaluate_convergence(
        ConvergenceInput(technical_regime="sideways", weekly_alignment="confirms")
    )
    assert all(item.key != "weekly_context" for item in neutral.observations)
    assert any(
        item.key == "weekly_context" and "needs a directional daily regime" in item.detail
        for item in neutral.missing
    )
    bearish = evaluate_convergence(
        ConvergenceInput(
            technical_regime="bearish_trend",
            weekly_alignment="opposes",
            four_hour_alignment="confirms",
        )
    )
    directions = {item.key: item.direction for item in bearish.observations}
    assert directions["weekly_context"] == "upward"
    assert directions["four_hour_context"] == "downward"
    assert bearish.conflicts


def test_conflicts_are_bounded_and_warned() -> None:
    report = evaluate_convergence(
        ConvergenceInput(
            price_change_pct=1.0,
            technical_regime="bullish_trend",
            dxy_percent_change=0.5,
            us10y_change_bps=5.0,
            us2y_change_bps=5.0,
            weekly_alignment="opposes",
            four_hour_alignment="opposes",
            cot_available=True,
            cot_net_change=100.0,
        )
    )
    assert len(report.conflicts) == MAX_CONFLICTS
    assert any("Conflict list was truncated" in item for item in report.warnings)
    alert = build_convergence_alert(report)
    assert alert is not None
    assert alert.fingerprint == report.dedupe_key
    assert alert.severity == "medium"
    assert alert.priority == "normal"
    assert f"first {MAX_ALERT_CONFLICTS} of {MAX_CONFLICTS}" in alert.body
    assert alert.body.count("- Conflicting context:") == MAX_ALERT_CONFLICTS
    assert CONTEXT_ONLY_NOTICE in alert.body
    for banned in ("BUY", "SELL", "PROBABILITY", "CONFIDENCE"):
        assert banned not in alert.body.upper()


def test_alert_is_one_deduplicated_bounded_report(tmp_path: Path) -> None:
    report = evaluate_convergence(
        ConvergenceInput(
            price_change_pct=1.0,
            technical_regime="bullish_trend",
            dxy_percent_change=0.5,
        )
    )
    alert = build_convergence_alert(report)
    assert alert is not None
    state = AlertStateStore(tmp_path / "alert-state.sqlite3")
    sinks = build_sinks(
        telegram_enabled=False,
        log_path=tmp_path / "alerts.log",
    )
    service = AlertService(
        AlertPolicy(AlertParameters()),
        state,
        sinks,
        now=lambda: NOW,
    )
    first = service.send_system_alert(alert)
    second = service.send_system_alert(alert)
    assert len(first.delivered) == 1
    assert second.delivered == ()
    assert second.suppressed is not None
    lines = (tmp_path / "alerts.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["alert"]["fingerprint"] == report.dedupe_key


def _payload() -> dict[str, object]:
    return {
        "symbol": "XAU/USD",
        "interval": "1day",
        "generated_at": "2026-12-09T07:30:00+00:00",
        "bias": "buy_bias",
        "confidence": "high",
        "technical": {
            "close": 2500.0,
            "change_pct": 0.5,
            "regime": "bullish_trend",
            "as_of": "2026-12-09",
        },
        "macro": [
            {
                "key": "DXY",
                "price": 104.2,
                "percent_change": -0.2,
                "as_of": "2026-12-09T07:00:00+00:00",
            },
            {
                "key": "US10Y",
                "price": 4.1,
                "change_bps": -2.5,
                "as_of": "2026-12-09T07:00:00+00:00",
            },
        ],
        "weekly_context": {
            "alignment": "confirms",
            "analysis": {"trend": "up", "momentum": "strong"},
        },
        "four_hour_context": {
            "alignment": "neutral",
            "analysis": {"trend": "sideways", "momentum": "flat"},
        },
        "news_context": {
            "items": [{"title": "<script>alert(1)</script>"}],
            "category_coverage": [{"category": "gold", "headline_count": 1}],
        },
        "surprise_context": {
            "available": True,
            "events": [{"direction": "above"}],
        },
        "quality": {"gold": {"usable": True}},
    }


def _record(**overrides: object) -> SnapshotHistoryRecord:
    payload = overrides.pop("payload", None) or _payload()
    values: dict[str, object] = {
        "id": None,
        "recorded_at": "2026-12-09T07:30:00+00:00",
        "generated_at": "2026-12-09T07:30:00+00:00",
        "rules_version": "gold_snapshot_v6",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "bullish_trend",
        "close": 2500.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 1,
        "reaction_events": 0,
        "payload_sha256": "a" * 64,
        "payload_json": json.dumps(payload),
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)  # type: ignore[arg-type]


def _dashboard(
    tmp_path: Path,
    *,
    payload: dict[str, object] | None = None,
    scorecard: Scorecard | None = None,
):
    history = SnapshotStore(tmp_path / "history.sqlite3")
    history.save(_record(payload=payload))
    alert_store = AlertStateStore(tmp_path / "alerts.sqlite3")
    monitor = MonitorStateStore(tmp_path / "monitor.sqlite3")
    monitor.record_success(NOW, "interval", 4)
    return load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
        cb_reserves_loader=lambda: None,
        cross_currency_loader=lambda: (),
        drivers_loader=lambda: (),
        forecast_scorecard_loader=lambda: scorecard,
    )


def test_dashboard_includes_read_only_convergence_and_scorecard(
    tmp_path: Path,
) -> None:
    card = Scorecard(
        generated_at="2026-12-09T08:00:00+00:00",
        slices=(
            ScorecardSlice(
                rule_id="gold_direction_5d",
                rule_version="v1",
                methodology_version="forecast-journal-v1",
                families=2,
                pending=2,
                measurable=False,
            ),
        ),
    )
    data = _dashboard(tmp_path, scorecard=card)
    assert data.convergence is not None
    assert data.forecast_scorecard == card
    directions = {
        item.key: item.direction for item in data.convergence.observations
    }
    assert directions["price_change"] == "upward"
    assert directions["macro_dxy"] == "upward"
    assert directions["weekly_context"] == "upward"
    assert directions["news_coverage"] == "neutral"
    text = render_dashboard(data)
    assert "Context convergence" in text
    assert "Forecast journal scorecard" in text
    assert "missing:" in text
    assert "Not yet measurable" in text
    assert "context only" in text
    assert "<script>alert(1)</script>" not in text
    payload = data.to_dict()
    assert payload["convergence"]["context_only"] is True
    assert payload["forecast_scorecard"]["slices"][0]["families"] == 2


def test_dashboard_warns_when_scorecard_loader_fails(tmp_path: Path) -> None:
    history = SnapshotStore(tmp_path / "history.sqlite3")
    history.save(_record(payload=_payload()))
    alert_store = AlertStateStore(tmp_path / "alerts.sqlite3")
    monitor = MonitorStateStore(tmp_path / "monitor.sqlite3")
    monitor.record_success(NOW, "interval", 4)

    def fail():
        from jarvis_ext.forecast import ForecastError

        raise ForecastError("corrupt journal")

    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
        cb_reserves_loader=lambda: None,
        cross_currency_loader=lambda: (),
        drivers_loader=lambda: (),
        forecast_scorecard_loader=fail,
    )
    assert data.forecast_scorecard is None
    assert any("Forecast scorecard is unavailable" in item for item in data.warnings)
    text = render_dashboard(data)
    assert "Forecast journal scorecard" in text
    assert "missing" in text


def test_cli_signals_text_json_and_explicit_alert_dedupe(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    conflict_payload = _payload()
    conflict_payload["macro"] = [
        {
            "key": "DXY",
            "price": 104.2,
            "percent_change": 0.4,
            "as_of": "2026-12-09T07:00:00+00:00",
        }
    ]
    data = _dashboard(tmp_path, payload=conflict_payload)
    assert data.convergence is not None
    assert data.convergence.conflicts

    monkeypatch.setattr("jarvis_ext.ui.data.load_dashboard", lambda: data)
    monkeypatch.setenv(
        "JARVIS_ALERT_STATE_DB", str(tmp_path / "alert-state.sqlite3")
    )
    monkeypatch.setenv("JARVIS_ALERT_LOG", str(tmp_path / "alerts.log"))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "")

    assert cli.main(["signals", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["context_only"] is True
    assert payload["conflicts"]
    assert "alert" not in payload

    assert cli.main(["signals"]) == 0
    text = capsys.readouterr().out
    assert "Context convergence" in text
    assert "Conflicts:" in text
    assert "context only" in text.lower()

    assert cli.main(["signals", "--alert", "--json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["alert"]["alert"]["fingerprint"] == payload["dedupe_key"]
    assert len(first["alert"]["deliveries"]) == 1

    assert cli.main(["signals", "--alert", "--json"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["alert"]["deliveries"] == []
    assert second["alert"]["suppressed"]
    assert second["alert"]["alert"] is None
    lines = (tmp_path / "alerts.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert first["alert"]["alert"]["body"]

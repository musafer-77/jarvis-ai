from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.history import SnapshotOutcome, SnapshotStore
from jarvis_ext.review import (
    analyze_outcomes,
    analytics_report_json,
    confidence_calibration,
    pattern_summary,
    render_analytics_report,
    summarize_outcomes,
    wilson_interval,
)


def _outcome(
    *,
    snapshot_id: int = 1,
    horizon_days: int = 1,
    status: str = "complete",
    return_pct: float | None = 1.0,
    bias: str = "buy_bias",
    confidence: str = "high",
    regime: str = "trending_up",
    event_risk_level: str | None = "low",
    baseline_date: str | None = "2026-12-01",
) -> SnapshotOutcome:
    return SnapshotOutcome(
        id=None,
        snapshot_id=snapshot_id,
        payload_sha256=f"hash-{snapshot_id}",
        symbol="XAU/USD",
        interval="1day",
        generated_at="2026-12-01T00:00:00+00:00",
        baseline_date=baseline_date,
        horizon_days=horizon_days,
        status=status,
        target_date="2026-12-02",
        baseline_close=100.0,
        target_close=101.0,
        return_pct=return_pct,
        bias=bias,
        confidence=confidence,
        regime=regime,
        event_risk_level=event_risk_level,
        source="fake",
        error=None,
        computed_at="2026-12-09T00:00:00+00:00",
    )


def test_wilson_interval_edges_and_validation() -> None:
    assert wilson_interval(0, 0) == (None, None)
    low, high = wilson_interval(0, 10)
    assert low == 0.0
    assert high == pytest.approx(0.2776, abs=1e-3)
    low, high = wilson_interval(10, 10)
    assert low == pytest.approx(0.7224, abs=1e-3)
    assert high == 1.0
    with pytest.raises(ValueError):
        wilson_interval(1, 0)
    with pytest.raises(ValueError):
        wilson_interval(2, 1)
    with pytest.raises(ValueError):
        wilson_interval(True, 2)
    with pytest.raises(ValueError):
        wilson_interval(1, 2, z=0)


def test_confidence_calibration_marks_sufficiency_and_orders() -> None:
    rows = [
        _outcome(snapshot_id=1, confidence="high", return_pct=2.0),
        _outcome(snapshot_id=2, confidence="high", return_pct=-1.0, bias="sell_bias"),
        _outcome(snapshot_id=3, confidence="high", return_pct=-0.5),
        _outcome(snapshot_id=4, confidence="medium", return_pct=1.0),
        _outcome(snapshot_id=5, confidence="low", return_pct=1.0, bias="wait"),
    ]

    bands = confidence_calibration(rows, horizon_days=1, min_samples=3)

    assert [band.confidence for band in bands] == ["high", "medium", "low"]
    high = bands[0]
    assert high.complete == 3
    assert high.samples == 3
    assert high.hits == 2
    assert high.hit_rate == pytest.approx(2 / 3)
    assert high.sufficient is True
    assert high.hit_rate_low is not None
    assert high.hit_rate_high is not None
    assert bands[1].sufficient is False
    assert bands[2].samples == 0
    assert bands[2].hit_rate is None


def test_pattern_summary_cross_tabs_and_sorts() -> None:
    rows = [
        _outcome(snapshot_id=1, regime="trending_up", bias="buy_bias", return_pct=2.0),
        _outcome(snapshot_id=2, regime="trending_up", bias="buy_bias", return_pct=-1.0),
        _outcome(snapshot_id=3, regime="ranging", bias="sell_bias", return_pct=2.0),
    ]

    patterns = pattern_summary(
        rows, horizon_days=1, fields=("regime", "bias"), min_samples=2
    )

    assert [row.values for row in patterns] == [
        ("trending_up", "buy_bias"),
        ("ranging", "sell_bias"),
    ]
    first = patterns[0]
    assert first.label == "trending_up / buy_bias"
    assert first.complete == 2
    assert first.samples == 2
    assert first.hits == 1
    assert first.sufficient is True
    assert patterns[1].sufficient is False


def test_analyze_outcomes_per_horizon_and_context_warning() -> None:
    rows = [
        _outcome(snapshot_id=1, horizon_days=1, return_pct=2.0),
        _outcome(snapshot_id=2, horizon_days=5, return_pct=-3.0, bias="sell_bias"),
    ]

    report = analyze_outcomes(rows, min_samples=1)

    assert [item.horizon_days for item in report.horizons] == [1, 5]
    assert report.warnings == ()
    assert report.horizons[0].stats.complete == 1
    assert report.horizons[1].stats.directional_hits == 1


def test_analyze_outcomes_warns_without_directional_calls() -> None:
    rows = [_outcome(bias="wait", return_pct=1.0)]

    report = analyze_outcomes(rows)

    assert report.horizons[0].stats.directional_samples == 0
    assert report.warnings == (
        "No completed directional (buy/sell) outcomes yet; "
        "hit rates are not meaningful.",
    )


def test_analyze_outcomes_empty_is_safe() -> None:
    report = analyze_outcomes([])
    assert report.horizons == ()
    assert report.warnings == ()
    assert summarize_outcomes([]) == {}


def test_non_complete_rows_are_not_scored() -> None:
    rows = [
        _outcome(snapshot_id=1, status="pending", return_pct=9.9),
        _outcome(snapshot_id=2, status="unavailable", return_pct=9.9),
    ]

    bands = confidence_calibration(rows, min_samples=1)
    patterns = pattern_summary(rows, min_samples=1)

    assert bands == ()
    assert patterns == ()


def test_render_analytics_report_is_descriptive() -> None:
    rows = [
        _outcome(snapshot_id=1, return_pct=2.0),
        _outcome(snapshot_id=2, return_pct=-1.0, bias="sell_bias"),
    ]

    text = render_analytics_report(analyze_outcomes(rows, min_samples=10))

    assert "Outcome analytics" in text
    assert "+1d" in text
    assert "Calibration" in text
    assert "95% CI" in text
    assert "insufficient (n<10)" in text
    assert "trending_up / buy_bias" in text


def test_analytics_report_json_shape() -> None:
    payload = analytics_report_json(analyze_outcomes([_outcome()], min_samples=5))

    assert set(payload) == {"horizons", "warnings"}
    horizon = payload["horizons"][0]
    assert horizon["horizon_days"] == 1
    assert horizon["min_samples"] == 5
    assert horizon["stats"]["complete"] == 1
    assert horizon["calibration"][0]["confidence"] == "high"
    assert horizon["patterns"][0]["label"] == "trending_up / buy_bias"


def _seed_store(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save_outcomes(
        [
            _outcome(snapshot_id=1, return_pct=2.0, confidence="high"),
            _outcome(snapshot_id=2, return_pct=-1.0, confidence="medium"),
        ]
    )
    return path, store


def test_review_analytics_cli_is_read_only(monkeypatch, tmp_path, capsys) -> None:
    path, store = _seed_store(tmp_path)
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=True,
        format="text",
        horizons="1",
        limit=100,
        min_samples=1,
        symbol=None,
    )

    assert cli._cmd_review_analytics(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["horizons"][0]["horizon_days"] == 1
    assert store.count_outcomes() == 2


def test_review_analytics_cli_filters_horizons(monkeypatch, tmp_path, capsys) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save_outcomes(
        [
            _outcome(snapshot_id=1, horizon_days=1),
            _outcome(snapshot_id=2, horizon_days=20),
        ]
    )
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=False,
        format="text",
        horizons="20",
        limit=100,
        min_samples=1,
        symbol=None,
    )

    assert cli._cmd_review_analytics(args) == 0
    out = capsys.readouterr().out
    assert "+20d" in out
    assert "+1d" not in out


def test_review_analytics_cli_reports_no_outcomes(monkeypatch, tmp_path, capsys) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.count_outcomes()
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=False,
        format="text",
        horizons="",
        limit=100,
        min_samples=10,
        symbol=None,
    )

    assert cli._cmd_review_analytics(args) == 0
    assert "No stored outcomes to analyze." in capsys.readouterr().out

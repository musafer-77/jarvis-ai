from __future__ import annotations

from jarvis_ext.analogs import find_analogs
from jarvis_ext.history.types import SnapshotOutcome


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "medium",
        "technical": {"regime": "trending"},
        "event_risk": {"level": "low"},
    }
    payload.update(overrides)
    return payload


def _outcome(
    snapshot_id: int,
    *,
    generated_at: str | None = None,
    bias: str = "buy_bias",
    confidence: str = "medium",
    regime: str = "trending",
    event_risk_level: str | None = "low",
    horizon_days: int = 1,
    status: str = "complete",
    return_pct: float | None = 1.0,
    symbol: str = "XAU/USD",
    interval: str = "1day",
) -> SnapshotOutcome:
    return SnapshotOutcome(
        id=snapshot_id,
        snapshot_id=snapshot_id,
        payload_sha256=f"{snapshot_id:064d}",
        symbol=symbol,
        interval=interval,
        generated_at=generated_at or f"2026-12-{snapshot_id:02d}T00:00:00+00:00",
        baseline_date="2026-12-01",
        horizon_days=horizon_days,
        status=status,  # type: ignore[arg-type]
        target_date="2026-12-02",
        baseline_close=3000.0,
        target_close=3030.0 if return_pct is not None else None,
        return_pct=return_pct,
        bias=bias,
        confidence=confidence,
        regime=regime,
        event_risk_level=event_risk_level,
        source="test",
        error=None,
        computed_at="2026-12-03T00:00:00+00:00",
    )


def test_exact_analogs_are_sorted_and_scored() -> None:
    outcomes = [
        _outcome(1, return_pct=2.0),
        _outcome(2, return_pct=-1.0),
        _outcome(3, generated_at="2026-12-05T00:00:00+00:00", return_pct=3.0),
        _outcome(4, bias="sell_bias", return_pct=-2.0),
    ]

    report = find_analogs(_payload(), outcomes)

    assert [match.snapshot_id for match in report.matches] == [3, 2, 1]
    assert report.matched_fields == (
        "bias",
        "confidence",
        "regime",
        "event_risk_level",
    )
    assert report.relaxed_fields == ()
    assert report.sample_size == 3
    assert report.directional_samples == 3
    assert report.hits == 2
    assert report.hit_rate == 2 / 3
    assert report.average_return_pct == 4 / 3
    assert report.median_return_pct == 2.0
    assert report.sufficient is True
    assert report.warnings == ()


def test_analogs_relax_event_risk_then_confidence() -> None:
    outcomes = [
        _outcome(1, event_risk_level="elevated", return_pct=2.0),
        _outcome(2, event_risk_level="elevated", return_pct=-1.0),
        _outcome(3, confidence="high", return_pct=4.0),
    ]

    report = find_analogs(_payload(), outcomes, min_samples=3)

    assert report.matched_fields == ("bias", "regime")
    assert report.relaxed_fields == ("confidence", "event_risk_level")
    assert [match.snapshot_id for match in report.matches] == [3, 2, 1]
    assert report.sufficient is True
    assert "relaxed confidence, event risk" in report.warnings[0]


def test_analogs_exclude_current_snapshot_and_other_horizons() -> None:
    outcomes = [
        _outcome(1, return_pct=1.0),
        _outcome(2, return_pct=2.0),
        _outcome(3, return_pct=3.0),
        _outcome(4, horizon_days=5, return_pct=4.0),
        _outcome(5, status="pending", return_pct=None),
    ]

    report = find_analogs(_payload(), outcomes, snapshot_id=1, min_samples=2)

    assert [match.snapshot_id for match in report.matches] == [3, 2]
    assert report.sample_size == 2


def test_analogs_report_insufficient_sample() -> None:
    report = find_analogs(_payload(), [_outcome(1, return_pct=1.0)], min_samples=3)

    assert report.sufficient is False
    assert report.sample_size == 1
    assert "below the minimum of 3" in report.warnings[-1]


def test_analogs_report_no_rows() -> None:
    report = find_analogs(_payload(), [], min_samples=3)

    assert report.matches == ()
    assert report.sample_size == 0
    assert report.hit_rate is None
    assert "No completed +1d outcomes" in report.warnings[0]


def test_analogs_report_no_match_after_relaxation() -> None:
    report = find_analogs(_payload(), [_outcome(1, bias="sell_bias")])

    assert report.matches == ()
    assert report.matched_fields == ("bias", "regime")
    assert report.relaxed_fields == ("confidence", "event_risk_level")
    assert "matched bias buy_bias and regime trending" in report.warnings[-1]

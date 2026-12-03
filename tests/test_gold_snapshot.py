from __future__ import annotations

import math
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from jarvis_ext.data.price import PriceBar, PriceQuote, PriceSeries
from jarvis_ext.snapshot import SnapshotParameters, build_gold_snapshot, render_text
from jarvis_ext.ta import TAParameters

BULL_CLOSES = [100.0 + index * 0.4 + 5.0 * math.sin(index / 10.0) for index in range(260)]
BEAR_CLOSES = [300.0 - index * 0.2 - 3.0 * math.sin(index / 10.0) for index in range(260)]


def _series(
    closes: list[float],
    *,
    band: float = 1.0,
    shrink_band: bool = False,
    fetched_at: str | None = None,
) -> PriceSeries:
    start = datetime.now(timezone.utc).date() - timedelta(days=len(closes) - 1)
    bars: list[PriceBar] = []
    for index, close in enumerate(closes):
        width = (
            band * ((1.0 - index / len(closes)) + 0.05)
            if shrink_band
            else band
        )
        bars.append(
            PriceBar(
                datetime=(start + timedelta(days=index)).isoformat(),
                open=close,
                high=close + width,
                low=close - width,
                close=close,
                volume=1000.0,
            )
        )
    return PriceSeries(
        symbol="XAU/USD",
        interval="1day",
        source="fake_price",
        fetched_at=fetched_at
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=tuple(bars),
    )


def _quote(
    key: str,
    price: float,
    change: float,
    *,
    percent_change: float | None = None,
) -> PriceQuote:
    return PriceQuote(
        symbol=key,
        price=price,
        source="fake_macro",
        fetched_at="2026-12-03T00:00:00+00:00",
        change=change,
        percent_change=percent_change,
        extra={
            "as_of": "2026-12-02",
            "instrument": key,
            "unit": "percent" if key.startswith("US") else "index",
            "tenor": "2y" if key == "US2Y" else "10y" if key == "US10Y" else None,
        },
    )


def _macro(
    *, dxy_change: float, yield_change: float, two_year_change: float | None = None
) -> dict[str, PriceQuote]:
    macro = {
        "DXY": _quote("DXY", 105.0, dxy_change, percent_change=dxy_change),
        "US10Y": _quote("US10Y", 5.0, yield_change),
    }
    if two_year_change is not None:
        macro["US2Y"] = _quote("US2Y", 4.8, two_year_change)
    return macro


def test_strong_bullish_setup_produces_buy_bias() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence in ("medium", "high")
    assert snapshot.technical.trend == "bullish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.missing == ()
    assert any(item.factor == "dxy" and item.stance == "bullish" for item in snapshot.evidence)
    assert any(
        item.factor == "us10y" and item.stance == "bullish"
        for item in snapshot.evidence
    )


def test_strong_bearish_setup_produces_sell_bias() -> None:
    snapshot = build_gold_snapshot(
        _series(BEAR_CLOSES, shrink_band=True),
        _macro(dxy_change=0.5, yield_change=0.05, two_year_change=0.03),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "sell_bias"
    assert snapshot.confidence in ("medium", "high")
    assert snapshot.technical.trend == "bearish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.technical.volatility in ("low", "normal")
    assert any(item.factor == "dxy" and item.stance == "bearish" for item in snapshot.evidence)
    assert any(
        item.factor == "us10y" and item.stance == "bearish"
        for item in snapshot.evidence
    )


def test_clean_confirmation_can_reach_high_confidence() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"
    assert snapshot.contradictions == ()


def test_missing_required_macro_forces_wait() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        {"DXY": _quote("DXY", 105.0, -0.5, percent_change=-0.5)},
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert snapshot.missing == ("US10Y",)
    assert "Required macro data is missing" in snapshot.decision_reason
    assert snapshot.quality.macro_complete is False


def test_opposing_macro_forces_wait() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=0.5, yield_change=0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "contradicts" in snapshot.decision_reason
    assert any("same direction" in item for item in snapshot.contradictions)


def test_same_direction_macro_never_confirms_buy_bias() -> None:
    closes = BULL_CLOSES[:-1] + [BULL_CLOSES[-2] - 1.0]
    snapshot = build_gold_snapshot(
        _series(closes),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.technical.trend == "bullish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.bias == "wait"
    assert "contradicts" in snapshot.decision_reason
    assert any("same direction" in item for item in snapshot.contradictions)


def test_one_divergent_macro_factor_blocks_confirmation() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert any("DXY" in item for item in snapshot.contradictions)
    assert any(
        item.factor == "us10y" and item.stance == "bullish"
        for item in snapshot.evidence
    )


def test_bullish_setup_without_macro_confirmation_waits() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.1, yield_change=-0.01),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "lacks DXY or US10Y confirmation" in snapshot.decision_reason


def test_flat_market_is_no_clear_direction() -> None:
    snapshot = build_gold_snapshot(
        _series([100.0 + (0.1 if index % 2 else -0.1) for index in range(260)]),
        _macro(dxy_change=0.0, yield_change=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "no_clear_direction"
    assert snapshot.confidence == "low"


def test_stale_gold_data_vetoes_bias() -> None:
    fetched_at = (
        datetime.now(timezone.utc) + timedelta(days=10)
    ).isoformat(timespec="seconds")
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES, fetched_at=fetched_at),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "not usable" in snapshot.decision_reason
    assert snapshot.technical.data_quality.usable is False


def test_extreme_volatility_vetoes_bias() -> None:
    snapshot = build_gold_snapshot(
        _series(BEAR_CLOSES),
        _macro(dxy_change=0.5, yield_change=0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert snapshot.technical.volatility == "extreme"
    assert "extreme" in snapshot.decision_reason


def test_snapshot_is_deterministic_for_same_inputs() -> None:
    series = _series(BULL_CLOSES)
    macro = _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03)
    first = build_gold_snapshot(
        series, macro, generated_at="2026-12-03T00:00:00+00:00"
    )
    second = build_gold_snapshot(
        series, macro, generated_at="2026-12-03T00:00:00+00:00"
    )

    assert asdict(first) == asdict(second)


def test_render_text_contains_briefing_sections() -> None:
    snapshot = build_gold_snapshot(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    text = render_text(snapshot)

    assert "Gold Snapshot - XAU/USD (1day)" in text
    assert "Bias: BUY BIAS" in text
    assert "Supporting evidence" in text
    assert "Contradicting evidence" in text
    assert "Limitations" in text
    assert "Analysis only." in text


def test_snapshot_parameters_reject_invalid_thresholds() -> None:
    import pytest

    with pytest.raises(ValueError):
        SnapshotParameters(dxy_move_pct=0)
    with pytest.raises(ValueError):
        SnapshotParameters(yield_move_bps=float("nan"))
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=1)
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=4)
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=0)

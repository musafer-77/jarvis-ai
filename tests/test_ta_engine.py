from __future__ import annotations

import math
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone

import pytest

from jarvis_ext.data.price import PriceBar, PriceSeries
from jarvis_ext.ta import TAParameters, TAError, analyze


def _series(
    closes: list[float],
    *,
    highs: list[float] | None = None,
    lows: list[float] | None = None,
    opens: list[float] | None = None,
    volumes: list[float | None] | None = None,
    start: date | None = None,
    symbol: str = "XAU/USD",
    interval: str = "1day",
) -> PriceSeries:
    if start is None:
        start = datetime.now(timezone.utc).date() - timedelta(days=len(closes) - 1)
    bars: list[PriceBar] = []
    for index, close in enumerate(closes):
        open_value = opens[index] if opens is not None else close
        high_value = (
            highs[index]
            if highs is not None
            else max(open_value, close) + 1.0
        )
        low_value = (
            lows[index] if lows is not None else min(open_value, close) - 1.0
        )
        volume = volumes[index] if volumes is not None else None
        bars.append(
            PriceBar(
                datetime=(start + timedelta(days=index)).isoformat(),
                open=open_value,
                high=high_value,
                low=low_value,
                close=close,
                volume=volume,
            )
        )
    return PriceSeries(
        symbol=symbol,
        interval=interval,
        source="test",
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=tuple(bars),
    )


def test_uptrend_is_bullish() -> None:
    closes = [100.0 + index * 0.3 + math.sin(index / 5.0) for index in range(260)]
    analysis = analyze(_series(closes))
    assert analysis.trend == "bullish"
    assert analysis.trend_strength in ("strong", "weak")
    assert analysis.indicators.ema_fast is not None
    assert analysis.indicators.ema_long is not None


def test_downtrend_is_bearish() -> None:
    closes = [200.0 - index * 0.3 + math.sin(index / 5.0) for index in range(260)]
    analysis = analyze(_series(closes))
    assert analysis.trend == "bearish"
    assert analysis.trend_strength in ("strong", "weak")


def test_flat_market_is_consolidation() -> None:
    closes = [100.0 + (0.1 if index % 2 else -0.1) for index in range(260)]
    analysis = analyze(_series(closes))
    assert analysis.trend in ("sideways", "uncertain")
    assert analysis.regime == "consolidation"


def test_high_volatility_without_direction_is_flagged() -> None:
    closes = [100.0] * 100
    highs = [101.0] * 60 + [120.0] * 40
    lows = [99.0] * 60 + [80.0] * 40
    analysis = analyze(_series(closes, highs=highs, lows=lows))
    assert analysis.trend == "sideways"
    assert analysis.volatility in ("high", "extreme")
    assert analysis.regime == "high_volatility"


def test_breakout_is_detected() -> None:
    closes = [100.0] * 79 + [105.0]
    analysis = analyze(_series(closes))
    assert analysis.breakout == "breakout"
    assert analysis.regime == "breakout"


def test_breakdown_is_detected() -> None:
    closes = [100.0] * 79 + [95.0]
    analysis = analyze(_series(closes))
    assert analysis.breakout == "breakdown"
    assert analysis.regime == "breakdown"


def test_insufficient_bars_are_flagged() -> None:
    analysis = analyze(_series([100.0] * 20))
    assert analysis.data_quality.sufficient is False
    assert analysis.data_quality.usable is False
    assert "insufficient_bars" in analysis.data_quality.flags
    assert analysis.trend == "uncertain"
    assert analysis.regime == "uncertain"
    assert analysis.indicators.ema_long is None
    assert analysis.indicators.adx is None


def test_stale_series_is_flagged() -> None:
    analysis = analyze(_series([100.0] * 80, start=date(2020, 1, 1)))
    assert analysis.data_quality.sufficient is True
    assert analysis.data_quality.stale is True
    assert analysis.data_quality.usable is False
    assert analysis.regime == "uncertain"


def test_staleness_uses_series_fetch_time() -> None:
    series = _series([100.0] * 80, start=date(2020, 1, 1))
    fetched = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=f"{series.bars[-1].datetime}T12:00:00+00:00",
        bars=series.bars,
    )
    analysis = analyze(fetched)
    assert analysis.data_quality.stale is False


def test_duplicate_timestamps_are_collapsed() -> None:
    series = _series([100.0 + index for index in range(80)])
    bars = list(series.bars)
    bars.insert(10, bars[9])
    duplicated = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(bars),
    )
    analysis = analyze(duplicated)
    assert analysis.data_quality.duplicates == 1
    assert "duplicate_timestamps" in analysis.data_quality.flags
    assert analysis.data_quality.bar_count == 80


def test_duplicate_order_does_not_change_analysis() -> None:
    series = _series([100.0 + index for index in range(80)])
    duplicate = series.bars[9]
    first_bars = list(series.bars)
    first_bars.insert(10, duplicate)
    second_bars = [duplicate, *series.bars]
    first = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(first_bars),
    )
    second = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(second_bars),
    )
    assert asdict(analyze(first)) == asdict(analyze(second))


def test_large_gaps_are_flagged() -> None:
    series = _series([100.0 + index for index in range(80)])
    bars = list(series.bars)
    del bars[40:45]
    gapped = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(bars),
    )
    analysis = analyze(gapped)
    assert analysis.data_quality.large_gaps == 1
    assert "large_gaps" in analysis.data_quality.flags


def test_descending_input_is_sorted() -> None:
    closes = [100.0 + index for index in range(80)]
    series = _series(closes)
    reversed_series = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(reversed(series.bars)),
    )
    analysis = analyze(reversed_series)
    assert analysis.close == pytest.approx(closes[-1])
    assert analysis.as_of == series.bars[-1].datetime


def test_invalid_ohlc_is_rejected() -> None:
    series = _series(
        [100.0] * 80,
        highs=[101.0] * 80,
        lows=[102.0] * 80,
    )
    with pytest.raises(TAError):
        analyze(series)


def test_volume_indicators_are_optional() -> None:
    without_volume = analyze(_series([100.0 + index for index in range(80)]))
    assert without_volume.indicators.volume_sma is None
    assert without_volume.indicators.volume_ratio is None

    with_volume = analyze(
        _series(
            [100.0 + index for index in range(80)],
            volumes=[1000.0 + index for index in range(80)],
        )
    )
    assert with_volume.indicators.volume_sma is not None
    assert with_volume.indicators.volume_ratio is not None
    assert with_volume.indicators.volume_ratio > 1.0


def test_custom_roc_and_volume_periods_are_used() -> None:
    params = TAParameters(roc_fast=3, roc_slow=10, volume_sma_period=5)
    analysis = analyze(
        _series(
            [100.0 + index for index in range(80)],
            volumes=[1000.0 + index for index in range(80)],
        ),
        params,
    )
    assert analysis.params.roc_fast == 3
    assert analysis.params.roc_slow == 10
    assert analysis.indicators.roc_fast is not None
    assert analysis.indicators.roc_slow is not None
    assert any("5-bar average" in item for item in analysis.evidence)


def test_structure_tracks_higher_highs_and_lows() -> None:
    closes: list[float] = []
    for cycle in range(6):
        base = 100.0 + cycle * 5.0
        closes.extend(base + step for step in range(10))
        closes.extend(base + 8.0 - step for step in range(10))
    analysis = analyze(_series(closes))
    assert analysis.structure == "higher_highs_higher_lows"


def test_analysis_is_deterministic() -> None:
    series = _series([100.0 + index * 0.2 for index in range(260)])
    first = asdict(analyze(series))
    second = asdict(analyze(series))
    assert first == second

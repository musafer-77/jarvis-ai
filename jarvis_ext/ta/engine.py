"""Deterministic technical-analysis engine."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Sequence

from jarvis_ext.data.price import PriceSeries
from jarvis_ext.ta.indicators import (
    atr,
    bollinger,
    directional_movement,
    ema,
    percentile_rank,
    roc,
    rsi,
    sma,
    swing_points,
)
from jarvis_ext.ta.types import (
    Anomaly,
    BreakoutState,
    DataQuality,
    IndicatorSet,
    MomentumState,
    Regime,
    StructureState,
    TAParameters,
    TAError,
    TechnicalAnalysis,
    TrendState,
    TrendStrength,
    VolatilityState,
)


@dataclass(frozen=True, slots=True)
class _Bar:
    moment: datetime
    raw_datetime: str
    open: float
    high: float
    low: float
    close: float
    volume: float | None


def _parse_moment(value: str) -> datetime:
    text = value.strip()
    if not text:
        raise TAError("bar datetime is empty.")
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise TAError(f"bar datetime is not ISO-8601: {value!r}.") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _prepare(
    series: PriceSeries,
) -> tuple[tuple[_Bar, ...], int]:
    if not series.bars:
        raise TAError(f"no bars were supplied for {series.symbol}.")
    parsed: list[_Bar] = []
    for bar in series.bars:
        prices = (bar.open, bar.high, bar.low, bar.close)
        if any(not math.isfinite(value) or value <= 0 for value in prices):
            raise TAError(f"bar prices must be positive finite numbers for {series.symbol}.")
        if bar.high < bar.low:
            raise TAError(f"bar high is below low for {series.symbol}.")
        if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
            raise TAError(f"bar OHLC values are inconsistent for {series.symbol}.")
        parsed.append(
            _Bar(
                moment=_parse_moment(bar.datetime),
                raw_datetime=bar.datetime,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
            )
        )
    parsed.sort(
        key=lambda item: (
            item.moment,
            item.raw_datetime,
            item.open,
            item.high,
            item.low,
            item.close,
            item.volume if item.volume is not None else -1.0,
        )
    )
    deduped: list[_Bar] = []
    duplicates = 0
    for bar in parsed:
        if deduped and bar.moment == deduped[-1].moment:
            deduped[-1] = bar
            duplicates += 1
        else:
            deduped.append(bar)
    return tuple(deduped), duplicates


def _latest(values: Sequence[float | None]) -> float | None:
    if not values:
        return None
    return values[-1]


def _data_quality(
    bars: Sequence[_Bar],
    params: TAParameters,
    duplicates: int,
    reference: datetime,
) -> DataQuality:
    bar_count = len(bars)
    sufficient = bar_count >= params.min_bars
    full = bar_count >= params.full_bars
    spacings = [
        (bars[index].moment - bars[index - 1].moment).total_seconds()
        for index in range(1, bar_count)
    ]
    spacings = [value for value in spacings if value > 0]
    median_spacing = statistics.median(spacings) if spacings else None
    stale = False
    large_gaps = 0
    if median_spacing is not None and median_spacing > 0:
        age = (reference - bars[-1].moment).total_seconds()
        stale = age > params.stale_after_bars * median_spacing
        large_gaps = sum(
            1
            for value in spacings
            if value > params.gap_threshold_bars * median_spacing
        )
    flags: list[str] = []
    if not sufficient:
        flags.append("insufficient_bars")
    if stale:
        flags.append("stale_data")
    if duplicates:
        flags.append("duplicate_timestamps")
    if large_gaps:
        flags.append("large_gaps")
    return DataQuality(
        bar_count=bar_count,
        minimum_bars=params.min_bars,
        full_bars=params.full_bars,
        sufficient=sufficient,
        full=full,
        stale=stale,
        duplicates=duplicates,
        large_gaps=large_gaps,
        last_bar_at=bars[-1].raw_datetime,
        median_spacing_seconds=median_spacing,
        usable=sufficient and not stale,
        flags=tuple(flags),
    )


def _trend_state(
    close: float,
    ema_fast: float | None,
    ema_slow: float | None,
    ema_long: float | None,
    adx_value: float | None,
    params: TAParameters,
) -> tuple[TrendState, TrendStrength]:
    if ema_fast is None or ema_slow is None:
        return "uncertain", "unknown"
    if adx_value is None:
        strength = "unknown"
    elif adx_value >= params.adx_trend:
        strength = "strong"
    elif adx_value >= params.adx_weak:
        strength = "weak"
    else:
        strength = "none"
    bullish = (
        close > ema_slow
        and ema_fast > ema_slow
        and (ema_long is None or ema_slow > ema_long)
    )
    bearish = (
        close < ema_slow
        and ema_fast < ema_slow
        and (ema_long is None or ema_slow < ema_long)
    )
    if strength == "none":
        return "sideways", strength
    if bullish:
        return "bullish", strength
    if bearish:
        return "bearish", strength
    return "sideways", strength


def _momentum_state(
    close: float,
    rsi_value: float | None,
    ema_fast: float | None,
    roc_fast: float | None,
    roc_slow: float | None,
    params: TAParameters,
) -> tuple[MomentumState, tuple[str, ...]]:
    if rsi_value is None:
        return "unknown", ()
    flags: list[str] = []
    if rsi_value >= params.rsi_overbought:
        flags.append("rsi_overbought")
    if rsi_value <= params.rsi_oversold:
        flags.append("rsi_oversold")
    if roc_fast is not None and roc_slow is not None:
        if roc_fast > 0 and roc_slow > 0:
            flags.append("positive_roc")
        elif roc_fast < 0 and roc_slow < 0:
            flags.append("negative_roc")
    if rsi_value > params.rsi_bull and (ema_fast is None or close > ema_fast):
        return "bullish", tuple(flags)
    if rsi_value < params.rsi_bear and (ema_fast is None or close < ema_fast):
        return "bearish", tuple(flags)
    return "neutral", tuple(flags)


def _volatility_state(
    atr_pct: float | None,
    percentile: float | None,
    params: TAParameters,
) -> VolatilityState:
    if atr_pct is None or percentile is None:
        return "unknown"
    if percentile <= params.volatility_low_pct:
        return "low"
    if percentile >= params.volatility_extreme_pct:
        return "extreme"
    if percentile >= params.volatility_high_pct:
        return "high"
    return "normal"


def _breakout_state(
    close: float,
    prior_high: float | None,
    prior_low: float | None,
    atr_value: float | None,
    params: TAParameters,
) -> BreakoutState:
    if prior_high is None or prior_low is None or atr_value is None:
        return "unknown"
    buffer = params.breakout_buffer_atr * atr_value
    if close > prior_high + buffer:
        return "breakout"
    if close < prior_low - buffer:
        return "breakdown"
    return "none"


def _structure_state(
    swing_highs: Sequence[float],
    swing_lows: Sequence[float],
) -> StructureState:
    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return "unknown"
    higher_high = swing_highs[-1] > swing_highs[-2]
    lower_high = swing_highs[-1] < swing_highs[-2]
    higher_low = swing_lows[-1] > swing_lows[-2]
    lower_low = swing_lows[-1] < swing_lows[-2]
    if higher_high and higher_low:
        return "higher_highs_higher_lows"
    if lower_high and lower_low:
        return "lower_highs_lower_lows"
    if higher_high and lower_low:
        return "expanding"
    if lower_high and higher_low:
        return "contracting"
    return "unclear"


def _anomalies(
    bars: Sequence[_Bar],
    atr_series: Sequence[float | None],
    atr_value: float | None,
    params: TAParameters,
) -> tuple[Anomaly, ...]:
    if atr_value is None or len(bars) < 2:
        return ()
    found: list[Anomaly] = []
    prior_atr = [
        value for value in atr_series[-21:-1] if value is not None
    ]
    if prior_atr:
        average = sum(prior_atr) / len(prior_atr)
        if average > 0 and atr_value > params.anomaly_atr_expansion * average:
            found.append(
                Anomaly(
                    "atr_expansion",
                    (
                        f"ATR {atr_value:.4f} exceeds "
                        f"{params.anomaly_atr_expansion:.1f}x its recent "
                        f"average {average:.4f}."
                    ),
                )
            )
    latest = bars[-1]
    if latest.high - latest.low > params.anomaly_candle_atr * atr_value:
        found.append(
            Anomaly(
                "abnormal_candle",
                (
                    f"Latest range {latest.high - latest.low:.4f} exceeds "
                    f"{params.anomaly_candle_atr:.1f}x ATR."
                ),
            )
        )
    gap = abs(latest.open - bars[-2].close)
    if gap > params.anomaly_gap_atr * atr_value:
        found.append(
            Anomaly(
                "gap",
                (
                    f"Latest open gaps {gap:.4f} from the previous close, "
                    f"above {params.anomaly_gap_atr:.1f}x ATR."
                ),
            )
        )
    move = abs(latest.close - bars[-2].close)
    if move > params.anomaly_move_atr * atr_value:
        found.append(
            Anomaly(
                "sharp_move",
                (
                    f"Latest close moved {move:.4f}, above "
                    f"{params.anomaly_move_atr:.1f}x ATR."
                ),
            )
        )
    return tuple(found)


def _regime(
    data_quality: DataQuality,
    breakout: BreakoutState,
    volatility: VolatilityState,
    trend: TrendState,
    trend_strength: TrendStrength,
    adx_value: float | None,
    bb_width_percentile: float | None,
    params: TAParameters,
) -> Regime:
    if not data_quality.usable:
        return "uncertain"
    if trend == "bullish" and trend_strength == "strong":
        return "bullish_trend"
    if trend == "bearish" and trend_strength == "strong":
        return "bearish_trend"
    if breakout == "breakout":
        return "breakout"
    if breakout == "breakdown":
        return "breakdown"
    if volatility in ("high", "extreme"):
        return "high_volatility"
    if trend == "sideways" and adx_value is not None and adx_value < params.adx_weak:
        if (
            bb_width_percentile is not None
            and bb_width_percentile <= params.bb_narrow_pct
        ):
            return "consolidation"
        return "sideways"
    if trend == "bullish":
        return "bullish_trend"
    if trend == "bearish":
        return "bearish_trend"
    return "sideways"


def _evidence(
    close: float,
    indicators: IndicatorSet,
    trend: TrendState,
    trend_strength: TrendStrength,
    momentum: MomentumState,
    volatility: VolatilityState,
    structure: StructureState,
    breakout: BreakoutState,
    anomalies: Sequence[Anomaly],
    data_quality: DataQuality,
    params: TAParameters,
) -> tuple[str, ...]:
    items: list[str] = []
    if indicators.ema_fast is not None and indicators.ema_slow is not None:
        parts = [
            f"Close {close:.4f}",
            f"EMA{params.ema_fast} {indicators.ema_fast:.4f}",
            f"EMA{params.ema_slow} {indicators.ema_slow:.4f}",
        ]
        if indicators.ema_long is not None:
            parts.append(f"EMA{params.ema_long} {indicators.ema_long:.4f}")
        items.append(", ".join(parts) + f"; trend {trend} ({trend_strength}).")
    if indicators.adx is not None:
        items.append(
            f"ADX {indicators.adx:.2f}, +DI {indicators.plus_di:.2f}, "
            f"-DI {indicators.minus_di:.2f}."
        )
    if indicators.rsi is not None:
        items.append(f"RSI {indicators.rsi:.2f}; momentum {momentum}.")
    if indicators.atr is not None and indicators.atr_pct is not None:
        percentile = (
            f", percentile {indicators.atr_pct_percentile:.1f}"
            if indicators.atr_pct_percentile is not None
            else ""
        )
        items.append(
            f"ATR {indicators.atr:.4f} ({indicators.atr_pct:.2f}% of price"
            f"{percentile}); volatility {volatility}."
        )
    if indicators.bb_width_pct is not None:
        percent_b = (
            f", %B {indicators.bb_percent_b:.3f}"
            if indicators.bb_percent_b is not None
            else ""
        )
        items.append(f"Bollinger width {indicators.bb_width_pct:.2f}%{percent_b}.")
    items.append(f"Structure {structure}; breakout state {breakout}.")
    if indicators.prior_high is not None and indicators.prior_low is not None:
        items.append(
            f"Prior {params.structure_lookback}-bar high "
            f"{indicators.prior_high:.4f}, low {indicators.prior_low:.4f}."
        )
    if indicators.support is not None or indicators.resistance is not None:
        items.append(
            f"Support {_format_level(indicators.support)}, "
            f"resistance {_format_level(indicators.resistance)}."
        )
    if indicators.volume_ratio is not None:
        items.append(
            f"Volume {indicators.volume_ratio:.2f}x its "
            f"{params.volume_sma_period}-bar average."
        )
    for anomaly in anomalies:
        items.append(f"Anomaly {anomaly.kind}: {anomaly.detail}")
    items.append(
        f"Data quality: {data_quality.bar_count} bars, last bar "
        f"{data_quality.last_bar_at}, stale={data_quality.stale}, "
        f"duplicates={data_quality.duplicates}, large_gaps={data_quality.large_gaps}."
    )
    return tuple(items)


def _format_level(value: float | None) -> str:
    return f"{value:.4f}" if value is not None else "n/a"


def _contradictions(
    trend: TrendState,
    momentum: MomentumState,
    structure: StructureState,
    volatility: VolatilityState,
    breakout: BreakoutState,
    momentum_flags: Sequence[str],
    data_quality: DataQuality,
    params: TAParameters,
) -> tuple[str, ...]:
    items: list[str] = []
    if trend == "bullish" and momentum == "bearish":
        items.append("Trend is bullish but momentum is bearish.")
    if trend == "bearish" and momentum == "bullish":
        items.append("Trend is bearish but momentum is bullish.")
    if trend == "bullish" and "rsi_overbought" in momentum_flags:
        items.append("Bullish trend with RSI overbought; chasing risk is elevated.")
    if trend == "bearish" and "rsi_oversold" in momentum_flags:
        items.append("Bearish trend with RSI oversold; chasing risk is elevated.")
    if breakout in ("breakout", "breakdown") and volatility in ("high", "extreme"):
        items.append("Breakout or breakdown is occurring under high volatility.")
    if structure == "higher_highs_higher_lows" and trend == "bearish":
        items.append("Market structure is bullish while the trend is bearish.")
    if structure == "lower_highs_lower_lows" and trend == "bullish":
        items.append("Market structure is bearish while the trend is bullish.")
    if not data_quality.sufficient:
        items.append(
            f"Only {data_quality.bar_count} bars are available; "
            f"{data_quality.minimum_bars} are required for a reliable read."
        )
    elif not data_quality.full:
        items.append(
            f"Only {data_quality.bar_count} bars are available; "
            f"EMA{params.ema_long} is seeded or unavailable."
        )
    if data_quality.stale:
        items.append("The latest bar is stale for this interval.")
    if data_quality.duplicates:
        items.append("Duplicate timestamps were collapsed, keeping the last bar.")
    if data_quality.large_gaps:
        items.append("Large gaps exist in the series.")
    return tuple(items)


def analyze(
    series: PriceSeries,
    params: TAParameters | None = None,
) -> TechnicalAnalysis:
    resolved = params or TAParameters()
    bars, duplicates = _prepare(series)
    try:
        reference = _parse_moment(series.fetched_at)
    except TAError:
        reference = bars[-1].moment
    data_quality = _data_quality(bars, resolved, duplicates, reference)
    closes = [bar.close for bar in bars]
    highs = [bar.high for bar in bars]
    lows = [bar.low for bar in bars]
    close = closes[-1]
    change_pct = (
        (closes[-1] / closes[-2] - 1.0) * 100.0 if len(closes) >= 2 else None
    )

    sma_fast_series = sma(closes, resolved.sma_fast)
    sma_slow_series = sma(closes, resolved.sma_slow)
    ema_fast_series = ema(closes, resolved.ema_fast)
    ema_slow_series = ema(closes, resolved.ema_slow)
    ema_long_series = ema(closes, resolved.ema_long)
    rsi_series = rsi(closes, resolved.rsi_period)
    atr_series = atr(highs, lows, closes, resolved.atr_period)
    plus_di_series, minus_di_series, adx_series = directional_movement(
        highs, lows, closes, resolved.adx_period
    )
    bb_middle_series, bb_upper_series, bb_lower_series = bollinger(
        closes, resolved.bb_period, resolved.bb_std
    )
    roc_fast_series = roc(closes, resolved.roc_fast)
    roc_slow_series = roc(closes, resolved.roc_slow)

    atr_pct_values = [
        value / price * 100.0
        for value, price in zip(atr_series, closes)
        if value is not None and price > 0
    ]
    atr_pct = atr_pct_values[-1] if atr_pct_values else None
    atr_pct_percentile = (
        percentile_rank(atr_pct_values[-resolved.volatility_lookback :], atr_pct)
        if atr_pct is not None
        else None
    )
    bb_width_values = [
        (upper - lower) / middle * 100.0
        for upper, lower, middle in zip(
            bb_upper_series, bb_lower_series, bb_middle_series
        )
        if upper is not None
        and lower is not None
        and middle is not None
        and middle > 0
    ]
    bb_width_pct = bb_width_values[-1] if bb_width_values else None
    bb_width_percentile = (
        percentile_rank(
            bb_width_values[-resolved.volatility_lookback :], bb_width_pct
        )
        if bb_width_pct is not None
        else None
    )
    bb_upper = _latest(bb_upper_series)
    bb_lower = _latest(bb_lower_series)
    bb_percent_b = (
        (close - bb_lower) / (bb_upper - bb_lower)
        if bb_upper is not None
        and bb_lower is not None
        and bb_upper > bb_lower
        else None
    )

    swing_high_indices, swing_low_indices = swing_points(
        highs, lows, resolved.swing_lookback
    )
    swing_high_values = [highs[index] for index in swing_high_indices]
    swing_low_values = [lows[index] for index in swing_low_indices]
    recent_swing_highs = [
        highs[index]
        for index in swing_high_indices
        if index >= len(bars) - resolved.support_resistance_lookback
    ]
    recent_swing_lows = [
        lows[index]
        for index in swing_low_indices
        if index >= len(bars) - resolved.support_resistance_lookback
    ]
    prior_end = len(bars) - 1
    prior_start = max(0, prior_end - resolved.structure_lookback)
    prior_high = max(highs[prior_start:prior_end]) if prior_end > prior_start else None
    prior_low = min(lows[prior_start:prior_end]) if prior_end > prior_start else None
    support_candidates = [value for value in recent_swing_lows if value < close]
    resistance_candidates = [value for value in recent_swing_highs if value > close]
    support = (
        max(support_candidates)
        if support_candidates
        else (prior_low if prior_low is not None and prior_low < close else None)
    )
    resistance = (
        min(resistance_candidates)
        if resistance_candidates
        else (
            prior_high
            if prior_high is not None and prior_high > close
            else None
        )
    )

    volume_values = [bar.volume for bar in bars]
    has_volume = all(value is not None and value > 0 for value in volume_values)
    volume_sma = None
    volume_ratio = None
    if has_volume:
        numeric_volumes = [float(value) for value in volume_values if value is not None]
        volume_sma = sma(numeric_volumes, resolved.volume_sma_period)[-1]
        if volume_sma is not None and volume_sma > 0:
            volume_ratio = numeric_volumes[-1] / volume_sma

    indicators = IndicatorSet(
        sma_fast=_latest(sma_fast_series),
        sma_slow=_latest(sma_slow_series),
        ema_fast=_latest(ema_fast_series),
        ema_slow=_latest(ema_slow_series),
        ema_long=_latest(ema_long_series),
        rsi=_latest(rsi_series),
        atr=_latest(atr_series),
        atr_pct=atr_pct,
        atr_pct_percentile=atr_pct_percentile,
        adx=_latest(adx_series),
        plus_di=_latest(plus_di_series),
        minus_di=_latest(minus_di_series),
        bb_upper=bb_upper,
        bb_middle=_latest(bb_middle_series),
        bb_lower=bb_lower,
        bb_width_pct=bb_width_pct,
        bb_width_pct_percentile=bb_width_percentile,
        bb_percent_b=bb_percent_b,
        volume_sma=volume_sma,
        volume_ratio=volume_ratio,
        roc_fast=_latest(roc_fast_series),
        roc_slow=_latest(roc_slow_series),
        swing_high=swing_high_values[-1] if swing_high_values else None,
        swing_low=swing_low_values[-1] if swing_low_values else None,
        prior_high=prior_high,
        prior_low=prior_low,
        support=support,
        resistance=resistance,
    )

    if data_quality.usable:
        trend, trend_strength = _trend_state(
            close,
            indicators.ema_fast,
            indicators.ema_slow,
            indicators.ema_long,
            indicators.adx,
            resolved,
        )
    else:
        trend, trend_strength = "uncertain", "unknown"
    momentum, momentum_flags = _momentum_state(
        close,
        indicators.rsi,
        indicators.ema_fast,
        indicators.roc_fast,
        indicators.roc_slow,
        resolved,
    )
    volatility = _volatility_state(
        indicators.atr_pct,
        indicators.atr_pct_percentile,
        resolved,
    )
    structure = _structure_state(swing_high_values, swing_low_values)
    breakout = _breakout_state(
        close,
        indicators.prior_high,
        indicators.prior_low,
        indicators.atr,
        resolved,
    )
    anomalies = _anomalies(bars, atr_series, indicators.atr, resolved)
    regime = _regime(
        data_quality,
        breakout,
        volatility,
        trend,
        trend_strength,
        indicators.adx,
        indicators.bb_width_pct_percentile,
        resolved,
    )
    evidence = _evidence(
        close,
        indicators,
        trend,
        trend_strength,
        momentum,
        volatility,
        structure,
        breakout,
        anomalies,
        data_quality,
        resolved,
    )
    contradictions = _contradictions(
        trend,
        momentum,
        structure,
        volatility,
        breakout,
        momentum_flags,
        data_quality,
        resolved,
    )

    return TechnicalAnalysis(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        as_of=bars[-1].raw_datetime,
        close=close,
        change_pct=change_pct,
        params=resolved,
        indicators=indicators,
        trend=trend,
        trend_strength=trend_strength,
        momentum=momentum,
        momentum_flags=momentum_flags,
        volatility=volatility,
        structure=structure,
        breakout=breakout,
        regime=regime,
        anomalies=anomalies,
        data_quality=data_quality,
        evidence=evidence,
        contradictions=contradictions,
        notes=(
            "Technical analysis is deterministic evidence, not a trade signal.",
            "Thresholds are v0 heuristics and can be tuned per asset and timeframe.",
        ),
    )


__all__ = ["analyze"]

"""Deterministic technical-analysis types and parameters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TrendState = Literal["bullish", "bearish", "sideways", "uncertain"]
TrendStrength = Literal["strong", "weak", "none", "unknown"]
MomentumState = Literal["bullish", "bearish", "neutral", "unknown"]
VolatilityState = Literal["low", "normal", "high", "extreme", "unknown"]
StructureState = Literal[
    "higher_highs_higher_lows",
    "lower_highs_lower_lows",
    "expanding",
    "contracting",
    "unclear",
    "unknown",
]
BreakoutState = Literal["breakout", "breakdown", "none", "unknown"]
AnomalyKind = Literal["atr_expansion", "abnormal_candle", "gap", "sharp_move"]
Regime = Literal[
    "bullish_trend",
    "bearish_trend",
    "sideways",
    "consolidation",
    "breakout",
    "breakdown",
    "high_volatility",
    "uncertain",
]


class TAError(RuntimeError):
    """A deterministic technical-analysis error."""


@dataclass(frozen=True, slots=True)
class TAParameters:
    ema_fast: int = 20
    ema_slow: int = 50
    ema_long: int = 200
    sma_fast: int = 20
    sma_slow: int = 50
    rsi_period: int = 14
    atr_period: int = 14
    adx_period: int = 14
    bb_period: int = 20
    bb_std: float = 2.0
    roc_fast: int = 5
    roc_slow: int = 20
    volume_sma_period: int = 20
    swing_lookback: int = 5
    structure_lookback: int = 20
    support_resistance_lookback: int = 100
    min_bars: int = 60
    full_bars: int = 250
    stale_after_bars: float = 4.0
    gap_threshold_bars: float = 5.0
    rsi_bull: float = 55.0
    rsi_bear: float = 45.0
    rsi_overbought: float = 70.0
    rsi_oversold: float = 30.0
    adx_trend: float = 25.0
    adx_weak: float = 20.0
    breakout_buffer_atr: float = 0.1
    anomaly_candle_atr: float = 2.0
    anomaly_atr_expansion: float = 1.5
    anomaly_gap_atr: float = 0.5
    anomaly_move_atr: float = 2.0
    volatility_lookback: int = 100
    volatility_low_pct: float = 25.0
    volatility_high_pct: float = 75.0
    volatility_extreme_pct: float = 90.0
    bb_narrow_pct: float = 50.0

    def __post_init__(self) -> None:
        periods = (
            self.ema_fast,
            self.ema_slow,
            self.ema_long,
            self.sma_fast,
            self.sma_slow,
            self.rsi_period,
            self.atr_period,
            self.adx_period,
            self.bb_period,
            self.roc_fast,
            self.roc_slow,
            self.volume_sma_period,
            self.swing_lookback,
            self.structure_lookback,
            self.support_resistance_lookback,
            self.volatility_lookback,
        )
        if any(not isinstance(period, int) or period <= 0 for period in periods):
            raise ValueError("all indicator periods must be positive integers.")
        if self.min_bars <= 0 or self.full_bars < self.min_bars:
            raise ValueError("min_bars must be positive and full_bars >= min_bars.")
        if self.bb_std <= 0:
            raise ValueError("bb_std must be positive.")
        if self.stale_after_bars <= 0 or self.gap_threshold_bars <= 0:
            raise ValueError("stale and gap thresholds must be positive.")
        if not 0 <= self.rsi_bear < self.rsi_bull <= 100:
            raise ValueError("RSI thresholds must satisfy 0 <= bear < bull <= 100.")
        if not 0 <= self.rsi_oversold < self.rsi_overbought <= 100:
            raise ValueError("RSI overbought/oversold thresholds are invalid.")
        if not 0 <= self.adx_weak < self.adx_trend <= 100:
            raise ValueError("ADX thresholds must satisfy 0 <= weak < trend <= 100.")
        if not (
            0 <= self.volatility_low_pct < self.volatility_high_pct
            < self.volatility_extreme_pct <= 100
        ):
            raise ValueError("volatility percentile thresholds are invalid.")
        if not 0 <= self.bb_narrow_pct <= 100:
            raise ValueError("bb_narrow_pct must be between 0 and 100.")


@dataclass(frozen=True, slots=True)
class DataQuality:
    bar_count: int
    minimum_bars: int
    full_bars: int
    sufficient: bool
    full: bool
    stale: bool
    duplicates: int
    large_gaps: int
    last_bar_at: str | None
    median_spacing_seconds: float | None
    usable: bool
    flags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IndicatorSet:
    sma_fast: float | None = None
    sma_slow: float | None = None
    ema_fast: float | None = None
    ema_slow: float | None = None
    ema_long: float | None = None
    rsi: float | None = None
    atr: float | None = None
    atr_pct: float | None = None
    atr_pct_percentile: float | None = None
    adx: float | None = None
    plus_di: float | None = None
    minus_di: float | None = None
    bb_upper: float | None = None
    bb_middle: float | None = None
    bb_lower: float | None = None
    bb_width_pct: float | None = None
    bb_width_pct_percentile: float | None = None
    bb_percent_b: float | None = None
    volume_sma: float | None = None
    volume_ratio: float | None = None
    roc_fast: float | None = None
    roc_slow: float | None = None
    swing_high: float | None = None
    swing_low: float | None = None
    prior_high: float | None = None
    prior_low: float | None = None
    support: float | None = None
    resistance: float | None = None


@dataclass(frozen=True, slots=True)
class Anomaly:
    kind: AnomalyKind
    detail: str


@dataclass(frozen=True, slots=True)
class TechnicalAnalysis:
    symbol: str
    interval: str
    source: str
    fetched_at: str
    as_of: str | None
    close: float
    change_pct: float | None
    params: TAParameters
    indicators: IndicatorSet
    trend: TrendState
    trend_strength: TrendStrength
    momentum: MomentumState
    momentum_flags: tuple[str, ...]
    volatility: VolatilityState
    structure: StructureState
    breakout: BreakoutState
    regime: Regime
    anomalies: tuple[Anomaly, ...]
    data_quality: DataQuality
    evidence: tuple[str, ...]
    contradictions: tuple[str, ...]
    notes: tuple[str, ...] = ()


__all__ = [
    "Anomaly",
    "AnomalyKind",
    "BreakoutState",
    "DataQuality",
    "IndicatorSet",
    "MomentumState",
    "Regime",
    "StructureState",
    "TAError",
    "TAParameters",
    "TechnicalAnalysis",
    "TrendState",
    "TrendStrength",
    "VolatilityState",
]

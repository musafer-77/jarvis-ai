"""Deterministic Gold Snapshot synthesis."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Iterable, Literal, Mapping, Sequence, cast

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.macro import normalize_macro
from jarvis_ext.data.news import NewsResult
from jarvis_ext.data.releases import ReleaseResult
from jarvis_ext.data.price import (
    PriceError,
    PriceQuote,
    PriceSeries,
    normalize_symbol,
    utc_now,
    validate_macro_quote,
    validate_series,
)
from jarvis_ext.snapshot.events import evaluate_calendar_risk
from jarvis_ext.snapshot.news import build_news_context
from jarvis_ext.snapshot.reactions import attach_release_reactions
from jarvis_ext.snapshot.surprises import build_surprise_context
from jarvis_ext.snapshot.types import (
    BIAS_LABELS,
    FOUR_HOUR_CONTEXT_INTERVAL,
    LIMITATIONS,
    WEEKLY_CONTEXT_INTERVAL,
    Bias,
    Confidence,
    EventRisk,
    EventRiskParameters,
    Evidence,
    EvidenceStance,
    Explanation,
    GoldSnapshot,
    MacroReading,
    NewsContext,
    NewsContextParameters,
    ReactionParameters,
    SnapshotError,
    SnapshotParameters,
    SnapshotQuality,
    SurpriseContext,
    SurpriseParameters,
    TimeframeAlignment,
    TimeframeContext,
    TimeframeRole,
)
from jarvis_ext.ta import TAParameters, TAError, TechnicalAnalysis, analyze
from jarvis_ext.ta.profiles import (
    FOUR_HOUR_STALE_AFTER_BARS,
    resolve_ta_parameters,
)

REQUIRED_MACRO: tuple[str, ...] = ("DXY", "US10Y")
MACRO_KEYS: tuple[str, ...] = ("DXY", "US2Y", "US10Y")


@dataclass(frozen=True, slots=True)
class _TimeframeSpec:
    role: TimeframeRole
    interval: str
    label: str
    require_full: bool


_TIMEFRAME_SPECS: dict[TimeframeRole, _TimeframeSpec] = {
    "weekly": _TimeframeSpec(
        role="weekly",
        interval=WEEKLY_CONTEXT_INTERVAL,
        label="Weekly",
        require_full=True,
    ),
    "four_hour": _TimeframeSpec(
        role="four_hour",
        interval=FOUR_HOUR_CONTEXT_INTERVAL,
        label="4H",
        require_full=False,
    ),
}

TechnicalDirection = Literal[
    "bullish",
    "bearish",
    "conflict",
    "weak_bullish",
    "weak_bearish",
    "neutral",
]


@dataclass(frozen=True, slots=True)
class _Decision:
    bias: Bias
    confidence: Confidence
    confidence_reasons: tuple[str, ...]
    decision_reason: str


def build_gold_snapshot(
    gold: PriceSeries,
    macro: Mapping[str, PriceQuote] | None = None,
    *,
    weekly: PriceSeries | None = None,
    four_hour: PriceSeries | None = None,
    ta_params: TAParameters | None = None,
    params: SnapshotParameters | None = None,
    event_params: EventRiskParameters | None = None,
    calendar_events: Sequence[CalendarEvent] | None = None,
    news: NewsResult | None = None,
    news_params: NewsContextParameters | None = None,
    news_unavailable_reason: str | None = None,
    releases: ReleaseResult | None = None,
    surprise_params: SurpriseParameters | None = None,
    surprises_unavailable_reason: str | None = None,
    intraday: PriceSeries | None = None,
    reaction_params: ReactionParameters | None = None,
    reactions_unavailable_reason: str | None = None,
    generated_at: str | None = None,
) -> GoldSnapshot:
    """Build a deterministic Gold Snapshot from validated-or-validatable inputs."""

    resolved_params = params or SnapshotParameters()
    resolved_event_params = event_params or EventRiskParameters()
    resolved_news_params = news_params or NewsContextParameters()
    resolved_surprise_params = surprise_params or SurpriseParameters()
    resolved_reaction_params = reaction_params or ReactionParameters()
    reactions_requested = reaction_params is not None or intraday is not None
    resolved_generated_at = generated_at or utc_now()
    try:
        series = validate_series(gold)
        resolved_ta_params = ta_params or resolve_ta_parameters(series.interval)
        technical = analyze(series, resolved_ta_params)
    except (PriceError, TAError, ValueError) as exc:
        raise SnapshotError(str(exc)) from exc

    readings, warnings = _canonical_macro(macro or {})
    macro_readings = tuple(
        _macro_reading(key, readings[key]) for key in MACRO_KEYS if key in readings
    )
    missing_macro = tuple(key for key in REQUIRED_MACRO if key not in readings)
    try:
        event_risk = evaluate_calendar_risk(
            calendar_events,
            generated_at=resolved_generated_at,
            params=resolved_event_params,
        )
    except ValueError as exc:
        raise SnapshotError(str(exc)) from exc
    try:
        news_context = build_news_context(
            news,
            generated_at=resolved_generated_at,
            params=resolved_news_params,
            unavailable_reason=news_unavailable_reason,
        )
    except ValueError as exc:
        raise SnapshotError(str(exc)) from exc
    try:
        surprise_context = build_surprise_context(
            releases,
            generated_at=resolved_generated_at,
            params=resolved_surprise_params,
            unavailable_reason=surprises_unavailable_reason,
        )
    except ValueError as exc:
        raise SnapshotError(str(exc)) from exc
    if reactions_requested:
        try:
            surprise_context = attach_release_reactions(
                surprise_context,
                intraday,
                generated_at=resolved_generated_at,
                all_releases=releases.events if releases is not None else None,
                params=resolved_reaction_params,
                unavailable_reason=reactions_unavailable_reason,
            )
        except ValueError as exc:
            raise SnapshotError(str(exc)) from exc
    technical_direction, technical_reason = _technical_direction(
        technical, resolved_params
    )
    weekly_context = _timeframe_context(
        "weekly",
        weekly,
        technical.symbol,
        technical_direction,
        ta_params,
    )
    four_hour_context = _timeframe_context(
        "four_hour",
        four_hour,
        technical.symbol,
        technical_direction,
        ta_params,
    )
    context_warnings = tuple(
        context.note
        for context in (weekly_context, four_hour_context)
        if context is not None
        and (
            not context.available
            or (
                context.analysis is not None
                and not context.analysis.data_quality.full
            )
        )
    )
    missing = missing_macro + (
        ("ECONOMIC_CALENDAR",) if not event_risk.available else ()
    )
    quality = SnapshotQuality(
        gold=technical.data_quality,
        macro_complete=not missing_macro,
        warnings=(
            warnings
            + event_risk.warnings
            + context_warnings
            + news_context.warnings
            + surprise_context.warnings
        ),
        calendar_available=event_risk.available,
        news_available=news_context.available,
        surprises_available=surprise_context.available,
    )

    evidence, contradictions, macro_conflict = _evidence(
        technical, readings, resolved_params
    )
    if (
        four_hour_context is not None
        and four_hour_context.available
        and four_hour_context.alignment == "opposes"
    ):
        contradictions = _unique(
            contradictions + (four_hour_context.note,)
        )
    decision = _decide(
        technical,
        technical_direction,
        technical_reason,
        evidence,
        missing_macro,
        macro_conflict,
        event_risk,
        weekly_context,
    )
    sources = _sources(
        technical,
        macro_readings,
        event_risk,
        news_context,
        surprise_context,
        intraday,
    )
    explanation = _explanation(
        technical,
        evidence,
        contradictions,
        decision,
        missing_macro,
        event_risk,
        weekly_context,
        four_hour_context,
    )

    return GoldSnapshot(
        symbol=technical.symbol,
        interval=technical.interval,
        generated_at=resolved_generated_at,
        bias=decision.bias,
        confidence=decision.confidence,
        confidence_reasons=decision.confidence_reasons,
        decision_reason=decision.decision_reason,
        technical=technical,
        macro=macro_readings,
        evidence=evidence,
        contradictions=contradictions,
        missing=missing,
        quality=quality,
        sources=sources,
        explanation=explanation,
        rules_version=resolved_params.rules_version,
        event_risk=event_risk,
        weekly_context=weekly_context,
        four_hour_context=four_hour_context,
        news_context=news_context,
        surprise_context=surprise_context,
    )


def _canonical_macro(
    macro: Mapping[str, PriceQuote],
) -> tuple[dict[str, PriceQuote], tuple[str, ...]]:
    resolved: dict[str, PriceQuote] = {}
    warnings: list[str] = []
    for raw_key, quote in macro.items():
        try:
            key = normalize_macro(raw_key)
        except (TypeError, ValueError):
            warnings.append(f"Ignored unknown macro key {raw_key!r}.")
            continue
        if key not in MACRO_KEYS:
            warnings.append(f"Ignored unsupported macro key {key}.")
            continue
        try:
            resolved[key] = validate_macro_quote(quote)
        except PriceError as exc:
            warnings.append(f"Ignored invalid macro reading for {key}: {exc}")
    return resolved, tuple(warnings)


def _macro_reading(key: str, quote: PriceQuote) -> MacroReading:
    extra = quote.extra or {}
    previous_close = _number(extra.get("previous_close"))
    percent_change = _quote_percent_change(quote, previous_close)
    change_bps = (
        _quote_change_bps(quote) if key in ("US2Y", "US10Y") else None
    )
    return MacroReading(
        key=key,
        price=quote.price,
        change=quote.change,
        percent_change=percent_change,
        change_bps=change_bps,
        previous_close=previous_close,
        source=quote.source,
        fetched_at=quote.fetched_at,
        as_of=_text(extra.get("as_of")),
        instrument=_text(extra.get("instrument")) or quote.name,
        unit=_text(extra.get("unit")),
        tenor=_text(extra.get("tenor")),
    )


def _quote_percent_change(
    quote: PriceQuote, previous_close: float | None
) -> float | None:
    if quote.percent_change is not None:
        return quote.percent_change
    if (
        quote.change is not None
        and previous_close is not None
        and previous_close > 0
    ):
        return quote.change / previous_close * 100.0
    return None


def _evidence(
    technical: TechnicalAnalysis,
    readings: Mapping[str, PriceQuote],
    params: SnapshotParameters,
) -> tuple[tuple[Evidence, ...], tuple[str, ...], bool]:
    gold_direction = _direction(technical.change_pct, params.gold_move_pct)
    evidence = [
        _trend_evidence(technical),
        _momentum_evidence(technical),
        _structure_evidence(technical),
        _breakout_evidence(technical),
        _volatility_evidence(technical),
    ]
    contradictions = list(technical.contradictions)
    macro_conflict = False

    dxy = readings.get("DXY")
    dxy_evidence, dxy_contradiction = _dxy_evidence(
        dxy, gold_direction, params
    )
    evidence.append(dxy_evidence)
    if dxy_contradiction:
        contradictions.append(dxy_contradiction)
        macro_conflict = True

    us10y = readings.get("US10Y")
    us10y_evidence, us10y_contradiction = _yield_evidence(
        "US10Y", us10y, gold_direction, params
    )
    evidence.append(us10y_evidence)
    if us10y_contradiction:
        contradictions.append(us10y_contradiction)
        macro_conflict = True

    us2y = readings.get("US2Y")
    us2y_evidence, us2y_contradiction = _context_yield_evidence(
        "US2Y", us2y, gold_direction, params
    )
    evidence.append(us2y_evidence)
    if us2y_contradiction:
        contradictions.append(us2y_contradiction)

    return tuple(evidence), _unique(contradictions), macro_conflict


def _stance(value: str, bullish: str, bearish: str) -> EvidenceStance:
    if value == bullish:
        return "bullish"
    if value == bearish:
        return "bearish"
    return "neutral"


def _trend_evidence(technical: TechnicalAnalysis) -> Evidence:
    return Evidence(
        "trend",
        _stance(technical.trend, "bullish", "bearish"),
        f"Daily trend is {technical.trend} ({technical.trend_strength}).",
    )


def _momentum_evidence(technical: TechnicalAnalysis) -> Evidence:
    stance = _stance(technical.momentum, "bullish", "bearish")
    indicators = technical.indicators
    parts = [f"momentum is {technical.momentum}"]
    if indicators.rsi is not None:
        parts.append(f"RSI {indicators.rsi:.2f}")
    if indicators.roc_fast is not None:
        parts.append(f"ROC fast {indicators.roc_fast:+.2f}%")
    if indicators.roc_slow is not None:
        parts.append(f"ROC slow {indicators.roc_slow:+.2f}%")
    return Evidence("momentum", stance, "; ".join(parts) + ".")


def _structure_evidence(technical: TechnicalAnalysis) -> Evidence:
    return Evidence(
        "structure",
        _stance(
            technical.structure,
            "higher_highs_higher_lows",
            "lower_highs_lower_lows",
        ),
        f"Market structure is {technical.structure.replace('_', ' ')}.",
    )


def _breakout_evidence(technical: TechnicalAnalysis) -> Evidence:
    return Evidence(
        "breakout",
        _stance(technical.breakout, "breakout", "breakdown"),
        f"Breakout state is {technical.breakout}.",
    )


def _volatility_evidence(technical: TechnicalAnalysis) -> Evidence:
    indicators = technical.indicators
    detail = f"Volatility is {technical.volatility}"
    if indicators.atr_pct is not None:
        detail += f" (ATR {indicators.atr_pct:.2f}% of price"
        if indicators.atr_pct_percentile is not None:
            detail += f", percentile {indicators.atr_pct_percentile:.1f}"
        detail += ")"
    return Evidence("volatility", "neutral", detail + ".")


def _dxy_evidence(
    quote: PriceQuote | None,
    gold_direction: int,
    params: SnapshotParameters,
) -> tuple[Evidence, str | None]:
    if quote is None:
        return Evidence("dxy", "unavailable", "DXY proxy is unavailable."), None
    previous = _number((quote.extra or {}).get("previous_close"))
    percent_change = _quote_percent_change(quote, previous)
    if percent_change is None:
        return (
            Evidence("dxy", "neutral", "DXY change is unavailable."),
            None,
        )
    dxy_direction = _direction(percent_change, params.dxy_move_pct)
    detail = (
        f"DXY proxy {quote.price:.2f} ({percent_change:+.2f}% 1d); "
        f"threshold +/-{params.dxy_move_pct:.2f}%."
    )
    if dxy_direction == 0 or gold_direction == 0:
        return Evidence("dxy", "neutral", detail), None
    if gold_direction > 0 and dxy_direction < 0:
        return (
            Evidence(
                "dxy",
                "bullish",
                detail + " The dollar fell while gold rose.",
            ),
            None,
        )
    if gold_direction < 0 and dxy_direction > 0:
        return (
            Evidence(
                "dxy",
                "bearish",
                detail + " The dollar rose while gold fell.",
            ),
            None,
        )
    return (
        Evidence(
            "dxy",
            "neutral",
            detail + " Gold and the dollar moved in the same direction.",
        ),
        "Gold and DXY moved in the same direction; the usual inverse "
        "relationship was not confirmed.",
    )


def _yield_evidence(
    key: str,
    quote: PriceQuote | None,
    gold_direction: int,
    params: SnapshotParameters,
) -> tuple[Evidence, str | None]:
    if quote is None:
        return Evidence(key.lower(), "unavailable", f"{key} is unavailable."), None
    change_bps = _quote_change_bps(quote)
    if change_bps is None:
        return (
            Evidence(key.lower(), "neutral", f"{key} change is unavailable."),
            None,
        )
    yield_direction = _direction(change_bps, params.yield_move_bps)
    detail = (
        f"{key} {quote.price:.2f}% ({change_bps:+.1f} bps 1d); "
        f"threshold +/-{params.yield_move_bps:.1f} bps."
    )
    if yield_direction == 0 or gold_direction == 0:
        return Evidence(key.lower(), "neutral", detail), None
    if gold_direction > 0 and yield_direction < 0:
        return (
            Evidence(
                key.lower(),
                "bullish",
                detail + " Yields fell while gold rose.",
            ),
            None,
        )
    if gold_direction < 0 and yield_direction > 0:
        return (
            Evidence(
                key.lower(),
                "bearish",
                detail + " Yields rose while gold fell.",
            ),
            None,
        )
    return (
        Evidence(
            key.lower(),
            "neutral",
            detail + " Gold and yields moved in the same direction.",
        ),
        f"Gold and {key} moved in the same direction; the usual inverse "
        "relationship was not confirmed.",
    )


def _context_yield_evidence(
    key: str,
    quote: PriceQuote | None,
    gold_direction: int,
    params: SnapshotParameters,
) -> tuple[Evidence, str | None]:
    if quote is None:
        return (
            Evidence(key.lower(), "unavailable", f"{key} context is unavailable."),
            None,
        )
    change_bps = _quote_change_bps(quote)
    if change_bps is None:
        return (
            Evidence(
                key.lower(), "neutral", f"{key} context change is unavailable."
            ),
            None,
        )
    detail = (
        f"{key} {quote.price:.2f}% ({change_bps:+.1f} bps 1d); context only, "
        "not used in the v0 decision."
    )
    yield_direction = _direction(change_bps, params.yield_move_bps)
    if gold_direction != 0 and yield_direction != 0:
        if (gold_direction > 0) == (yield_direction > 0):
            return (
                Evidence(
                    key.lower(),
                    "neutral",
                    detail + " Gold and yields moved in the same direction.",
                ),
                f"Gold and {key} moved in the same direction; context only, "
                "not used in the v0 decision.",
            )
        return (
            Evidence(
                key.lower(),
                "neutral",
                detail + " The usual inverse relationship held.",
            ),
            None,
        )
    return Evidence(key.lower(), "neutral", detail), None


def _quote_change_bps(quote: PriceQuote) -> float | None:
    return quote.change * 100.0 if quote.change is not None else None


def _direction(value: float | None, threshold: float) -> int:
    if value is None:
        return 0
    if value >= threshold:
        return 1
    if value <= -threshold:
        return -1
    return 0


def _technical_direction(
    technical: TechnicalAnalysis, params: SnapshotParameters
) -> tuple[TechnicalDirection, str]:
    momentum = technical.momentum
    structure = technical.structure
    breakout = technical.breakout
    bullish_confirmations = sum(
        (
            momentum == "bullish",
            structure == "higher_highs_higher_lows",
            breakout == "breakout",
        )
    )
    bearish_confirmations = sum(
        (
            momentum == "bearish",
            structure == "lower_highs_lower_lows",
            breakout == "breakdown",
        )
    )
    strong = technical.trend_strength == "strong"

    if (
        technical.trend == "bullish"
        and strong
        and bullish_confirmations >= params.min_technical_confirmations
        and bearish_confirmations == 0
    ):
        return (
            "bullish",
            f"Strong bullish trend with {bullish_confirmations} independent "
            "technical confirmations.",
        )
    if (
        technical.trend == "bearish"
        and strong
        and bearish_confirmations >= params.min_technical_confirmations
        and bullish_confirmations == 0
    ):
        return (
            "bearish",
            f"Strong bearish trend with {bearish_confirmations} independent "
            "technical confirmations.",
        )
    if bullish_confirmations > 0 and bearish_confirmations > 0:
        return (
            "conflict",
            "Technical evidence is mixed: bullish and bearish confirmations "
            "are both present.",
        )
    if technical.trend == "bullish" and strong:
        return (
            "weak_bullish",
            "The trend is strongly bullish, but independent technical "
            "confirmation is insufficient.",
        )
    if technical.trend == "bearish" and strong:
        return (
            "weak_bearish",
            "The trend is strongly bearish, but independent technical "
            "confirmation is insufficient.",
        )
    return (
        "neutral",
        "Technical evidence is weak or neutral; no directional setup is "
        "confirmed.",
    )


def _timeframe_context(
    role: TimeframeRole,
    series: PriceSeries | None,
    symbol: str,
    daily_direction: TechnicalDirection,
    ta_params: TAParameters | None,
) -> TimeframeContext | None:
    if series is None:
        return None
    spec = _TIMEFRAME_SPECS[role]
    try:
        if normalize_symbol(series.symbol) != symbol:
            return _unavailable_context(
                spec,
                None,
                f"{spec.label} context uses a different symbol "
                f"({series.symbol}).",
            )
        if series.interval != spec.interval:
            return _unavailable_context(
                spec,
                None,
                f"{spec.label} context expected {spec.interval} bars but "
                f"received {series.interval}.",
            )
        params = (
            _context_ta_params(role, ta_params)
            if ta_params is not None
            else resolve_ta_parameters(spec.interval)
        )
        analysis = analyze(validate_series(series), params)
    except (PriceError, TAError, ValueError) as exc:
        return _unavailable_context(
            spec, None, f"{spec.label} context is unavailable: {exc}"
        )
    if not analysis.data_quality.usable:
        return _unavailable_context(
            spec,
            analysis,
            f"{spec.label} context is stale or insufficient for a reliable read.",
        )
    if spec.require_full and not analysis.data_quality.full:
        return _unavailable_context(
            spec,
            analysis,
            f"{spec.label} context has only {analysis.data_quality.bar_count} "
            f"of {analysis.data_quality.full_bars} bars.",
        )
    alignment = _timeframe_alignment(role, analysis, daily_direction)
    note = _timeframe_note(role, analysis, daily_direction, alignment)
    if not analysis.data_quality.full:
        note += (
            f" Only {analysis.data_quality.bar_count} of "
            f"{analysis.data_quality.full_bars} bars are available."
        )
    return TimeframeContext(
        role=role,
        interval=spec.interval,
        analysis=analysis,
        available=True,
        alignment=alignment,
        note=note,
    )


def _unavailable_context(
    spec: _TimeframeSpec,
    analysis: TechnicalAnalysis | None,
    note: str,
) -> TimeframeContext:
    return TimeframeContext(
        role=spec.role,
        interval=spec.interval,
        analysis=analysis,
        available=False,
        alignment="unavailable",
        note=note,
    )


def _context_ta_params(
    role: TimeframeRole, params: TAParameters
) -> TAParameters:
    if role == "four_hour":
        return replace(params, stale_after_bars=FOUR_HOUR_STALE_AFTER_BARS)
    return params


def _opposite(
    direction: Literal["bullish", "bearish"],
) -> Literal["bearish", "bullish"]:
    return "bearish" if direction == "bullish" else "bullish"


def _timeframe_alignment(
    role: TimeframeRole,
    analysis: TechnicalAnalysis,
    daily_direction: TechnicalDirection,
) -> TimeframeAlignment:
    if daily_direction not in ("bullish", "bearish"):
        return "neutral"
    opposite = _opposite(daily_direction)
    if role == "weekly":
        if analysis.trend_strength != "strong":
            return "neutral"
        if analysis.trend == daily_direction:
            return "confirms"
        if analysis.trend == opposite:
            return "opposes"
        return "neutral"
    if analysis.trend == opposite or analysis.momentum == opposite:
        return "opposes"
    if analysis.trend == daily_direction and analysis.momentum == daily_direction:
        return "confirms"
    return "neutral"


def _timeframe_note(
    role: TimeframeRole,
    analysis: TechnicalAnalysis,
    daily_direction: TechnicalDirection,
    alignment: TimeframeAlignment,
) -> str:
    if alignment == "confirms":
        if role == "weekly":
            return (
                f"Weekly trend is strongly {analysis.trend}, in line with the "
                f"daily {daily_direction} setup."
            )
        return (
            f"4H trend and momentum are {analysis.trend}, in line with the "
            f"daily {daily_direction} setup."
        )
    if alignment == "opposes":
        if role == "weekly":
            return (
                f"Weekly trend is strongly {analysis.trend}, against the daily "
                f"{daily_direction} setup."
            )
        opposite = _opposite(
            cast(Literal["bullish", "bearish"], daily_direction)
        )
        causes: list[str] = []
        if analysis.trend == opposite:
            causes.append("trend")
        if analysis.momentum == opposite:
            causes.append("momentum")
        cause = " and ".join(causes) or "context"
        return (
            f"4H {cause} is {opposite}, against the daily {daily_direction} "
            "setup (context only)."
        )
    if role == "weekly":
        return (
            f"Weekly trend is {analysis.trend} ({analysis.trend_strength}); it "
            "does not strongly confirm or oppose the daily setup."
        )
    return (
        f"4H trend is {analysis.trend} and momentum is {analysis.momentum}; "
        "no direct conflict with the daily setup."
    )


def _decide(
    technical: TechnicalAnalysis,
    technical_direction: TechnicalDirection,
    technical_reason: str,
    evidence: tuple[Evidence, ...],
    missing_macro: tuple[str, ...],
    macro_conflict: bool,
    event_risk: EventRisk,
    weekly_context: TimeframeContext | None,
) -> _Decision:
    if not technical.data_quality.usable:
        return _wait(
            "Gold data is not usable: "
            + ", ".join(technical.data_quality.flags or ("insufficient quality",))
            + "."
        )
    if not event_risk.available:
        return _wait(event_risk.summary)
    if event_risk.blackout:
        return _wait(event_risk.summary)
    if missing_macro:
        return _wait(
            "Required macro data is missing: " + ", ".join(missing_macro) + "."
        )
    if macro_conflict:
        return _wait(
            "A required macro input moved with Gold, which contradicts the "
            "usual inverse relationship."
        )
    if technical.volatility == "extreme":
        return _wait("Volatility is extreme; directional conviction is unsafe.")
    if (
        technical.regime == "high_volatility"
        and technical.trend_strength != "strong"
    ):
        return _wait(
            "Volatility is elevated without a strong trend; the market regime "
            "is chaotic."
        )

    if technical_direction == "conflict":
        return _wait(technical_reason)
    if technical_direction in ("weak_bullish", "weak_bearish"):
        return _wait(technical_reason)
    if technical_direction == "neutral":
        return _no_clear(technical_reason)
    if (
        weekly_context is not None
        and weekly_context.available
        and weekly_context.alignment == "opposes"
    ):
        return _wait(weekly_context.note)

    macro = {
        item.factor: item
        for item in evidence
        if item.factor in ("dxy", "us10y")
    }
    bullish_macro = [
        item for item in macro.values() if item.stance == "bullish"
    ]
    bearish_macro = [
        item for item in macro.values() if item.stance == "bearish"
    ]

    if technical_direction == "bullish":
        if bearish_macro:
            return _wait(
                "DXY or US10Y contradicts the bullish technical setup."
            )
        if not bullish_macro:
            return _wait(
                "The bullish technical setup lacks DXY or US10Y confirmation."
            )
        return _directional(
            "buy_bias",
            technical,
            bullish_macro,
            technical_reason,
            event_risk,
            weekly_context,
        )
    if bearish_macro and not bullish_macro:
        return _directional(
            "sell_bias",
            technical,
            bearish_macro,
            technical_reason,
            event_risk,
            weekly_context,
        )
    if bullish_macro:
        return _wait("DXY or US10Y contradicts the bearish technical setup.")
    return _wait(
        "The bearish technical setup lacks DXY or US10Y confirmation."
    )


def _directional(
    bias: Bias,
    technical: TechnicalAnalysis,
    macro_confirmations: list[Evidence],
    technical_reason: str,
    event_risk: EventRisk,
    weekly_context: TimeframeContext | None,
) -> _Decision:
    desired = "bullish" if bias == "buy_bias" else "bearish"
    reasons: list[str] = []
    if len(macro_confirmations) < 2:
        reasons.append("Only one macro factor confirms the setup.")
    if not technical.data_quality.full:
        reasons.append("Less than the full 250-bar history is available.")
    if technical.anomalies:
        reasons.append("Market anomalies are present.")
    if technical.contradictions:
        reasons.append("Technical risk flags are present.")
    if technical.volatility == "high":
        reasons.append("Volatility is high.")
    if event_risk.level == "elevated":
        reasons.append("A high-impact USD event is scheduled within the risk window.")

    if not reasons:
        confidence: Confidence = "high"
        confidence_reasons = (
            "Both DXY and US10Y confirm; full history; no technical risk flags.",
        )
    elif len(reasons) <= 2:
        confidence = "medium"
        confidence_reasons = tuple(reasons)
    else:
        confidence = "low"
        confidence_reasons = tuple(reasons)

    if weekly_context is None or not weekly_context.available:
        if confidence == "high":
            confidence = "medium"
        confidence_reasons = confidence_reasons + (
            "Weekly context is unavailable or incomplete.",
        )

    confirmation_text = ", ".join(item.factor.upper() for item in macro_confirmations)
    return _Decision(
        bias=bias,
        confidence=confidence,
        confidence_reasons=confidence_reasons,
        decision_reason=(
            f"{technical_reason} {confirmation_text} confirms the {desired} "
            "gold direction; no macro contradiction is present."
        ),
    )


def _wait(reason: str) -> _Decision:
    return _Decision(
        bias="wait",
        confidence="low",
        confidence_reasons=(reason,),
        decision_reason=reason,
    )


def _no_clear(reason: str) -> _Decision:
    return _Decision(
        bias="no_clear_direction",
        confidence="low",
        confidence_reasons=(reason,),
        decision_reason=reason,
    )


def _explanation(
    technical: TechnicalAnalysis,
    evidence: tuple[Evidence, ...],
    contradictions: tuple[str, ...],
    decision: _Decision,
    missing_macro: tuple[str, ...],
    event_risk: EventRisk,
    weekly_context: TimeframeContext | None,
    four_hour_context: TimeframeContext | None,
) -> Explanation:
    change = (
        f"{technical.change_pct:+.2f}%"
        if technical.change_pct is not None
        else "unavailable"
    )
    context_parts: list[str] = []
    if weekly_context is not None:
        context_parts.append(f"weekly context {weekly_context.alignment}")
    if four_hour_context is not None:
        context_parts.append(f"4H context {four_hour_context.alignment}")
    context_text = (
        " " + "; ".join(context_parts) + "." if context_parts else ""
    )
    happened = (
        f"Gold closed at {technical.close:.2f} ({change} on the day) with a "
        f"{technical.trend} trend ({technical.trend_strength}) and "
        f"{technical.regime} regime.{context_text}"
    )
    why = (
        f"Calendar risk: {event_risk.summary} News is headline context only, "
        "not scored or used in the decision; FedWatch and geopolitics are not "
        "assessed."
    )
    matters = (
        f"{BIAS_LABELS[decision.bias]} with {decision.confidence} confidence. "
        f"{decision.decision_reason}"
    )

    if decision.bias == "buy_bias":
        supports = [
            item.detail for item in evidence if item.stance == "bullish"
        ]
    elif decision.bias == "sell_bias":
        supports = [
            item.detail for item in evidence if item.stance == "bearish"
        ]
    else:
        supports = [decision.decision_reason]
        supports.extend(
            item.detail for item in evidence if item.stance == "neutral"
        )
    if missing_macro:
        supports.append(
            "Missing required macro data: " + ", ".join(missing_macro) + "."
        )
    if not event_risk.available:
        supports.append(
            "Economic calendar is unavailable; directional bias is disabled."
        )

    opposing_stance = (
        "bearish"
        if decision.bias == "buy_bias"
        else "bullish"
        if decision.bias == "sell_bias"
        else None
    )
    contradicts = list(contradictions)
    if opposing_stance is not None:
        contradicts.extend(
            item.detail
            for item in evidence
            if item.stance == opposing_stance
        )
    else:
        contradicts.extend(
            item.detail
            for item in evidence
            if item.stance in ("bullish", "bearish")
        )

    levels = _level_guidance(technical, decision.bias)
    could_change = list(levels)
    could_change.append(
        "A reversal in DXY or US2Y/US10Y against the current gold move."
    )
    could_change.append(
        "A data refresh that changes trend, volatility or macro alignment."
    )
    could_change.append(
        "A scheduled high-impact event, a calendar revision, or a release surprise."
    )
    could_change.append(
        "A change in weekly trend or a conflicting 4H trend/momentum."
    )

    watch_next = [event_risk.summary]
    if (
        technical.indicators.support is not None
        or technical.indicators.resistance is not None
    ):
        watch_next.append(
            "Gold support "
            f"{_level(technical.indicators.support)} / resistance "
            f"{_level(technical.indicators.resistance)}."
        )
    watch_next.append("DXY direction and US2Y/US10Y yield changes.")
    watch_next.append("Weekly trend and 4H trend/momentum alignment.")
    watch_next.append(
        "Economic-calendar releases and revisions; monitor headlines as "
        "context only."
    )

    return Explanation(
        happened=happened,
        why=why,
        matters=matters,
        supports=_unique(supports),
        contradicts=_unique(contradicts),
        could_change=_unique(could_change),
        watch_next=tuple(watch_next),
        limitations=LIMITATIONS,
    )


def _level_guidance(technical: TechnicalAnalysis, bias: Bias) -> tuple[str, ...]:
    support = technical.indicators.support
    resistance = technical.indicators.resistance
    items: list[str] = []
    if bias == "buy_bias":
        if support is not None:
            items.append(
                f"A close below support {support:.2f} would weaken the "
                "bullish case."
            )
        if resistance is not None:
            items.append(
                f"A confirmed break above resistance {resistance:.2f} would "
                "strengthen the bullish case."
            )
    elif bias == "sell_bias":
        if resistance is not None:
            items.append(
                f"A close above resistance {resistance:.2f} would weaken the "
                "bearish case."
            )
        if support is not None:
            items.append(
                f"A confirmed break below support {support:.2f} would "
                "strengthen the bearish case."
            )
    else:
        if support is not None and resistance is not None:
            items.append(
                f"A confirmed break above resistance {resistance:.2f} or "
                f"below support {support:.2f}, with macro alignment, would "
                "change the assessment."
            )
        elif support is not None:
            items.append(
                f"A confirmed break below support {support:.2f} would change "
                "the assessment."
            )
        elif resistance is not None:
            items.append(
                f"A confirmed break above resistance {resistance:.2f} would "
                "change the assessment."
            )
    return tuple(items)


def _level(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:.2f}"


def _sources(
    technical: TechnicalAnalysis,
    macro: Sequence[MacroReading],
    event_risk: EventRisk,
    news: NewsContext,
    surprises: SurpriseContext,
    intraday: PriceSeries | None = None,
) -> tuple[str, ...]:
    values = [technical.source]
    if intraday is not None:
        values.append(intraday.source)
    values.extend(item.source for item in macro if item.source)
    values.extend(
        event.source for event in event_risk.events if event.source
    )
    values.extend(item.source for item in news.items if item.source)
    if news.provider:
        values.append(news.provider)
    values.extend(
        item.event.source
        for item in surprises.events
        if item.event.source
    )
    if surprises.provider:
        values.append(surprises.provider)
    return _unique(values)


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _unique(values: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value)
        if text in seen:
            continue
        seen.add(text)
        result.append(text)
    return tuple(result)


__all__ = ["build_gold_snapshot"]

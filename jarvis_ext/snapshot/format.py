"""Human-readable rendering for the Gold Snapshot."""

from __future__ import annotations

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.news import NewsItem
from jarvis_ext.snapshot.types import (
    BIAS_LABELS,
    GoldSnapshot,
    MacroReading,
    TimeframeContext,
)


def render_text(snapshot: GoldSnapshot) -> str:
    """Render a deterministic console briefing."""

    technical = snapshot.technical
    lines = [
        f"Gold Snapshot - {snapshot.symbol} ({snapshot.interval})",
        f"Generated: {snapshot.generated_at}",
        f"Bias: {BIAS_LABELS[snapshot.bias]}",
        f"Confidence: {snapshot.confidence.upper()}",
        f"Reason: {snapshot.decision_reason}",
        "",
        "Gold",
        f"  Close: {technical.close:.2f} "
        f"(change {_pct(technical.change_pct)})",
        f"  As of: {technical.as_of or 'unknown'}",
        f"  Trend: {technical.trend} ({technical.trend_strength})",
        f"  Momentum: {technical.momentum}",
        f"  Structure: {technical.structure}",
        f"  Breakout: {technical.breakout}",
        f"  Volatility: {technical.volatility}",
        f"  Regime: {technical.regime}",
        f"  Support: {_level(technical.indicators.support)}",
        f"  Resistance: {_level(technical.indicators.resistance)}",
        "",
        "Macro",
    ]
    if snapshot.macro:
        for reading in snapshot.macro:
            lines.append(_macro_line(reading))
    else:
        lines.append("  No macro readings available.")

    lines.extend(["", "Event risk"])
    event_risk = snapshot.event_risk
    if event_risk is None:
        lines.append("  Economic calendar unavailable.")
    else:
        lines.append(f"  Level: {event_risk.level.upper()}")
        lines.append(f"  {event_risk.summary}")
        for event in event_risk.events:
            lines.append(_event_line(event))

    lines.extend(["", "Timeframe context"])
    for label, context in (
        ("Weekly", snapshot.weekly_context),
        ("4H", snapshot.four_hour_context),
    ):
        lines.append(f"  {label}: {_context_line(context)}")

    lines.extend(["", "News context"])
    news = snapshot.news_context
    if news is None:
        lines.append("  Not provided.")
    else:
        lines.append(f"  Available: {'yes' if news.available else 'no'}")
        lines.append(f"  {news.summary}")
        if news.categories:
            lines.append(f"  Categories: {', '.join(news.categories)}")
        for item in news.items[:5]:
            lines.append(_news_line(item))

    lines.extend(
        [
            "",
            "What happened",
            f"  {snapshot.explanation.happened}",
            "",
            "Why",
            f"  {snapshot.explanation.why}",
            "",
            "What matters",
            f"  {snapshot.explanation.matters}",
            "",
            "Supporting evidence",
        ]
    )
    lines.extend(_bullets(snapshot.explanation.supports))
    lines.append("")
    lines.append("Contradicting evidence")
    lines.extend(_bullets(snapshot.explanation.contradicts))
    lines.append("")
    lines.append("What could change")
    lines.extend(_bullets(snapshot.explanation.could_change))
    lines.append("")
    lines.append("Watch next")
    lines.extend(_bullets(snapshot.explanation.watch_next))
    lines.append("")
    lines.append("Missing")
    if snapshot.missing:
        lines.append("  " + ", ".join(snapshot.missing))
    else:
        lines.append("  None of the required inputs.")
    if snapshot.quality.warnings:
        lines.append("  Warnings:")
        lines.extend(f"    - {item}" for item in snapshot.quality.warnings)
    lines.append("")
    lines.append("Sources")
    lines.append("  " + (", ".join(snapshot.sources) or "unknown"))
    lines.append("")
    lines.append("Limitations")
    lines.extend(_bullets(snapshot.explanation.limitations))
    lines.append("")
    lines.append(snapshot.disclaimer)
    return "\n".join(lines) + "\n"


def _macro_line(reading: MacroReading) -> str:
    source = reading.source or "unknown"
    as_of = reading.as_of or "unknown"
    if reading.key in ("US2Y", "US10Y"):
        value = f"{reading.price:.2f}%"
        change = _bps(reading.change_bps)
    else:
        value = f"{reading.price:.2f}"
        change = _pct(reading.percent_change)
    return f"  {reading.key}: {value} ({change}) source={source} as_of={as_of}"


def _context_line(context: TimeframeContext | None) -> str:
    if context is None:
        return "not provided"
    availability = "available" if context.available else "unavailable"
    return f"{context.alignment} ({availability}); {context.note}"


def _news_line(item: NewsItem) -> str:
    return (
        f"  - [{item.source}] {item.title} "
        f"({item.published_at})"
    )


def _event_line(event: CalendarEvent) -> str:
    when = event.scheduled_at or "time unconfirmed"
    actual = f", actual={event.actual}" if event.actual else ""
    return (
        f"  - {event.currency} {event.impact}: {event.title} at {when}"
        f"{actual} source={event.source or 'unknown'}"
    )


def _pct(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:+.2f}%"


def _bps(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:+.1f} bps"


def _level(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:.2f}"


def _bullets(items: tuple[str, ...]) -> list[str]:
    if not items:
        return ["  - none"]
    return [f"  - {item}" for item in items]


__all__ = ["render_text"]

"""Human-readable rendering for the Gold Snapshot."""

from __future__ import annotations

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.news import NewsItem
from jarvis_ext.snapshot.types import (
    BIAS_LABELS,
    GoldSnapshot,
    MacroReading,
    NewsCategoryCoverage,
    ReleaseReaction,
    ReleaseSurprise,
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

    lines.extend(["", "Release surprises"])
    surprises = snapshot.surprise_context
    if surprises is None:
        lines.append("  Not provided.")
    else:
        lines.append(f"  Available: {'yes' if surprises.available else 'no'}")
        lines.append(f"  {surprises.summary}")
        if surprises.provider:
            lines.append(
                f"  Source: {surprises.provider} "
                "(third-party; not official consensus)."
            )
        for item in surprises.events:
            lines.append(_surprise_line(item))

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
        if news.category_coverage:
            lines.append(
                "  Coverage: "
                + "; ".join(
                    _coverage_line(item)
                    for item in news.category_coverage
                )
            )
        for item in news.items:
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


def _coverage_line(item: NewsCategoryCoverage) -> str:
    official = " (official)" if item.official_source else ""
    return (
        f"{item.category} {item.source_count} src/"
        f"{item.headline_count} headline(s){official}"
    )


def _news_line(item: NewsItem) -> str:
    sources = "; ".join(item.source_names)
    return (
        f"  - [{sources}] {item.title} "
        f"({item.published_at})"
    )


def _surprise_line(item: ReleaseSurprise) -> str:
    event = item.event
    hint = _unit_hint(event.unit, event.multiplier)
    actual = f"{event.actual:g}{hint}"
    forecast = (
        f"{event.forecast:g}{hint}" if event.forecast is not None else "n/a"
    )
    detail = (
        f"  - {event.scheduled_at} {event.currency} {event.impact}: "
        f"{event.title}: actual {actual} vs forecast {forecast} "
        f"({item.direction.replace('_', ' ')}"
    )
    if item.difference is not None:
        detail += f", {item.difference:+g}"
        if item.difference_pct is not None:
            detail += f" / {item.difference_pct:+.2f}%"
    detail += ")"
    if item.previous_change is not None:
        detail += f"; change vs previous {item.previous_change:+g}{hint}"
    if (
        item.previous_revised is not None
        and item.previous_revised != item.previous_change
    ):
        detail += (
            f"; revised change vs previous {item.previous_revised:+g}{hint}"
        )
    detail += "; context only"
    if item.note:
        detail += f". {item.note}"
    if item.reaction is not None:
        detail += ". " + _reaction_line(item.reaction)
    return detail


def _reaction_line(reaction: ReleaseReaction) -> str:
    if reaction.status == "unavailable":
        text = "Post-release move unavailable"
        if reaction.note:
            text += f": {reaction.note}"
        return text
    parts: list[str] = []
    for point in reaction.points:
        label = _window_label(point.window_minutes)
        if point.status == "complete" and point.move_pct is not None:
            value = f"{point.move_pct:+.2f}%"
            if point.overlap:
                value += " (overlap)"
            parts.append(f"{label} {value}")
        elif point.status == "pending":
            parts.append(f"{label} pending")
        else:
            parts.append(f"{label} unavailable")
    text = "Post-release move " + ", ".join(parts)
    if reaction.status == "partial":
        text += " (partial)"
    if reaction.note and not any(point.overlap for point in reaction.points):
        text += f"; {reaction.note}"
    return text


def _window_label(minutes: int) -> str:
    if minutes % 60 == 0:
        return f"{minutes // 60}h"
    return f"{minutes}m"


def _unit_hint(unit: str | None, multiplier: str | None) -> str:
    parts = [
        value
        for value in (unit, multiplier)
        if value and value.lower() != "none"
    ]
    return f" [{', '.join(parts)}]" if parts else ""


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

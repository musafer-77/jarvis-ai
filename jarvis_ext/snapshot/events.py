"""Deterministic economic-calendar event risk."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Sequence

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.snapshot.types import EventRisk, EventRiskParameters


def evaluate_calendar_risk(
    events: Sequence[CalendarEvent] | None,
    *,
    generated_at: str,
    params: EventRiskParameters | None = None,
) -> EventRisk:
    """Evaluate scheduled high-impact USD event risk without predicting outcomes."""

    resolved = params or EventRiskParameters()
    if events is None:
        return EventRisk(
            available=False,
            level="unknown",
            blackout=False,
            window_hours=resolved.window_hours,
            summary=(
                "Economic calendar is unavailable; directional bias is disabled."
            ),
            warnings=("Economic calendar data is unavailable.",),
        )

    now = _parse_generated_at(generated_at)
    high_usd = [
        event
        for event in events
        if event.currency == "USD" and event.impact == "high"
    ]
    confirmed = [
        event
        for event in high_usd
        if event.time_confirmed and not event.actual
    ]
    blackout_hits = [
        (event, delta)
        for event, delta in _deltas(confirmed, now)
        if -resolved.blackout_minutes <= delta <= resolved.blackout_minutes
    ]
    future_hits = [
        (event, delta)
        for event, delta in _deltas(confirmed, now)
        if 0 <= delta <= resolved.window_hours * 60
    ]
    unknown_time = [
        event
        for event in high_usd
        if not event.time_confirmed
        and not event.actual
        and _date_in_window(event, now, resolved.window_hours)
    ]
    recent = [
        event
        for event, delta in _deltas(high_usd, now)
        if -resolved.lookback_hours * 60 <= delta < 0 and event.actual
    ]

    warnings: list[str] = []
    for event in unknown_time:
        warnings.append(
            f"High-impact USD event time is unconfirmed: {event.title}."
        )
    for event, delta in _deltas(high_usd, now):
        if event.actual and delta >= 0:
            warnings.append(
                f"Event shows an actual value while still scheduled: {event.title}."
            )

    if blackout_hits:
        event = min(blackout_hits, key=lambda item: abs(item[1]))[0]
        level = "imminent"
        blackout = True
        summary = (
            f"High-impact USD event within {resolved.blackout_minutes} minutes: "
            f"{_label(event)}."
        )
    elif future_hits or unknown_time:
        level = "elevated"
        blackout = False
        summary = _elevated_summary(
            future_hits, unknown_time, resolved.window_hours
        )
    else:
        level = "low"
        blackout = False
        summary = f"No high-impact USD events within {resolved.window_hours}h."

    if recent:
        summary += " Recent release: " + _label(recent[-1]) + "."

    return EventRisk(
        available=True,
        level=level,
        blackout=blackout,
        window_hours=resolved.window_hours,
        summary=summary,
        events=tuple(events),
        warnings=tuple(_unique(warnings)),
    )


def _deltas(
    events: Sequence[CalendarEvent], now: datetime
) -> list[tuple[CalendarEvent, float]]:
    result: list[tuple[CalendarEvent, float]] = []
    for event in events:
        if event.scheduled_at is None:
            continue
        moment = _parse_generated_at(event.scheduled_at)
        result.append((event, (moment - now).total_seconds() / 60.0))
    return result


def _elevated_summary(
    future_hits: list[tuple[CalendarEvent, float]],
    unknown_time: list[CalendarEvent],
    window_hours: int,
) -> str:
    if future_hits:
        event = min(future_hits, key=lambda item: item[1])[0]
        return (
            f"High-impact USD event within {window_hours}h: {_label(event)}."
        )
    event = unknown_time[0]
    return (
        f"High-impact USD event has an unconfirmed time within the "
        f"{window_hours}h window: {_label(event)}."
    )


def _date_in_window(
    event: CalendarEvent, now: datetime, window_hours: int
) -> bool:
    if event.scheduled_date is None:
        return True
    try:
        day = datetime.fromisoformat(event.scheduled_date).date()
    except ValueError:
        return False
    end = (now + timedelta(hours=window_hours)).date()
    return now.date() <= day <= end


def _label(event: CalendarEvent) -> str:
    if event.scheduled_at is None:
        if event.scheduled_date is not None:
            return f"{event.title} on {event.scheduled_date} (time unconfirmed)"
        return f"{event.title} (time unconfirmed)"
    return f"{event.title} at {event.scheduled_at}"


def _parse_generated_at(value: str) -> datetime:
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        raise ValueError("generated_at must be an ISO timestamp.")
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError("generated_at must be an ISO timestamp.") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _unique(values: Sequence[str]) -> tuple[str, ...]:
    result: list[str] = []
    for value in values:
        if value not in result:
            result.append(value)
    return tuple(result)


__all__ = ["evaluate_calendar_risk"]

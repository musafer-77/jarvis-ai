"""Deterministic economic-release surprise context for the Gold Snapshot."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from jarvis_ext.data.releases import ReleaseEvent, ReleaseResult
from jarvis_ext.snapshot.types import (
    ReleaseSurprise,
    SurpriseContext,
    SurpriseDirection,
    SurpriseParameters,
)

_EPSILON = 1e-9


def build_surprise_context(
    releases: ReleaseResult | None,
    *,
    generated_at: str,
    params: SurpriseParameters | None = None,
    unavailable_reason: str | None = None,
) -> SurpriseContext:
    """Build a deterministic, context-only actual-versus-forecast summary."""

    resolved = params or SurpriseParameters()
    if releases is None:
        warnings = (unavailable_reason,) if unavailable_reason else ()
        return SurpriseContext(
            available=False,
            events=(),
            summary=(
                "Release surprises unavailable."
                if unavailable_reason
                else "Release surprises not requested."
            ),
            lookback_hours=resolved.lookback_hours,
            provider=None,
            warnings=warnings,
        )
    now = _parse_datetime(generated_at)
    start = now - timedelta(hours=resolved.lookback_hours)
    surprises: list[ReleaseSurprise] = []
    for event in releases.events:
        scheduled = _parse_datetime(event.scheduled_at)
        if scheduled < start or scheduled > now:
            continue
        surprises.append(_surprise(event))
    surprises.sort(
        key=lambda item: (
            _parse_datetime(item.event.scheduled_at),
            abs(item.difference) if item.difference is not None else 0.0,
            item.event.title.lower(),
            item.event.event_id,
        ),
        reverse=True,
    )
    selected = tuple(surprises[: resolved.max_events])
    counts = {
        "above": sum(item.direction == "above" for item in selected),
        "below": sum(item.direction == "below" for item in selected),
        "in_line": sum(item.direction == "in_line" for item in selected),
        "unknown": sum(item.direction == "unknown" for item in selected),
    }
    if selected:
        summary = (
            f"{len(selected)} high-impact USD release(s) with actuals in the "
            f"last {resolved.lookback_hours}h; above={counts['above']}, "
            f"below={counts['below']}, in_line={counts['in_line']}, "
            f"unknown={counts['unknown']}."
        )
    else:
        summary = (
            f"No high-impact USD releases with actuals in the last "
            f"{resolved.lookback_hours}h."
        )
    return SurpriseContext(
        available=True,
        events=selected,
        summary=summary,
        lookback_hours=resolved.lookback_hours,
        provider=releases.provider,
        warnings=releases.warnings,
    )


def _surprise(event: ReleaseEvent) -> ReleaseSurprise:
    direction: SurpriseDirection
    difference: float | None
    difference_pct: float | None
    precision = event.digits if event.digits is not None else 6
    notes: list[str] = []
    if event.forecast is None:
        direction = "unknown"
        difference = None
        difference_pct = None
        notes.append("Forecast was unavailable.")
    else:
        raw_difference = event.actual - event.forecast
        difference = round(raw_difference, precision)
        if abs(raw_difference) <= _EPSILON:
            direction = "in_line"
            difference = 0.0
            difference_pct = 0.0
        elif raw_difference > 0:
            direction = "above"
        else:
            direction = "below"
        if direction != "in_line":
            if abs(difference) <= _EPSILON:
                difference = round(raw_difference, 6)
            difference_pct = (
                round(
                    raw_difference / abs(event.forecast) * 100.0,
                    4,
                )
                if abs(event.forecast) > _EPSILON
                else None
            )
    previous_change = (
        round(event.actual - event.previous, precision)
        if event.previous is not None
        else None
    )
    previous_revised = (
        round(event.actual - event.revised_previous, precision)
        if event.revised_previous is not None
        else None
    )
    if (
        event.revised_previous is not None
        and event.previous is not None
        and not math.isclose(
            event.revised_previous, event.previous, abs_tol=_EPSILON
        )
    ):
        notes.append(
            f"Previous was revised to {event.revised_previous:g}."
        )
    return ReleaseSurprise(
        event=event,
        direction=direction,
        difference=difference,
        difference_pct=difference_pct,
        previous_change=previous_change,
        previous_revised=previous_revised,
        note=" ".join(notes) if notes else None,
    )


def _parse_datetime(value: str) -> datetime:
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        raise ValueError("release surprise timestamp must be an ISO timestamp.")
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError(
            "release surprise timestamp must be an ISO timestamp."
        ) from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


__all__ = ["build_surprise_context"]

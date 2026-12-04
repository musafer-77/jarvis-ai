"""Deterministic post-release moves for the Gold Snapshot."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Sequence

from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceProvider,
    PriceSeries,
    validate_series,
)
from jarvis_ext.data.releases import ReleaseEvent
from jarvis_ext.snapshot.types import (
    REACTION_BAR_MINUTES,
    REACTION_INTERVAL,
    ReactionParameters,
    ReactionPoint,
    ReactionStatus,
    ReleaseReaction,
    ReleaseSurprise,
    SurpriseContext,
)


def load_reaction_series(
    provider: PriceProvider,
    symbol: str,
    params: ReactionParameters,
) -> tuple[PriceSeries | None, str | None]:
    """Fetch the optional intraday series, degrading to a warning."""

    try:
        return (
            validate_series(
                provider.time_series(
                    symbol,
                    interval=REACTION_INTERVAL,
                    outputsize=params.outputsize,
                )
            ),
            None,
        )
    except (PriceError, ValueError) as exc:
        return None, f"Post-release moves unavailable: {exc}"
    except Exception as exc:
        return None, (
            f"Post-release moves unavailable ({type(exc).__name__})."
        )


def attach_release_reactions(
    context: SurpriseContext,
    intraday: PriceSeries | None,
    *,
    generated_at: str,
    all_releases: Sequence[ReleaseEvent] | None = None,
    params: ReactionParameters | None = None,
    unavailable_reason: str | None = None,
) -> SurpriseContext:
    """Attach observed post-release moves without changing decisions."""

    if not context.events:
        return context
    resolved = params or ReactionParameters()
    if intraday is None:
        reason = (
            unavailable_reason
            or "15-minute price series was not available."
        )
        return _unavailable_context(context, resolved, reason)
    if intraday.interval != REACTION_INTERVAL:
        reason = (
            f"Intraday series interval was {intraday.interval}, "
            f"expected {REACTION_INTERVAL}."
        )
        return _unavailable_context(context, resolved, reason)
    now = _parse_utc(generated_at)
    bars = _sorted_bars(intraday)
    if not bars:
        return _unavailable_context(
            context,
            resolved,
            "15-minute price series contained no usable bars.",
        )
    events = tuple(all_releases) if all_releases is not None else tuple(
        item.event for item in context.events
    )
    updated: list[ReleaseSurprise] = []
    unavailable_count = 0
    for item in context.events:
        reaction = _reaction_for(
            item.event,
            bars,
            now=now,
            all_releases=events,
            params=resolved,
        )
        if reaction.status == "unavailable":
            unavailable_count += 1
        updated.append(replace(item, reaction=reaction))
    warnings = list(context.warnings)
    if unavailable_count:
        warning = (
            f"Post-release moves unavailable for {unavailable_count} "
            "release(s)."
        )
        if warning not in warnings:
            warnings.append(warning)
    return replace(
        context,
        events=tuple(updated),
        warnings=tuple(warnings),
    )


def _unavailable_context(
    context: SurpriseContext,
    params: ReactionParameters,
    reason: str,
) -> SurpriseContext:
    events = tuple(
        replace(
            item,
            reaction=_unavailable_reaction(reason, params),
        )
        for item in context.events
    )
    warnings = list(context.warnings)
    if reason not in warnings:
        warnings.append(reason)
    return replace(context, events=events, warnings=tuple(warnings))


def _unavailable_reaction(
    reason: str,
    params: ReactionParameters,
) -> ReleaseReaction:
    points = tuple(
        ReactionPoint(
            window_minutes=window,
            status="unavailable",
            note=reason,
        )
        for window in params.windows_minutes
    )
    return ReleaseReaction(
        status="unavailable",
        baseline_at=None,
        baseline_price=None,
        points=points,
        note=reason,
    )


def _reaction_for(
    event: ReleaseEvent,
    bars: tuple[tuple[datetime, PriceBar], ...],
    *,
    now: datetime,
    all_releases: Sequence[ReleaseEvent],
    params: ReactionParameters,
) -> ReleaseReaction:
    release = _parse_utc(event.scheduled_at)
    baseline = _baseline_bar(bars, release, params)
    if baseline is None:
        return _unavailable_reaction(
            "No recent completed 15-minute bar before the release.",
            params,
        )
    baseline_at, _baseline_end, baseline_bar = baseline
    points: list[ReactionPoint] = []
    for window in params.windows_minutes:
        target = release + timedelta(minutes=window)
        overlap = _has_overlap(
            event,
            release,
            target,
            all_releases,
        )
        if now < target:
            points.append(
                ReactionPoint(
                    window_minutes=window,
                    status="pending",
                    overlap=overlap,
                    note=_join_notes(
                        overlap,
                        "Window has not elapsed.",
                    ),
                )
            )
            continue
        endpoint_status, endpoint = _endpoint_bar(
            bars,
            release,
            target,
            now,
            params,
        )
        if endpoint_status == "pending":
            points.append(
                ReactionPoint(
                    window_minutes=window,
                    status="pending",
                    overlap=overlap,
                    note=_join_notes(
                        overlap,
                        "Window reached; waiting for a completed bar.",
                    ),
                )
            )
            continue
        if endpoint is None:
            points.append(
                ReactionPoint(
                    window_minutes=window,
                    status="unavailable",
                    overlap=overlap,
                    note=_join_notes(
                        overlap,
                        "No recent completed 15-minute bar at the window "
                        "endpoint.",
                    ),
                )
            )
            continue
        observed_at, observed_bar = endpoint
        move = (
            (observed_bar.close - baseline_bar.close)
            / baseline_bar.close
            * 100.0
        )
        points.append(
            ReactionPoint(
                window_minutes=window,
                status="complete",
                observed_at=_iso(observed_at),
                move_pct=round(move, 4),
                overlap=overlap,
                note=(
                    "Another high-impact USD release occurred in this window."
                    if overlap
                    else None
                ),
            )
        )
    status = _status(points)
    return ReleaseReaction(
        status=status,
        baseline_at=_iso(baseline_at),
        baseline_price=baseline_bar.close,
        points=tuple(points),
        note=(
            "Overlaps with another high-impact USD release."
            if any(point.overlap for point in points)
            else None
        ),
    )


def _baseline_bar(
    bars: tuple[tuple[datetime, PriceBar], ...],
    release: datetime,
    params: ReactionParameters,
) -> tuple[datetime, datetime, PriceBar] | None:
    interval = timedelta(minutes=REACTION_BAR_MINUTES)
    candidate = None
    for start, bar in bars:
        end = start + interval
        if end <= release:
            candidate = (start, end, bar)
        else:
            break
    if candidate is None:
        return None
    start, end, bar = candidate
    if release - end > timedelta(minutes=params.max_baseline_gap_minutes):
        return None
    return start, end, bar


def _endpoint_bar(
    bars: tuple[tuple[datetime, PriceBar], ...],
    release: datetime,
    target: datetime,
    now: datetime,
    params: ReactionParameters,
) -> tuple[str, tuple[datetime, PriceBar] | None]:
    interval = timedelta(minutes=REACTION_BAR_MINUTES)
    for start, bar in bars:
        if start < release:
            continue
        end = start + interval
        if end < target:
            continue
        if end - target > timedelta(
            minutes=params.max_endpoint_gap_minutes
        ):
            return "unavailable", None
        if end > now:
            return "pending", None
        return "complete", (start, bar)
    return "unavailable", None


def _has_overlap(
    event: ReleaseEvent,
    release: datetime,
    target: datetime,
    all_releases: Sequence[ReleaseEvent],
) -> bool:
    for other in all_releases:
        if other.event_id == event.event_id:
            continue
        if other.currency != "USD":
            continue
        if other.impact != "high":
            continue
        moment = _parse_utc(other.scheduled_at)
        if release <= moment <= target:
            return True
    return False


def _status(points: list[ReactionPoint]) -> ReactionStatus:
    complete = sum(point.status == "complete" for point in points)
    pending = sum(point.status == "pending" for point in points)
    if complete == len(points):
        return "complete"
    if complete:
        return "partial"
    if pending:
        return "pending"
    return "unavailable"


def _join_notes(overlap: bool, reason: str) -> str:
    notes = []
    if overlap:
        notes.append("Another high-impact USD release occurred in this window.")
    notes.append(reason)
    return " ".join(notes)


def _sorted_bars(
    series: PriceSeries,
) -> tuple[tuple[datetime, PriceBar], ...]:
    unique: dict[datetime, PriceBar] = {}
    for bar in series.bars:
        try:
            moment = _parse_utc(bar.datetime)
        except ValueError:
            continue
        unique[moment] = bar
    return tuple(sorted(unique.items(), key=lambda item: item[0]))


def _parse_utc(value: str) -> datetime:
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        raise ValueError("post-release move timestamp must be an ISO timestamp.")
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError(
            "post-release move timestamp must be an ISO timestamp."
        ) from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


__all__ = ["attach_release_reactions", "load_reaction_series"]

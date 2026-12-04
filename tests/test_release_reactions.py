from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jarvis_ext.data.price import PriceBar, PriceSeries
from jarvis_ext.data.releases import ReleaseEvent
from jarvis_ext.snapshot import (
    ReactionParameters,
    ReleaseSurprise,
    SurpriseContext,
    attach_release_reactions,
)
from jarvis_ext.snapshot.types import REACTION_INTERVAL

START = datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)


def _event(
    *,
    event_id: str = "cpi",
    when: str = "2026-12-02T12:30:00+00:00",
    impact: str = "high",
    currency: str = "USD",
    actual: float | None = 3.2,
) -> ReleaseEvent:
    return ReleaseEvent(
        event_id=event_id,
        title="US CPI" if event_id == "cpi" else "US NFP",
        currency=currency,
        impact=impact,
        scheduled_at=when,
        actual=actual,
        forecast=3.0,
        previous=2.9,
        unit="percent",
        source="fake_release",
        source_url=f"https://example.com/{event_id}",
    )


def _context(*events: ReleaseEvent) -> SurpriseContext:
    return SurpriseContext(
        available=True,
        events=tuple(
            ReleaseSurprise(
                event=event,
                direction="above",
                difference=0.2,
                difference_pct=6.6667,
            )
            for event in events
        ),
        summary="1 high-impact USD release with actuals.",
        lookback_hours=72,
        provider="fake_release",
    )


def _series(
    closes: list[float],
    *,
    start: datetime = START,
    interval: str = REACTION_INTERVAL,
) -> PriceSeries:
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(minutes=15 * index)).isoformat(),
            open=close,
            high=close + 0.5,
            low=close - 0.5,
            close=close,
            volume=1000.0,
        )
        for index, close in enumerate(closes)
    )
    return PriceSeries(
        symbol="XAU/USD",
        interval=interval,
        source="fake_price",
        fetched_at="2026-12-03T00:00:00+00:00",
        bars=bars,
    )


def _closes() -> list[float]:
    return [
        99.0,
        99.2,
        99.4,
        99.6,
        99.8,
        100.0,
        100.2,
        101.0,
        101.1,
        101.2,
        101.3,
        101.4,
        101.5,
        102.0,
        102.1,
    ]


def test_complete_reaction_uses_completed_bars_only() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes()),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "complete"
    assert reaction.baseline_at == "2026-12-02T12:15:00+00:00"
    assert reaction.baseline_price == 100.0
    assert [point.move_pct for point in reaction.points] == [1.0, 2.0]
    assert [point.observed_at for point in reaction.points] == [
        "2026-12-02T12:45:00+00:00",
        "2026-12-02T14:15:00+00:00",
    ]


def test_reaction_uses_first_completed_bar_at_or_after_window() -> None:
    event = _event(when="2026-12-02T12:37:00+00:00")
    context = attach_release_reactions(
        _context(event),
        _series(_closes()),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert [point.move_pct for point in reaction.points] == [1.1, 2.1]
    assert [point.observed_at for point in reaction.points] == [
        "2026-12-02T13:00:00+00:00",
        "2026-12-02T14:30:00+00:00",
    ]


def test_reaction_waits_for_the_next_completed_bar() -> None:
    event = _event(when="2026-12-02T12:37:00+00:00")
    context = attach_release_reactions(
        _context(event),
        _series(_closes()),
        generated_at="2026-12-02T13:08:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "pending"
    assert [point.status for point in reaction.points] == [
        "pending",
        "pending",
    ]


def test_reaction_ignores_bars_after_the_window() -> None:
    closes = _closes()
    closes[8] = 200.0
    context = attach_release_reactions(
        _context(_event()),
        _series(closes),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.points[0].move_pct == 1.0
    assert reaction.points[0].observed_at == "2026-12-02T12:45:00+00:00"


def test_reaction_sorts_newest_first_bars() -> None:
    series = _series(_closes())
    reversed_series = PriceSeries(
        symbol=series.symbol,
        interval=series.interval,
        source=series.source,
        fetched_at=series.fetched_at,
        bars=tuple(reversed(series.bars)),
    )
    context = attach_release_reactions(
        _context(_event()),
        reversed_series,
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "complete"
    assert [point.move_pct for point in reaction.points] == [1.0, 2.0]


def test_reaction_is_pending_when_windows_have_not_elapsed() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes()),
        generated_at="2026-12-02T12:40:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "pending"
    assert [point.status for point in reaction.points] == [
        "pending",
        "pending",
    ]


def test_reaction_is_partial_when_only_one_window_has_elapsed() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes()),
        generated_at="2026-12-02T13:10:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "partial"
    assert [point.status for point in reaction.points] == [
        "complete",
        "pending",
    ]


def test_reaction_marks_overlapping_release_window() -> None:
    other = _event(
        event_id="nfp",
        when="2026-12-02T14:00:00+00:00",
    )
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes()),
        generated_at="2026-12-03T00:00:00+00:00",
        all_releases=(_event(), other),
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert [point.overlap for point in reaction.points] == [False, True]
    assert reaction.note == "Overlaps with another high-impact USD release."
    assert reaction.points[1].note is not None
    assert "Another high-impact USD release" in reaction.points[1].note


def test_reaction_is_unavailable_without_a_baseline() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes(), start=datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "unavailable"
    assert reaction.baseline_at is None
    assert all(point.status == "unavailable" for point in reaction.points)
    assert "Post-release moves unavailable for 1 release(s)." in context.warnings


def test_reaction_degrades_without_intraday_series() -> None:
    context = attach_release_reactions(
        _context(_event()),
        None,
        generated_at="2026-12-03T00:00:00+00:00",
        unavailable_reason="Post-release moves unavailable: feed failed.",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "unavailable"
    assert "Post-release moves unavailable: feed failed." in context.warnings
    assert all(
        point.note == "Post-release moves unavailable: feed failed."
        for point in reaction.points
    )


def test_reaction_degrades_on_interval_mismatch() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes(), interval="1h"),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "unavailable"
    assert any("expected 15min" in item for item in context.warnings)


def test_reaction_window_parameters_are_configurable() -> None:
    context = attach_release_reactions(
        _context(_event()),
        _series(_closes()),
        generated_at="2026-12-03T00:00:00+00:00",
        params=ReactionParameters(windows_minutes=(15, 60)),
    )

    reaction = context.events[0].reaction
    assert reaction is not None
    assert [point.window_minutes for point in reaction.points] == [15, 60]
    assert [point.move_pct for point in reaction.points] == [0.2, 1.2]


def test_reaction_without_events_is_unchanged() -> None:
    initial = SurpriseContext(
        available=True,
        events=(),
        summary="No releases.",
        lookback_hours=72,
    )

    result = attach_release_reactions(
        initial,
        None,
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert result == initial

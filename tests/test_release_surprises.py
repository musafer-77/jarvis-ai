from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from jarvis_ext.data.releases import ReleaseEvent, ReleaseResult
from jarvis_ext.snapshot import SurpriseParameters, build_surprise_context

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
GENERATED_AT = NOW.isoformat(timespec="seconds")


def _event(
    event_id: str,
    *,
    hours_ago: float,
    actual: float,
    forecast: float | None,
    previous: float | None = None,
    revised_previous: float | None = None,
    digits: int | None = None,
    title: str = "US release",
) -> ReleaseEvent:
    moment = (NOW - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
    return ReleaseEvent(
        event_id=event_id,
        title=title,
        currency="USD",
        impact="high",
        scheduled_at=moment,
        actual=actual,
        forecast=forecast,
        previous=previous,
        revised_previous=revised_previous,
        digits=digits,
        unit="percent",
        source="BLS",
        source_url="https://www.bls.gov/",
    )


def _result(*events: ReleaseEvent) -> ReleaseResult:
    return ReleaseResult(events=tuple(events), provider="fake_release")


def test_surprise_context_computes_directions_and_changes() -> None:
    context = build_surprise_context(
        _result(
            _event(
                "above",
                hours_ago=1,
                actual=3.2,
                forecast=3.0,
                previous=2.9,
                revised_previous=2.95,
                title="CPI",
            ),
            _event("below", hours_ago=2, actual=99.0, forecast=100.0),
            _event("in-line", hours_ago=3, actual=0.0, forecast=0.0),
            _event("unknown", hours_ago=4, actual=5.0, forecast=None),
        ),
        generated_at=GENERATED_AT,
        params=SurpriseParameters(lookback_hours=72, max_events=8),
    )

    assert context.available is True
    assert context.provider == "fake_release"
    assert [item.event.event_id for item in context.events] == [
        "above",
        "below",
        "in-line",
        "unknown",
    ]
    above = context.events[0]
    assert above.direction == "above"
    assert above.difference == pytest.approx(0.2)
    assert above.difference_pct == pytest.approx(
        round(0.2 / 3.0 * 100.0, 4)
    )
    assert above.previous_change == pytest.approx(0.3)
    assert above.previous_revised == pytest.approx(0.25)
    assert above.note == "Previous was revised to 2.95."
    assert context.events[1].direction == "below"
    assert context.events[1].difference == pytest.approx(-1.0)
    assert context.events[2].direction == "in_line"
    assert context.events[2].difference == pytest.approx(0.0)
    assert context.events[2].difference_pct == pytest.approx(0.0)
    assert context.events[3].direction == "unknown"
    assert context.events[3].difference is None
    assert context.events[3].note == "Forecast was unavailable."
    assert context.summary == (
        "4 high-impact USD release(s) with actuals in the last 72h; "
        "above=1, below=1, in_line=1, unknown=1."
    )


def test_surprise_direction_uses_unrounded_difference() -> None:
    context = build_surprise_context(
        _result(
            _event(
                "rounded-above",
                hours_ago=1,
                actual=100.4,
                forecast=100.0,
                digits=0,
            )
        ),
        generated_at=GENERATED_AT,
    )

    item = context.events[0]
    assert item.direction == "above"
    assert item.difference == pytest.approx(0.4)
    assert item.difference_pct == pytest.approx(0.4)


def test_surprise_context_filters_window_and_limits_events() -> None:
    context = build_surprise_context(
        _result(
            _event("recent", hours_ago=1, actual=2.0, forecast=1.0),
            _event("older", hours_ago=50, actual=1.0, forecast=2.0),
            _event("stale", hours_ago=100, actual=3.0, forecast=1.0),
            ReleaseEvent(
                event_id="future",
                title="Future release",
                currency="USD",
                impact="high",
                scheduled_at=(NOW + timedelta(hours=1)).isoformat(
                    timespec="seconds"
                ),
                actual=1.0,
                forecast=1.0,
            ),
        ),
        generated_at=GENERATED_AT,
        params=SurpriseParameters(lookback_hours=72, max_events=1),
    )

    assert len(context.events) == 1
    assert context.events[0].event.event_id == "recent"
    assert context.summary.startswith("1 high-impact USD release(s)")


def test_surprise_context_valid_empty_is_available() -> None:
    context = build_surprise_context(
        _result(),
        generated_at=GENERATED_AT,
    )

    assert context.available is True
    assert context.events == ()
    assert context.summary == (
        "No high-impact USD releases with actuals in the last 72h."
    )


def test_unavailable_surprises_are_context_only() -> None:
    context = build_surprise_context(
        None,
        generated_at=GENERATED_AT,
        unavailable_reason="Release surprises unavailable: feed failed.",
    )

    assert context.available is False
    assert context.events == ()
    assert context.summary == "Release surprises unavailable."
    assert context.warnings == (
        "Release surprises unavailable: feed failed.",
    )


def test_surprise_parameters_validate_ranges() -> None:
    with pytest.raises(ValueError):
        SurpriseParameters(lookback_hours=0)
    with pytest.raises(ValueError):
        SurpriseParameters(max_events=0)
    with pytest.raises(ValueError):
        SurpriseParameters(max_events=True)

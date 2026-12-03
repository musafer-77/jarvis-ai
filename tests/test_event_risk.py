from __future__ import annotations

import pytest

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.snapshot.events import evaluate_calendar_risk

NOW = "2026-12-03T12:00:00+00:00"


def _event(
    scheduled_at: str | None,
    *,
    impact: str = "high",
    currency: str = "USD",
    actual: str | None = None,
    title: str = "US event",
    time_confirmed: bool | None = None,
    scheduled_date: str | None = None,
) -> CalendarEvent:
    return CalendarEvent(
        event_id=f"{title}-{scheduled_at}-{impact}-{currency}",
        title=title,
        currency=currency,
        impact=impact,
        scheduled_at=scheduled_at,
        scheduled_date=scheduled_date,
        time_confirmed=(
            scheduled_at is not None
            if time_confirmed is None
            else time_confirmed
        ),
        actual=actual,
        source="fake_calendar",
    )


def test_valid_empty_calendar_is_low_risk() -> None:
    risk = evaluate_calendar_risk((), generated_at=NOW)

    assert risk.available is True
    assert risk.level == "low"
    assert risk.blackout is False
    assert "No high-impact USD events" in risk.summary


def test_missing_calendar_is_unknown() -> None:
    risk = evaluate_calendar_risk(None, generated_at=NOW)

    assert risk.available is False
    assert risk.level == "unknown"
    assert risk.blackout is False
    assert "unavailable" in risk.summary


def test_high_impact_event_within_blackout_is_imminent() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-03T12:10:00+00:00"),),
        generated_at=NOW,
    )

    assert risk.level == "imminent"
    assert risk.blackout is True
    assert "within 30 minutes" in risk.summary


def test_high_impact_event_within_window_is_elevated() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-03T13:00:00+00:00"),),
        generated_at=NOW,
    )

    assert risk.level == "elevated"
    assert risk.blackout is False
    assert "within 24h" in risk.summary


def test_high_impact_event_outside_window_is_low() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-05T13:00:00+00:00"),),
        generated_at=NOW,
    )

    assert risk.level == "low"


def test_medium_or_non_usd_events_do_not_elevate() -> None:
    risk = evaluate_calendar_risk(
        (
            _event("2026-12-03T13:00:00+00:00", impact="medium"),
            _event("2026-12-03T13:00:00+00:00", currency="EUR"),
        ),
        generated_at=NOW,
    )

    assert risk.level == "low"


def test_unknown_time_high_impact_event_is_elevated() -> None:
    risk = evaluate_calendar_risk(
        (_event(None, title="Tentative CPI"),),
        generated_at=NOW,
    )

    assert risk.level == "elevated"
    assert "unconfirmed" in risk.summary
    assert any("unconfirmed" in warning for warning in risk.warnings)


def test_released_event_does_not_trigger_blackout() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-03T11:50:00+00:00", actual="200K"),),
        generated_at=NOW,
    )

    assert risk.level == "low"
    assert risk.blackout is False
    assert "Recent release" in risk.summary


def test_date_only_event_outside_window_is_ignored() -> None:
    risk = evaluate_calendar_risk(
        (
            _event(
                None,
                scheduled_date="2026-12-09",
                time_confirmed=False,
            ),
        ),
        generated_at=NOW,
    )

    assert risk.level == "low"


def test_date_only_event_within_window_is_elevated() -> None:
    risk = evaluate_calendar_risk(
        (
            _event(
                None,
                scheduled_date="2026-12-03",
                time_confirmed=False,
            ),
        ),
        generated_at=NOW,
    )

    assert risk.level == "elevated"
    assert "on 2026-12-03" in risk.summary


def test_unconfirmed_time_does_not_trigger_blackout() -> None:
    risk = evaluate_calendar_risk(
        (
            _event(
                "2026-12-03T12:10:00+00:00",
                time_confirmed=False,
            ),
        ),
        generated_at=NOW,
    )

    assert risk.level == "elevated"
    assert risk.blackout is False
    assert any("unconfirmed" in warning for warning in risk.warnings)


def test_actual_value_on_scheduled_event_is_not_future_risk() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-03T13:00:00+00:00", actual="200K"),),
        generated_at=NOW,
    )

    assert risk.level == "low"
    assert any("actual value" in warning for warning in risk.warnings)


def test_recent_release_is_context_only() -> None:
    risk = evaluate_calendar_risk(
        (_event("2026-12-03T11:00:00+00:00", actual="200K"),),
        generated_at=NOW,
    )

    assert risk.level == "low"
    assert "Recent release" in risk.summary


def test_custom_blackout_and_window() -> None:
    from jarvis_ext.snapshot import EventRiskParameters

    risk = evaluate_calendar_risk(
        (_event("2026-12-03T12:20:00+00:00"),),
        generated_at=NOW,
        params=EventRiskParameters(blackout_minutes=15, window_hours=2),
    )

    assert risk.blackout is False
    assert risk.level == "elevated"
    assert "within 2h" in risk.summary


def test_invalid_generated_at_raises() -> None:
    with pytest.raises(ValueError):
        evaluate_calendar_risk((), generated_at="not-a-time")

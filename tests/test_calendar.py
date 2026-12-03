from __future__ import annotations

import json

import httpx
import pytest

from jarvis_ext.data.calendar import (
    CalendarError,
    CalendarEvent,
    FallbackCalendarProvider,
    FXMacroDataCalendarProvider,
    ShowMyTradesCalendarProvider,
)
from jarvis_ext.tools.calendar import EconomicCalendarTool

NOW = "2026-12-03T12:00:00+00:00"


def _showmytrades_client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://showmytrades.com",
        transport=httpx.MockTransport(handler),
    )


def _fxmacro_client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.fxmacrodata.com",
        transport=httpx.MockTransport(handler),
    )


def _showmytrades_payload() -> dict[str, object]:
    return {
        "events": [
            {
                "id": "1",
                "title": "Non-Farm Payrolls",
                "currency": "USD",
                "impact": "high",
                "time": "2026-12-03T12:15:00Z",
                "forecast": "180K",
                "previous": "175K",
                "actual": "",
                "status": "scheduled",
                "confidence": "high",
            },
            {
                "id": "2",
                "title": "ECB Speech",
                "currency": "EUR",
                "impact": "high",
                "time": "2026-12-03T13:00:00Z",
            },
            {
                "id": "3",
                "title": "Minor US release",
                "currency": "USD",
                "impact": "low",
                "time": "2026-12-03T14:00:00Z",
            },
            {
                "id": "4",
                "title": "US CPI",
                "currency": "USD",
                "impact": "medium",
                "time": "2026-12-04T12:00:00Z",
            },
            {
                "id": "5",
                "title": "Far US event",
                "currency": "USD",
                "impact": "high",
                "time": "2026-12-08T12:00:00Z",
            },
            {
                "id": "6",
                "title": "Tentative US event",
                "currency": "USD",
                "impact": "high",
                "time": "2026-12-04",
                "status": "tentative",
            },
        ]
    }


def test_showmytrades_filters_and_sorts_events() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["currency"] = request.url.params.get("currency")
        seen["impact"] = request.url.params.get("impact")
        seen["days"] = request.url.params.get("days")
        return httpx.Response(200, json=_showmytrades_payload())

    provider = ShowMyTradesCalendarProvider(
        client=_showmytrades_client(handler)
    )
    events = provider.events(
        currencies=("USD",),
        impacts=("high", "medium"),
        hours=24,
        lookback_hours=6,
        as_of=NOW,
    )

    assert seen == {"currency": "USD", "impact": "high,medium", "days": "2"}
    assert [event.event_id for event in events] == ["1", "4", "6"]
    assert events[0].scheduled_at == "2026-12-03T12:15:00+00:00"
    assert events[0].source == "showmytrades_calendar"
    assert events[-1].scheduled_at is None
    assert events[-1].time_confirmed is False


def test_showmytrades_keeps_actual_with_scheduled_status() -> None:
    payload = {
        "events": [
            {
                "id": "1",
                "title": "Released but scheduled",
                "currency": "USD",
                "impact": "high",
                "time": "2026-12-03T11:00:00Z",
                "actual": "200K",
                "status": "scheduled",
            }
        ]
    }
    provider = ShowMyTradesCalendarProvider(
        client=_showmytrades_client(
            lambda request: httpx.Response(200, json=payload)
        )
    )

    events = provider.events(
        hours=24, lookback_hours=6, as_of=NOW
    )

    assert len(events) == 1
    assert events[0].actual == "200K"
    assert events[0].status == "scheduled"


def test_showmytrades_http_error_is_reported() -> None:
    provider = ShowMyTradesCalendarProvider(
        client=_showmytrades_client(
            lambda request: httpx.Response(429, json={"error": "rate limited"})
        )
    )

    with pytest.raises(CalendarError, match="429"):
        provider.events(as_of=NOW)


def test_showmytrades_rejects_unexpected_payload() -> None:
    provider = ShowMyTradesCalendarProvider(
        client=_showmytrades_client(
            lambda request: httpx.Response(200, json={"ok": True})
        )
    )

    with pytest.raises(CalendarError, match="events list"):
        provider.events(as_of=NOW)


def test_fxmacrodata_parses_official_unix_timestamp() -> None:
    payload = {
        "data_quality": {"is_official": True},
        "data": [
            {
                "calendar_event_id": "us-cpi",
                "name": "US CPI",
                "currency": "USD",
                "event_importance": "high",
                "announcement_datetime": 1796299200,
                "time_announced": True,
                "source": "BLS",
                "source_url": "https://www.bls.gov/cpi/",
            },
            {
                "calendar_event_id": "us-date-only",
                "name": "Date-only event",
                "currency": "USD",
                "event_importance": "medium",
                "announcement_date": "2026-12-04",
                "time_announced": False,
            },
            {
                "calendar_event_id": "eu-event",
                "name": "Euro event",
                "currency": "EUR",
                "event_importance": "high",
                "announcement_datetime": 1764763200,
                "time_announced": True,
            },
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("limit") == "100"
        return httpx.Response(200, json=payload)

    provider = FXMacroDataCalendarProvider(client=_fxmacro_client(handler))
    events = provider.events(
        currencies=("USD",),
        impacts=("high", "medium"),
        hours=24,
        lookback_hours=6,
        as_of=NOW,
    )

    assert [event.event_id for event in events] == ["us-cpi", "us-date-only"]
    assert events[0].scheduled_at == "2026-12-03T12:00:00+00:00"
    assert events[0].confidence == "official"
    assert events[0].source_url == "https://www.bls.gov/cpi/"
    assert events[1].scheduled_at is None
    assert events[1].time_confirmed is False


def test_fxmacrodata_returns_empty_for_non_usd_request() -> None:
    provider = FXMacroDataCalendarProvider(
        client=_fxmacro_client(
            lambda request: (_ for _ in ()).throw(
                AssertionError("should not request non-USD")
            )
        )
    )

    assert provider.events(currencies=("EUR",), as_of=NOW) == ()


class _CalendarProvider:
    name = "fake_calendar"

    def __init__(
        self, events: tuple[CalendarEvent, ...] = (), error: bool = False
    ) -> None:
        self._events = events
        self._error = error
        self.closed = False

    def events(self, **kwargs) -> tuple[CalendarEvent, ...]:
        if self._error:
            raise CalendarError("primary unavailable")
        return self._events

    def health(self) -> bool:
        return not self._error

    def close(self) -> None:
        self.closed = True


def test_calendar_fallback_uses_secondary_on_error() -> None:
    event = CalendarEvent(
        event_id="1",
        title="US CPI",
        currency="USD",
        impact="high",
        scheduled_at="2026-12-03T13:00:00+00:00",
        source="fallback",
    )
    primary = _CalendarProvider(error=True)
    fallback = _CalendarProvider(events=(event,))
    provider = FallbackCalendarProvider(primary, fallback)

    assert provider.events(as_of=NOW) == (event,)
    assert provider.health() is True
    provider.close()
    assert primary.closed is True
    assert fallback.closed is True


def test_calendar_fallback_does_not_replace_valid_empty() -> None:
    class _MustNotRun(_CalendarProvider):
        def events(self, **kwargs) -> tuple[CalendarEvent, ...]:
            raise AssertionError("fallback should not run")

    provider = FallbackCalendarProvider(_CalendarProvider(events=()), _MustNotRun())
    assert provider.events(as_of=NOW) == ()


def test_calendar_tool_returns_json_and_metadata() -> None:
    event = CalendarEvent(
        event_id="1",
        title="US CPI",
        currency="USD",
        impact="high",
        scheduled_at="2026-12-03T13:00:00+00:00",
        source="fake_calendar",
    )
    provider = _CalendarProvider(events=(event,))
    tool = EconomicCalendarTool(provider=provider)
    result = tool.execute(action="upcoming", currency="USD", impact="high")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["count"] == 1
    assert payload["provider"] == "fake_calendar"
    assert payload["events"][0]["event_id"] == "1"
    assert result.metadata["count"] == 1


def test_calendar_tool_rejects_unknown_action() -> None:
    result = EconomicCalendarTool(provider=_CalendarProvider()).execute(
        action="past"
    )

    assert result.success is False
    assert "action must be one of" in json.loads(result.content)["error"]


def test_calendar_tool_reports_provider_error() -> None:
    result = EconomicCalendarTool(
        provider=_CalendarProvider(error=True)
    ).execute(action="upcoming")

    assert result.success is False
    assert "primary unavailable" in json.loads(result.content)["error"]

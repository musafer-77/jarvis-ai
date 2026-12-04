from __future__ import annotations

import pytest
import httpx

from jarvis_ext.data.releases import (
    BiquoteReleaseProvider,
    ReleaseError,
    ReleaseEvent,
)

NOW = "2026-12-03T12:00:00+00:00"


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://biquote.io",
        transport=httpx.MockTransport(handler),
    )


def _payload() -> list[dict[str, object]]:
    return [
        {
            "id": "jolts",
            "eventId": "jolts-2026-12",
            "time": "2026-12-03T10:00:00Z",
            "countryCode": "US",
            "currency": "USD",
            "name": "JOLTS Job Openings",
            "importance": "high",
            "type": "indicator",
            "unit": "job",
            "multiplier": "millions",
            "digits": 3,
            "actual": 7.739,
            "forecast": 7.039,
            "previous": 7.5,
            "revisedPrevious": 7.45,
            "revision": 3,
            "timeMode": "exact",
            "source": "BLS",
            "sourceUrl": "https://www.bls.gov/jlt/",
        },
        {
            "id": "duplicate",
            "eventId": "jolts-2026-12",
            "time": "2026-12-03T10:00:00Z",
            "currency": "USD",
            "name": "Duplicate row",
            "importance": "high",
            "actual": 9.999,
            "forecast": 7.039,
        },
        {
            "id": "cpi",
            "time": "2026-12-02T12:30:00Z",
            "currency": "usd",
            "name": "US CPI",
            "importance": "3",
            "actual": "3.2",
            "forecast": None,
            "previous": 3.1,
        },
        {
            "id": "approx",
            "time": "2026-12-03T09:00:00Z",
            "currency": "USD",
            "name": "Approximate release",
            "importance": "high",
            "actual": 5.0,
            "timeMode": "approximate",
        },
        {
            "id": "future",
            "time": "2026-12-04T09:00:00Z",
            "currency": "USD",
            "name": "Future release",
            "importance": "high",
            "actual": 5.0,
        },
        {
            "id": "eur",
            "time": "2026-12-03T09:00:00Z",
            "currency": "EUR",
            "name": "Euro release",
            "importance": "high",
            "actual": 5.0,
        },
        {
            "id": "junk",
            "time": "2026-12-03T09:00:00Z",
            "currency": "USD",
            "name": "Malformed release",
            "importance": "high",
            "actual": "n/a",
        },
        {
            "id": "date-only",
            "time": "2026-12-03",
            "currency": "USD",
            "name": "Date-only release",
            "importance": "high",
            "actual": 5.0,
        },
        {
            "id": "no-impact",
            "time": "2026-12-03T09:00:00Z",
            "currency": "USD",
            "name": "Unknown-impact release",
            "actual": 5.0,
        },
    ]


def test_biquote_filters_parses_and_dedupes() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["from"] = request.url.params.get("from")
        seen["to"] = request.url.params.get("to")
        seen["countries"] = request.url.params.get("countries")
        seen["importance"] = request.url.params.get("importance")
        seen["type"] = request.url.params.get("type")
        seen["limit"] = request.url.params.get("limit")
        return httpx.Response(200, json=_payload())

    provider = BiquoteReleaseProvider(client=_client(handler))
    result = provider.releases(
        currency="USD",
        impact="high",
        lookback_hours=72,
        as_of=NOW,
    )

    assert seen == {
        "from": "2026-11-30T12:00:00+00:00",
        "to": NOW,
        "countries": "US",
        "importance": "high",
        "type": "indicator",
        "limit": "500",
    }
    assert result.provider == "biquote"
    assert [event.event_id for event in result.events] == [
        "jolts-2026-12",
        "cpi",
    ]
    jolts = result.events[0]
    assert jolts.title == "JOLTS Job Openings"
    assert jolts.scheduled_at == "2026-12-03T10:00:00+00:00"
    assert jolts.actual == pytest.approx(7.739)
    assert jolts.forecast == pytest.approx(7.039)
    assert jolts.previous == pytest.approx(7.5)
    assert jolts.revised_previous == pytest.approx(7.45)
    assert jolts.unit == "job"
    assert jolts.multiplier == "millions"
    assert jolts.digits == 3
    assert jolts.source == "BLS"
    assert jolts.source_url == "https://www.bls.gov/jlt/"
    assert result.events[1].actual == pytest.approx(3.2)
    assert result.events[1].forecast is None
    assert result.warnings == (
        "Ignored 2 biquote release(s) without an exact release time.",
        "Ignored 1 malformed biquote release(s).",
    )


def test_biquote_reports_http_and_shape_errors() -> None:
    provider = BiquoteReleaseProvider(
        client=_client(lambda request: httpx.Response(503))
    )
    with pytest.raises(ReleaseError, match="HTTP 503"):
        provider.releases(as_of=NOW)

    bad_shape = BiquoteReleaseProvider(
        client=_client(
            lambda request: httpx.Response(200, json={"events": []})
        )
    )
    with pytest.raises(ReleaseError, match="unexpected response shape"):
        bad_shape.releases(as_of=NOW)


def test_biquote_rejects_invalid_arguments() -> None:
    provider = BiquoteReleaseProvider(
        client=_client(lambda request: httpx.Response(200, json=[]))
    )

    with pytest.raises(ValueError, match="USD only"):
        provider.releases(currency="EUR", as_of=NOW)
    with pytest.raises(ValueError, match="between 1 and 720"):
        provider.releases(lookback_hours=0, as_of=NOW)
    with pytest.raises(ValueError, match="high, medium or low"):
        provider.releases(impact="critical", as_of=NOW)


def test_biquote_health() -> None:
    provider = BiquoteReleaseProvider(
        client=_client(lambda request: httpx.Response(200, json=[]))
    )
    assert provider.health() is True

    failing = BiquoteReleaseProvider(
        client=_client(lambda request: httpx.Response(500))
    )
    assert failing.health() is False


def test_release_event_validates_numeric_fields() -> None:
    with pytest.raises(ValueError, match="actual"):
        ReleaseEvent(
            event_id="x",
            title="Bad event",
            currency="USD",
            impact="high",
            scheduled_at=NOW,
            actual=float("nan"),
        )
    with pytest.raises(ValueError, match="timestamp"):
        ReleaseEvent(
            event_id="x",
            title="Bad event",
            currency="USD",
            impact="high",
            scheduled_at="2026-12-03",
            actual=1.0,
        )

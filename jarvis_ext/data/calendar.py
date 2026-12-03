"""Provider-neutral economic-calendar adapters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Protocol, Sequence

import httpx

from jarvis_ext.data.price import utc_now

_IMPACTS = frozenset({"high", "medium", "low", "holiday"})
_MAX_HOURS = 24 * 30
_USER_AGENT = "JARVIS/0.1 (local research)"
_SHOWMYTRADES_BASE = "https://showmytrades.com"
_SHOWMYTRADES_PATH = "/api/public/calendar/v1"
_SHOWMYTRADES_DOCS = "https://showmytrades.com/tools/economic-calendar"
_FXMACRODATA_BASE = "https://api.fxmacrodata.com"
_FXMACRODATA_PATH = "/v1/calendar/usd"
_FXMACRODATA_DOCS = "https://fxmacrodata.com"
_IMPACT_ALIASES = {
    "high": "high",
    "3": "high",
    "medium": "medium",
    "med": "medium",
    "2": "medium",
    "low": "low",
    "1": "low",
    "holiday": "holiday",
    "none": "holiday",
    "0": "holiday",
}


class CalendarError(RuntimeError):
    """An economic-calendar provider error."""


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    event_id: str
    title: str
    currency: str
    impact: str
    scheduled_at: str | None
    scheduled_date: str | None = None
    time_confirmed: bool = True
    forecast: str | None = None
    previous: str | None = None
    actual: str | None = None
    status: str | None = None
    confidence: str | None = None
    source: str | None = None
    source_url: str | None = None

    def __post_init__(self) -> None:
        if not _text(self.event_id):
            raise ValueError("calendar event_id must be a non-empty string.")
        if not _text(self.title):
            raise ValueError("calendar title must be a non-empty string.")
        if _currency(self.currency) != self.currency:
            raise ValueError("calendar currency must be a three-letter code.")
        if self.impact not in _IMPACTS:
            raise ValueError("calendar impact is invalid.")
        if not isinstance(self.time_confirmed, bool):
            raise ValueError("calendar time_confirmed must be a boolean.")
        if self.scheduled_at is not None:
            _parse_datetime(self.scheduled_at)
        elif self.time_confirmed:
            raise ValueError(
                "calendar time_confirmed must be false when scheduled_at is missing."
            )
        if self.scheduled_date is not None:
            _parse_date(self.scheduled_date)
        for name in (
            "forecast",
            "previous",
            "actual",
            "status",
            "confidence",
            "source",
            "source_url",
        ):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"calendar {name} must be text or null.")


class CalendarProvider(Protocol):
    name: str

    def events(
        self,
        *,
        currencies: Sequence[str] = ("USD",),
        impacts: Sequence[str] = ("high", "medium"),
        hours: int = 24,
        lookback_hours: int = 6,
        as_of: str | None = None,
    ) -> tuple[CalendarEvent, ...]: ...

    def health(self) -> bool: ...


class ShowMyTradesCalendarProvider:
    """Economic calendar backed by the ShowMyTrades public API."""

    name = "showmytrades_calendar"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_SHOWMYTRADES_BASE,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "ShowMyTradesCalendarProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(
        self,
        currencies: tuple[str, ...],
        impacts: tuple[str, ...],
        days: int,
    ) -> dict[str, Any]:
        params = {
            "currency": ",".join(currencies),
            "impact": ",".join(impacts),
            "days": str(days),
            "format": "json",
        }
        try:
            response = self._client.get(_SHOWMYTRADES_PATH, params=params)
        except httpx.TimeoutException:
            raise CalendarError("ShowMyTrades did not answer in time.") from None
        except httpx.HTTPError:
            raise CalendarError("ShowMyTrades could not be reached.") from None
        if response.status_code != 200:
            raise CalendarError(
                f"ShowMyTrades returned HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError:
            raise CalendarError("ShowMyTrades returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise CalendarError("ShowMyTrades returned an unexpected response shape.")
        return payload

    def events(
        self,
        *,
        currencies: Sequence[str] = ("USD",),
        impacts: Sequence[str] = ("high", "medium"),
        hours: int = 24,
        lookback_hours: int = 6,
        as_of: str | None = None,
    ) -> tuple[CalendarEvent, ...]:
        resolved_currencies, resolved_impacts, horizon, lookback, now = _query(
            currencies, impacts, hours, lookback_hours, as_of
        )
        days = max(1, min(30, math.ceil((horizon + lookback) / 24)))
        payload = self._request(resolved_currencies, resolved_impacts, days)
        rows = payload.get("events")
        if not isinstance(rows, list):
            raise CalendarError("ShowMyTrades returned no events list.")
        events: list[CalendarEvent] = []
        for row in rows:
            event = _showmytrades_event(row)
            if event is not None:
                events.append(event)
        if rows and not events:
            raise CalendarError("ShowMyTrades returned no usable events.")
        filtered = [
            event
            for event in events
            if event.currency in resolved_currencies
            and event.impact in resolved_impacts
        ]
        return _window(filtered, now, horizon, lookback)

    def health(self) -> bool:
        try:
            self.events(hours=1, lookback_hours=0)
        except (CalendarError, ValueError):
            return False
        return True


class FXMacroDataCalendarProvider:
    """USD calendar fallback backed by the FXMacroData public API."""

    name = "fxmacrodata_calendar"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_FXMACRODATA_BASE,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "FXMacroDataCalendarProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(self) -> dict[str, Any]:
        try:
            response = self._client.get(
                _FXMACRODATA_PATH, params={"limit": "100"}
            )
        except httpx.TimeoutException:
            raise CalendarError("FXMacroData did not answer in time.") from None
        except httpx.HTTPError:
            raise CalendarError("FXMacroData could not be reached.") from None
        if response.status_code != 200:
            raise CalendarError(
                f"FXMacroData returned HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError:
            raise CalendarError("FXMacroData returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise CalendarError("FXMacroData returned an unexpected response shape.")
        return payload

    def events(
        self,
        *,
        currencies: Sequence[str] = ("USD",),
        impacts: Sequence[str] = ("high", "medium"),
        hours: int = 24,
        lookback_hours: int = 6,
        as_of: str | None = None,
    ) -> tuple[CalendarEvent, ...]:
        resolved_currencies, resolved_impacts, horizon, lookback, now = _query(
            currencies, impacts, hours, lookback_hours, as_of
        )
        if "USD" not in resolved_currencies:
            return ()
        payload = self._request()
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise CalendarError("FXMacroData returned no data list.")
        quality = payload.get("data_quality")
        official = (
            bool(quality.get("is_official"))
            if isinstance(quality, dict)
            else False
        )
        events: list[CalendarEvent] = []
        for row in rows:
            event = _fxmacrodata_event(row, official)
            if event is not None:
                events.append(event)
        if rows and not events:
            raise CalendarError("FXMacroData returned no usable events.")
        filtered = [
            event
            for event in events
            if event.currency in resolved_currencies
            and event.impact in resolved_impacts
        ]
        return _window(filtered, now, horizon, lookback)

    def health(self) -> bool:
        try:
            self.events(hours=1, lookback_hours=0)
        except (CalendarError, ValueError):
            return False
        return True


class FallbackCalendarProvider:
    """Try the primary calendar, then the fallback on provider errors."""

    def __init__(
        self, primary: CalendarProvider, fallback: CalendarProvider
    ) -> None:
        self._primary = primary
        self._fallback = fallback

    @property
    def name(self) -> str:
        return f"{self._primary.name}+{self._fallback.name}"

    def close(self) -> None:
        for provider in (self._primary, self._fallback):
            close = getattr(provider, "close", None)
            if callable(close):
                close()

    def events(
        self,
        *,
        currencies: Sequence[str] = ("USD",),
        impacts: Sequence[str] = ("high", "medium"),
        hours: int = 24,
        lookback_hours: int = 6,
        as_of: str | None = None,
    ) -> tuple[CalendarEvent, ...]:
        try:
            return self._primary.events(
                currencies=currencies,
                impacts=impacts,
                hours=hours,
                lookback_hours=lookback_hours,
                as_of=as_of,
            )
        except CalendarError as primary_error:
            try:
                return self._fallback.events(
                    currencies=currencies,
                    impacts=impacts,
                    hours=hours,
                    lookback_hours=lookback_hours,
                    as_of=as_of,
                )
            except CalendarError as fallback_error:
                raise CalendarError(
                    f"Primary calendar failed ({primary_error}); "
                    f"fallback failed ({fallback_error})."
                ) from fallback_error

    def health(self) -> bool:
        return self._primary.health() or self._fallback.health()


def _query(
    currencies: Sequence[str],
    impacts: Sequence[str],
    hours: int,
    lookback_hours: int,
    as_of: str | None,
) -> tuple[tuple[str, ...], tuple[str, ...], int, int, datetime]:
    resolved_currencies = _currencies(currencies)
    resolved_impacts = _impacts(impacts)
    horizon = _bounded_int(hours, "hours", 1, _MAX_HOURS)
    lookback = _bounded_int(
        lookback_hours, "lookback_hours", 0, _MAX_HOURS
    )
    now = _parse_datetime(as_of) if as_of is not None else datetime.now(timezone.utc)
    return resolved_currencies, resolved_impacts, horizon, lookback, now


def _currencies(values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError("currencies must be a sequence of currency codes.")
    result: list[str] = []
    for value in values:
        currency = _currency(value)
        if currency not in result:
            result.append(currency)
    if not result:
        raise ValueError("at least one currency is required.")
    return tuple(result)


def _impacts(values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ValueError("impacts must be a sequence of impact levels.")
    result: list[str] = []
    for value in values:
        impact = _impact(value)
        if impact not in result:
            result.append(impact)
    if not result:
        raise ValueError("at least one impact level is required.")
    return tuple(result)


def _bounded_int(value: int, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return value


def _currency(value: object) -> str:
    text = value.strip().upper() if isinstance(value, str) else ""
    if len(text) != 3 or not text.isalpha():
        raise ValueError("currency must be a three-letter code.")
    return text


def _impact(value: object) -> str:
    text = value.strip().lower() if isinstance(value, str) else ""
    impact = _IMPACT_ALIASES.get(text)
    if impact is None:
        raise ValueError("impact must be high, medium, low or holiday.")
    return impact


def _showmytrades_event(row: object) -> CalendarEvent | None:
    if not isinstance(row, dict):
        return None
    title = _text(row.get("title") or row.get("name"))
    currency = _text(row.get("currency") or row.get("country"))
    impact = _impact_or_none(row.get("impact"))
    if title is None or currency is None or impact is None:
        return None
    try:
        resolved_currency = _currency(currency)
    except ValueError:
        return None
    status = _text(row.get("status"))
    scheduled_at, has_time, scheduled_date = _time_from_row(row)
    time_confirmed = has_time and status != "tentative"
    event_id = _text(row.get("id") or row.get("event_id")) or (
        f"showmytrades:{resolved_currency}:{impact}:{title}:{scheduled_at or 'unscheduled'}"
    )
    try:
        return CalendarEvent(
            event_id=event_id,
            title=title,
            currency=resolved_currency,
            impact=impact,
            scheduled_at=scheduled_at,
            scheduled_date=scheduled_date,
            time_confirmed=time_confirmed,
            forecast=_text(row.get("forecast")),
            previous=_text(row.get("previous")),
            actual=_text(row.get("actual")),
            status=status,
            confidence=_text(row.get("confidence")),
            source=ShowMyTradesCalendarProvider.name,
            source_url=_SHOWMYTRADES_DOCS,
        )
    except ValueError:
        return None


def _fxmacrodata_event(row: object, official: bool) -> CalendarEvent | None:
    if not isinstance(row, dict):
        return None
    title = _text(row.get("name") or row.get("title"))
    impact = _impact_or_none(row.get("event_importance"))
    if title is None or impact is None:
        return None
    currency = _text(row.get("currency")) or "USD"
    try:
        resolved_currency = _currency(currency)
    except ValueError:
        return None
    time_confirmed = _bool(row.get("time_announced")) is True
    scheduled_at = _fx_time(row, time_confirmed)
    if scheduled_at is None:
        time_confirmed = False
    scheduled_date = _fx_date(row)
    event_id = _text(
        row.get("calendar_event_id")
        or row.get("event_id")
        or row.get("event_key")
        or row.get("id")
    ) or f"fxmacrodata:{resolved_currency}:{impact}:{title}:{scheduled_at or 'unscheduled'}"
    source = _text(row.get("source"))
    confidence = _text(row.get("confidence"))
    if confidence is None and official and source:
        confidence = "official"
    try:
        return CalendarEvent(
            event_id=event_id,
            title=title,
            currency=resolved_currency,
            impact=impact,
            scheduled_at=scheduled_at,
            scheduled_date=scheduled_date,
            time_confirmed=time_confirmed,
            forecast=_text(row.get("forecast") or row.get("consensus")),
            previous=_text(
                row.get("previous") or row.get("previous_value")
            ),
            actual=_text(row.get("actual") or row.get("actual_value")),
            status=_text(row.get("release_time_status")),
            confidence=confidence,
            source=FXMacroDataCalendarProvider.name,
            source_url=_text(row.get("source_url")) or _FXMACRODATA_DOCS,
        )
    except ValueError:
        return None


def _time_from_row(
    row: dict[str, Any],
) -> tuple[str | None, bool, str | None]:
    for key in ("time", "datetime", "date", "scheduled_at"):
        value = row.get(key)
        parsed = _parse_optional_datetime(value)
        if parsed is not None:
            return parsed, True, parsed[:10]
    timestamp = _timestamp(row.get("ts") or row.get("timestamp"))
    if timestamp is not None:
        return timestamp, True, timestamp[:10]
    for key in ("date", "time", "datetime", "scheduled_at"):
        date_hint = _date_from_value(row.get(key))
        if date_hint is not None:
            return None, False, date_hint
    return None, False, None


def _fx_date(row: dict[str, Any]) -> str | None:
    for key in (
        "announcement_date",
        "announcement_datetime_utc",
        "announcement_datetime",
    ):
        date_hint = _date_from_value(row.get(key))
        if date_hint is not None:
            return date_hint
    return None


def _fx_time(row: dict[str, Any], time_confirmed: bool) -> str | None:
    if time_confirmed:
        for key in ("announcement_datetime_utc", "announcement_datetime"):
            parsed = _parse_optional_datetime(row.get(key))
            if parsed is not None:
                return parsed
    timestamp = _timestamp(row.get("announcement_datetime"))
    if timestamp is not None:
        return timestamp
    return None


def _date_from_value(value: object) -> str | None:
    timestamp = _timestamp(value)
    if timestamp is not None:
        return timestamp[:10]
    text = _text(value)
    if text is None or len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return None


def _parse_date(value: str) -> date:
    text = _text(value)
    if text is None:
        raise ValueError("calendar scheduled_date must be an ISO date.")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("calendar scheduled_date must be an ISO date.") from None


def _parse_optional_datetime(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _timestamp(value)
    text = _text(value)
    if text is None:
        return None
    candidate = text.replace("Z", "+00:00")
    if " " in candidate and "T" not in candidate:
        candidate = candidate.replace(" ", "T", 1)
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if len(text) <= 10 and moment.tzinfo is None:
        return None
    return _iso(moment)


def _timestamp(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    try:
        return _iso(datetime.fromtimestamp(number, tz=timezone.utc))
    except (OSError, OverflowError, ValueError):
        return None


def _parse_datetime(value: str) -> datetime:
    text = _text(value)
    if text is None:
        raise ValueError("as_of must be an ISO timestamp.")
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError("as_of must be an ISO timestamp.") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    moment = value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _window(
    events: Sequence[CalendarEvent],
    now: datetime,
    hours: int,
    lookback_hours: int,
) -> tuple[CalendarEvent, ...]:
    start = now - timedelta(hours=lookback_hours)
    end = now + timedelta(hours=hours)
    selected: list[CalendarEvent] = []
    for event in events:
        if event.scheduled_at is None:
            if event.scheduled_date is None:
                selected.append(event)
                continue
            day = _parse_date(event.scheduled_date)
            if start.date() <= day <= end.date():
                selected.append(event)
            continue
        moment = _parse_datetime(event.scheduled_at)
        if start <= moment <= end:
            selected.append(event)
    selected.sort(
        key=lambda event: (
            event.scheduled_at is None,
            event.scheduled_at or event.scheduled_date or "",
            event.title.lower(),
            event.event_id,
        )
    )
    return tuple(selected)


def _impact_or_none(value: object) -> str | None:
    try:
        return _impact(value)
    except ValueError:
        return None


def _bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text[:300] if text else None


__all__ = [
    "CalendarError",
    "CalendarEvent",
    "CalendarProvider",
    "FXMacroDataCalendarProvider",
    "FallbackCalendarProvider",
    "ShowMyTradesCalendarProvider",
]

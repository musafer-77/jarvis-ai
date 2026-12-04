"""Provider-neutral economic-release adapters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

import httpx

_IMPACTS = frozenset({"high", "medium", "low"})
_MAX_LOOKBACK_HOURS = 24 * 30
_USER_AGENT = "JARVIS/0.1 (local research)"
_BIQUOTE_BASE = "https://biquote.io"
_BIQUOTE_PATH = "/api/calendar"
_BIQUOTE_DOCS = "https://biquote.io/calendar/"
_IMPACT_ALIASES = {
    "high": "high",
    "3": "high",
    "medium": "medium",
    "med": "medium",
    "2": "medium",
    "low": "low",
    "1": "low",
}


class ReleaseError(RuntimeError):
    """An economic-release provider error."""


@dataclass(frozen=True, slots=True)
class ReleaseEvent:
    event_id: str
    title: str
    currency: str
    impact: str
    scheduled_at: str
    actual: float
    forecast: float | None = None
    previous: float | None = None
    revised_previous: float | None = None
    unit: str | None = None
    multiplier: str | None = None
    digits: int | None = None
    time_mode: str | None = None
    source: str | None = None
    source_url: str | None = None

    def __post_init__(self) -> None:
        if not _text(self.event_id):
            raise ValueError("release event_id must be a non-empty string.")
        if not _text(self.title):
            raise ValueError("release title must be a non-empty string.")
        if _currency(self.currency) != self.currency:
            raise ValueError("release currency must be a three-letter code.")
        if self.impact not in _IMPACTS:
            raise ValueError("release impact is invalid.")
        _parse_datetime(self.scheduled_at)
        if _number(self.actual) is None:
            raise ValueError("release actual must be a finite number.")
        for name in ("forecast", "previous", "revised_previous"):
            value = getattr(self, name)
            if value is not None and _number(value) is None:
                raise ValueError(f"release {name} must be a finite number or null.")
        if self.digits is not None:
            if (
                isinstance(self.digits, bool)
                or not isinstance(self.digits, int)
                or not 0 <= self.digits <= 11
            ):
                raise ValueError("release digits must be an integer from 0 to 11.")
        for name in ("unit", "multiplier", "time_mode", "source", "source_url"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"release {name} must be text or null.")


@dataclass(frozen=True, slots=True)
class ReleaseResult:
    events: tuple[ReleaseEvent, ...]
    provider: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.events, tuple):
            raise ValueError("release events must be a tuple.")
        if any(not isinstance(event, ReleaseEvent) for event in self.events):
            raise ValueError("release events must contain ReleaseEvent values.")
        if not _text(self.provider):
            raise ValueError("release provider must be a non-empty string.")
        if not isinstance(self.warnings, tuple):
            raise ValueError("release warnings must be a tuple.")


class ReleaseProvider(Protocol):
    name: str

    def releases(
        self,
        *,
        currency: str = "USD",
        impact: str = "high",
        lookback_hours: int = 72,
        as_of: str | None = None,
    ) -> ReleaseResult: ...

    def health(self) -> bool: ...


class BiquoteReleaseProvider:
    """Released US economic data from the biquote public calendar."""

    name = "biquote"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BIQUOTE_BASE,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "BiquoteReleaseProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(self, params: dict[str, str]) -> list[Any]:
        try:
            response = self._client.get(_BIQUOTE_PATH, params=params)
        except httpx.TimeoutException:
            raise ReleaseError("biquote did not answer in time.") from None
        except httpx.HTTPError:
            raise ReleaseError("biquote could not be reached.") from None
        if response.status_code != 200:
            raise ReleaseError(f"biquote returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError:
            raise ReleaseError("biquote returned a non-JSON response.") from None
        if not isinstance(payload, list):
            raise ReleaseError("biquote returned an unexpected response shape.")
        return payload

    def releases(
        self,
        *,
        currency: str = "USD",
        impact: str = "high",
        lookback_hours: int = 72,
        as_of: str | None = None,
    ) -> ReleaseResult:
        resolved_currency = _currency(currency)
        resolved_impact = _impact(impact)
        if resolved_currency != "USD":
            raise ValueError("biquote releases support USD only.")
        lookback = _bounded_int(
            lookback_hours, "lookback_hours", 1, _MAX_LOOKBACK_HOURS
        )
        now = _parse_datetime(as_of) if as_of is not None else datetime.now(timezone.utc)
        start = now - timedelta(hours=lookback)
        params = {
            "from": _iso(start),
            "to": _iso(now),
            "countries": "US",
            "importance": resolved_impact,
            "type": "indicator",
            "limit": "500",
        }
        rows = self._request(params)
        events: list[ReleaseEvent] = []
        seen: set[str] = set()
        skipped_time = 0
        skipped_malformed = 0
        for row in rows:
            event, reason = _biquote_event(row, resolved_impact, now, lookback)
            if event is None:
                if reason == "time":
                    skipped_time += 1
                elif reason == "malformed":
                    skipped_malformed += 1
                continue
            if event.event_id in seen:
                continue
            seen.add(event.event_id)
            events.append(event)
        warnings: list[str] = []
        if skipped_time:
            warnings.append(
                f"Ignored {skipped_time} biquote release(s) without an exact "
                "release time."
            )
        if skipped_malformed:
            warnings.append(
                f"Ignored {skipped_malformed} malformed biquote release(s)."
            )
        events.sort(
            key=lambda event: (
                event.scheduled_at,
                event.title.lower(),
                event.event_id,
            ),
            reverse=True,
        )
        return ReleaseResult(
            events=tuple(events),
            provider=self.name,
            warnings=tuple(warnings),
        )

    def health(self) -> bool:
        try:
            self.releases(lookback_hours=1)
        except (ReleaseError, ValueError):
            return False
        return True


def _biquote_event(
    row: object,
    impact: str,
    now: datetime,
    lookback_hours: int,
) -> tuple[ReleaseEvent | None, str | None]:
    if not isinstance(row, dict):
        return None, "malformed"
    title = _text(row.get("name"))
    row_impact = _impact_or_none(row.get("importance"))
    currency = _text(row.get("currency")) or "USD"
    actual = _number(row.get("actual"))
    if row_impact is None or row_impact != impact:
        return None, None
    if title is None or actual is None:
        return None, "malformed"
    try:
        resolved_currency = _currency(currency)
    except ValueError:
        return None, "malformed"
    if resolved_currency != "USD":
        return None, None
    country = _text(row.get("countryCode"))
    if country is not None and country.upper() != "US":
        return None, None
    time_mode = _text(row.get("timeMode"))
    if time_mode is not None and time_mode.lower() != "exact":
        return None, "time"
    scheduled_at = _parse_optional_datetime(row.get("time"))
    if scheduled_at is None:
        return None, "time"
    moment = _parse_datetime(scheduled_at)
    if moment > now or moment < now - timedelta(hours=lookback_hours):
        return None, None
    event_id = _text(row.get("eventId") or row.get("id")) or (
        f"biquote:{resolved_currency}:{row_impact}:{title}:{scheduled_at}"
    )
    try:
        event = ReleaseEvent(
            event_id=event_id,
            title=title,
            currency=resolved_currency,
            impact=row_impact,
            scheduled_at=scheduled_at,
            actual=actual,
            forecast=_number(row.get("forecast")),
            previous=_number(row.get("previous")),
            revised_previous=_number(row.get("revisedPrevious")),
            unit=_text(row.get("unit")),
            multiplier=_text(row.get("multiplier")),
            digits=_int_or_none(row.get("digits")),
            time_mode=time_mode,
            source=_text(row.get("source")) or "biquote",
            source_url=_text(row.get("sourceUrl")) or _BIQUOTE_DOCS,
        )
    except ValueError:
        return None, "malformed"
    return event, None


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
        raise ValueError("impact must be high, medium or low.")
    return impact


def _impact_or_none(value: object) -> str | None:
    try:
        return _impact(value)
    except ValueError:
        return None


def _parse_datetime(value: str) -> datetime:
    text = value.strip() if isinstance(value, str) else ""
    if not text or ("T" not in text and " " not in text):
        raise ValueError("release timestamp must be an ISO timestamp.")
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        raise ValueError("release timestamp must be an ISO timestamp.") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _parse_optional_datetime(value: object) -> str | None:
    text = _text(value)
    if text is None or ("T" not in text and " " not in text):
        return None
    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return _iso(moment)


def _iso(value: datetime) -> str:
    moment = value
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 11 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
        return number if 0 <= number <= 11 else None
    return None


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text[:300] if text else None


__all__ = [
    "BiquoteReleaseProvider",
    "ReleaseError",
    "ReleaseEvent",
    "ReleaseProvider",
    "ReleaseResult",
]

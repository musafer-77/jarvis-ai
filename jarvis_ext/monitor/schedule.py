"""Deterministic adaptive scheduling for the monitor heartbeat."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jarvis_ext.history.types import SnapshotHistoryRecord
from jarvis_ext.monitor.state import MonitorState

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9 fallback
    ZoneInfo = None  # type: ignore[assignment]

_MARKET_TZ = "America/New_York"
_EST = timezone(timedelta(hours=-5))
_UTC = timezone.utc


@dataclass(frozen=True, slots=True)
class ScheduleParameters:
    enabled: bool = True
    session_aware: bool = True
    base_interval_minutes: int = 30
    hot_interval_minutes: int = 15
    event_hot_before_minutes: int = 120
    event_hot_after_minutes: int = 120
    stale_after_hours: int = 6
    error_retry_minutes: int = 15
    max_credits_per_day: int = 700
    credits_per_run: int = 4

    def __post_init__(self) -> None:
        for name in ("enabled", "session_aware"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"schedule {name} must be a boolean.")
        for name, minimum, maximum in (
            ("base_interval_minutes", 1, 24 * 60),
            ("hot_interval_minutes", 1, 24 * 60),
            ("event_hot_before_minutes", 0, 24 * 60),
            ("event_hot_after_minutes", 0, 24 * 60),
            ("stale_after_hours", 1, 24 * 7),
            ("error_retry_minutes", 1, 24 * 60),
            ("max_credits_per_day", 1, 10_000),
            ("credits_per_run", 1, 100),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"schedule {name} must be an integer.")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"schedule {name} must be between {minimum} and {maximum}."
                )
        if self.hot_interval_minutes > self.base_interval_minutes:
            raise ValueError(
                "schedule hot_interval_minutes must not exceed "
                "base_interval_minutes."
            )
        if self.credits_per_run > self.max_credits_per_day:
            raise ValueError(
                "schedule credits_per_run must not exceed max_credits_per_day."
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "session_aware": self.session_aware,
            "base_interval_minutes": self.base_interval_minutes,
            "hot_interval_minutes": self.hot_interval_minutes,
            "event_hot_before_minutes": self.event_hot_before_minutes,
            "event_hot_after_minutes": self.event_hot_after_minutes,
            "stale_after_hours": self.stale_after_hours,
            "error_retry_minutes": self.error_retry_minutes,
            "max_credits_per_day": self.max_credits_per_day,
            "credits_per_run": self.credits_per_run,
        }


@dataclass(frozen=True, slots=True)
class ScheduleDecision:
    due: bool
    reason: str
    session: str
    interval_minutes: int | None
    next_due_at: datetime | None
    next_event_at: datetime | None
    credits_today: int
    credits_remaining: int
    checked_at: datetime

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("schedule reason must not be empty.")
        if self.session not in ("open", "closed"):
            raise ValueError("schedule session is invalid.")
        if self.credits_today < 0 or self.credits_remaining < 0:
            raise ValueError("schedule credits must not be negative.")

    def to_dict(self) -> dict[str, object]:
        return {
            "due": self.due,
            "reason": self.reason,
            "session": self.session,
            "interval_minutes": self.interval_minutes,
            "next_due_at": _iso(self.next_due_at),
            "next_event_at": _iso(self.next_event_at),
            "credits_today": self.credits_today,
            "credits_remaining": self.credits_remaining,
            "checked_at": _iso(self.checked_at),
        }


class SchedulingPolicy:
    def __init__(self, params: ScheduleParameters | None = None) -> None:
        self.params = params or ScheduleParameters()

    def evaluate(
        self,
        *,
        now: datetime,
        state: MonitorState,
        latest: SnapshotHistoryRecord | None,
        force: bool = False,
        ignore_budget: bool = False,
    ) -> ScheduleDecision:
        params = self.params
        moment = _as_utc(now)
        session = market_session(moment) if params.session_aware else "open"
        today = moment.date().isoformat()
        credits_today = (
            state.credits_today if state.day == today else 0
        )
        credits_remaining = max(
            0, params.max_credits_per_day - credits_today
        )
        next_event, in_hot = _event_window(latest, moment, params)
        interval = (
            params.hot_interval_minutes
            if in_hot
            else params.base_interval_minutes
        )

        def decision(
            due: bool,
            reason: str,
            next_due_at: datetime | None = None,
        ) -> ScheduleDecision:
            return ScheduleDecision(
                due=due,
                reason=reason,
                session=session,
                interval_minutes=interval,
                next_due_at=next_due_at,
                next_event_at=next_event,
                credits_today=credits_today,
                credits_remaining=credits_remaining,
                checked_at=moment,
            )

        if not params.enabled:
            return decision(True, "schedule_disabled")

        budget_ok = ignore_budget or (
            credits_today + params.credits_per_run
            <= params.max_credits_per_day
        )
        if force:
            return decision(True, "forced") if budget_ok else decision(
                False, "budget"
            )
        if not budget_ok:
            return decision(False, "budget")

        last_success = state.last_success_at
        if last_success is None:
            return decision(True, "first_run")
        last_success = _as_utc(last_success)

        last_error = (
            _as_utc(state.last_error_at)
            if state.last_error_at is not None
            else None
        )
        if last_error is not None and last_error >= last_success:
            elapsed = (moment - last_error).total_seconds() / 60.0
            if elapsed < params.error_retry_minutes:
                return decision(
                    False,
                    "error_backoff",
                    last_error
                    + timedelta(minutes=params.error_retry_minutes),
                )

        if in_hot:
            hot_due = (moment - last_success) >= timedelta(
                minutes=params.hot_interval_minutes
            )
            return decision(
                hot_due,
                "hot_event" if hot_due else "interval",
                None
                if hot_due
                else last_success
                + timedelta(minutes=params.hot_interval_minutes),
            )

        if params.session_aware and session == "closed":
            return decision(False, "market_closed")

        if (moment - last_success) >= timedelta(hours=params.stale_after_hours):
            return decision(True, "stale")

        due = (moment - last_success) >= timedelta(
            minutes=params.base_interval_minutes
        )
        return decision(
            due,
            "interval",
            None
            if due
            else last_success
            + timedelta(minutes=params.base_interval_minutes),
        )


def market_session(now: datetime) -> str:
    local = _market_local(now)
    weekday = local.weekday()
    hour = local.hour
    if weekday == 5:
        return "closed"
    if weekday == 6:
        return "open" if hour >= 18 else "closed"
    if weekday == 4:
        return "open" if hour < 17 else "closed"
    return "closed" if hour == 17 else "open"


def _market_local(now: datetime) -> datetime:
    moment = _as_utc(now)
    if ZoneInfo is not None:
        try:
            return moment.astimezone(ZoneInfo(_MARKET_TZ))
        except Exception:
            pass
    return moment.astimezone(_EST)


def _event_window(
    latest: SnapshotHistoryRecord | None,
    now: datetime,
    params: ScheduleParameters,
) -> tuple[datetime | None, bool]:
    if latest is None:
        return None, False
    events = _events_from_record(latest)
    blackout = bool(getattr(latest, "event_blackout", False))
    if not events:
        return None, blackout
    before = timedelta(minutes=params.event_hot_before_minutes)
    after = timedelta(minutes=params.event_hot_after_minutes)
    next_event: datetime | None = None
    in_hot = False
    for scheduled_at in events:
        delta = scheduled_at - now
        if -after <= delta <= before:
            in_hot = True
        if delta >= timedelta(0) and (
            next_event is None or scheduled_at < next_event
        ):
            next_event = scheduled_at
    return next_event, in_hot


def _events_from_record(
    record: SnapshotHistoryRecord,
) -> list[datetime] | None:
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    event_risk = payload.get("event_risk")
    if not isinstance(event_risk, dict):
        return None
    raw_events = event_risk.get("events")
    if not isinstance(raw_events, list):
        return []
    result: list[datetime] = []
    for item in raw_events:
        if not isinstance(item, dict):
            continue
        if item.get("currency") != "USD" or item.get("impact") != "high":
            continue
        if not item.get("time_confirmed"):
            continue
        raw = item.get("scheduled_at")
        if not isinstance(raw, str):
            continue
        moment = _parse_iso(raw)
        if moment is not None:
            result.append(moment)
    return result


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=_UTC)
    return value.astimezone(_UTC)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _as_utc(value).isoformat(timespec="seconds")


def _parse_iso(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _as_utc(parsed)


__all__ = [
    "ScheduleDecision",
    "ScheduleParameters",
    "SchedulingPolicy",
    "market_session",
]

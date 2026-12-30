"""Refresh, validate, and apply staleness to cached CME context."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Callable, Protocol, TypeVar

from jarvis_ext.cme.parsing import (
    parse_fedwatch_payload,
    parse_gold_payload,
    parse_sofr_payload,
)
from jarvis_ext.cme.types import (
    CME_DEFAULT_STALE_AFTER_DAYS,
    CME_MAX_STALE_AFTER_DAYS,
    CME_MAX_WARNING_CHARS,
    CME_MIN_STALE_AFTER_DAYS,
    CME_SOURCE,
    CME_SOURCE_URL,
    CmeContext,
    CmeFedwatch,
    CmeGold,
    CmeSofrCurve,
)
from jarvis_ext.intel.types import DataState
from jarvis_ext.security.redaction import redact_text

CME_STALENESS_WARNING_PREFIX = "CME staleness: "
_T = TypeVar("_T")


class CmeProvider(Protocol):
    def get_json(self, path: str) -> object: ...


def build_cme_context(
    *,
    gold: CmeGold | None,
    fedwatch: CmeFedwatch | None,
    sofr_curve: CmeSofrCurve | None,
    fetched_at: datetime | None = None,
    warnings: tuple[str, ...] = (),
) -> CmeContext:
    stamp = _utc(
        fetched_at if fetched_at is not None else datetime.now(timezone.utc)
    ).isoformat(timespec="seconds")
    state = (
        DataState.OK
        if any(item is not None for item in (gold, fedwatch, sofr_curve))
        else DataState.ERROR
    )
    return CmeContext(
        source=CME_SOURCE,
        source_url=CME_SOURCE_URL,
        fetched_at=stamp,
        state=state,
        gold=gold,
        fedwatch=fedwatch,
        sofr_curve=sofr_curve,
        warnings=tuple(warnings),
    )


def error_cme_context(
    message: str,
    *,
    fetched_at: datetime,
) -> CmeContext:
    stamp = _utc(fetched_at).isoformat(timespec="seconds")
    text = redact_text(
        " ".join(str(message).split()), limit=CME_MAX_WARNING_CHARS
    )
    if not text:
        text = "CME market context is unavailable."
    return CmeContext(
        source=CME_SOURCE,
        source_url=CME_SOURCE_URL,
        fetched_at=stamp,
        state=DataState.ERROR,
        warnings=(text,),
    )


def refresh_cme_context(
    provider: CmeProvider,
    *,
    now: Callable[[], datetime] | None = None,
) -> CmeContext:
    clock = now or (lambda: datetime.now(timezone.utc))
    fetched_at = _utc(clock())
    warnings: list[str] = []

    def parse_section(
        name: str,
        path: str,
        parser: Callable[[object], _T],
    ) -> _T | None:
        try:
            return parser(provider.get_json(path))
        except Exception as exc:  # noqa: BLE001 - isolate one provider section
            warning = redact_text(
                f"{name} section unavailable: {exc}",
                limit=CME_MAX_WARNING_CHARS,
            )
            warnings.append(
                warning or f"{name} section unavailable: request failed."
            )
            return None

    gold = parse_section("Gold", "/gold", parse_gold_payload)
    fedwatch = parse_section(
        "FedWatch",
        "/fedwatch",
        lambda payload: parse_fedwatch_payload(
            payload, today=fetched_at.date()
        ),
    )
    sofr_curve = parse_section(
        "SOFR curve", "/sofr-curve", parse_sofr_payload
    )

    if gold is None and fedwatch is None and sofr_curve is None:
        detail = warnings[0] if warnings else "all sections failed."
        return error_cme_context(detail, fetched_at=fetched_at)
    return build_cme_context(
        gold=gold,
        fedwatch=fedwatch,
        sofr_curve=sofr_curve,
        fetched_at=fetched_at,
        warnings=tuple(warnings),
    )


def apply_cme_staleness(
    context: CmeContext,
    *,
    now: datetime,
    stale_after_days: int = CME_DEFAULT_STALE_AFTER_DAYS,
) -> CmeContext:
    if not isinstance(context, CmeContext):
        raise ValueError("context must be a CmeContext value.")
    if (
        isinstance(stale_after_days, bool)
        or not isinstance(stale_after_days, int)
        or not CME_MIN_STALE_AFTER_DAYS
        <= stale_after_days
        <= CME_MAX_STALE_AFTER_DAYS
    ):
        raise ValueError(
            "stale_after_days must be between "
            f"{CME_MIN_STALE_AFTER_DAYS} and {CME_MAX_STALE_AFTER_DAYS}."
        )
    if context.state not in (DataState.OK, DataState.STALE):
        return context
    base_warnings = tuple(
        warning
        for warning in context.warnings
        if not warning.startswith(CME_STALENESS_WARNING_PREFIX)
    )
    fetched = _parse_datetime(context.fetched_at)
    age = _utc(now) - fetched
    if age > timedelta(days=stale_after_days):
        age_days = age.total_seconds() / 86400
        warning = (
            f"{CME_STALENESS_WARNING_PREFIX}snapshot fetched "
            f"{context.fetched_at} is {age_days:.1f} days old "
            f"(threshold {stale_after_days}d)."
        )
        return replace(
            context,
            state=DataState.STALE,
            warnings=base_warnings + (warning,),
        )
    return replace(
        context,
        state=DataState.OK,
        warnings=base_warnings,
    )


def _parse_datetime(value: object) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be an ISO datetime.")
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError("timestamp must be an ISO datetime.") from None
    return _utc(parsed)


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "CME_STALENESS_WARNING_PREFIX",
    "CmeProvider",
    "apply_cme_staleness",
    "build_cme_context",
    "error_cme_context",
    "refresh_cme_context",
]

"""Interval-aware technical-analysis parameter profiles."""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from jarvis_ext.ta.types import TAParameters

FOUR_HOUR_STALE_AFTER_BARS: Final[float] = 20.0

_DEFAULT: Final[TAParameters] = TAParameters()
_WEEKLY: Final[TAParameters] = replace(_DEFAULT)
_FOUR_HOUR: Final[TAParameters] = replace(
    _DEFAULT,
    stale_after_bars=FOUR_HOUR_STALE_AFTER_BARS,
)
_PROFILES: Final[dict[str, TAParameters]] = {
    "1day": _DEFAULT,
    "1week": _WEEKLY,
    "4h": _FOUR_HOUR,
}


def resolve_ta_parameters(
    interval: str,
    *,
    base: TAParameters | None = None,
) -> TAParameters:
    """Resolve interval-specific TA parameters, honoring an explicit override."""

    if base is not None:
        return base
    key = interval.strip().lower() if isinstance(interval, str) else ""
    return _PROFILES.get(key, _DEFAULT)


__all__ = [
    "FOUR_HOUR_STALE_AFTER_BARS",
    "resolve_ta_parameters",
]

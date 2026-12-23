"""Read-only Fed market-path service with explicit states."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from jarvis_ext.intel.fed.effr import EffrProvider
from jarvis_ext.intel.fed.mpt import MPTProvider, MPTSnapshot
from jarvis_ext.intel.fed.types import (
    FED_FORWARD_WINDOW_COUNT,
    FED_MARKET_PATH_METHODOLOGY_VERSION,
    FED_MARKET_STALE_AFTER_DAYS,
    MPT_LICENSE_NOTE,
    MPT_SOURCE,
    MPT_SOURCE_URL,
    NY_FED_LICENSE_NOTE,
    NY_FED_SOURCE,
    NY_FED_SOURCE_URL,
    EffrSnapshot,
    FedMarketPath,
    FedMarketReport,
    FedQuarterWindow,
)
from jarvis_ext.intel.errors import IntelProviderError
from jarvis_ext.intel.fed.cache import load_fed_market_path
from jarvis_ext.intel.types import (
    DataState,
    Provenance,
    SourceRef,
)
from jarvis_ext.security.redaction import redact_text

MISSING_FED_PATH_WARNING = (
    "No cached Fed market path; run `jarvis intel fed --refresh --save`."
)
FED_STALENESS_WARNING_PREFIX = "Fed market path staleness: "
_COMBINED_SOURCE = f"{MPT_SOURCE}; {NY_FED_SOURCE}"
_TARGET_RANGE = re.compile(
    r"^\s*(-?\d+)\s*bps\s*-\s*(-?\d+)\s*bps\s*$"
)


def build_fed_market_path(
    snapshot: MPTSnapshot,
    effr: EffrSnapshot,
    *,
    fetched_at: datetime,
) -> FedMarketPath:
    now = _utc(fetched_at)
    latest = snapshot.latest
    forward = sorted(
        (
            window
            for window in latest.windows
            if window.reference_start >= latest.observation_date
        ),
        key=lambda window: window.reference_start,
    )
    selected = tuple(forward[:FED_FORWARD_WINDOW_COUNT])
    if len(selected) != FED_FORWARD_WINDOW_COUNT:
        raise IntelProviderError(
            "MPT latest observation has fewer than four forward quarterly "
            "windows."
        )
    target_ranges = {window.target_range for window in selected}
    if len(target_ranges) != 1:
        raise IntelProviderError(
            "MPT quarterly windows disagree on the current target range."
        )
    target_range = selected[0].target_range
    warnings: list[str] = []
    previous_date: str | None = None
    windows = selected
    if snapshot.previous is not None:
        previous_by_start = {
            window.reference_start: window
            for window in snapshot.previous.windows
        }
        repriced: list[FedQuarterWindow] = []
        matched = 0
        for window in selected:
            previous = previous_by_start.get(window.reference_start)
            if previous is None:
                repriced.append(window)
                continue
            repriced.append(_with_repricing(window, previous))
            matched += 1
        windows = tuple(repriced)
        if matched:
            previous_date = snapshot.previous.observation_date
        if matched == 0:
            warnings.append(
                "Previous MPT observation is missing matching quarterly "
                "windows; repricing omitted."
            )
        elif matched < len(selected):
            warnings.append(
                f"Previous MPT observation matched {matched} of "
                f"{len(selected)} quarterly windows; repricing omitted for "
                "unmatched windows."
            )
    else:
        warnings.append(
            "Previous MPT observation is unavailable; repricing omitted."
        )
    return FedMarketPath(
        observation_date=latest.observation_date,
        previous_observation_date=previous_date,
        target_range=target_range,
        windows=windows,
        effr=effr,
        state=DataState.OK,
        source=_COMBINED_SOURCE,
        source_url=MPT_SOURCE_URL,
        fetched_at=now.isoformat(timespec="seconds"),
        methodology_version=FED_MARKET_PATH_METHODOLOGY_VERSION,
        warnings=tuple(warnings),
    )


def _with_repricing(
    window: FedQuarterWindow,
    previous: FedQuarterWindow,
) -> FedQuarterWindow:
    return replace(
        window,
        delta_p_cut=round(window.p_cut - previous.p_cut, 2),
        delta_p_in_range=round(
            window.p_in_range - previous.p_in_range, 2
        ),
        delta_p_hike=round(window.p_hike - previous.p_hike, 2),
        delta_mean_bps=round(
            window.mean_rate_bps - previous.mean_rate_bps, 2
        ),
    )


def error_fed_market_path(
    message: str,
    *,
    fetched_at: datetime,
) -> FedMarketPath:
    stamp = _utc(fetched_at).isoformat(timespec="seconds")
    text = redact_text(" ".join(str(message).split()))
    if not text:
        text = "Fed market path is unavailable."
    return FedMarketPath(
        observation_date=None,
        previous_observation_date=None,
        target_range=None,
        windows=(),
        effr=None,
        state=DataState.ERROR,
        source=_COMBINED_SOURCE,
        source_url=MPT_SOURCE_URL,
        fetched_at=stamp,
        methodology_version=FED_MARKET_PATH_METHODOLOGY_VERSION,
        warnings=(text,),
    )


def apply_fed_market_path_staleness(
    section: FedMarketPath,
    *,
    now: datetime,
    stale_after_days: int = FED_MARKET_STALE_AFTER_DAYS,
) -> FedMarketPath:
    if not isinstance(section, FedMarketPath):
        raise ValueError("section must be a FedMarketPath value.")
    if (
        isinstance(stale_after_days, bool)
        or not isinstance(stale_after_days, int)
        or not 1 <= stale_after_days <= 365
    ):
        raise ValueError("stale_after_days must be between 1 and 365.")
    if section.state not in (DataState.OK, DataState.STALE):
        return section
    if section.observation_date is None or section.effr is None:
        return section
    current = _utc(now).date()
    base_warnings = tuple(
        warning
        for warning in section.warnings
        if not warning.startswith(FED_STALENESS_WARNING_PREFIX)
    )
    dynamic: list[str] = []
    observation_age = (
        current - date.fromisoformat(section.observation_date)
    ).days
    if observation_age > stale_after_days:
        dynamic.append(
            f"MPT observation {section.observation_date} is "
            f"{observation_age} days old (threshold {stale_after_days}d)."
        )
    effr_age = (
        current - date.fromisoformat(section.effr.effective_date)
    ).days
    if effr_age > stale_after_days:
        dynamic.append(
            f"NY Fed EFFR {section.effr.effective_date} is "
            f"{effr_age} days old (threshold {stale_after_days}d)."
        )
    if not _target_range_matches(section.target_range, section.effr):
        dynamic.append(
            f"MPT target range {section.target_range} differs from NY Fed "
            f"target range {section.effr.target_range_pct}."
        )
    if dynamic:
        warnings = base_warnings + tuple(
            FED_STALENESS_WARNING_PREFIX + item for item in dynamic
        )
        return replace(
            section,
            state=DataState.STALE,
            warnings=warnings,
        )
    return replace(
        section,
        state=DataState.OK,
        warnings=base_warnings,
    )


def _target_range_matches(
    target_range: str | None,
    effr: EffrSnapshot,
) -> bool:
    if target_range is None:
        return False
    match = _TARGET_RANGE.fullmatch(target_range)
    if match is None:
        return False
    lower_bps = int(match.group(1))
    upper_bps = int(match.group(2))
    return (
        abs(lower_bps / 100.0 - effr.target_lower_pct) < 1e-6
        and abs(upper_bps / 100.0 - effr.target_upper_pct) < 1e-6
    )


class FedMarketService:
    def __init__(
        self,
        *,
        mpt_provider: MPTProvider | None = None,
        effr_provider: EffrProvider | None = None,
        cache_path: str | Path | None = None,
        stale_after_days: int = FED_MARKET_STALE_AFTER_DAYS,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(stale_after_days, bool)
            or not isinstance(stale_after_days, int)
            or not 1 <= stale_after_days <= 365
        ):
            raise ValueError("stale_after_days must be between 1 and 365.")
        self._mpt_provider = mpt_provider
        self._effr_provider = effr_provider
        self._cache_path = cache_path
        self._stale_after_days = stale_after_days
        self._now = now or (lambda: datetime.now(timezone.utc))

    def build(self, *, refresh: bool = False) -> FedMarketReport:
        now = _utc(self._now())
        stamp = now.isoformat(timespec="seconds")
        if refresh:
            section = self._refresh(now)
        else:
            cached = load_fed_market_path(self._cache_path)
            section = (
                apply_fed_market_path_staleness(
                    cached,
                    now=now,
                    stale_after_days=self._stale_after_days,
                )
                if cached is not None
                else None
            )
        return FedMarketReport(
            as_of=stamp,
            methodology_version=FED_MARKET_PATH_METHODOLOGY_VERSION,
            market_path=section,
            provenance=self._provenance(section),
        )

    def _refresh(self, now: datetime) -> FedMarketPath:
        if self._mpt_provider is None or self._effr_provider is None:
            return error_fed_market_path(
                "No Fed market path provider is configured.",
                fetched_at=now,
            )
        try:
            snapshot = self._mpt_provider.fetch()
            effr = self._effr_provider.fetch(
                date.fromisoformat(snapshot.latest.observation_date)
            )
            section = build_fed_market_path(
                snapshot,
                effr,
                fetched_at=now,
            )
        except Exception as exc:
            return error_fed_market_path(
                _safe_error(exc, "Fed market path refresh failed."),
                fetched_at=now,
            )
        return apply_fed_market_path_staleness(
            section,
            now=now,
            stale_after_days=self._stale_after_days,
        )

    def _provenance(
        self,
        section: FedMarketPath | None,
    ) -> Provenance:
        if section is None:
            return Provenance(
                sources=(),
                state=DataState.MISSING,
                warnings=(MISSING_FED_PATH_WARNING,),
            )
        numeric = section.state in (DataState.OK, DataState.STALE)
        sources = (
            SourceRef(
                name=MPT_SOURCE,
                url=MPT_SOURCE_URL,
                as_of=section.observation_date if numeric else None,
                retrieved_at=section.fetched_at,
                license_note=MPT_LICENSE_NOTE,
            ),
            SourceRef(
                name=NY_FED_SOURCE,
                url=NY_FED_SOURCE_URL,
                as_of=(
                    section.effr.effective_date
                    if numeric and section.effr is not None
                    else None
                ),
                retrieved_at=section.fetched_at,
                license_note=NY_FED_LICENSE_NOTE,
            ),
        )
        return Provenance(
            sources=sources,
            state=section.state,
            warnings=section.warnings,
        )


def _safe_error(exc: Exception, fallback: str) -> str:
    text = redact_text(" ".join(str(exc).split()))
    return text or fallback


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "FED_STALENESS_WARNING_PREFIX",
    "MISSING_FED_PATH_WARNING",
    "FedMarketService",
    "apply_fed_market_path_staleness",
    "build_fed_market_path",
    "error_fed_market_path",
]

"""Read-only gold context service with explicit states."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

from jarvis_ext.intel.gold.cb_reserves import (
    CbReservesProvider,
    apply_staleness,
    error_cb_reserves,
)
from jarvis_ext.intel.gold.cross_currency import (
    CrossCurrencyProvider,
    apply_cross_currency_staleness,
    error_cross_currency,
)
from jarvis_ext.intel.gold.drivers import DriversProvider, error_drivers
from jarvis_ext.intel.store import (
    load_cb_reserves,
    load_cross_currency,
    load_drivers,
)
from jarvis_ext.intel.types import (
    CB_RESERVES_METHODOLOGY_VERSION,
    CROSS_CURRENCY_METHODOLOGY_VERSION,
    DRIVERS_METHODOLOGY_VERSION,
    ECB_EXR_LICENSE_NOTE,
    EIA_LICENSE_NOTE,
    FED_H15_LICENSE_NOTE,
    IMF_LICENSE_NOTE,
    TREASURY_LICENSE_NOTE,
    TWELVE_DATA_LICENSE_NOTE,
    YAHOO_LICENSE_NOTE,
    CbReserves,
    CrossCurrencyGold,
    DataState,
    GoldContextReport,
    GoldDriver,
    Provenance,
    SourceRef,
)
from jarvis_ext.security.redaction import redact_text

MISSING_CB_WARNING = (
    "No cached IMF IRFCL central-bank reserves; run "
    "`jarvis intel gold --refresh --save`."
)
MISSING_CROSS_WARNING = (
    "No cached cross-currency gold context; run "
    "`jarvis intel gold --refresh --save`."
)
MISSING_DRIVERS_WARNING = (
    "No cached gold market drivers; run "
    "`jarvis intel gold --refresh --save`."
)
_STATE_SEVERITY = {
    DataState.OK: 0,
    DataState.INSUFFICIENT_HISTORY: 1,
    DataState.MISSING: 2,
    DataState.STALE: 3,
    DataState.ERROR: 4,
}


class GoldContextService:
    def __init__(
        self,
        *,
        provider: CbReservesProvider | None = None,
        cb_reserves_path: str | Path | None = None,
        stale_after_days: int = 45,
        include_cb_reserves: bool = True,
        cross_currency_provider: CrossCurrencyProvider | None = None,
        cross_currency_path: str | Path | None = None,
        include_cross_currency: bool = False,
        fx_stale_after_days: int = 3,
        drivers_provider: DriversProvider | None = None,
        drivers_path: str | Path | None = None,
        include_drivers: bool = False,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(stale_after_days, bool)
            or not isinstance(stale_after_days, int)
            or not 1 <= stale_after_days <= 365
        ):
            raise ValueError("stale_after_days must be between 1 and 365.")
        if (
            isinstance(fx_stale_after_days, bool)
            or not isinstance(fx_stale_after_days, int)
            or not 1 <= fx_stale_after_days <= 365
        ):
            raise ValueError("fx_stale_after_days must be between 1 and 365.")
        for name, value in (
            ("include_cb_reserves", include_cb_reserves),
            ("include_cross_currency", include_cross_currency),
            ("include_drivers", include_drivers),
        ):
            if not isinstance(value, bool):
                raise ValueError(f"{name} must be a boolean.")
        self._provider = provider
        self._cb_reserves_path = cb_reserves_path
        self._stale_after_days = stale_after_days
        self._include_cb_reserves = include_cb_reserves
        self._cross_provider = cross_currency_provider
        self._cross_currency_path = cross_currency_path
        self._include_cross_currency = include_cross_currency
        self._fx_stale_after_days = fx_stale_after_days
        self._drivers_provider = drivers_provider
        self._drivers_path = drivers_path
        self._include_drivers = include_drivers
        self._now = now or (lambda: datetime.now(timezone.utc))

    def build(self, *, refresh: bool = False) -> GoldContextReport:
        now = _utc(self._now())
        stamp = now.isoformat(timespec="seconds")
        cb_section = (
            self._build_cb(refresh=refresh, now=now)
            if self._include_cb_reserves
            else None
        )
        cross_entries = (
            self._build_cross(refresh=refresh, now=now)
            if self._include_cross_currency
            else ()
        )
        drivers = (
            self._build_drivers(refresh=refresh, now=now)
            if self._include_drivers
            else ()
        )
        provenance = self._provenance(cb_section, cross_entries, drivers)
        return GoldContextReport(
            as_of=stamp,
            methodology_version=self._methodology_version(),
            cb_reserves=cb_section,
            provenance=provenance,
            cross_currency=cross_entries,
            drivers=drivers,
        )

    def _methodology_version(self) -> str:
        if self._include_cb_reserves:
            return CB_RESERVES_METHODOLOGY_VERSION
        versions: list[str] = []
        if self._include_cross_currency:
            versions.append(CROSS_CURRENCY_METHODOLOGY_VERSION)
        if self._include_drivers:
            versions.append(DRIVERS_METHODOLOGY_VERSION)
        return "+".join(versions) or CB_RESERVES_METHODOLOGY_VERSION

    def _build_cb(
        self,
        *,
        refresh: bool,
        now: datetime,
    ) -> CbReserves | None:
        if refresh:
            if self._provider is None:
                return error_cb_reserves(
                    "No IMF IRFCL provider is configured.",
                    fetched_at=now,
                )
            try:
                section = self._provider.fetch()
            except Exception as exc:
                return error_cb_reserves(
                    _safe_error(exc, "IMF IRFCL request failed."),
                    fetched_at=now,
                )
            return apply_staleness(
                section,
                now=now,
                stale_after_days=self._stale_after_days,
            )
        cached = load_cb_reserves(self._cb_reserves_path)
        if cached is None:
            return None
        return apply_staleness(
            cached,
            now=now,
            stale_after_days=self._stale_after_days,
        )

    def _build_cross(
        self,
        *,
        refresh: bool,
        now: datetime,
    ) -> tuple[CrossCurrencyGold, ...]:
        if refresh:
            if self._cross_provider is None:
                return error_cross_currency(
                    "No ECB EXR/provider is configured for cross-currency gold.",
                    fetched_at=now,
                )
            try:
                entries = self._cross_provider.fetch()
            except Exception as exc:
                return error_cross_currency(
                    _safe_error(exc, "Cross-currency provider failed."),
                    fetched_at=now,
                )
            return apply_cross_currency_staleness(
                entries,
                now=now,
                stale_after_days=self._fx_stale_after_days,
            )
        cached = load_cross_currency(self._cross_currency_path)
        if cached is None:
            return ()
        return apply_cross_currency_staleness(
            cached,
            now=now,
            stale_after_days=self._fx_stale_after_days,
        )

    def _build_drivers(
        self,
        *,
        refresh: bool,
        now: datetime,
    ) -> tuple[GoldDriver, ...]:
        if refresh:
            if self._drivers_provider is None:
                return error_drivers(
                    "No market drivers provider is configured.",
                    fetched_at=now,
                )
            try:
                return self._drivers_provider.fetch()
            except Exception as exc:
                return error_drivers(
                    _safe_error(exc, "Market drivers provider failed."),
                    fetched_at=now,
                )
        cached = load_drivers(self._drivers_path)
        return cached if cached is not None else ()

    def _provenance(
        self,
        cb_section: CbReserves | None,
        cross_entries: tuple[CrossCurrencyGold, ...],
        drivers: tuple[GoldDriver, ...],
    ) -> Provenance:
        sources: list[SourceRef] = []
        states: list[DataState] = []
        warnings: list[str] = []
        if self._include_cb_reserves:
            if cb_section is None:
                states.append(DataState.MISSING)
                warnings.append(MISSING_CB_WARNING)
            else:
                sources.append(
                    SourceRef(
                        name=cb_section.source,
                        url=cb_section.source_url,
                        as_of=cb_section.as_of_month,
                        retrieved_at=cb_section.fetched_at,
                        license_note=IMF_LICENSE_NOTE,
                    )
                )
                states.append(cb_section.state)
                warnings.extend(cb_section.warnings)
        if self._include_cross_currency:
            if not cross_entries:
                states.append(DataState.MISSING)
                warnings.append(MISSING_CROSS_WARNING)
            else:
                for entry in cross_entries:
                    states.append(entry.state)
                    warnings.extend(entry.warnings)
                    _append_source(
                        sources,
                        name=entry.gold_source,
                        url=entry.gold_source_url,
                        as_of=entry.gold_date,
                        retrieved_at=entry.fetched_at,
                        license_note=_license_for_source(entry.gold_source),
                    )
                    _append_source(
                        sources,
                        name=entry.fx_source,
                        url=entry.fx_source_url,
                        as_of=entry.fx_date,
                        retrieved_at=entry.fetched_at,
                        license_note=ECB_EXR_LICENSE_NOTE,
                    )
        if self._include_drivers:
            if not drivers:
                states.append(DataState.MISSING)
                warnings.append(MISSING_DRIVERS_WARNING)
            else:
                for driver in drivers:
                    states.append(driver.state)
                    warnings.extend(driver.warnings)
                    _append_source(
                        sources,
                        name=driver.source,
                        url=driver.source_url,
                        as_of=driver.as_of,
                        retrieved_at=driver.fetched_at,
                        license_note=_license_for_source(driver.source),
                    )
        return Provenance(
            sources=tuple(sources),
            state=_report_state(
                states,
                include_cb_reserves=self._include_cb_reserves,
                cb_state=cb_section.state if cb_section is not None else None,
            ),
            warnings=_dedupe(warnings),
        )


def _append_source(
    sources: list[SourceRef],
    *,
    name: str,
    url: str,
    as_of: str | None,
    retrieved_at: str,
    license_note: str,
) -> None:
    if name.strip().lower() == "unavailable":
        return
    candidate = SourceRef(
        name=name,
        url=url,
        as_of=as_of,
        retrieved_at=retrieved_at,
        license_note=license_note,
    )
    key = (
        candidate.name,
        candidate.url,
        candidate.as_of,
        candidate.license_note,
    )
    if any(
        (item.name, item.url, item.as_of, item.license_note) == key
        for item in sources
    ):
        return
    sources.append(candidate)


def _license_for_source(source: str) -> str:
    lowered = source.lower()
    if "imf" in lowered:
        return IMF_LICENSE_NOTE
    if "ecb" in lowered:
        return ECB_EXR_LICENSE_NOTE
    if "h15" in lowered or "federal reserve" in lowered:
        return FED_H15_LICENSE_NOTE
    if "treasury" in lowered:
        return TREASURY_LICENSE_NOTE
    if "eia" in lowered or "energy information" in lowered:
        return EIA_LICENSE_NOTE
    if "yahoo" in lowered:
        return YAHOO_LICENSE_NOTE
    if "twelve" in lowered:
        return TWELVE_DATA_LICENSE_NOTE
    return "Context only; source attribution unavailable."


def _aggregate_state(states: Sequence[DataState]) -> DataState:
    if not states:
        return DataState.OK
    return max(states, key=lambda state: _STATE_SEVERITY[state])


def _report_state(
    states: Sequence[DataState],
    *,
    include_cb_reserves: bool,
    cb_state: DataState | None,
) -> DataState:
    if include_cb_reserves:
        return cb_state if cb_state is not None else DataState.MISSING
    return _aggregate_state(states)


def _dedupe(items: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)


def _safe_error(exc: Exception, fallback: str) -> str:
    text = redact_text(" ".join(str(exc).split()))
    return text or fallback


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "MISSING_CB_WARNING",
    "MISSING_CROSS_WARNING",
    "MISSING_DRIVERS_WARNING",
    "GoldContextService",
]

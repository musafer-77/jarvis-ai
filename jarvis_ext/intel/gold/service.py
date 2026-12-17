"""Read-only gold context service with explicit states."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from jarvis_ext.intel.errors import IntelError
from jarvis_ext.intel.gold.cb_reserves import (
    CbReservesProvider,
    apply_staleness,
    error_cb_reserves,
)
from jarvis_ext.intel.store import load_cb_reserves
from jarvis_ext.intel.types import (
    CB_RESERVES_METHODOLOGY_VERSION,
    IMF_LICENSE_NOTE,
    CbReserves,
    DataState,
    GoldContextReport,
    Provenance,
    SourceRef,
)

MISSING_CB_WARNING = (
    "No cached IMF IRFCL central-bank reserves; run "
    "`jarvis intel gold --refresh --save`."
)


class GoldContextService:
    def __init__(
        self,
        *,
        provider: CbReservesProvider | None = None,
        cb_reserves_path: str | Path | None = None,
        stale_after_days: int = 45,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(stale_after_days, bool)
            or not isinstance(stale_after_days, int)
            or not 1 <= stale_after_days <= 365
        ):
            raise ValueError("stale_after_days must be between 1 and 365.")
        self._provider = provider
        self._cb_reserves_path = cb_reserves_path
        self._stale_after_days = stale_after_days
        self._now = now or (lambda: datetime.now(timezone.utc))

    def build(self, *, refresh: bool = False) -> GoldContextReport:
        now = _utc(self._now())
        stamp = now.isoformat(timespec="seconds")
        if refresh:
            if self._provider is None:
                section = error_cb_reserves(
                    "No IMF IRFCL provider is configured.",
                    fetched_at=now,
                )
            else:
                try:
                    section = self._provider.fetch()
                except IntelError as exc:
                    section = error_cb_reserves(str(exc), fetched_at=now)
                else:
                    section = apply_staleness(
                        section,
                        now=now,
                        stale_after_days=self._stale_after_days,
                    )
            return self._report(stamp, section)
        cached = load_cb_reserves(self._cb_reserves_path)
        if cached is None:
            provenance = Provenance(
                sources=(),
                state=DataState.MISSING,
                warnings=(MISSING_CB_WARNING,),
            )
            return GoldContextReport(
                as_of=stamp,
                methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
                cb_reserves=None,
                provenance=provenance,
            )
        section = apply_staleness(
            cached,
            now=now,
            stale_after_days=self._stale_after_days,
        )
        return self._report(stamp, section)

    def _report(self, stamp: str, section: CbReserves) -> GoldContextReport:
        provenance = Provenance(
            sources=(
                SourceRef(
                    name=section.source,
                    url=section.source_url,
                    as_of=section.as_of_month,
                    retrieved_at=section.fetched_at,
                    license_note=IMF_LICENSE_NOTE,
                ),
            ),
            state=section.state,
            warnings=section.warnings,
        )
        return GoldContextReport(
            as_of=stamp,
            methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
            cb_reserves=section,
            provenance=provenance,
        )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "MISSING_CB_WARNING",
    "GoldContextService",
]

"""Deterministic 30-observation gold driver correlations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Callable, Protocol, Sequence

from jarvis_ext.data.macro import MacroProvider
from jarvis_ext.data.price import PriceError, PriceProvider, PriceSeries
from jarvis_ext.intel.types import (
    DRIVERS_METHODOLOGY_VERSION,
    DRIVERS_MIN_OBSERVATIONS,
    DataState,
    GoldDriver,
)
from jarvis_ext.security.redaction import redact_text

DRIVER_OUTPUTSIZE = 90
DRIVER_MACRO_RANGE = "3mo"
_CORRELATION_RETURN_WINDOW = DRIVERS_MIN_OBSERVATIONS


@dataclass(frozen=True, slots=True)
class _DriverSpec:
    key: str
    symbol: str
    label: str
    source_url: str
    optional: bool = False


_DRIVER_SPECS: tuple[_DriverSpec, ...] = (
    _DriverSpec(
        key="DXY",
        symbol="DXY",
        label="US Dollar Index proxy",
        source_url="https://finance.yahoo.com/quote/DX-Y.NYB/",
    ),
    _DriverSpec(
        key="US10Y",
        symbol="US10Y",
        label="10-year Treasury constant maturity",
        source_url="https://www.federalreserve.gov/releases/h15/",
    ),
    _DriverSpec(
        key="OIL",
        symbol="OIL",
        label="WTI crude oil spot",
        source_url="https://www.eia.gov/opendata/",
    ),
    _DriverSpec(
        key="XAG/USD",
        symbol="XAG/USD",
        label="Silver spot",
        source_url="https://twelvedata.com/",
        optional=True,
    ),
)
_SPEC_BY_KEY = {spec.key: spec for spec in _DRIVER_SPECS}


class DriversProvider(Protocol):
    def fetch(self) -> tuple[GoldDriver, ...]: ...

    def close(self) -> None: ...


class _InsufficientHistory(ValueError):
    def __init__(self, available: int) -> None:
        super().__init__("insufficient paired observations")
        self.available = available


class MarketDriversProvider:
    def __init__(
        self,
        *,
        price_provider: PriceProvider,
        macro_provider: MacroProvider,
        now: Callable[[], datetime] | None = None,
        outputsize: int = DRIVER_OUTPUTSIZE,
    ) -> None:
        if (
            isinstance(outputsize, bool)
            or not isinstance(outputsize, int)
            or not 1 <= outputsize <= 5000
        ):
            raise ValueError("outputsize must be between 1 and 5000.")
        self._price_provider = price_provider
        self._macro_provider = macro_provider
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._outputsize = outputsize

    def close(self) -> None:
        for provider in (self._price_provider, self._macro_provider):
            close = getattr(provider, "close", None)
            if callable(close):
                close()

    def fetch(self) -> tuple[GoldDriver, ...]:
        fetched_at = _utc(self._now())
        stamp = fetched_at.isoformat(timespec="seconds")
        try:
            gold_series = self._price_provider.time_series(
                "XAU/USD",
                interval="1day",
                outputsize=self._outputsize,
            )
            gold_points = _points(gold_series, positive=True)
        except (PriceError, ValueError) as exc:
            return error_drivers(
                f"XAU/USD daily series unavailable: {exc}",
                fetched_at=fetched_at,
            )
        if not gold_points:
            return error_drivers(
                "XAU/USD daily series has no usable observations.",
                fetched_at=fetched_at,
            )
        drivers: list[GoldDriver] = []
        for spec in _DRIVER_SPECS:
            if spec.key == "XAG/USD":
                continue
            try:
                series = self._macro_provider.time_series(
                    spec.key,
                    range_=DRIVER_MACRO_RANGE,
                    interval="1d",
                )
            except (PriceError, ValueError) as exc:
                drivers.append(
                    _error_driver(
                        spec,
                        f"Driver series unavailable: {exc}",
                        fetched_at=fetched_at,
                    )
                )
                continue
            drivers.append(
                _build_driver(
                    spec,
                    series,
                    gold_points,
                    fetched_at=stamp,
                    fetched_at_dt=fetched_at,
                )
            )
        silver_spec = _SPEC_BY_KEY["XAG/USD"]
        try:
            silver_series = self._price_provider.time_series(
                "XAG/USD",
                interval="1day",
                outputsize=self._outputsize,
            )
            drivers.append(
                _build_driver(
                    silver_spec,
                    silver_series,
                    gold_points,
                    fetched_at=stamp,
                    fetched_at_dt=fetched_at,
                )
            )
        except (PriceError, ValueError):
            pass
        return tuple(drivers)


def _build_driver(
    spec: _DriverSpec,
    series: PriceSeries,
    gold_points: Sequence[tuple[str, float]],
    *,
    fetched_at: str,
    fetched_at_dt: datetime,
) -> GoldDriver:
    try:
        points = _points(series, positive=False)
    except ValueError as exc:
        return _error_driver(spec, str(exc), fetched_at=fetched_at_dt)
    if not points:
        return _error_driver(
            spec,
            "Driver series has no usable observations.",
            fetched_at=fetched_at_dt,
        )
    source = series.source or "unknown"
    meta = getattr(series, "meta", None)
    actual_url = meta.get("source_url") if isinstance(meta, dict) else None
    source_url = actual_url if isinstance(actual_url, str) and actual_url else spec.source_url
    latest_date, latest_value = points[-1]
    if len(points) < 2 or points[-2][1] == 0:
        return _error_driver(
            spec,
            "Driver series does not have a usable previous observation.",
            fetched_at=fetched_at_dt,
            source=source,
            source_url=source_url,
        )
    previous = points[-2][1]
    change_pct = (latest_value - previous) / abs(previous) * 100.0
    if not math.isfinite(change_pct):
        return _error_driver(
            spec,
            "Driver change percent is not finite.",
            fetched_at=fetched_at_dt,
            source=source,
            source_url=source_url,
        )
    try:
        correlation, observations = _correlation(gold_points, points)
    except _InsufficientHistory as exc:
        return _insufficient_driver(
            spec,
            available=exc.available,
            as_of=latest_date,
            source=source,
            source_url=source_url,
            fetched_at=fetched_at_dt,
        )
    except ValueError as exc:
        return _error_driver(
            spec,
            str(exc),
            fetched_at=fetched_at_dt,
            source=source,
            source_url=source_url,
        )
    return GoldDriver(
        symbol=spec.symbol,
        label=spec.label,
        value=round(latest_value, 6),
        change_pct=round(change_pct, 4),
        correlation_30d=round(correlation, 4),
        observations=observations,
        as_of=latest_date,
        state=DataState.OK,
        source=source,
        source_url=source_url,
        fetched_at=fetched_at,
        methodology_version=DRIVERS_METHODOLOGY_VERSION,
    )


def pearson_correlation(
    xs: Sequence[float],
    ys: Sequence[float],
) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("correlation requires two equal-length series.")
    values_x = [float(value) for value in xs]
    values_y = [float(value) for value in ys]
    if any(not math.isfinite(value) for value in values_x + values_y):
        raise ValueError("correlation values must be finite.")
    mean_x = sum(values_x) / len(values_x)
    mean_y = sum(values_y) / len(values_y)
    covariance = sum(
        (x - mean_x) * (y - mean_y)
        for x, y in zip(values_x, values_y)
    )
    variance_x = sum((x - mean_x) ** 2 for x in values_x)
    variance_y = sum((y - mean_y) ** 2 for y in values_y)
    if variance_x <= 0 or variance_y <= 0:
        raise ValueError(
            "correlation is undefined when either series has zero variance."
        )
    corr = covariance / math.sqrt(variance_x * variance_y)
    return max(-1.0, min(1.0, corr))


def error_drivers(
    message: str,
    *,
    fetched_at: datetime,
) -> tuple[GoldDriver, ...]:
    return tuple(
        _error_driver(spec, message, fetched_at=fetched_at)
        for spec in _DRIVER_SPECS
        if not spec.optional
    )


def _error_driver(
    spec: _DriverSpec,
    message: str,
    *,
    fetched_at: datetime,
    source: str = "unavailable",
    source_url: str | None = None,
) -> GoldDriver:
    return GoldDriver(
        symbol=spec.symbol,
        label=spec.label,
        value=None,
        change_pct=None,
        correlation_30d=None,
        observations=None,
        as_of=None,
        state=DataState.ERROR,
        source=source,
        source_url=source_url or spec.source_url,
        fetched_at=_utc(fetched_at).isoformat(timespec="seconds"),
        methodology_version=DRIVERS_METHODOLOGY_VERSION,
        warnings=(_safe_message(message, "Driver series is unavailable."),),
    )


def _insufficient_driver(
    spec: _DriverSpec,
    *,
    available: int,
    as_of: str | None,
    source: str,
    source_url: str,
    fetched_at: datetime,
) -> GoldDriver:
    warning = (
        f"Fewer than {DRIVERS_MIN_OBSERVATIONS} paired daily return "
        "observations (requires 31 aligned daily closes); "
        f"available: {available}."
    )
    return GoldDriver(
        symbol=spec.symbol,
        label=spec.label,
        value=None,
        change_pct=None,
        correlation_30d=None,
        observations=None,
        as_of=as_of,
        state=DataState.INSUFFICIENT_HISTORY,
        source=source,
        source_url=source_url,
        fetched_at=_utc(fetched_at).isoformat(timespec="seconds"),
        methodology_version=DRIVERS_METHODOLOGY_VERSION,
        warnings=(warning,),
    )


def _correlation(
    gold_points: Sequence[tuple[str, float]],
    driver_points: Sequence[tuple[str, float]],
) -> tuple[float, int]:
    gold = dict(gold_points)
    driver = dict(driver_points)
    common = sorted(set(gold) & set(driver))
    if len(common) > _CORRELATION_RETURN_WINDOW + 1:
        common = common[-_CORRELATION_RETURN_WINDOW - 1 :]
    gold_returns: list[float] = []
    driver_returns: list[float] = []
    for previous_date, current_date in zip(common, common[1:]):
        g0 = gold[previous_date]
        g1 = gold[current_date]
        d0 = driver[previous_date]
        d1 = driver[current_date]
        if g0 <= 0 or g1 <= 0 or d0 <= 0 or d1 <= 0:
            continue
        gold_returns.append((g1 - g0) / g0)
        driver_returns.append((d1 - d0) / d0)
    if len(gold_returns) < DRIVERS_MIN_OBSERVATIONS:
        raise _InsufficientHistory(len(gold_returns))
    gold_returns = gold_returns[-DRIVERS_MIN_OBSERVATIONS:]
    driver_returns = driver_returns[-DRIVERS_MIN_OBSERVATIONS:]
    return (
        pearson_correlation(gold_returns, driver_returns),
        DRIVERS_MIN_OBSERVATIONS,
    )


def _points(
    series: PriceSeries,
    *,
    positive: bool,
) -> list[tuple[str, float]]:
    bars = getattr(series, "bars", None)
    if not isinstance(bars, (list, tuple)):
        raise ValueError("Price series is invalid.")
    result: list[tuple[str, float]] = []
    for bar in bars:
        moment = str(getattr(bar, "datetime", "")).strip()[:10]
        try:
            date.fromisoformat(moment)
        except ValueError:
            continue
        close = getattr(bar, "close", None)
        if isinstance(close, bool) or not isinstance(close, (int, float)):
            continue
        value = float(close)
        if not math.isfinite(value):
            continue
        if positive and value <= 0:
            continue
        result.append((moment, value))
    result.sort(key=lambda item: item[0])
    return result


def _safe_message(message: str, fallback: str) -> str:
    text = redact_text(" ".join(str(message).split()))
    return text or fallback


def build_drivers_provider(
    *,
    now: Callable[[], datetime] | None = None,
) -> MarketDriversProvider:
    from jarvis_ext.data import get_macro_provider, get_price_provider

    return MarketDriversProvider(
        price_provider=get_price_provider(),
        macro_provider=get_macro_provider(),
        now=now,
    )


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "DRIVER_MACRO_RANGE",
    "DRIVER_OUTPUTSIZE",
    "DriversProvider",
    "MarketDriversProvider",
    "build_drivers_provider",
    "error_drivers",
    "pearson_correlation",
]

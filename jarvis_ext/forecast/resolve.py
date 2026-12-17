"""Deterministic YES/NO/VOID resolution from stored forecast evidence."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable, Iterable

from jarvis_ext.data.price import PriceBar, PriceProvider, PriceSeries
from jarvis_ext.forecast.types import (
    RESOLUTION_METHODOLOGY_VERSION,
    SUPPORTED_INTERVAL,
    Forecast,
    ForecastResolutionReport,
    Resolution,
)

DEFAULT_RESOLVE_OUTPUTSIZE = 250


class ForecastResolver:
    def __init__(
        self,
        provider: PriceProvider,
        *,
        outputsize: int = DEFAULT_RESOLVE_OUTPUTSIZE,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(outputsize, bool)
            or not isinstance(outputsize, int)
            or not 1 <= outputsize <= 5000
        ):
            raise ValueError("outputsize must be between 1 and 5000.")
        self.provider = provider
        self.outputsize = outputsize
        self._now = now or (lambda: datetime.now(timezone.utc))

    def resolve(
        self,
        forecasts: Iterable[Forecast],
    ) -> ForecastResolutionReport:
        rows = tuple(forecasts)
        if not rows:
            return ForecastResolutionReport()
        current = _utc(self._now())
        timestamp = current.isoformat(timespec="seconds")
        today = current.date()
        cache: dict[str, PriceSeries | Exception] = {}
        resolutions: list[Resolution] = []
        warnings: list[str] = []
        for forecast in rows:
            deadline = date.fromisoformat(forecast.deadline)
            if deadline > today:
                continue
            if forecast.symbol not in cache:
                try:
                    cache[forecast.symbol] = self.provider.time_series(
                        forecast.symbol,
                        interval=SUPPORTED_INTERVAL,
                        outputsize=self.outputsize,
                    )
                except Exception as exc:
                    cache[forecast.symbol] = exc
                    warnings.append(
                        f"{forecast.symbol}: price series unavailable: {exc}"
                    )
            series = cache[forecast.symbol]
            if isinstance(series, Exception):
                continue
            resolution, warning = _resolve_one(
                forecast,
                series,
                deadline,
                timestamp,
            )
            if resolution is not None:
                resolutions.append(resolution)
            if warning is not None:
                warnings.append(warning)
        return ForecastResolutionReport(
            resolutions=tuple(resolutions),
            warnings=tuple(warnings),
        )


def _resolve_one(
    forecast: Forecast,
    series: PriceSeries,
    deadline: date,
    resolved_at: str,
) -> tuple[Resolution | None, str | None]:
    bars = _completed_bars(series)
    baseline_date = date.fromisoformat(forecast.baseline_date)
    if not bars:
        return None, (
            f"{forecast.symbol}: price series has no completed bars; "
            f"forecast {forecast.forecast_id} remains pending."
        )
    dated = [(_bar_date(bar), bar) for bar in bars]
    dated = [(day, bar) for day, bar in dated if day is not None]
    if not dated:
        return None, (
            f"{forecast.symbol}: price series has no dated completed bars; "
            f"forecast {forecast.forecast_id} remains pending."
        )
    first_date = dated[0][0]
    last_date = dated[-1][0]
    baseline = next(
        (bar for day, bar in dated if day == baseline_date),
        None,
    )
    if baseline is None:
        if first_date > baseline_date:
            return _void(
                forecast,
                resolved_at,
                series.source,
                "baseline bar is older than the fetched window.",
            ), None
        if last_date < baseline_date:
            return None, (
                f"{forecast.symbol}: baseline bar is not available yet; "
                f"forecast {forecast.forecast_id} remains pending."
            )
        return _void(
            forecast,
            resolved_at,
            series.source,
            "baseline bar was not found in the price series.",
        ), None
    target = next(
        (bar for day, bar in dated if day >= deadline),
        None,
    )
    if target is None:
        if last_date < deadline:
            return None, (
                f"{forecast.symbol}: target bar is not available yet; "
                f"forecast {forecast.forecast_id} remains pending."
            )
        return _void(
            forecast,
            resolved_at,
            series.source,
            "deadline has passed but no target bar could be identified.",
        ), None
    target_date = _bar_date(target)
    if target_date is None:
        return _void(
            forecast,
            resolved_at,
            series.source,
            "target bar has no usable date.",
        ), None
    outcome = "yes" if target.close > forecast.baseline_close else "no"
    return_pct = (
        (target.close - forecast.baseline_close)
        / forecast.baseline_close
        * 100.0
    )
    evidence = {
        "forecast_id": forecast.forecast_id,
        "rule_id": forecast.rule_id,
        "rule_version": forecast.rule_version,
        "symbol": forecast.symbol,
        "deadline": forecast.deadline,
        "baseline_date": forecast.baseline_date,
        "baseline_close": forecast.baseline_close,
        "baseline_bar_close": baseline.close,
        "target_date": target_date.isoformat(),
        "target_close": target.close,
        "return_pct": return_pct,
        "outcome": outcome,
        "source": series.source,
        "methodology_version": RESOLUTION_METHODOLOGY_VERSION,
    }
    return Resolution(
        forecast_id=forecast.forecast_id,
        forecast_revision=forecast.revision,
        status=outcome,  # type: ignore[arg-type]
        resolved_at=resolved_at,
        evidence=evidence,
    ), None


def _void(
    forecast: Forecast,
    resolved_at: str,
    source: str,
    reason: str,
) -> Resolution:
    evidence = {
        "forecast_id": forecast.forecast_id,
        "rule_id": forecast.rule_id,
        "rule_version": forecast.rule_version,
        "symbol": forecast.symbol,
        "deadline": forecast.deadline,
        "baseline_date": forecast.baseline_date,
        "baseline_close": forecast.baseline_close,
        "reason": reason,
        "source": source,
        "methodology_version": RESOLUTION_METHODOLOGY_VERSION,
    }
    return Resolution(
        forecast_id=forecast.forecast_id,
        forecast_revision=forecast.revision,
        status="void",
        resolved_at=resolved_at,
        evidence=evidence,
    )


def _completed_bars(series: PriceSeries) -> list[PriceBar]:
    bars = sorted(series.bars, key=lambda bar: bar.datetime)
    fetched_date = _parse_date(series.fetched_at)
    if fetched_date is None:
        return bars
    return [
        bar
        for bar in bars
        if (day := _bar_date(bar)) is None or day < fetched_date
    ]


def _bar_date(bar: PriceBar) -> date | None:
    return _parse_date(bar.datetime)


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = ["DEFAULT_RESOLVE_OUTPUTSIZE", "ForecastResolver"]

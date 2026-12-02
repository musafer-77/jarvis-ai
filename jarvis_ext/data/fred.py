"""FRED CSV macro provider for US Treasury yields."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from jarvis_ext.data.macro import MACRO_SYMBOLS, MacroSpec, normalize_macro
from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
    to_float,
    utc_now,
    validate_macro_quote,
    validate_macro_series,
)

_BASE_URL = "https://fred.stlouisfed.org"
_PATH = "/graph/fredgraph.csv"
_USER_AGENT = "JARVIS/0.1 (local research)"
_DAILY_INTERVALS = frozenset({"1d", "1day"})
_QUOTE_RANGE = "5d"
_RANGE_DAYS = {
    "1d": 10,
    "5d": 10,
    "1w": 14,
    "1mo": 35,
    "3mo": 100,
    "6mo": 190,
    "1y": 370,
    "2y": 740,
    "5y": 1830,
    "10y": 3650,
}


def _range_start(range_: str) -> str:
    text = range_.strip().lower() if isinstance(range_, str) else ""
    if text in {"max", "all"}:
        return "1900-01-01"
    days = _RANGE_DAYS.get(text)
    if days is None:
        allowed = ", ".join(sorted(_RANGE_DAYS))
        raise ValueError(f"range must be one of: {allowed}, max.")
    today = datetime.now(timezone.utc).date()
    return (today - timedelta(days=days)).isoformat()


def _validate_daily(interval: str) -> str:
    text = interval.strip().lower() if isinstance(interval, str) else ""
    if text not in _DAILY_INTERVALS:
        raise ValueError("FRED macro data is daily; interval must be 1d or 1day.")
    return "1day"


def _fred_spec(resolved: str) -> tuple[MacroSpec, str]:
    spec = MACRO_SYMBOLS[resolved]
    if spec.fred_series is None:
        raise PriceError(f"FRED has no series for {resolved}; use Yahoo.")
    return spec, spec.fred_series


def _parse_csv(text: str, series_id: str) -> tuple[tuple[str, float], ...]:
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        raise PriceError(f"FRED returned an empty response for {series_id}.") from None
    if len(header) < 2 or header[0].strip().lstrip("\ufeff") != "observation_date":
        raise PriceError(f"FRED returned an unexpected CSV header for {series_id}.")
    values: dict[str, float] = {}
    for row in reader:
        if len(row) < 2:
            continue
        raw_date = row[0].strip()
        raw_value = row[1].strip()
        if not raw_date or not raw_value:
            continue
        value = to_float(raw_value)
        if value is None:
            continue
        try:
            moment = date.fromisoformat(raw_date)
        except ValueError:
            continue
        values[moment.isoformat()] = value
    if not values:
        raise PriceError(f"FRED returned no usable observations for {series_id}.")
    return tuple((moment, values[moment]) for moment in sorted(values))


class FredMacroProvider:
    """Macro provider backed by the public FRED CSV endpoint."""

    name = "fred_macro"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BASE_URL,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "text/csv"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "FredMacroProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(self, series_id: str, cosd: str) -> str:
        try:
            response = self._client.get(
                _PATH, params={"id": series_id, "cosd": cosd}
            )
        except httpx.TimeoutException:
            raise PriceError("FRED did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("FRED could not be reached.") from None
        if response.status_code != 200:
            raise PriceError(
                f"FRED returned HTTP {response.status_code} for {series_id}."
            )
        text = response.text
        if not text.strip():
            raise PriceError(f"FRED returned an empty response for {series_id}.")
        return text

    def _bars(
        self, resolved: str, range_: str
    ) -> tuple[MacroSpec, str, tuple[PriceBar, ...]]:
        spec, series_id = _fred_spec(resolved)
        text = self._request(series_id, _range_start(range_))
        observations = _parse_csv(text, series_id)
        bars = tuple(
            PriceBar(
                datetime=moment,
                open=value,
                high=value,
                low=value,
                close=value,
                volume=None,
            )
            for moment, value in observations
        )
        return spec, series_id, bars

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec, series_id, bars = self._bars(resolved, _QUOTE_RANGE)
        latest = bars[-1]
        previous = bars[-2] if len(bars) > 1 else None
        change = latest.close - previous.close if previous is not None else None
        percent_change = (
            change / previous.close * 100.0
            if change is not None and previous is not None and previous.close != 0
            else None
        )
        quote = PriceQuote(
            symbol=resolved,
            price=latest.close,
            source=self.name,
            fetched_at=utc_now(),
            name=spec.instrument or f"FRED {series_id}",
            change=change,
            percent_change=percent_change,
            extra={
                "as_of": latest.datetime,
                "macro": resolved,
                "kind": spec.kind,
                "unit": spec.unit,
                "tenor": spec.tenor,
                "instrument": spec.instrument,
                "provider_series": series_id,
                "previous_close": previous.close if previous is not None else None,
            },
        )
        return validate_macro_quote(quote)

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        resolved = normalize_macro(key)
        canonical = _validate_daily(interval)
        spec, series_id, bars = self._bars(resolved, range_)
        series = PriceSeries(
            symbol=resolved,
            interval=canonical,
            source=self.name,
            fetched_at=utc_now(),
            bars=bars,
            meta={
                "range": range_,
                "macro": resolved,
                "kind": spec.kind,
                "unit": spec.unit,
                "tenor": spec.tenor,
                "instrument": spec.instrument,
                "provider_series": series_id,
            },
        )
        return validate_macro_series(series)

    def health(self) -> bool:
        try:
            self.quote("US10Y")
        except (PriceError, ValueError):
            return False
        return True


__all__ = ["FredMacroProvider"]

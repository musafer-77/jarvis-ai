"""US Treasury daily CSV macro provider for fallback Treasury yields."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from typing import Any, Callable

import httpx

from jarvis_ext.data.macro import (
    MACRO_SYMBOLS,
    MacroSpec,
    macro_daily_interval,
    macro_meta,
    macro_quote_from_points,
    macro_range_start,
    macro_series_from_points,
    normalize_macro,
)
from jarvis_ext.data.price import PriceError, PriceQuote, PriceSeries, to_float

_BASE_URL = "https://home.treasury.gov"
_CSV_PATH = (
    "/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all"
)
_SOURCE_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/"
    "interest-rates/TextView?type={dataset}"
)
_USER_AGENT = "JARVIS/0.1 (local research)"
_QUOTE_RANGE = "5d"
_FIRST_YEAR = {
    "daily_treasury_yield_curve": 1990,
    "daily_treasury_bill_rates": 2005,
}
_REQUIRED_COLUMNS = {
    "daily_treasury_yield_curve": frozenset({"2 Yr", "5 Yr", "10 Yr", "30 Yr"}),
    "daily_treasury_bill_rates": frozenset({"13 WEEKS BANK DISCOUNT"}),
}


class TreasuryMacroProvider:
    """Fallback macro provider backed by official Treasury CSV downloads."""

    name = "treasury_macro"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
        today: Callable[[], date] | None = None,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BASE_URL,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "text/csv"},
        )
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._years: dict[
            tuple[str, int], dict[str, tuple[tuple[str, float], ...]]
        ] = {}

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "TreasuryMacroProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request_year(self, dataset: str, year: int) -> str:
        try:
            response = self._client.get(
                _CSV_PATH.format(year=year),
                params={
                    "type": dataset,
                    "field_tdr_date_value": str(year),
                    "page": "",
                    "_format": "csv",
                },
            )
        except httpx.TimeoutException:
            raise PriceError("Treasury did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("Treasury could not be reached.") from None
        if response.status_code != 200:
            raise PriceError(
                f"Treasury returned HTTP {response.status_code} for {year}."
            )
        text = response.text
        if not text.strip():
            raise PriceError(f"Treasury returned an empty response for {year}.")
        return text

    def _parse_year(
        self, text: str, dataset: str, year: int
    ) -> dict[str, tuple[tuple[str, float], ...]]:
        reader = csv.reader(io.StringIO(text))
        try:
            header = next(reader)
        except StopIteration:
            raise PriceError(f"Treasury returned an empty CSV for {year}.") from None
        columns = [item.strip().lstrip("\ufeff") for item in header]
        required = {"Date", *_REQUIRED_COLUMNS[dataset]}
        if not required.issubset(columns):
            raise PriceError(
                f"Treasury returned an unexpected CSV header for {dataset} {year}."
            )
        date_index = columns.index("Date")
        values: dict[str, dict[str, float]] = {}
        for row in reader:
            if len(row) <= date_index:
                continue
            raw_date = row[date_index].strip()
            if not raw_date:
                continue
            try:
                moment = datetime.strptime(raw_date, "%m/%d/%Y").date().isoformat()
            except ValueError:
                continue
            for index, column in enumerate(columns):
                if index == date_index or not column or index >= len(row):
                    continue
                raw_value = row[index].strip()
                if not raw_value:
                    continue
                value = to_float(raw_value)
                if value is None:
                    continue
                values.setdefault(column, {})[moment] = value
        return {
            column: tuple(sorted(column_values.items()))
            for column, column_values in values.items()
        }

    def _year_table(
        self, dataset: str, year: int
    ) -> dict[str, tuple[tuple[str, float], ...]]:
        key = (dataset, year)
        cached = self._years.get(key)
        if cached is None:
            cached = self._parse_year(
                self._request_year(dataset, year), dataset, year
            )
            self._years[key] = cached
        return cached

    def _points(
        self, resolved: str, range_: str
    ) -> tuple[MacroSpec, str, str, tuple[tuple[str, float], ...]]:
        spec = MACRO_SYMBOLS[resolved]
        dataset = spec.treasury_dataset
        column = spec.treasury_column
        if dataset is None or column is None:
            raise PriceError(f"Treasury has no series for {resolved}.")
        first_year = _FIRST_YEAR.get(dataset)
        if first_year is None:
            raise PriceError(f"Treasury dataset {dataset} is not configured.")
        today = self._today()
        start_day = macro_range_start(range_, today=today)
        start = start_day.isoformat()
        values: dict[str, float] = {}
        for year in range(max(start_day.year, first_year), today.year + 1):
            table = self._year_table(dataset, year)
            for moment, value in table.get(column, ()):
                if moment >= start:
                    values[moment] = value
        points = tuple(sorted(values.items()))
        if not points:
            raise PriceError(
                f"Treasury has no observations for {resolved} in range {range_}."
            )
        return spec, dataset, column, points

    def _metadata(
        self, spec: MacroSpec, resolved: str, dataset: str, column: str
    ) -> dict[str, Any]:
        instrument = spec.treasury_instrument or spec.instrument
        return {
            **macro_meta(
                spec,
                resolved,
                instrument=instrument,
                source_url=_SOURCE_URL.format(dataset=dataset),
            ),
            "provider_series": column,
            "provider_dataset": dataset,
        }

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec, dataset, column, points = self._points(resolved, _QUOTE_RANGE)
        return macro_quote_from_points(
            resolved,
            points,
            source=self.name,
            name=spec.treasury_instrument
            or spec.instrument
            or f"US Treasury {column}",
            metadata=self._metadata(spec, resolved, dataset, column),
        )

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        resolved = normalize_macro(key)
        macro_daily_interval(interval)
        spec, dataset, column, points = self._points(resolved, range_)
        return macro_series_from_points(
            resolved,
            points,
            source=self.name,
            range_=range_,
            interval=interval,
            metadata=self._metadata(spec, resolved, dataset, column),
        )

    def health(self) -> bool:
        try:
            self.quote("US10Y")
        except (PriceError, ValueError):
            return False
        return True


__all__ = ["TreasuryMacroProvider"]

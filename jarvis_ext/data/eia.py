"""US EIA API v2 macro provider for WTI crude oil spot prices."""

from __future__ import annotations

import os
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
from jarvis_ext.data.price import (
    PriceError,
    PriceQuote,
    PriceSeries,
    to_float,
)

_BASE_URL = "https://api.eia.gov"
_PATH = "/v2/petroleum/pri/spt/data"
_SOURCE_URL = "https://www.eia.gov/opendata/"
_ATTRIBUTION = "Source: U.S. Energy Information Administration"
_USER_AGENT = "JARVIS/0.1 (+https://github.com/musafer-77/jarvis-ai)"
_ENV_KEY = "EIA_API_KEY"
_QUOTE_RANGE = "5d"
_PAGE_LIMIT = 5000
_FIRST_DATE = date(1986, 1, 1)
_SERIES_KEYS = {"PET.RWTC.D": "RWTC"}


class EiaMacroProvider:
    """Macro provider backed by the key-gated EIA API v2 spot price route."""

    name = "eia_macro"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
        today: Callable[[], date] | None = None,
    ) -> None:
        self._provided_key = api_key
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BASE_URL,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )
        self._today = today or (lambda: datetime.now(timezone.utc).date())

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "EiaMacroProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _api_key(self) -> str:
        raw = (
            self._provided_key
            if self._provided_key is not None
            else os.environ.get(_ENV_KEY)
        )
        key = raw.strip() if isinstance(raw, str) else ""
        if not key:
            raise PriceError(f"{_ENV_KEY} is not configured; WTI is unavailable.")
        return key

    def _request_page(
        self,
        *,
        key: str,
        series_key: str,
        start: date,
        end: date,
        offset: int,
    ) -> tuple[list[Any], int | None]:
        params = {
            "api_key": key,
            "frequency": "daily",
            "data[0]": "value",
            "facets[series][]": series_key,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
            "offset": offset,
            "length": _PAGE_LIMIT,
        }
        try:
            response = self._client.get(_PATH, params=params)
        except httpx.TimeoutException:
            raise PriceError("EIA did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("EIA could not be reached.") from None
        if response.status_code in {401, 403}:
            raise PriceError(
                "EIA rejected the API request; check EIA_API_KEY and access."
            )
        if response.status_code == 429:
            raise PriceError("EIA API rate limit was reached (HTTP 429).")
        if response.status_code != 200:
            raise PriceError(
                f"EIA returned HTTP {response.status_code} for the spot price request."
            )
        try:
            payload = response.json()
        except ValueError:
            raise PriceError("EIA returned invalid JSON.") from None
        node = payload.get("response") if isinstance(payload, dict) else None
        rows = node.get("data") if isinstance(node, dict) else None
        if not isinstance(rows, list):
            raise PriceError("EIA returned an unexpected response.")
        raw_total = node.get("total") if isinstance(node, dict) else None
        total: int | None = None
        if isinstance(raw_total, int) and not isinstance(raw_total, bool):
            total = raw_total
        elif isinstance(raw_total, str) and raw_total.isdigit():
            total = int(raw_total)
        return rows, total

    def _points(
        self, resolved: str, range_: str
    ) -> tuple[MacroSpec, str, tuple[tuple[str, float], ...]]:
        spec = MACRO_SYMBOLS[resolved]
        series_id = spec.eia_series
        if series_id is None:
            raise PriceError(f"EIA has no series for {resolved}.")
        series_key = _SERIES_KEYS.get(series_id)
        if series_key is None:
            raise PriceError(f"EIA series {series_id} is not configured.")
        today = self._today()
        start = max(macro_range_start(range_, today=today), _FIRST_DATE)
        key = self._api_key()
        values: dict[str, float] = {}
        offset = 0
        while True:
            rows, total = self._request_page(
                key=key,
                series_key=series_key,
                start=start,
                end=today,
                offset=offset,
            )
            for row in rows:
                if not isinstance(row, dict):
                    continue
                raw_period = row.get("period")
                value = to_float(row.get("value"))
                if not isinstance(raw_period, str) or value is None:
                    continue
                try:
                    moment = date.fromisoformat(raw_period[:10])
                except ValueError:
                    continue
                if moment < start or moment > today:
                    continue
                values[moment.isoformat()] = value
            if not rows:
                break
            offset += len(rows)
            if total is not None:
                if offset >= total:
                    break
            elif len(rows) < _PAGE_LIMIT:
                break
        points = tuple(sorted(values.items()))
        if not points:
            raise PriceError(
                f"EIA has no usable observations for {resolved} in range {range_}."
            )
        return spec, series_id, points

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec, series_id, points = self._points(resolved, _QUOTE_RANGE)
        metadata = {
            **macro_meta(spec, resolved, source_url=_SOURCE_URL),
            "provider_series": series_id,
            "attribution": _ATTRIBUTION,
        }
        return macro_quote_from_points(
            resolved,
            points,
            source=self.name,
            name=spec.instrument or f"EIA {series_id}",
            metadata=metadata,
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
        spec, series_id, points = self._points(resolved, range_)
        metadata = {
            **macro_meta(spec, resolved, source_url=_SOURCE_URL),
            "provider_series": series_id,
            "attribution": _ATTRIBUTION,
        }
        return macro_series_from_points(
            resolved,
            points,
            source=self.name,
            range_=range_,
            interval=interval,
            metadata=metadata,
        )

    def health(self) -> bool:
        try:
            self.quote("OIL")
        except (PriceError, ValueError):
            return False
        return True


__all__ = ["EiaMacroProvider"]

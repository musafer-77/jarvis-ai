"""Yahoo Finance chart provider for macro proxies (DXY and Treasury yields)."""

from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone
from typing import Any

import httpx

from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
    to_float,
    utc_now,
    validate_price,
    validate_quote,
    validate_series,
)

_BASE_URL = "https://query1.finance.yahoo.com"
_USER_AGENT = "JARVIS/0.1 (local research)"
_DEFAULT_RANGE = "5d"
_DEFAULT_INTERVAL = "1d"
_INTERVALS: dict[str, tuple[str, str]] = {
    "1min": ("1m", "1min"),
    "1m": ("1m", "1min"),
    "5min": ("5m", "5min"),
    "5m": ("5m", "5min"),
    "15min": ("15m", "15min"),
    "15m": ("15m", "15min"),
    "30min": ("30m", "30min"),
    "30m": ("30m", "30min"),
    "1h": ("1h", "1h"),
    "60m": ("1h", "1h"),
    "1day": ("1d", "1day"),
    "1d": ("1d", "1day"),
    "1week": ("1wk", "1week"),
    "1wk": ("1wk", "1week"),
    "1month": ("1mo", "1month"),
    "1mo": ("1mo", "1month"),
}


def validate_yahoo_interval(value: object) -> tuple[str, str]:
    text = value.strip().lower() if isinstance(value, str) else ""
    if text not in _INTERVALS:
        raise ValueError(
            "interval must be one of: " + ", ".join(sorted(_INTERVALS)) + "."
        )
    return _INTERVALS[text]


class YahooChartProvider:
    """Read the public Yahoo Finance chart endpoint without an API key."""

    name = "yahoo"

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
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "YahooChartProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(
        self, symbol: str, *, range_: str, interval: str
    ) -> dict[str, Any]:
        encoded = urllib.parse.quote(symbol, safe="")
        try:
            response = self._client.get(
                f"/v8/finance/chart/{encoded}",
                params={"range": range_, "interval": interval},
            )
        except httpx.TimeoutException:
            raise PriceError("Yahoo Finance did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("Yahoo Finance could not be reached.") from None
        if response.status_code != 200:
            raise PriceError(
                f"Yahoo Finance returned HTTP {response.status_code} for {symbol}."
            )
        try:
            payload = response.json()
        except ValueError:
            raise PriceError("Yahoo Finance returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise PriceError("Yahoo Finance returned an unexpected response shape.")
        chart = payload.get("chart")
        if not isinstance(chart, dict):
            raise PriceError("Yahoo Finance returned no chart data.")
        error = chart.get("error")
        if error:
            detail = _error_text(error)
            raise PriceError(f"Yahoo Finance error for {symbol}: {detail}")
        results = chart.get("result")
        if not isinstance(results, list) or not results:
            raise PriceError(f"Yahoo Finance returned no data for {symbol}.")
        result = results[0]
        if not isinstance(result, dict):
            raise PriceError("Yahoo Finance returned an unexpected result shape.")
        return result

    def quote(self, symbol: str) -> PriceQuote:
        result = self._request(symbol, range_="1d", interval=_DEFAULT_INTERVAL)
        meta = result.get("meta")
        if not isinstance(meta, dict):
            raise PriceError(f"Yahoo Finance returned no quote for {symbol}.")
        value = to_float(meta.get("regularMarketPrice"))
        if value is None:
            value = _last_close(result)
        if value is None:
            raise PriceError(f"Yahoo Finance returned no quote for {symbol}.")
        previous = to_float(meta.get("chartPreviousClose"))
        quote = PriceQuote(
            symbol=symbol,
            price=validate_price(value, label=f"price for {symbol}"),
            source=self.name,
            fetched_at=utc_now(),
            name=_text(meta.get("longName")) or _text(meta.get("shortName")),
            currency=_text(meta.get("currency")),
            change=value - previous if previous is not None else None,
            percent_change=to_float(meta.get("regularMarketChangePercent")),
            extra={
                "as_of": _epoch(meta.get("regularMarketTime")),
                "exchange": _text(meta.get("exchangeName")),
                "previous_close": previous,
                "provider_symbol": _text(meta.get("symbol")) or symbol,
            },
        )
        return validate_quote(quote)

    def time_series(
        self,
        symbol: str,
        *,
        range_: str = _DEFAULT_RANGE,
        interval: str = _DEFAULT_INTERVAL,
    ) -> PriceSeries:
        yahoo_interval, canonical = validate_yahoo_interval(interval)
        result = self._request(symbol, range_=range_, interval=yahoo_interval)
        timestamps = result.get("timestamp")
        if not isinstance(timestamps, list):
            raise PriceError(f"Yahoo Finance returned no timestamps for {symbol}.")
        quote = _quote_block(result)
        if quote is None:
            raise PriceError(f"Yahoo Finance returned no bars for {symbol}.")
        opens = quote.get("open")
        highs = quote.get("high")
        lows = quote.get("low")
        closes = quote.get("close")
        volumes = quote.get("volume")
        bars: list[PriceBar] = []
        for index, timestamp in enumerate(timestamps):
            close = to_float(_at(closes, index))
            if close is None:
                continue
            open_value = to_float(_at(opens, index)) or close
            high_value = to_float(_at(highs, index)) or close
            low_value = to_float(_at(lows, index)) or close
            moment = _moment(timestamp, canonical)
            if moment is None:
                continue
            bars.append(
                PriceBar(
                    datetime=moment,
                    open=open_value,
                    high=high_value,
                    low=low_value,
                    close=close,
                    volume=to_float(_at(volumes, index)),
                )
            )
        if not bars:
            raise PriceError(f"Yahoo Finance returned no usable bars for {symbol}.")
        meta = result.get("meta")
        meta = meta if isinstance(meta, dict) else {}
        series = PriceSeries(
            symbol=symbol,
            interval=canonical,
            source=self.name,
            fetched_at=utc_now(),
            bars=tuple(bars),
            meta={
                "range": range_,
                "exchange": _text(meta.get("exchangeName")),
                "currency": _text(meta.get("currency")),
                "provider_symbol": _text(meta.get("symbol")) or symbol,
            },
        )
        return validate_series(series)

    def health(self) -> bool:
        try:
            self.quote("DX-Y.NYB")
        except PriceError:
            return False
        return True


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _at(values: Any, index: int) -> Any:
    if isinstance(values, list) and index < len(values):
        return values[index]
    return None


def _quote_block(result: dict[str, Any]) -> dict[str, Any] | None:
    indicators = result.get("indicators")
    if not isinstance(indicators, dict):
        return None
    quotes = indicators.get("quote")
    if not isinstance(quotes, list) or not quotes or not isinstance(quotes[0], dict):
        return None
    return quotes[0]


def _last_close(result: dict[str, Any]) -> float | None:
    quote = _quote_block(result)
    if quote is None:
        return None
    closes = quote.get("close")
    if not isinstance(closes, list):
        return None
    for value in reversed(closes):
        number = to_float(value)
        if number is not None:
            return number
    return None


def _epoch(value: Any) -> str | None:
    try:
        moment = datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None
    return moment.isoformat(timespec="seconds")


def _moment(value: Any, interval: str) -> str | None:
    try:
        moment = datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None
    if interval.endswith(("day", "week", "month")):
        return moment.date().isoformat()
    return moment.isoformat(timespec="seconds")


def _error_text(error: Any) -> str:
    if isinstance(error, dict):
        description = _text(error.get("description"))
        code = _text(error.get("code"))
        if description and code:
            return f"{code}: {description}"
        return description or code or "the request failed"
    return "the request failed"


__all__ = ["YahooChartProvider", "validate_yahoo_interval"]

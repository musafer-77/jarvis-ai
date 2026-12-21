"""Twelve Data price provider (free-tier friendly, credential-safe)."""

from __future__ import annotations

import os
import sys
from typing import Any

import httpx

from openjarvis.core.credentials import load_credentials

from jarvis_ext.data.price import (
    DEFAULT_INTERVAL,
    DEFAULT_OUTPUTSIZE,
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
    normalize_symbol,
    to_float,
    utc_now,
    validate_interval,
    validate_outputsize,
    validate_price,
    validate_quote,
    validate_series,
)
from jarvis_ext.data.rate_limit import (
    RateLimiter,
    default_twelve_data_limiter,
)
from jarvis_ext.security import redact_text

_BASE_URL = "https://api.twelvedata.com"
_API_KEY_ENV = "TWELVE_DATA_API_KEY"
_CREDENTIALS_SECTION = "market_price"
_STATUS_DETAILS = {
    400: "the request was invalid",
    401: "the API key is missing or rejected",
    403: "the API key does not cover this request",
    404: "the symbol was not found",
    429: "the rate limit was exceeded",
}


def _windows_user_env(name: str) -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None


def resolve_api_key() -> str | None:
    value = os.environ.get(_API_KEY_ENV)
    if isinstance(value, str) and value.strip():
        return value.strip()
    try:
        credentials = load_credentials()
    except Exception:
        credentials = {}
    section = credentials.get(_CREDENTIALS_SECTION, {})
    if isinstance(section, dict):
        value = section.get(_API_KEY_ENV)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return _windows_user_env(_API_KEY_ENV)


class TwelveDataProvider:
    """Price provider backed by the Twelve Data REST API."""

    name = "twelve_data"

    def __init__(
        self,
        api_key: str | None = None,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
        limiter: RateLimiter | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip() or resolve_api_key()
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BASE_URL,
            timeout=timeout,
            headers={"Accept": "application/json"},
        )
        self._limiter = limiter

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "TwelveDataProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _request(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        if not self._api_key:
            raise PriceError(
                f"Twelve Data API key is not configured; set {_API_KEY_ENV}."
            )
        try:
            if self._limiter is None:
                self._limiter = default_twelve_data_limiter()
            self._limiter.acquire()
        except Exception as exc:
            detail = redact_text(str(exc)).strip() or type(exc).__name__
            raise PriceError(
                f"Twelve Data shared rate limiter failed: {detail}"
            ) from None
        query = {**params, "apikey": self._api_key}
        try:
            response = self._client.get(path, params=query)
        except httpx.TimeoutException:
            raise PriceError("Twelve Data did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("Twelve Data could not be reached.") from None
        if response.status_code != 200:
            detail = _STATUS_DETAILS.get(response.status_code, "the request failed")
            raise PriceError(
                f"Twelve Data returned HTTP {response.status_code}: {detail}."
            )
        try:
            payload = response.json()
        except ValueError:
            raise PriceError("Twelve Data returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise PriceError("Twelve Data returned an unexpected response shape.")
        self._raise_for_api_error(payload)
        return payload

    def _raise_for_api_error(self, payload: dict[str, Any]) -> None:
        if payload.get("status") != "error" and not (
            "code" in payload
            and "message" in payload
            and "symbol" not in payload
            and "values" not in payload
            and "price" not in payload
        ):
            return
        code = payload.get("code")
        message = redact_text(
            str(payload.get("message") or "the request failed"),
            limit=None,
        )
        if self._api_key:
            message = message.replace(self._api_key, "[REDACTED]")
        raise PriceError(f"Twelve Data error {code}: {message}")

    def price(self, symbol: str) -> float:
        resolved = normalize_symbol(symbol)
        payload = self._request("/price", {"symbol": resolved})
        value = to_float(payload.get("price"))
        if value is None:
            raise PriceError(f"Twelve Data returned no price for {resolved}.")
        return validate_price(value, label=f"price for {resolved}")

    def quote(self, symbol: str) -> PriceQuote:
        resolved = normalize_symbol(symbol)
        payload = self._request("/quote", {"symbol": resolved})
        value = to_float(payload.get("close"))
        if value is None:
            value = to_float(payload.get("price"))
        if value is None:
            raise PriceError(f"Twelve Data returned no quote for {resolved}.")
        quote = PriceQuote(
            symbol=resolved,
            price=value,
            source=self.name,
            fetched_at=utc_now(),
            name=_text(payload.get("name")),
            currency=_text(payload.get("currency")),
            change=to_float(payload.get("change")),
            percent_change=to_float(payload.get("percent_change")),
            is_market_open=_bool(payload.get("is_market_open")),
            extra={
                "datetime": _text(payload.get("datetime")),
                "exchange": _text(payload.get("exchange")),
                "previous_close": to_float(payload.get("previous_close")),
            },
        )
        return validate_quote(quote)

    def time_series(
        self,
        symbol: str,
        *,
        interval: str = DEFAULT_INTERVAL,
        outputsize: int = DEFAULT_OUTPUTSIZE,
    ) -> PriceSeries:
        resolved = normalize_symbol(symbol)
        resolved_interval = validate_interval(interval)
        resolved_size = validate_outputsize(outputsize)
        payload = self._request(
            "/time_series",
            {
                "symbol": resolved,
                "interval": resolved_interval,
                "outputsize": str(resolved_size),
                "timezone": "UTC",
            },
        )
        values = payload.get("values")
        if not isinstance(values, list) or not values:
            raise PriceError(f"Twelve Data returned no bars for {resolved}.")
        bars = []
        for row in values:
            bar = _bar(row)
            if bar is not None:
                bars.append(bar)
        if not bars:
            raise PriceError(f"Twelve Data returned no usable bars for {resolved}.")
        meta = payload.get("meta")
        series = PriceSeries(
            symbol=resolved,
            interval=resolved_interval,
            source=self.name,
            fetched_at=utc_now(),
            bars=tuple(bars),
            meta=meta if isinstance(meta, dict) else {},
        )
        return validate_series(series)

    def health(self) -> bool:
        """Probe the API with one price request (consumes one API credit)."""
        try:
            self.price("XAU/USD")
        except PriceError:
            return False
        return True


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _bar(row: Any) -> PriceBar | None:
    if not isinstance(row, dict):
        return None
    moment = _text(row.get("datetime"))
    open_value = to_float(row.get("open"))
    high_value = to_float(row.get("high"))
    low_value = to_float(row.get("low"))
    close_value = to_float(row.get("close"))
    if (
        moment is None
        or open_value is None
        or high_value is None
        or low_value is None
        or close_value is None
    ):
        return None
    return PriceBar(
        datetime=moment,
        open=open_value,
        high=high_value,
        low=low_value,
        close=close_value,
        volume=to_float(row.get("volume")),
    )


__all__ = ["TwelveDataProvider", "resolve_api_key"]

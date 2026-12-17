"""Daily cross-currency gold conversions backed by ECB reference rates."""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Protocol

import httpx

from jarvis_ext.data.price import PriceProvider
from jarvis_ext.intel.errors import IntelProviderError
from jarvis_ext.intel.types import (
    CROSS_CURRENCY_METHODOLOGY_VERSION,
    ECB_EXR_SOURCE,
    ECB_EXR_SOURCE_URL,
    FX_STALE_AFTER_DAYS,
    TARGET_CURRENCIES,
    CrossCurrencyGold,
    DataState,
)
from jarvis_ext.security.redaction import redact_text

ECB_EXR_BASE_URL = "https://data-api.ecb.europa.eu"
ECB_EXR_PATH = "/service/data/EXR/D.USD+GBP+JPY+CNY+INR+CHF.EUR.SP00.A"
ECB_EXR_LOOKBACK_DAYS = 14
STALE_WARNING_PREFIX = "FX date "
_USER_AGENT = "JARVIS/0.1 (local read-only gold context)"
_CROSS_GOLD_SOURCE_FALLBACK = "XAU/USD daily close"
_CROSS_GOLD_SOURCE_URL = "https://twelvedata.com/"


@dataclass(frozen=True, slots=True)
class FxRatePoint:
    currency: str
    date: str
    rate_per_eur: float

    def __post_init__(self) -> None:
        if self.currency not in TARGET_CURRENCIES + ("USD",):
            raise ValueError(f"unsupported ECB currency: {self.currency}")
        _date_text(self.date)
        if not _positive(self.rate_per_eur):
            raise ValueError("ECB rate must be positive and finite.")


@dataclass(frozen=True, slots=True)
class EcbFxSnapshot:
    points: tuple[FxRatePoint, ...]
    fetched_at: str
    source: str
    source_url: str


class EcbFxProviderProtocol(Protocol):
    def fetch(self) -> EcbFxSnapshot: ...

    def close(self) -> None: ...


class CrossCurrencyProvider(Protocol):
    def fetch(self) -> tuple[CrossCurrencyGold, ...]: ...

    def close(self) -> None: ...


class EcbFxProvider:
    name = "ecb_exr"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
        max_response_bytes: int = 2_000_000,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(float(timeout_seconds))
            or not 1 <= float(timeout_seconds) <= 120
        ):
            raise ValueError("timeout_seconds must be between 1 and 120.")
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or not 1_024 <= max_response_bytes <= 50_000_000
        ):
            raise ValueError(
                "max_response_bytes must be between 1024 and 50000000."
            )
        self._owns_client = client is None
        self._client = client or httpx.Client(
            follow_redirects=False,
            timeout=float(timeout_seconds),
        )
        self._timeout = float(timeout_seconds)
        self._max_response_bytes = max_response_bytes
        self._now = now or (lambda: datetime.now(timezone.utc))

    def fetch(self) -> EcbFxSnapshot:
        fetched_at = _utc(self._now())
        start = (fetched_at.date() - timedelta(days=ECB_EXR_LOOKBACK_DAYS)).isoformat()
        params = {"format": "csvdata", "startPeriod": start}
        headers = {"Accept": "text/csv", "User-Agent": _USER_AGENT}
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream(
                "GET",
                f"{ECB_EXR_BASE_URL}{ECB_EXR_PATH}",
                params=params,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                if response.status_code != 200:
                    raise IntelProviderError(
                        f"ECB EXR request failed with HTTP {response.status_code}."
                    )
                content_type = response.headers.get("content-type", "")
                if content_type and "csv" not in content_type.lower():
                    raise IntelProviderError(
                        "ECB EXR returned a non-CSV response."
                    )
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self._max_response_bytes:
                        raise IntelProviderError(
                            "ECB EXR response exceeded the size limit."
                        )
                    chunks.append(chunk)
        except httpx.TimeoutException as exc:
            raise IntelProviderError("ECB EXR request timed out.") from exc
        except httpx.HTTPError as exc:
            raise IntelProviderError(
                f"ECB EXR request failed: {redact_text(str(exc))}"
            ) from exc
        try:
            text = b"".join(chunks).decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise IntelProviderError("ECB EXR returned invalid UTF-8.") from exc
        points = parse_ecb_csv(text)
        return EcbFxSnapshot(
            points=points,
            fetched_at=fetched_at.isoformat(timespec="seconds"),
            source=ECB_EXR_SOURCE,
            source_url=ECB_EXR_SOURCE_URL,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


def parse_ecb_csv(text: str) -> tuple[FxRatePoint, ...]:
    if not isinstance(text, str) or not text.strip():
        raise IntelProviderError("ECB EXR returned an empty response.")
    reader = csv.DictReader(io.StringIO(text))
    required = {"FREQ", "CURRENCY", "CURRENCY_DENOM", "EXR_TYPE", "EXR_SUFFIX", "TIME_PERIOD", "OBS_VALUE"}
    if reader.fieldnames is None:
        raise IntelProviderError("ECB EXR CSV is missing a header.")
    fieldnames = {name.lstrip("\ufeff").strip() for name in reader.fieldnames}
    if not required <= fieldnames:
        raise IntelProviderError("ECB EXR returned an unexpected CSV header.")
    values: dict[tuple[str, str], float] = {}
    for row in reader:
        if not isinstance(row, dict):
            continue
        if (
            _cell(row, "FREQ") != "D"
            or _cell(row, "CURRENCY_DENOM") != "EUR"
            or _cell(row, "EXR_TYPE") != "SP00"
            or _cell(row, "EXR_SUFFIX") != "A"
        ):
            continue
        currency = _cell(row, "CURRENCY")
        if currency not in TARGET_CURRENCIES + ("USD",):
            continue
        raw_date = _cell(row, "TIME_PERIOD")
        raw_value = _cell(row, "OBS_VALUE")
        if not raw_date or not raw_value:
            continue
        try:
            date.fromisoformat(raw_date)
        except ValueError:
            continue
        try:
            rate = float(raw_value)
        except ValueError:
            continue
        if not _positive(rate):
            continue
        values[(currency, raw_date)] = rate
    if not values:
        raise IntelProviderError("ECB EXR returned no usable observations.")
    return tuple(
        FxRatePoint(currency=currency, date=moment, rate_per_eur=rate)
        for (currency, moment), rate in sorted(values.items())
    )


def convert_gold_price(
    gold_usd: float,
    fx_rate: float,
    orientation: str,
) -> float:
    if not _positive(gold_usd):
        raise ValueError("gold_usd must be a positive finite number.")
    if not _positive(fx_rate):
        raise ValueError("fx_rate must be a positive finite number.")
    if orientation == "multiply":
        converted = float(gold_usd) * float(fx_rate)
    elif orientation == "divide":
        converted = float(gold_usd) / float(fx_rate)
    else:
        raise ValueError("orientation must be multiply or divide.")
    if not _positive(converted):
        raise ValueError("converted gold price must be positive and finite.")
    return converted


def pair_orientation(currency: str) -> tuple[str, str]:
    if currency in ("EUR", "GBP"):
        return f"{currency}/USD", "divide"
    return f"USD/{currency}", "multiply"


class GoldCrossCurrencyProvider:
    def __init__(
        self,
        *,
        fx_provider: EcbFxProviderProtocol,
        price_provider: PriceProvider,
        now: Callable[[], datetime] | None = None,
        gold_outputsize: int = 10,
    ) -> None:
        if (
            isinstance(gold_outputsize, bool)
            or not isinstance(gold_outputsize, int)
            or not 1 <= gold_outputsize <= 5000
        ):
            raise ValueError("gold_outputsize must be between 1 and 5000.")
        self._fx_provider = fx_provider
        self._price_provider = price_provider
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._gold_outputsize = gold_outputsize

    def close(self) -> None:
        for provider in (self._fx_provider, self._price_provider):
            close = getattr(provider, "close", None)
            if callable(close):
                close()

    def fetch(self) -> tuple[CrossCurrencyGold, ...]:
        fetched_at = _utc(self._now())
        try:
            series = self._price_provider.time_series(
                "XAU/USD",
                interval="1day",
                outputsize=self._gold_outputsize,
            )
        except Exception as exc:
            return error_cross_currency(
                f"XAU/USD daily close unavailable: {exc}",
                fetched_at=fetched_at,
            )
        try:
            bars = _positive_bars(series.bars)
        except ValueError as exc:
            return error_cross_currency(str(exc), fetched_at=fetched_at)
        if not bars:
            return error_cross_currency(
                "XAU/USD daily close series has no usable bars.",
                fetched_at=fetched_at,
            )
        gold_by_date = dict(bars)
        gold_source = series.source or _CROSS_GOLD_SOURCE_FALLBACK
        gold_source_url = _CROSS_GOLD_SOURCE_URL
        try:
            snapshot = self._fx_provider.fetch()
        except Exception as exc:
            return error_cross_currency(
                f"ECB EXR unavailable: {exc}",
                fetched_at=fetched_at,
                gold_source=gold_source,
                gold_source_url=gold_source_url,
            )
        by_currency: dict[str, dict[str, float]] = {}
        for point in snapshot.points:
            by_currency.setdefault(point.currency, {})[point.date] = point.rate_per_eur
        usd_rates = by_currency.get("USD")
        if not usd_rates:
            return error_cross_currency(
                "ECB EXR did not return a USD rate.",
                fetched_at=fetched_at,
                gold_source=gold_source,
                gold_source_url=gold_source_url,
            )
        entries: list[CrossCurrencyGold] = []
        for currency in TARGET_CURRENCIES:
            fx_pair, orientation = pair_orientation(currency)
            rates = (
                {moment: 1.0 for moment in usd_rates}
                if currency == "EUR"
                else by_currency.get(currency, {})
            )
            common = sorted(
                set(gold_by_date) & set(usd_rates) & set(rates)
            )
            if not common:
                entries.append(
                    _missing_entry(
                        currency,
                        f"No common gold and ECB EXR date is available for {currency}.",
                        fetched_at=fetched_at,
                        gold_source=gold_source,
                        gold_source_url=gold_source_url,
                    )
                )
                continue
            fx_date = common[-1]
            gold_date = fx_date
            gold_usd = gold_by_date[gold_date]
            usd_per_eur = usd_rates[fx_date]
            currency_per_eur = rates[fx_date]
            try:
                if orientation == "divide":
                    fx_rate = usd_per_eur / currency_per_eur
                else:
                    fx_rate = currency_per_eur / usd_per_eur
                value = convert_gold_price(gold_usd, fx_rate, orientation)
            except (ValueError, ZeroDivisionError) as exc:
                entries.append(
                    _error_entry(
                        currency,
                        f"Cross-currency calculation failed: {exc}",
                        fetched_at=fetched_at,
                        gold_source=gold_source,
                        gold_source_url=gold_source_url,
                    )
                )
                continue
            entries.append(
                CrossCurrencyGold(
                    currency=currency,
                    pair=f"XAU/{currency}",
                    value=round(value, 2),
                    gold_usd=gold_usd,
                    gold_date=gold_date,
                    gold_source=gold_source,
                    gold_source_url=gold_source_url,
                    fx_pair=fx_pair,
                    fx_rate=round(fx_rate, 6),
                    fx_orientation=orientation,
                    fx_date=fx_date,
                    fx_source=snapshot.source,
                    fx_source_url=snapshot.source_url,
                    state=DataState.OK,
                    fetched_at=fetched_at.isoformat(timespec="seconds"),
                    methodology_version=CROSS_CURRENCY_METHODOLOGY_VERSION,
                )
            )
        return apply_cross_currency_staleness(
            tuple(entries),
            now=fetched_at,
        )


def apply_cross_currency_staleness(
    entries: tuple[CrossCurrencyGold, ...],
    *,
    now: datetime,
    stale_after_days: int = FX_STALE_AFTER_DAYS,
) -> tuple[CrossCurrencyGold, ...]:
    if (
        isinstance(stale_after_days, bool)
        or not isinstance(stale_after_days, int)
        or not 1 <= stale_after_days <= 365
    ):
        raise ValueError("stale_after_days must be between 1 and 365.")
    current = _utc(now).date()
    result: list[CrossCurrencyGold] = []
    for entry in entries:
        if entry.state not in (DataState.OK, DataState.STALE) or entry.fx_date is None:
            result.append(entry)
            continue
        age_days = (current - date.fromisoformat(entry.fx_date)).days
        base = tuple(
            warning
            for warning in entry.warnings
            if not warning.startswith(STALE_WARNING_PREFIX)
        )
        if age_days > stale_after_days:
            warning = (
                f"{STALE_WARNING_PREFIX}{entry.fx_date} is {age_days} days "
                f"old (threshold {stale_after_days}d)."
            )
            result.append(
                replace(
                    entry,
                    state=DataState.STALE,
                    warnings=base + (warning,),
                )
            )
        else:
            result.append(replace(entry, state=DataState.OK, warnings=base))
    return tuple(result)


def error_cross_currency(
    message: str,
    *,
    fetched_at: datetime,
    gold_source: str = "unavailable",
    gold_source_url: str = _CROSS_GOLD_SOURCE_URL,
) -> tuple[CrossCurrencyGold, ...]:
    entries = []
    for currency in TARGET_CURRENCIES:
        entries.append(
            _error_entry(
                currency,
                message,
                fetched_at=fetched_at,
                gold_source=gold_source,
                gold_source_url=gold_source_url,
            )
        )
    return tuple(entries)


def _error_entry(
    currency: str,
    message: str,
    *,
    fetched_at: datetime,
    gold_source: str,
    gold_source_url: str,
) -> CrossCurrencyGold:
    fx_pair, orientation = pair_orientation(currency)
    return CrossCurrencyGold(
        currency=currency,
        pair=f"XAU/{currency}",
        value=None,
        gold_usd=None,
        gold_date=None,
        gold_source=gold_source,
        gold_source_url=gold_source_url,
        fx_pair=fx_pair,
        fx_rate=None,
        fx_orientation=orientation,
        fx_date=None,
        fx_source=ECB_EXR_SOURCE,
        fx_source_url=ECB_EXR_SOURCE_URL,
        state=DataState.ERROR,
        fetched_at=_utc(fetched_at).isoformat(timespec="seconds"),
        methodology_version=CROSS_CURRENCY_METHODOLOGY_VERSION,
        warnings=(_safe_message(message, "ECB EXR is unavailable."),),
    )


def _missing_entry(
    currency: str,
    message: str,
    *,
    fetched_at: datetime,
    gold_source: str,
    gold_source_url: str,
) -> CrossCurrencyGold:
    fx_pair, orientation = pair_orientation(currency)
    return CrossCurrencyGold(
        currency=currency,
        pair=f"XAU/{currency}",
        value=None,
        gold_usd=None,
        gold_date=None,
        gold_source=gold_source,
        gold_source_url=gold_source_url,
        fx_pair=fx_pair,
        fx_rate=None,
        fx_orientation=orientation,
        fx_date=None,
        fx_source=ECB_EXR_SOURCE,
        fx_source_url=ECB_EXR_SOURCE_URL,
        state=DataState.MISSING,
        fetched_at=_utc(fetched_at).isoformat(timespec="seconds"),
        methodology_version=CROSS_CURRENCY_METHODOLOGY_VERSION,
        warnings=(_safe_message(message, "ECB EXR currency is unavailable."),),
    )


def build_cross_currency_provider(
    *,
    timeout_seconds: float = 20.0,
    max_response_bytes: int = 2_000_000,
    now: Callable[[], datetime] | None = None,
) -> GoldCrossCurrencyProvider:
    from jarvis_ext.data import get_price_provider

    return GoldCrossCurrencyProvider(
        fx_provider=EcbFxProvider(
            timeout_seconds=timeout_seconds,
            max_response_bytes=max_response_bytes,
            now=now,
        ),
        price_provider=get_price_provider(),
        now=now,
    )


def _positive_bars(bars: object) -> list[tuple[str, float]]:
    result: list[tuple[str, float]] = []
    if not isinstance(bars, (list, tuple)):
        raise ValueError("XAU/USD daily series is invalid.")
    for bar in bars:
        moment = str(getattr(bar, "datetime", "")).strip()[:10]
        try:
            date.fromisoformat(moment)
        except ValueError:
            continue
        close = getattr(bar, "close", None)
        if not isinstance(close, (int, float)) or isinstance(close, bool):
            continue
        if not _positive(close):
            continue
        result.append((moment, float(close)))
    result.sort(key=lambda item: item[0])
    return result


def _positive(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    number = float(value)
    return math.isfinite(number) and number > 0


def _cell(row: dict[str, str], name: str) -> str:
    value = row.get(name)
    if value is None:
        for key, item in row.items():
            if key is not None and key.lstrip("\ufeff").strip() == name:
                value = item
                break
    return value.strip() if isinstance(value, str) else ""


def _date_text(value: str) -> None:
    if not isinstance(value, str):
        raise ValueError("date must be YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError("date must be between 1900 and 2200.")


def _safe_message(message: str, fallback: str) -> str:
    text = redact_text(" ".join(str(message).split()))
    return text or fallback


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "ECB_EXR_BASE_URL",
    "ECB_EXR_LOOKBACK_DAYS",
    "ECB_EXR_PATH",
    "STALE_WARNING_PREFIX",
    "CrossCurrencyProvider",
    "EcbFxProvider",
    "EcbFxSnapshot",
    "FxRatePoint",
    "GoldCrossCurrencyProvider",
    "apply_cross_currency_staleness",
    "build_cross_currency_provider",
    "convert_gold_price",
    "error_cross_currency",
    "pair_orientation",
    "parse_ecb_csv",
]

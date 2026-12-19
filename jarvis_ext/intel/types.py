"""Validated types for read-only gold intelligence context."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any

CB_RESERVES_INDICATOR = "IRFCLDT1_IRFCL56V_FTO"
CB_RESERVES_METHODOLOGY_VERSION = "cb-reserves-v1"
CROSS_CURRENCY_METHODOLOGY_VERSION = "cross-currency-v1"
DRIVERS_METHODOLOGY_VERSION = "gold-drivers-v1"
FX_STALE_AFTER_DAYS = 3
DRIVERS_MIN_OBSERVATIONS = 30
TARGET_CURRENCIES = ("EUR", "GBP", "JPY", "CNY", "INR", "CHF")
INTEL_CACHE_VERSION = 1
SUPPORTED_INTEL_CACHE_VERSIONS = (1,)
IMF_IRFCL_SOURCE = (
    "International Monetary Fund, International Reserves and Foreign "
    "Currency Liquidity (IRFCL)"
)
IMF_IRFCL_SOURCE_URL = "https://data.imf.org/en/datasets/IMF.STA:IRFCL"
IMF_LICENSE_NOTE = (
    "IMF Copyright and Usage notice (effective 2024-10-11): reuse with "
    "attribution; automated bulk download and commercial reuse require "
    "IMF permission."
)
IMF_VALUATION_CAVEAT = (
    "Percent of reserves uses IMF-reported USD values; national gold "
    "valuation conventions vary, so shares are approximate context."
)
ECB_EXR_SOURCE = "ECB euro foreign exchange reference rates (EXR)"
ECB_EXR_SOURCE_URL = "https://data.ecb.europa.eu/data/datasets/EXR"
ECB_EXR_LICENSE_NOTE = (
    "Source: ECB statistics. Free reuse with attribution; derived "
    "cross-currency gold values are calculations by JARVIS. ECB accepts "
    "no liability for use of the rates."
)
FED_H15_LICENSE_NOTE = (
    "Federal Reserve Board H.15 public-domain data; T+1 release lag; "
    "no explicit AI/LLM clause found."
)
TREASURY_LICENSE_NOTE = (
    "U.S. Treasury daily interest rates public-domain data; "
    "no explicit AI/LLM clause found."
)
EIA_LICENSE_NOTE = (
    "U.S. Energy Information Administration public-domain data; "
    "no explicit AI/LLM clause found."
)
YAHOO_LICENSE_NOTE = "Yahoo Finance market data; existing JARVIS proxy source."
TWELVE_DATA_LICENSE_NOTE = (
    "Twelve Data market data via the existing JARVIS free-tier adapter."
)
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO3 = re.compile(r"^[A-Z]{3}$")


class DataState(str, Enum):
    OK = "ok"
    MISSING = "missing"
    STALE = "stale"
    INSUFFICIENT_HISTORY = "insufficient_history"
    ERROR = "error"


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _optional_text(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _text(value, name)


def _boolean(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean.")
    return value


def _integer(
    value: object,
    name: str,
    *,
    minimum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


def _optional_integer(value: object, name: str) -> int | None:
    if value is None:
        return None
    return _integer(value, name)


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _optional_number(value: object, name: str) -> float | None:
    if value is None:
        return None
    return _number(value, name)


def _nonnegative(value: object, name: str) -> float:
    number = _number(value, name)
    if number < 0:
        raise ValueError(f"{name} must not be negative.")
    return number


def _month(value: object, name: str) -> str:
    if not isinstance(value, str) or _MONTH.match(value) is None:
        raise ValueError(f"{name} must be a YYYY-MM month.")
    if not 1900 <= int(value[:4]) <= 2200:
        raise ValueError(f"{name} must be between 1900 and 2200.")
    return value


def _optional_month(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _month(value, name)


def _date(value: object, name: str) -> str:
    if not isinstance(value, str) or _DATE.match(value) is None:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError(f"{name} must be between 1900 and 2200.")
    return value


def _optional_date(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _date(value, name)


def _optional_as_of(value: object, name: str) -> str | None:
    if value is None:
        return None
    text = _text(value, name)
    if _MONTH.match(text) is not None:
        return _month(text, name)
    return _date(text, name)


def _iso3(value: object, name: str) -> str:
    if not isinstance(value, str) or _ISO3.match(value) is None:
        raise ValueError(f"{name} must be an ISO3 country code.")
    return value


def _datetime_text(value: object, name: str) -> str:
    text = _text(value, name).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be an ISO datetime.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _state(value: object) -> DataState:
    if isinstance(value, DataState):
        return value
    if not isinstance(value, str):
        raise ValueError("state must be a data state.")
    try:
        return DataState(value)
    except ValueError:
        raise ValueError(f"unknown data state: {value}") from None


def _warnings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError("warnings must be a list.")
    items = tuple(_text(item, "warning") for item in value)
    return items


def _warning_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise ValueError("warnings must be a tuple.")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError("warnings must contain non-empty strings.")
    return value


def _typed_tuple(value: object, name: str, item_type: type) -> tuple[Any, ...]:
    if not isinstance(value, tuple):
        raise ValueError(f"{name} must be a tuple.")
    if any(not isinstance(item, item_type) for item in value):
        raise ValueError(f"{name} must contain {item_type.__name__} values.")
    return value


def _dict_list(value: object, name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list.")
    if any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{name} must contain JSON objects.")
    return value  # type: ignore[return-value]


def month_end(month: str) -> date:
    parsed = _month(month, "month")
    year = int(parsed[:4])
    mon = int(parsed[5:7])
    if mon == 12:
        return date(year, 12, 31)
    return date(year, mon + 1, 1) - timedelta(days=1)


def shift_month(month: str, delta: int) -> str:
    if isinstance(delta, bool) or not isinstance(delta, int):
        raise ValueError("delta must be an integer.")
    parsed = _month(month, "month")
    index = int(parsed[:4]) * 12 + (int(parsed[5:7]) - 1) + delta
    year, mon = divmod(index, 12)
    if not 1900 <= year <= 2200:
        raise ValueError("shifted month is out of range.")
    return f"{year:04d}-{mon + 1:02d}"


@dataclass(frozen=True, slots=True)
class SourceRef:
    name: str
    url: str
    as_of: str | None
    retrieved_at: str
    license_note: str

    def __post_init__(self) -> None:
        _text(self.name, "name")
        _text(self.url, "url")
        _optional_as_of(self.as_of, "as_of")
        _datetime_text(self.retrieved_at, "retrieved_at")
        _text(self.license_note, "license_note")

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "url": self.url,
            "as_of": self.as_of,
            "retrieved_at": self.retrieved_at,
            "license_note": self.license_note,
        }

    @classmethod
    def from_dict(cls, value: object) -> "SourceRef":
        if not isinstance(value, dict):
            raise ValueError("SourceRef must be a JSON object.")
        return cls(
            name=_text(value.get("name"), "name"),
            url=_text(value.get("url"), "url"),
            as_of=_optional_as_of(value.get("as_of"), "as_of"),
            retrieved_at=_datetime_text(
                value.get("retrieved_at"), "retrieved_at"
            ),
            license_note=_text(value.get("license_note"), "license_note"),
        )


@dataclass(frozen=True, slots=True)
class Provenance:
    sources: tuple[SourceRef, ...]
    state: DataState
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _typed_tuple(self.sources, "sources", SourceRef)
        _state(self.state)
        _warning_tuple(self.warnings)

    def to_dict(self) -> dict[str, object]:
        return {
            "sources": [source.to_dict() for source in self.sources],
            "state": self.state.value,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "Provenance":
        if not isinstance(value, dict):
            raise ValueError("Provenance must be a JSON object.")
        sources = value.get("sources")
        if not isinstance(sources, list):
            raise ValueError("provenance sources must be a list.")
        warnings = value.get("warnings", [])
        if not isinstance(warnings, list):
            raise ValueError("provenance warnings must be a list.")
        return cls(
            sources=tuple(SourceRef.from_dict(item) for item in sources),
            state=_state(value.get("state")),
            warnings=tuple(_text(item, "warning") for item in warnings),
        )


@dataclass(frozen=True, slots=True)
class CbHolder:
    iso3: str
    name: str
    tonnes: float
    pct_of_reserves: float | None = None
    as_of_month: str | None = None
    pct_as_of_month: str | None = None

    def __post_init__(self) -> None:
        _iso3(self.iso3, "iso3")
        _text(self.name, "name")
        _nonnegative(self.tonnes, "tonnes")
        if self.pct_of_reserves is not None:
            _nonnegative(self.pct_of_reserves, "pct_of_reserves")
        _optional_month(self.as_of_month, "as_of_month")
        _optional_month(self.pct_as_of_month, "pct_as_of_month")

    def to_dict(self) -> dict[str, object]:
        return {
            "iso3": self.iso3,
            "name": self.name,
            "tonnes": self.tonnes,
            "pct_of_reserves": self.pct_of_reserves,
            "as_of_month": self.as_of_month,
            "pct_as_of_month": self.pct_as_of_month,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CbHolder":
        if not isinstance(value, dict):
            raise ValueError("CbHolder must be a JSON object.")
        return cls(
            iso3=_iso3(value.get("iso3"), "iso3"),
            name=_text(value.get("name"), "name"),
            tonnes=_number(value.get("tonnes"), "tonnes"),
            pct_of_reserves=_optional_number(
                value.get("pct_of_reserves"), "pct_of_reserves"
            ),
            as_of_month=_optional_month(
                value.get("as_of_month"), "as_of_month"
            ),
            pct_as_of_month=_optional_month(
                value.get("pct_as_of_month"), "pct_as_of_month"
            ),
        )


@dataclass(frozen=True, slots=True)
class CbMover:
    iso3: str
    name: str
    delta_tonnes_12m: float
    from_month: str
    to_month: str

    def __post_init__(self) -> None:
        _iso3(self.iso3, "iso3")
        _text(self.name, "name")
        _number(self.delta_tonnes_12m, "delta_tonnes_12m")
        _month(self.from_month, "from_month")
        _month(self.to_month, "to_month")

    def to_dict(self) -> dict[str, object]:
        return {
            "iso3": self.iso3,
            "name": self.name,
            "delta_tonnes_12m": self.delta_tonnes_12m,
            "from_month": self.from_month,
            "to_month": self.to_month,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CbMover":
        if not isinstance(value, dict):
            raise ValueError("CbMover must be a JSON object.")
        return cls(
            iso3=_iso3(value.get("iso3"), "iso3"),
            name=_text(value.get("name"), "name"),
            delta_tonnes_12m=_number(
                value.get("delta_tonnes_12m"), "delta_tonnes_12m"
            ),
            from_month=_month(value.get("from_month"), "from_month"),
            to_month=_month(value.get("to_month"), "to_month"),
        )


@dataclass(frozen=True, slots=True)
class CbReserves:
    as_of_month: str | None
    indicator: str
    value_is_ounces: bool
    total_tonnes: float | None
    holders_count: int | None
    top_holders: tuple[CbHolder, ...]
    top_buyers_12m: tuple[CbMover, ...]
    top_sellers_12m: tuple[CbMover, ...]
    state: DataState
    source: str
    source_url: str
    fetched_at: str
    methodology_version: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _optional_month(self.as_of_month, "as_of_month")
        _text(self.indicator, "indicator")
        _boolean(self.value_is_ounces, "value_is_ounces")
        state = _state(self.state)
        _text(self.source, "source")
        _text(self.source_url, "source_url")
        _datetime_text(self.fetched_at, "fetched_at")
        _text(self.methodology_version, "methodology_version")
        _warning_tuple(self.warnings)
        _typed_tuple(self.top_holders, "top_holders", CbHolder)
        _typed_tuple(self.top_buyers_12m, "top_buyers_12m", CbMover)
        _typed_tuple(self.top_sellers_12m, "top_sellers_12m", CbMover)
        if state in (DataState.OK, DataState.STALE):
            if self.as_of_month is None:
                raise ValueError(
                    "as_of_month is required for an ok/stale section."
                )
            if self.value_is_ounces is not True:
                raise ValueError(
                    "value_is_ounces must be true for numeric sections."
                )
            if self.total_tonnes is None or self.holders_count is None:
                raise ValueError("ok/stale sections must include totals.")
            _nonnegative(self.total_tonnes, "total_tonnes")
            _integer(self.holders_count, "holders_count", minimum=1)
            if not self.top_holders:
                raise ValueError(
                    "ok/stale sections must include top holders."
                )
            return
        if (
            self.total_tonnes is not None
            or self.holders_count is not None
            or self.top_holders
            or self.top_buyers_12m
            or self.top_sellers_12m
        ):
            raise ValueError(
                f"{state.value} sections must omit numeric values."
            )
        if state is DataState.INSUFFICIENT_HISTORY and self.as_of_month is None:
            raise ValueError("insufficient_history requires as_of_month.")

    def to_dict(self) -> dict[str, object]:
        return {
            "as_of_month": self.as_of_month,
            "indicator": self.indicator,
            "value_is_ounces": self.value_is_ounces,
            "total_tonnes": self.total_tonnes,
            "holders_count": self.holders_count,
            "top_holders": [holder.to_dict() for holder in self.top_holders],
            "top_buyers_12m": [mover.to_dict() for mover in self.top_buyers_12m],
            "top_sellers_12m": [
                mover.to_dict() for mover in self.top_sellers_12m
            ],
            "state": self.state.value,
            "source": self.source,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "methodology_version": self.methodology_version,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "CbReserves":
        if not isinstance(value, dict):
            raise ValueError("CB reserves must be a JSON object.")
        holders = _dict_list(value.get("top_holders"), "top_holders")
        buyers = _dict_list(value.get("top_buyers_12m"), "top_buyers_12m")
        sellers = _dict_list(value.get("top_sellers_12m"), "top_sellers_12m")
        return cls(
            as_of_month=_optional_month(
                value.get("as_of_month"), "as_of_month"
            ),
            indicator=_text(value.get("indicator"), "indicator"),
            value_is_ounces=_boolean(
                value.get("value_is_ounces"), "value_is_ounces"
            ),
            total_tonnes=_optional_number(
                value.get("total_tonnes"), "total_tonnes"
            ),
            holders_count=_optional_integer(
                value.get("holders_count"), "holders_count"
            ),
            top_holders=tuple(
                CbHolder.from_dict(item) for item in holders
            ),
            top_buyers_12m=tuple(CbMover.from_dict(item) for item in buyers),
            top_sellers_12m=tuple(CbMover.from_dict(item) for item in sellers),
            state=_state(value.get("state")),
            source=_text(value.get("source"), "source"),
            source_url=_text(value.get("source_url"), "source_url"),
            fetched_at=_datetime_text(value.get("fetched_at"), "fetched_at"),
            methodology_version=_text(
                value.get("methodology_version"), "methodology_version"
            ),
            warnings=_warnings(value.get("warnings", [])),
        )


@dataclass(frozen=True, slots=True)
class CrossCurrencyGold:
    currency: str
    pair: str
    value: float | None
    gold_usd: float | None
    gold_date: str | None
    gold_source: str
    gold_source_url: str
    fx_pair: str
    fx_rate: float | None
    fx_orientation: str
    fx_date: str | None
    fx_source: str
    fx_source_url: str
    state: DataState
    fetched_at: str
    methodology_version: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.currency, str) or _ISO3.match(self.currency) is None:
            raise ValueError("currency must be an ISO3 currency code.")
        _text(self.pair, "pair")
        state = _state(self.state)
        _text(self.gold_source, "gold_source")
        _text(self.gold_source_url, "gold_source_url")
        _text(self.fx_pair, "fx_pair")
        if self.fx_orientation not in ("multiply", "divide"):
            raise ValueError("fx_orientation must be multiply or divide.")
        _text(self.fx_source, "fx_source")
        _text(self.fx_source_url, "fx_source_url")
        _datetime_text(self.fetched_at, "fetched_at")
        _text(self.methodology_version, "methodology_version")
        _warning_tuple(self.warnings)
        if state in (DataState.OK, DataState.STALE):
            for name in ("value", "gold_usd", "fx_rate"):
                number = _number(getattr(self, name), name)
                if number <= 0:
                    raise ValueError(f"{name} must be positive.")
            if self.gold_date is None or self.fx_date is None:
                raise ValueError(
                    "ok/stale cross-currency entries require dates."
                )
            _date(self.gold_date, "gold_date")
            _date(self.fx_date, "fx_date")
            return
        for name in ("value", "gold_usd", "fx_rate"):
            if getattr(self, name) is not None:
                raise ValueError(
                    f"{state.value} cross-currency entries must omit numbers."
                )
        if self.gold_date is not None:
            _date(self.gold_date, "gold_date")
        if self.fx_date is not None:
            _date(self.fx_date, "fx_date")

    def to_dict(self) -> dict[str, object]:
        return {
            "currency": self.currency,
            "pair": self.pair,
            "value": self.value,
            "gold_usd": self.gold_usd,
            "gold_date": self.gold_date,
            "gold_source": self.gold_source,
            "gold_source_url": self.gold_source_url,
            "fx_pair": self.fx_pair,
            "fx_rate": self.fx_rate,
            "fx_orientation": self.fx_orientation,
            "fx_date": self.fx_date,
            "fx_source": self.fx_source,
            "fx_source_url": self.fx_source_url,
            "state": self.state.value,
            "fetched_at": self.fetched_at,
            "methodology_version": self.methodology_version,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "CrossCurrencyGold":
        if not isinstance(value, dict):
            raise ValueError("Cross-currency entry must be a JSON object.")
        warnings = value.get("warnings", [])
        if not isinstance(warnings, list):
            raise ValueError("warnings must be a list.")
        return cls(
            currency=_text(value.get("currency"), "currency"),
            pair=_text(value.get("pair"), "pair"),
            value=_optional_number(value.get("value"), "value"),
            gold_usd=_optional_number(value.get("gold_usd"), "gold_usd"),
            gold_date=_optional_date(value.get("gold_date"), "gold_date"),
            gold_source=_text(value.get("gold_source"), "gold_source"),
            gold_source_url=_text(
                value.get("gold_source_url"), "gold_source_url"
            ),
            fx_pair=_text(value.get("fx_pair"), "fx_pair"),
            fx_rate=_optional_number(value.get("fx_rate"), "fx_rate"),
            fx_orientation=_text(
                value.get("fx_orientation"), "fx_orientation"
            ),
            fx_date=_optional_date(value.get("fx_date"), "fx_date"),
            fx_source=_text(value.get("fx_source"), "fx_source"),
            fx_source_url=_text(
                value.get("fx_source_url"), "fx_source_url"
            ),
            state=_state(value.get("state")),
            fetched_at=_datetime_text(value.get("fetched_at"), "fetched_at"),
            methodology_version=_text(
                value.get("methodology_version"), "methodology_version"
            ),
            warnings=tuple(_text(item, "warning") for item in warnings),
        )


@dataclass(frozen=True, slots=True)
class GoldDriver:
    symbol: str
    label: str
    value: float | None
    change_pct: float | None
    correlation_30d: float | None
    observations: int | None
    as_of: str | None
    state: DataState
    source: str
    source_url: str
    fetched_at: str
    methodology_version: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.symbol, "symbol")
        _text(self.label, "label")
        state = _state(self.state)
        _text(self.source, "source")
        _text(self.source_url, "source_url")
        _datetime_text(self.fetched_at, "fetched_at")
        _text(self.methodology_version, "methodology_version")
        _warning_tuple(self.warnings)
        _optional_date(self.as_of, "as_of")
        if state is DataState.OK:
            _number(self.value, "value")
            _number(self.change_pct, "change_pct")
            correlation = _number(self.correlation_30d, "correlation_30d")
            if not -1.0 <= correlation <= 1.0:
                raise ValueError("correlation_30d must be between -1 and 1.")
            _integer(
                self.observations,
                "observations",
                minimum=DRIVERS_MIN_OBSERVATIONS,
            )
            if self.as_of is None:
                raise ValueError("ok driver entries require as_of.")
            return
        for name in (
            "value",
            "change_pct",
            "correlation_30d",
            "observations",
        ):
            if getattr(self, name) is not None:
                raise ValueError(f"{state.value} driver entries must omit numbers.")

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "label": self.label,
            "value": self.value,
            "change_pct": self.change_pct,
            "correlation_30d": self.correlation_30d,
            "observations": self.observations,
            "as_of": self.as_of,
            "state": self.state.value,
            "source": self.source,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "methodology_version": self.methodology_version,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "GoldDriver":
        if not isinstance(value, dict):
            raise ValueError("Gold driver must be a JSON object.")
        warnings = value.get("warnings", [])
        if not isinstance(warnings, list):
            raise ValueError("warnings must be a list.")
        return cls(
            symbol=_text(value.get("symbol"), "symbol"),
            label=_text(value.get("label"), "label"),
            value=_optional_number(value.get("value"), "value"),
            change_pct=_optional_number(
                value.get("change_pct"), "change_pct"
            ),
            correlation_30d=_optional_number(
                value.get("correlation_30d"), "correlation_30d"
            ),
            observations=_optional_integer(
                value.get("observations"), "observations"
            ),
            as_of=_optional_date(value.get("as_of"), "as_of"),
            state=_state(value.get("state")),
            source=_text(value.get("source"), "source"),
            source_url=_text(value.get("source_url"), "source_url"),
            fetched_at=_datetime_text(value.get("fetched_at"), "fetched_at"),
            methodology_version=_text(
                value.get("methodology_version"), "methodology_version"
            ),
            warnings=tuple(_text(item, "warning") for item in warnings),
        )


@dataclass(frozen=True, slots=True)
class GoldContextReport:
    as_of: str
    methodology_version: str
    cb_reserves: CbReserves | None
    provenance: Provenance
    cross_currency: tuple[CrossCurrencyGold, ...] = ()
    drivers: tuple[GoldDriver, ...] = ()

    def __post_init__(self) -> None:
        _datetime_text(self.as_of, "as_of")
        _text(self.methodology_version, "methodology_version")
        if self.cb_reserves is not None and not isinstance(
            self.cb_reserves, CbReserves
        ):
            raise ValueError("cb_reserves must be a CbReserves value or null.")
        if not isinstance(self.provenance, Provenance):
            raise ValueError("provenance must be a Provenance value.")
        _typed_tuple(self.cross_currency, "cross_currency", CrossCurrencyGold)
        _typed_tuple(self.drivers, "drivers", GoldDriver)

    def to_dict(self) -> dict[str, object]:
        return {
            "as_of": self.as_of,
            "methodology_version": self.methodology_version,
            "cb_reserves": (
                self.cb_reserves.to_dict()
                if self.cb_reserves is not None
                else None
            ),
            "cross_currency": [
                entry.to_dict() for entry in self.cross_currency
            ],
            "drivers": [driver.to_dict() for driver in self.drivers],
            "provenance": self.provenance.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class IntelCacheRecord:
    version: int
    saved_at: str
    cb_reserves: CbReserves

    def __post_init__(self) -> None:
        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise ValueError("Intel cache version must be an integer.")
        if self.version not in SUPPORTED_INTEL_CACHE_VERSIONS:
            raise ValueError(f"unsupported intel cache version: {self.version}")
        _datetime_text(self.saved_at, "saved_at")
        if not isinstance(self.cb_reserves, CbReserves):
            raise ValueError("Intel cache cb_reserves must be a CbReserves value.")

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "cb_reserves": self.cb_reserves.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: object) -> "IntelCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("Intel cache must be a JSON object.")
        version = value.get("version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("Intel cache version must be an integer.")
        if version not in SUPPORTED_INTEL_CACHE_VERSIONS:
            raise ValueError(f"unsupported intel cache version: {version}")
        section = value.get("cb_reserves")
        if not isinstance(section, dict):
            raise ValueError("Intel cache cb_reserves must be an object.")
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            cb_reserves=CbReserves.from_dict(section),
        )


@dataclass(frozen=True, slots=True)
class CrossCurrencyCacheRecord:
    version: int
    saved_at: str
    cross_currency: tuple[CrossCurrencyGold, ...]

    def __post_init__(self) -> None:
        _cache_header(self.version, self.saved_at)
        _typed_tuple(self.cross_currency, "cross_currency", CrossCurrencyGold)
        if not self.cross_currency:
            raise ValueError("Cross-currency cache must include entries.")

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "cross_currency": [
                entry.to_dict() for entry in self.cross_currency
            ],
        }

    @classmethod
    def from_dict(cls, value: object) -> "CrossCurrencyCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("Cross-currency cache must be a JSON object.")
        version = _cache_version(value.get("version"))
        entries = _dict_list(
            value.get("cross_currency"), "cross_currency"
        )
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            cross_currency=tuple(
                CrossCurrencyGold.from_dict(item) for item in entries
            ),
        )


@dataclass(frozen=True, slots=True)
class DriversCacheRecord:
    version: int
    saved_at: str
    drivers: tuple[GoldDriver, ...]

    def __post_init__(self) -> None:
        _cache_header(self.version, self.saved_at)
        _typed_tuple(self.drivers, "drivers", GoldDriver)
        if not self.drivers:
            raise ValueError("Drivers cache must include entries.")

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "drivers": [driver.to_dict() for driver in self.drivers],
        }

    @classmethod
    def from_dict(cls, value: object) -> "DriversCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("Drivers cache must be a JSON object.")
        version = _cache_version(value.get("version"))
        drivers = _dict_list(value.get("drivers"), "drivers")
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            drivers=tuple(GoldDriver.from_dict(item) for item in drivers),
        )


def _cache_version(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Intel cache version must be an integer.")
    if value not in SUPPORTED_INTEL_CACHE_VERSIONS:
        raise ValueError(f"unsupported intel cache version: {value}")
    return value


def _cache_header(version: int, saved_at: str) -> None:
    _cache_version(version)
    _datetime_text(saved_at, "saved_at")


__all__ = [
    "CB_RESERVES_INDICATOR",
    "CB_RESERVES_METHODOLOGY_VERSION",
    "CROSS_CURRENCY_METHODOLOGY_VERSION",
    "DRIVERS_METHODOLOGY_VERSION",
    "DRIVERS_MIN_OBSERVATIONS",
    "ECB_EXR_LICENSE_NOTE",
    "ECB_EXR_SOURCE",
    "ECB_EXR_SOURCE_URL",
    "EIA_LICENSE_NOTE",
    "FED_H15_LICENSE_NOTE",
    "FX_STALE_AFTER_DAYS",
    "IMF_IRFCL_SOURCE",
    "IMF_IRFCL_SOURCE_URL",
    "IMF_LICENSE_NOTE",
    "IMF_VALUATION_CAVEAT",
    "INTEL_CACHE_VERSION",
    "SUPPORTED_INTEL_CACHE_VERSIONS",
    "TARGET_CURRENCIES",
    "TREASURY_LICENSE_NOTE",
    "TWELVE_DATA_LICENSE_NOTE",
    "YAHOO_LICENSE_NOTE",
    "CbHolder",
    "CbMover",
    "CbReserves",
    "CrossCurrencyCacheRecord",
    "CrossCurrencyGold",
    "DataState",
    "DriversCacheRecord",
    "GoldContextReport",
    "GoldDriver",
    "IntelCacheRecord",
    "Provenance",
    "SourceRef",
    "month_end",
    "shift_month",
]

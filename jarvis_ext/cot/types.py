"""Validated CFTC COT context types and local cache schema."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

COT_CACHE_VERSION = 1
SUPPORTED_COT_CACHE_VERSIONS = (1,)


class CotCacheError(RuntimeError):
    """A local COT cache error."""


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _optional_text(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _text(value, name)


def _integer(
    value: object,
    name: str,
    *,
    minimum: int | None = 0,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number.")
    return result


def _date_text(value: object, name: str) -> str:
    text = _text(value, name)
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be an ISO date.") from None
    return text


def _datetime_text(value: object, name: str) -> str:
    text = _text(value, name).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be an ISO datetime.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class CotWeek:
    report_date: str
    open_interest: int
    noncommercial_long: int
    noncommercial_short: int
    noncommercial_net: int
    noncommercial_net_pct_open_interest: float

    def __post_init__(self) -> None:
        _date_text(self.report_date, "report_date")
        _integer(self.open_interest, "open_interest", minimum=1)
        _integer(self.noncommercial_long, "noncommercial_long")
        _integer(self.noncommercial_short, "noncommercial_short")
        if self.noncommercial_net != (
            self.noncommercial_long - self.noncommercial_short
        ):
            raise ValueError("noncommercial_net does not match long/short.")
        _number(self.noncommercial_net_pct_open_interest, "net_pct_open_interest")

    def to_dict(self) -> dict[str, object]:
        return {
            "report_date": self.report_date,
            "open_interest": self.open_interest,
            "noncommercial_long": self.noncommercial_long,
            "noncommercial_short": self.noncommercial_short,
            "noncommercial_net": self.noncommercial_net,
            "noncommercial_net_pct_open_interest": (
                self.noncommercial_net_pct_open_interest
            ),
        }


@dataclass(frozen=True, slots=True)
class CotContext:
    symbol: str
    market: str
    contract_code: str
    report_date: str
    as_of: str
    lag_days: int
    open_interest: int
    noncommercial_long: int
    noncommercial_short: int
    noncommercial_spread: int
    noncommercial_net: int
    noncommercial_net_pct_open_interest: float
    noncommercial_long_short_ratio: float | None
    commercial_long: int
    commercial_short: int
    commercial_net: int
    nonreportable_long: int
    nonreportable_short: int
    nonreportable_net: int
    prior_report_date: str | None
    open_interest_change: int | None
    noncommercial_long_change: int | None
    noncommercial_short_change: int | None
    noncommercial_net_change: int | None
    commercial_net_change: int | None
    nonreportable_net_change: int | None
    weeks: tuple[CotWeek, ...]
    source: str
    source_url: str
    fetched_at: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("symbol", "market", "contract_code"):
            _text(getattr(self, name), name)
        _date_text(self.report_date, "report_date")
        _datetime_text(self.as_of, "as_of")
        _integer(self.lag_days, "lag_days")
        _integer(self.open_interest, "open_interest", minimum=1)
        for name in (
            "noncommercial_long",
            "noncommercial_short",
            "noncommercial_spread",
            "commercial_long",
            "commercial_short",
            "nonreportable_long",
            "nonreportable_short",
        ):
            _integer(getattr(self, name), name)
        if self.noncommercial_net != (
            self.noncommercial_long - self.noncommercial_short
        ):
            raise ValueError("noncommercial_net does not match long/short.")
        if self.commercial_net != self.commercial_long - self.commercial_short:
            raise ValueError("commercial_net does not match long/short.")
        if self.nonreportable_net != (
            self.nonreportable_long - self.nonreportable_short
        ):
            raise ValueError("nonreportable_net does not match long/short.")
        _number(
            self.noncommercial_net_pct_open_interest,
            "noncommercial_net_pct_open_interest",
        )
        if self.noncommercial_long_short_ratio is not None:
            ratio = _number(
                self.noncommercial_long_short_ratio,
                "noncommercial_long_short_ratio",
            )
            if ratio < 0:
                raise ValueError(
                    "noncommercial_long_short_ratio must not be negative."
                )
        if self.prior_report_date is not None:
            _date_text(self.prior_report_date, "prior_report_date")
        for name in (
            "open_interest_change",
            "noncommercial_long_change",
            "noncommercial_short_change",
            "noncommercial_net_change",
            "commercial_net_change",
            "nonreportable_net_change",
        ):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int)
            ):
                raise ValueError(f"{name} must be an integer or null.")
        if not isinstance(self.weeks, tuple):
            raise ValueError("weeks must be a tuple.")
        if any(not isinstance(item, CotWeek) for item in self.weeks):
            raise ValueError("weeks must contain CotWeek values.")
        if not self.weeks:
            raise ValueError("weeks must not be empty.")
        for name in ("source", "source_url"):
            _text(getattr(self, name), name)
        _datetime_text(self.fetched_at, "fetched_at")
        if not isinstance(self.warnings, tuple):
            raise ValueError("warnings must be a tuple.")
        if any(not isinstance(item, str) for item in self.warnings):
            raise ValueError("warnings must contain strings.")

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "market": self.market,
            "contract_code": self.contract_code,
            "report_date": self.report_date,
            "as_of": self.as_of,
            "lag_days": self.lag_days,
            "open_interest": self.open_interest,
            "noncommercial_long": self.noncommercial_long,
            "noncommercial_short": self.noncommercial_short,
            "noncommercial_spread": self.noncommercial_spread,
            "noncommercial_net": self.noncommercial_net,
            "noncommercial_net_pct_open_interest": (
                self.noncommercial_net_pct_open_interest
            ),
            "noncommercial_long_short_ratio": (
                self.noncommercial_long_short_ratio
            ),
            "commercial_long": self.commercial_long,
            "commercial_short": self.commercial_short,
            "commercial_net": self.commercial_net,
            "nonreportable_long": self.nonreportable_long,
            "nonreportable_short": self.nonreportable_short,
            "nonreportable_net": self.nonreportable_net,
            "prior_report_date": self.prior_report_date,
            "open_interest_change": self.open_interest_change,
            "noncommercial_long_change": self.noncommercial_long_change,
            "noncommercial_short_change": self.noncommercial_short_change,
            "noncommercial_net_change": self.noncommercial_net_change,
            "commercial_net_change": self.commercial_net_change,
            "nonreportable_net_change": self.nonreportable_net_change,
            "weeks": [week.to_dict() for week in self.weeks],
            "source": self.source,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CotContext":
        if not isinstance(value, dict):
            raise ValueError("COT context must be a JSON object.")
        weeks = value.get("weeks")
        if not isinstance(weeks, list):
            raise ValueError("COT context weeks must be a list.")
        parsed_weeks = tuple(
            CotWeek(
                report_date=_text(item.get("report_date"), "report_date"),
                open_interest=_integer(item.get("open_interest"), "open_interest", minimum=1),
                noncommercial_long=_integer(
                    item.get("noncommercial_long"), "noncommercial_long"
                ),
                noncommercial_short=_integer(
                    item.get("noncommercial_short"), "noncommercial_short"
                ),
                noncommercial_net=_integer(
                    item.get("noncommercial_net"),
                    "noncommercial_net",
                    minimum=None,
                ),
                noncommercial_net_pct_open_interest=_number(
                    item.get("noncommercial_net_pct_open_interest"),
                    "noncommercial_net_pct_open_interest",
                ),
            )
            for item in weeks
            if isinstance(item, dict)
        )
        if len(parsed_weeks) != len(weeks):
            raise ValueError("COT context weeks contain a non-object entry.")
        warnings = value.get("warnings", [])
        if not isinstance(warnings, list):
            raise ValueError("COT context warnings must be a list.")
        return cls(
            symbol=_text(value.get("symbol"), "symbol"),
            market=_text(value.get("market"), "market"),
            contract_code=_text(value.get("contract_code"), "contract_code"),
            report_date=_text(value.get("report_date"), "report_date"),
            as_of=_datetime_text(value.get("as_of"), "as_of"),
            lag_days=_integer(value.get("lag_days"), "lag_days"),
            open_interest=_integer(
                value.get("open_interest"), "open_interest", minimum=1
            ),
            noncommercial_long=_integer(
                value.get("noncommercial_long"), "noncommercial_long"
            ),
            noncommercial_short=_integer(
                value.get("noncommercial_short"), "noncommercial_short"
            ),
            noncommercial_spread=_integer(
                value.get("noncommercial_spread"), "noncommercial_spread"
            ),
            noncommercial_net=_integer(
                value.get("noncommercial_net"),
                "noncommercial_net",
                minimum=None,
            ),
            noncommercial_net_pct_open_interest=_number(
                value.get("noncommercial_net_pct_open_interest"),
                "noncommercial_net_pct_open_interest",
            ),
            noncommercial_long_short_ratio=_optional_number(
                value.get("noncommercial_long_short_ratio"),
                "noncommercial_long_short_ratio",
            ),
            commercial_long=_integer(
                value.get("commercial_long"), "commercial_long"
            ),
            commercial_short=_integer(
                value.get("commercial_short"), "commercial_short"
            ),
            commercial_net=_integer(
                value.get("commercial_net"),
                "commercial_net",
                minimum=None,
            ),
            nonreportable_long=_integer(
                value.get("nonreportable_long"), "nonreportable_long"
            ),
            nonreportable_short=_integer(
                value.get("nonreportable_short"), "nonreportable_short"
            ),
            nonreportable_net=_integer(
                value.get("nonreportable_net"),
                "nonreportable_net",
                minimum=None,
            ),
            prior_report_date=_optional_date(
                value.get("prior_report_date"), "prior_report_date"
            ),
            open_interest_change=_optional_integer(
                value.get("open_interest_change"), "open_interest_change"
            ),
            noncommercial_long_change=_optional_integer(
                value.get("noncommercial_long_change"),
                "noncommercial_long_change",
            ),
            noncommercial_short_change=_optional_integer(
                value.get("noncommercial_short_change"),
                "noncommercial_short_change",
            ),
            noncommercial_net_change=_optional_integer(
                value.get("noncommercial_net_change"),
                "noncommercial_net_change",
            ),
            commercial_net_change=_optional_integer(
                value.get("commercial_net_change"), "commercial_net_change"
            ),
            nonreportable_net_change=_optional_integer(
                value.get("nonreportable_net_change"),
                "nonreportable_net_change",
            ),
            weeks=parsed_weeks,
            source=_text(value.get("source"), "source"),
            source_url=_text(value.get("source_url"), "source_url"),
            fetched_at=_datetime_text(value.get("fetched_at"), "fetched_at"),
            warnings=tuple(_text(item, "warning") for item in warnings),
        )


@dataclass(frozen=True, slots=True)
class CotCacheRecord:
    version: int = COT_CACHE_VERSION
    saved_at: str = ""
    context: CotContext | None = None

    def __post_init__(self) -> None:
        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise ValueError("COT cache version must be an integer.")
        if self.version not in SUPPORTED_COT_CACHE_VERSIONS:
            raise ValueError(f"unsupported COT cache version: {self.version}")
        _datetime_text(self.saved_at, "saved_at")
        if not isinstance(self.context, CotContext):
            raise ValueError("COT cache context must be a CotContext.")

    def to_dict(self) -> dict[str, object]:
        assert self.context is not None
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "context": self.context.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CotCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("COT cache must be a JSON object.")
        version = value.get("version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("COT cache version must be an integer.")
        if version not in SUPPORTED_COT_CACHE_VERSIONS:
            raise ValueError(f"unsupported COT cache version: {version}")
        context = value.get("context")
        if not isinstance(context, dict):
            raise ValueError("COT cache context must be an object.")
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            context=CotContext.from_dict(context),
        )


def _optional_integer(value: object, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer or null.")
    return value


def _optional_number(value: object, name: str) -> float | None:
    if value is None:
        return None
    return _number(value, name)


def _optional_date(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _date_text(value, name)


__all__ = [
    "COT_CACHE_VERSION",
    "SUPPORTED_COT_CACHE_VERSIONS",
    "CotCacheError",
    "CotCacheRecord",
    "CotContext",
    "CotWeek",
]

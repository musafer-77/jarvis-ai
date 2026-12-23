"""Validated types for cached Fed market-path context."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from jarvis_ext.intel.types import (
    INTEL_CACHE_VERSION,
    SUPPORTED_INTEL_CACHE_VERSIONS,
    DataState,
    Provenance,
)

FED_MARKET_PATH_METHODOLOGY_VERSION = "fed-market-path-v1"
FED_MARKET_STALE_AFTER_DAYS = 5
FED_FORWARD_WINDOW_COUNT = 4
FED_PROBABILITY_TOLERANCE = 0.25
MPT_SOURCE = (
    "Federal Reserve Bank of Atlanta, Market Probability Tracker (MPT)"
)
MPT_SOURCE_URL = (
    "https://www.atlantafed.org/research-and-data/data/"
    "market-probability-tracker"
)
MPT_DATA_URL = (
    "https://www.atlantafed.org/-/media/Project/Atlanta/FRBA/Documents/"
    "research-and-data/data/market-probability-tracker/mpt_histdata.xlsx"
)
MPT_LICENSE_NOTE = (
    "Federal Reserve Bank of Atlanta MPT terms: personal, educational, "
    "noncommercial use with attribution; no redistribution; MPT uses CME "
    "data with permission."
)
NY_FED_SOURCE = (
    "Federal Reserve Bank of New York, Effective Federal Funds Rate (EFFR)"
)
NY_FED_SOURCE_URL = (
    "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.csv"
)
NY_FED_DOCS_URL = (
    "https://markets.newyorkfed.org/static/docs/markets-api.html"
)
NY_FED_LICENSE_NOTE = (
    "Subject to the New York Fed Terms of Use at newyorkfed.org. The New "
    "York Fed is not responsible for publication of EFFR data by JARVIS "
    "and does not sanction or endorse any particular republication."
)
FED_MARKET_SCOPE_CAVEAT = (
    "Quarterly 3-month SOFR-implied range context; not single-meeting "
    "FedWatch odds and not trading advice."
)
_RATE_LIMIT_BPS = 100_000.0
_RATE_LIMIT_PCT = 1_000.0
_TARGET_RANGE = re.compile(
    r"^\s*(-?\d+)\s*bps\s*-\s*(-?\d+)\s*bps\s*$"
)


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _optional_text(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _text(value, name)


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


def _bounded_number(
    value: object,
    name: str,
    minimum: float,
    maximum: float,
) -> float:
    number = _number(value, name)
    if number < minimum or number > maximum:
        raise ValueError(
            f"{name} must be between {minimum:g} and {maximum:g}."
        )
    return number


def _probability(value: object, name: str) -> float:
    return _bounded_number(value, name, 0.0, 100.0)


def _date(value: object, name: str) -> str:
    text = _text(value, name)
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise ValueError(f"{name} must be a YYYY-MM-DD date.")
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError(f"{name} must be between 1900 and 2200.")
    return text


def _optional_date(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _date(value, name)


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


def _target_range(value: object, name: str) -> str:
    text = _text(value, name)
    match = _TARGET_RANGE.match(text)
    if match is None:
        raise ValueError(f"{name} must be '<lower>bps - <upper>bps'.")
    lower = int(match.group(1))
    upper = int(match.group(2))
    if lower >= upper:
        raise ValueError(f"{name} lower bound must be below upper bound.")
    return text


def _optional_target_range(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _target_range(value, name)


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
        raise ValueError(
            f"{name} must contain {item_type.__name__} values."
        )
    return value


def _dict_list(value: object, name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list.")
    result: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError(f"{name} must contain JSON objects.")
        result.append(item)
    return result


def _cache_header(version: object, saved_at: object) -> int:
    if isinstance(version, bool) or not isinstance(version, int):
        raise ValueError("Fed market cache version must be an integer.")
    if version not in SUPPORTED_INTEL_CACHE_VERSIONS:
        raise ValueError(f"unsupported Fed market cache version: {version}")
    _datetime_text(saved_at, "saved_at")
    return version


@dataclass(frozen=True, slots=True)
class FedQuarterWindow:
    reference_start: str
    target_range: str
    p_cut: float
    p_in_range: float
    p_hike: float
    mean_rate_bps: float
    p25_bps: float
    p75_bps: float
    mode_bps: float
    delta_p_cut: float | None = None
    delta_p_in_range: float | None = None
    delta_p_hike: float | None = None
    delta_mean_bps: float | None = None

    def __post_init__(self) -> None:
        _date(self.reference_start, "reference_start")
        _target_range(self.target_range, "target_range")
        p_cut = _probability(self.p_cut, "p_cut")
        p_in_range = _probability(self.p_in_range, "p_in_range")
        p_hike = _probability(self.p_hike, "p_hike")
        if abs((p_cut + p_in_range + p_hike) - 100.0) > (
            FED_PROBABILITY_TOLERANCE
        ):
            raise ValueError(
                "outcome probabilities must sum to 100 within tolerance."
            )
        _bounded_number(
            self.mean_rate_bps, "mean_rate_bps", 0.0, _RATE_LIMIT_BPS
        )
        p25 = _bounded_number(self.p25_bps, "p25_bps", 0.0, _RATE_LIMIT_BPS)
        p75 = _bounded_number(self.p75_bps, "p75_bps", 0.0, _RATE_LIMIT_BPS)
        _bounded_number(self.mode_bps, "mode_bps", 0.0, _RATE_LIMIT_BPS)
        if p25 > p75:
            raise ValueError("p25_bps must not exceed p75_bps.")
        deltas = (
            self.delta_p_cut,
            self.delta_p_in_range,
            self.delta_p_hike,
            self.delta_mean_bps,
        )
        present = [item is not None for item in deltas]
        if any(present) and not all(present):
            raise ValueError(
                "repricing deltas must be all present or all null."
            )
        if self.delta_p_cut is not None:
            _number(self.delta_p_cut, "delta_p_cut")
            _number(self.delta_p_in_range, "delta_p_in_range")
            _number(self.delta_p_hike, "delta_p_hike")
            _number(self.delta_mean_bps, "delta_mean_bps")

    @property
    def quarter_label(self) -> str:
        parsed = date.fromisoformat(self.reference_start)
        quarter = (parsed.month - 1) // 3 + 1
        return f"{parsed.year}Q{quarter}"

    def to_dict(self) -> dict[str, object]:
        return {
            "reference_start": self.reference_start,
            "target_range": self.target_range,
            "p_cut": self.p_cut,
            "p_in_range": self.p_in_range,
            "p_hike": self.p_hike,
            "mean_rate_bps": self.mean_rate_bps,
            "p25_bps": self.p25_bps,
            "p75_bps": self.p75_bps,
            "mode_bps": self.mode_bps,
            "delta_p_cut": self.delta_p_cut,
            "delta_p_in_range": self.delta_p_in_range,
            "delta_p_hike": self.delta_p_hike,
            "delta_mean_bps": self.delta_mean_bps,
        }

    @classmethod
    def from_dict(cls, value: object) -> "FedQuarterWindow":
        if not isinstance(value, dict):
            raise ValueError("FedQuarterWindow must be a JSON object.")
        return cls(
            reference_start=_date(
                value.get("reference_start"), "reference_start"
            ),
            target_range=_target_range(
                value.get("target_range"), "target_range"
            ),
            p_cut=_probability(value.get("p_cut"), "p_cut"),
            p_in_range=_probability(
                value.get("p_in_range"), "p_in_range"
            ),
            p_hike=_probability(value.get("p_hike"), "p_hike"),
            mean_rate_bps=_bounded_number(
                value.get("mean_rate_bps"),
                "mean_rate_bps",
                0.0,
                _RATE_LIMIT_BPS,
            ),
            p25_bps=_bounded_number(
                value.get("p25_bps"), "p25_bps", 0.0, _RATE_LIMIT_BPS
            ),
            p75_bps=_bounded_number(
                value.get("p75_bps"), "p75_bps", 0.0, _RATE_LIMIT_BPS
            ),
            mode_bps=_bounded_number(
                value.get("mode_bps"), "mode_bps", 0.0, _RATE_LIMIT_BPS
            ),
            delta_p_cut=_optional_number(
                value.get("delta_p_cut"), "delta_p_cut"
            ),
            delta_p_in_range=_optional_number(
                value.get("delta_p_in_range"), "delta_p_in_range"
            ),
            delta_p_hike=_optional_number(
                value.get("delta_p_hike"), "delta_p_hike"
            ),
            delta_mean_bps=_optional_number(
                value.get("delta_mean_bps"), "delta_mean_bps"
            ),
        )


@dataclass(frozen=True, slots=True)
class EffrSnapshot:
    effective_date: str
    rate_pct: float
    target_lower_pct: float
    target_upper_pct: float

    def __post_init__(self) -> None:
        _date(self.effective_date, "effective_date")
        _bounded_number(self.rate_pct, "rate_pct", -5.0, _RATE_LIMIT_PCT)
        lower = _bounded_number(
            self.target_lower_pct, "target_lower_pct", -5.0, _RATE_LIMIT_PCT
        )
        upper = _bounded_number(
            self.target_upper_pct, "target_upper_pct", -5.0, _RATE_LIMIT_PCT
        )
        if lower > upper:
            raise ValueError("target_lower_pct must not exceed target_upper_pct.")

    @property
    def target_range_pct(self) -> str:
        return f"{self.target_lower_pct:.2f}%-{self.target_upper_pct:.2f}%"

    def to_dict(self) -> dict[str, object]:
        return {
            "effective_date": self.effective_date,
            "rate_pct": self.rate_pct,
            "target_lower_pct": self.target_lower_pct,
            "target_upper_pct": self.target_upper_pct,
        }

    @classmethod
    def from_dict(cls, value: object) -> "EffrSnapshot":
        if not isinstance(value, dict):
            raise ValueError("EffrSnapshot must be a JSON object.")
        return cls(
            effective_date=_date(
                value.get("effective_date"), "effective_date"
            ),
            rate_pct=_bounded_number(
                value.get("rate_pct"), "rate_pct", -5.0, _RATE_LIMIT_PCT
            ),
            target_lower_pct=_bounded_number(
                value.get("target_lower_pct"),
                "target_lower_pct",
                -5.0,
                _RATE_LIMIT_PCT,
            ),
            target_upper_pct=_bounded_number(
                value.get("target_upper_pct"),
                "target_upper_pct",
                -5.0,
                _RATE_LIMIT_PCT,
            ),
        )


@dataclass(frozen=True, slots=True)
class FedMarketPath:
    observation_date: str | None
    previous_observation_date: str | None
    target_range: str | None
    windows: tuple[FedQuarterWindow, ...]
    effr: EffrSnapshot | None
    state: DataState
    source: str
    source_url: str
    fetched_at: str
    methodology_version: str
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        state = _state(self.state)
        if state not in (DataState.OK, DataState.STALE, DataState.ERROR):
            raise ValueError(
                "Fed market path state must be ok, stale, or error."
            )
        observation_date = _optional_date(
            self.observation_date, "observation_date"
        )
        previous_date = _optional_date(
            self.previous_observation_date, "previous_observation_date"
        )
        target_range = _optional_target_range(
            self.target_range, "target_range"
        )
        _typed_tuple(self.windows, "windows", FedQuarterWindow)
        if self.effr is not None and not isinstance(
            self.effr, EffrSnapshot
        ):
            raise ValueError("effr must be an EffrSnapshot value or null.")
        _text(self.source, "source")
        _text(self.source_url, "source_url")
        _datetime_text(self.fetched_at, "fetched_at")
        _text(self.methodology_version, "methodology_version")
        _warning_tuple(self.warnings)
        if state in (DataState.OK, DataState.STALE):
            if observation_date is None or target_range is None:
                raise ValueError(
                    "numeric Fed market path requires observation_date and "
                    "target_range."
                )
            if len(self.windows) != FED_FORWARD_WINDOW_COUNT:
                raise ValueError(
                    f"numeric Fed market path requires exactly "
                    f"{FED_FORWARD_WINDOW_COUNT} windows."
                )
            if self.effr is None:
                raise ValueError(
                    "numeric Fed market path requires an EFFR snapshot."
                )
            starts = [window.reference_start for window in self.windows]
            if starts != sorted(starts) or len(set(starts)) != len(starts):
                raise ValueError(
                    "Fed market path windows must be unique and sorted."
                )
            if any(
                window.target_range != target_range
                for window in self.windows
            ):
                raise ValueError(
                    "Fed market path windows must share target_range."
                )
            has_deltas = [
                window.delta_mean_bps is not None for window in self.windows
            ]
            if previous_date is None:
                if any(has_deltas):
                    raise ValueError(
                        "repricing deltas require previous_observation_date."
                    )
            else:
                if previous_date >= observation_date:
                    raise ValueError(
                        "previous_observation_date must precede "
                        "observation_date."
                    )
                if not any(has_deltas):
                    raise ValueError(
                        "previous_observation_date requires repricing deltas "
                        "for at least one window."
                    )
            return
        if (
            observation_date is not None
            or previous_date is not None
            or target_range is not None
            or self.windows
            or self.effr is not None
        ):
            raise ValueError("error Fed market path must omit numeric values.")
        if not self.warnings:
            raise ValueError("error Fed market path requires a warning.")

    def to_dict(self) -> dict[str, object]:
        return {
            "observation_date": self.observation_date,
            "previous_observation_date": self.previous_observation_date,
            "target_range": self.target_range,
            "windows": [window.to_dict() for window in self.windows],
            "effr": self.effr.to_dict() if self.effr is not None else None,
            "state": self.state.value,
            "source": self.source,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "methodology_version": self.methodology_version,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "FedMarketPath":
        if not isinstance(value, dict):
            raise ValueError("FedMarketPath must be a JSON object.")
        windows = _dict_list(value.get("windows"), "windows")
        effr_raw = value.get("effr")
        if effr_raw is not None and not isinstance(effr_raw, dict):
            raise ValueError("effr must be a JSON object or null.")
        warnings = value.get("warnings", [])
        if not isinstance(warnings, list):
            raise ValueError("warnings must be a list.")
        return cls(
            observation_date=_optional_date(
                value.get("observation_date"), "observation_date"
            ),
            previous_observation_date=_optional_date(
                value.get("previous_observation_date"),
                "previous_observation_date",
            ),
            target_range=_optional_target_range(
                value.get("target_range"), "target_range"
            ),
            windows=tuple(
                FedQuarterWindow.from_dict(item) for item in windows
            ),
            effr=(
                EffrSnapshot.from_dict(effr_raw)
                if effr_raw is not None
                else None
            ),
            state=_state(value.get("state")),
            source=_text(value.get("source"), "source"),
            source_url=_text(value.get("source_url"), "source_url"),
            fetched_at=_datetime_text(
                value.get("fetched_at"), "fetched_at"
            ),
            methodology_version=_text(
                value.get("methodology_version"), "methodology_version"
            ),
            warnings=tuple(_text(item, "warning") for item in warnings),
        )


@dataclass(frozen=True, slots=True)
class FedMarketPathCacheRecord:
    version: int
    saved_at: str
    market_path: FedMarketPath

    def __post_init__(self) -> None:
        _cache_header(self.version, self.saved_at)
        if not isinstance(self.market_path, FedMarketPath):
            raise ValueError(
                "Fed market cache market_path must be a FedMarketPath value."
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "market_path": self.market_path.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: object) -> "FedMarketPathCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("Fed market cache must be a JSON object.")
        version = _cache_header(value.get("version"), value.get("saved_at"))
        section = value.get("market_path")
        if not isinstance(section, dict):
            raise ValueError("Fed market cache market_path must be an object.")
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            market_path=FedMarketPath.from_dict(section),
        )


@dataclass(frozen=True, slots=True)
class FedMarketReport:
    as_of: str
    methodology_version: str
    market_path: FedMarketPath | None
    provenance: Provenance

    def __post_init__(self) -> None:
        _datetime_text(self.as_of, "as_of")
        _text(self.methodology_version, "methodology_version")
        if self.market_path is not None and not isinstance(
            self.market_path, FedMarketPath
        ):
            raise ValueError(
                "market_path must be a FedMarketPath value or null."
            )
        if not isinstance(self.provenance, Provenance):
            raise ValueError("provenance must be a Provenance value.")

    def to_dict(self) -> dict[str, object]:
        return {
            "as_of": self.as_of,
            "methodology_version": self.methodology_version,
            "market_path": (
                self.market_path.to_dict()
                if self.market_path is not None
                else None
            ),
            "provenance": self.provenance.to_dict(),
        }


FED_MARKET_CACHE_VERSION = INTEL_CACHE_VERSION

__all__ = [
    "FED_FORWARD_WINDOW_COUNT",
    "FED_MARKET_CACHE_VERSION",
    "FED_MARKET_PATH_METHODOLOGY_VERSION",
    "FED_MARKET_SCOPE_CAVEAT",
    "FED_MARKET_STALE_AFTER_DAYS",
    "FED_PROBABILITY_TOLERANCE",
    "MPT_DATA_URL",
    "MPT_LICENSE_NOTE",
    "MPT_SOURCE",
    "MPT_SOURCE_URL",
    "NY_FED_DOCS_URL",
    "NY_FED_LICENSE_NOTE",
    "NY_FED_SOURCE",
    "NY_FED_SOURCE_URL",
    "EffrSnapshot",
    "FedMarketPath",
    "FedMarketPathCacheRecord",
    "FedMarketReport",
    "FedQuarterWindow",
]

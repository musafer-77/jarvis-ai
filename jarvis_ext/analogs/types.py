"""Validated historical-analog types."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

DEFAULT_ANALOG_HORIZON = 1
DEFAULT_ANALOG_MIN_SAMPLES = 3
ANALOG_FIELDS = ("bias", "confidence", "regime", "event_risk_level")
ANALOG_FIELD_LABELS = {
    "bias": "bias",
    "confidence": "confidence",
    "regime": "regime",
    "event_risk_level": "event risk",
}


class AnalogError(RuntimeError):
    """Raised when historical analogs cannot be built."""


@dataclass(frozen=True, slots=True)
class AnalogMatch:
    snapshot_id: int
    generated_at: str
    bias: str
    confidence: str
    regime: str
    event_risk_level: str | None
    baseline_date: str | None
    target_date: str | None
    return_pct: float
    directional_correct: bool | None

    def __post_init__(self) -> None:
        if (
            isinstance(self.snapshot_id, bool)
            or not isinstance(self.snapshot_id, int)
            or self.snapshot_id <= 0
        ):
            raise ValueError("analog snapshot_id must be a positive integer.")
        for name in ("generated_at", "bias", "confidence", "regime"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"analog {name} must be non-empty text.")
        if self.event_risk_level is not None and (
            not isinstance(self.event_risk_level, str)
            or not self.event_risk_level.strip()
        ):
            raise ValueError("analog event_risk_level must be text or null.")
        for name in ("baseline_date", "target_date"):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"analog {name} must be text or null.")
        if (
            isinstance(self.return_pct, bool)
            or not isinstance(self.return_pct, (int, float))
            or not math.isfinite(self.return_pct)
        ):
            raise ValueError("analog return_pct must be a finite number.")
        if self.directional_correct is not None and not isinstance(
            self.directional_correct, bool
        ):
            raise ValueError("analog directional_correct must be boolean or null.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AnalogReport:
    symbol: str
    interval: str
    horizon_days: int
    criteria: tuple[tuple[str, str], ...]
    matched_fields: tuple[str, ...]
    relaxed_fields: tuple[str, ...]
    matches: tuple[AnalogMatch, ...]
    sample_size: int
    directional_samples: int
    hits: int
    hit_rate: float | None
    average_return_pct: float | None
    median_return_pct: float | None
    sufficient: bool
    min_samples: int
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("symbol", "interval"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"analog report {name} must be non-empty text.")
        if (
            isinstance(self.horizon_days, bool)
            or not isinstance(self.horizon_days, int)
            or self.horizon_days < 1
        ):
            raise ValueError("analog horizon_days must be a positive integer.")
        for name in ("criteria", "matched_fields", "relaxed_fields", "matches"):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                raise ValueError(f"analog report {name} must be a tuple.")
        if any(
            not isinstance(pair, tuple)
            or len(pair) != 2
            or any(not isinstance(item, str) for item in pair)
            for pair in self.criteria
        ):
            raise ValueError("analog criteria must contain string pairs.")
        for field in self.matched_fields + self.relaxed_fields:
            if field not in ANALOG_FIELDS:
                raise ValueError(f"unknown analog field {field!r}.")
        if any(not isinstance(match, AnalogMatch) for match in self.matches):
            raise ValueError("analog matches must contain AnalogMatch values.")
        for name in ("sample_size", "directional_samples", "hits", "min_samples"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
            ):
                raise ValueError(f"analog report {name} must be a non-negative integer.")
        if self.sample_size != len(self.matches):
            raise ValueError("analog sample_size must equal the match count.")
        if self.directional_samples > self.sample_size or self.hits > self.directional_samples:
            raise ValueError("analog hit counts are inconsistent.")
        for name in ("hit_rate", "average_return_pct", "median_return_pct"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"analog report {name} must be finite or null.")
        if not isinstance(self.sufficient, bool):
            raise ValueError("analog report sufficient must be a boolean.")
        if not isinstance(self.warnings, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.warnings
        ):
            raise ValueError("analog report warnings must be a tuple of text.")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["criteria"] = [list(pair) for pair in self.criteria]
        data["matched_fields"] = list(self.matched_fields)
        data["relaxed_fields"] = list(self.relaxed_fields)
        data["matches"] = [match.to_dict() for match in self.matches]
        data["warnings"] = list(self.warnings)
        return data


__all__ = [
    "ANALOG_FIELDS",
    "ANALOG_FIELD_LABELS",
    "AnalogError",
    "AnalogMatch",
    "AnalogReport",
    "DEFAULT_ANALOG_HORIZON",
    "DEFAULT_ANALOG_MIN_SAMPLES",
]

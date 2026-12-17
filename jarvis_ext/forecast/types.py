"""Validated types for the fixed-rule forecast journal."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, Literal

from jarvis_ext.security.redaction import redact_text

FORECAST_SCHEMA_VERSION = 2
FORECAST_METHODOLOGY_VERSION = "forecast-journal-v1"
RESOLUTION_METHODOLOGY_VERSION = "forecast-resolution-v1"
SCORECARD_METHODOLOGY_VERSION = "forecast-scorecard-v1"
DEFAULT_MIN_FAMILIES = 30
DEFAULT_MIN_YES = 5
DEFAULT_MIN_NO = 5
MAX_EVIDENCE_BYTES = 32_768
MAX_HORIZON_DAYS = 365
SUPPORTED_INTERVAL = "1day"

ForecastStatus = Literal["pending", "yes", "no", "void"]
ResolutionStatus = Literal["yes", "no", "void"]

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


class ForecastError(RuntimeError):
    """Raised when the forecast journal cannot be read or written."""


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _date_text(value: object, name: str) -> str:
    text = _text(value, name)
    if _DATE.fullmatch(text) is None:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{name} must be a valid YYYY-MM-DD date.") from exc
    return text


def _probability(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number) or not 0.0 < number < 1.0:
        raise ValueError(f"{name} must be greater than 0 and less than 1.")
    return number


def _positive_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a positive finite number.")
    return number


def _integer(
    value: object,
    name: str,
    *,
    minimum: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value, limit=None)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, dict):
        return {
            str(key): _redact_value(item) for key, item in value.items()
        }
    return value


def _evidence(value: object, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object.")
    redacted = _redact_value(value)
    try:
        encoded = json.dumps(
            redacted,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be JSON serializable.") from exc
    if len(encoded) > MAX_EVIDENCE_BYTES:
        raise ValueError(
            f"{name} must not exceed {MAX_EVIDENCE_BYTES} encoded bytes."
        )
    return redacted


def _iso_datetime(value: object, name: str) -> str:
    text = _text(value, name)
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO datetime.") from exc
    return text


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    rule_version: str
    domain: str
    question: str
    horizon_days: int
    probabilities: tuple[tuple[str, float], ...]
    methodology_version: str = FORECAST_METHODOLOGY_VERSION

    def __post_init__(self) -> None:
        for name, value in (
            ("rule_id", self.rule_id),
            ("rule_version", self.rule_version),
            ("domain", self.domain),
            ("question", self.question),
            ("methodology_version", self.methodology_version),
        ):
            _text(value, name)
        if _ID.fullmatch(self.rule_id) is None:
            raise ValueError("rule_id contains unsupported characters.")
        if _ID.fullmatch(self.rule_version) is None:
            raise ValueError("rule_version contains unsupported characters.")
        _integer(self.horizon_days, "horizon_days", minimum=1)
        if self.horizon_days > MAX_HORIZON_DAYS:
            raise ValueError(
                f"horizon_days must not exceed {MAX_HORIZON_DAYS}."
            )
        if not isinstance(self.probabilities, tuple) or not self.probabilities:
            raise ValueError("probabilities must be a non-empty tuple.")
        seen: set[str] = set()
        for bias, probability in self.probabilities:
            key = _text(bias, "bias")
            if key in seen:
                raise ValueError("rule probabilities must use unique biases.")
            seen.add(key)
            _probability(probability, f"probability for {key}")

    def probability_for(self, bias: str) -> float | None:
        for key, probability in self.probabilities:
            if key == bias:
                return probability
        return None

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["probabilities"] = {
            bias: probability for bias, probability in self.probabilities
        }
        return data


@dataclass(frozen=True, slots=True)
class Forecast:
    forecast_id: str
    question: str
    rule_id: str
    rule_version: str
    domain: str
    probability: float
    deadline: str
    status: ForecastStatus
    evidence: dict[str, Any]
    methodology_version: str
    symbol: str
    baseline_date: str
    baseline_close: float
    horizon_days: int
    issued_at: str
    revision: int = 1
    supersedes_id: int | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("forecast_id", self.forecast_id),
            ("question", self.question),
            ("rule_id", self.rule_id),
            ("rule_version", self.rule_version),
            ("domain", self.domain),
            ("methodology_version", self.methodology_version),
            ("symbol", self.symbol),
            ("issued_at", self.issued_at),
        ):
            _text(value, name)
        if _ID.fullmatch(self.forecast_id) is None:
            raise ValueError("forecast_id contains unsupported characters.")
        if _ID.fullmatch(self.rule_id) is None:
            raise ValueError("rule_id contains unsupported characters.")
        if _ID.fullmatch(self.rule_version) is None:
            raise ValueError("rule_version contains unsupported characters.")
        if self.status not in ("pending", "yes", "no", "void"):
            raise ValueError("forecast status is invalid.")
        _probability(self.probability, "probability")
        _date_text(self.deadline, "deadline")
        _date_text(self.baseline_date, "baseline_date")
        _positive_number(self.baseline_close, "baseline_close")
        _integer(self.horizon_days, "horizon_days", minimum=1)
        if self.horizon_days > MAX_HORIZON_DAYS:
            raise ValueError(
                f"horizon_days must not exceed {MAX_HORIZON_DAYS}."
            )
        _iso_datetime(self.issued_at, "issued_at")
        _integer(self.revision, "revision", minimum=1)
        if self.supersedes_id is not None:
            _integer(self.supersedes_id, "supersedes_id", minimum=1)
        if self.id is not None:
            _integer(self.id, "id", minimum=1)
        object.__setattr__(
            self, "evidence", _evidence(self.evidence, "evidence")
        )

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["evidence"] = dict(self.evidence)
        return data


@dataclass(frozen=True, slots=True)
class Resolution:
    forecast_id: str
    forecast_revision: int
    status: ResolutionStatus
    resolved_at: str
    evidence: dict[str, Any]
    methodology_version: str = RESOLUTION_METHODOLOGY_VERSION
    id: int | None = None

    def __post_init__(self) -> None:
        _text(self.forecast_id, "forecast_id")
        _integer(self.forecast_revision, "forecast_revision", minimum=1)
        if self.status not in ("yes", "no", "void"):
            raise ValueError("resolution status is invalid.")
        _iso_datetime(self.resolved_at, "resolved_at")
        _text(self.methodology_version, "methodology_version")
        if self.id is not None:
            _integer(self.id, "id", minimum=1)
        object.__setattr__(
            self, "evidence", _evidence(self.evidence, "evidence")
        )

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["evidence"] = dict(self.evidence)
        return data


@dataclass(frozen=True, slots=True)
class ForecastResolutionReport:
    resolutions: tuple[Resolution, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "resolutions": [item.to_dict() for item in self.resolutions],
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class ScorecardSlice:
    rule_id: str
    rule_version: str
    methodology_version: str
    families: int = 0
    pending: int = 0
    yes: int = 0
    no: int = 0
    void: int = 0
    resolvable: int = 0
    brier: float | None = None
    wilson_low: float | None = None
    wilson_high: float | None = None
    measurable: bool = False
    void_rate: float | None = None
    min_families: int = DEFAULT_MIN_FAMILIES
    min_yes: int = DEFAULT_MIN_YES
    min_no: int = DEFAULT_MIN_NO

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Scorecard:
    generated_at: str
    slices: tuple[ScorecardSlice, ...] = ()
    min_families: int = DEFAULT_MIN_FAMILIES
    min_yes: int = DEFAULT_MIN_YES
    min_no: int = DEFAULT_MIN_NO
    warnings: tuple[str, ...] = ()
    methodology_version: str = SCORECARD_METHODOLOGY_VERSION

    def to_dict(self) -> dict[str, object]:
        return {
            "generated_at": self.generated_at,
            "methodology_version": self.methodology_version,
            "min_families": self.min_families,
            "min_yes": self.min_yes,
            "min_no": self.min_no,
            "slices": [item.to_dict() for item in self.slices],
            "warnings": list(self.warnings),
        }


def parse_deadline(value: str) -> date:
    return date.fromisoformat(_date_text(value, "deadline"))


def parse_baseline_date(value: str) -> date:
    return date.fromisoformat(_date_text(value, "baseline_date"))


__all__ = [
    "DEFAULT_MIN_FAMILIES",
    "DEFAULT_MIN_NO",
    "DEFAULT_MIN_YES",
    "FORECAST_METHODOLOGY_VERSION",
    "FORECAST_SCHEMA_VERSION",
    "ForecastError",
    "Forecast",
    "ForecastResolutionReport",
    "ForecastStatus",
    "MAX_EVIDENCE_BYTES",
    "MAX_HORIZON_DAYS",
    "RESOLUTION_METHODOLOGY_VERSION",
    "Resolution",
    "ResolutionStatus",
    "Rule",
    "SCORECARD_METHODOLOGY_VERSION",
    "SUPPORTED_INTERVAL",
    "Scorecard",
    "ScorecardSlice",
    "parse_baseline_date",
    "parse_deadline",
]

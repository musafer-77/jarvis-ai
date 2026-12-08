"""Types for deterministic snapshot outcome review."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from jarvis_ext.data.price import MAX_OUTPUTSIZE
from jarvis_ext.history.types import SnapshotOutcome

DEFAULT_HORIZONS = (1, 5)
MAX_HORIZON = 30
DEFAULT_REVIEW_OUTPUTSIZE = MAX_OUTPUTSIZE
OUTCOME_GROUP_FIELDS = (
    ("bias", "bias"),
    ("confidence", "confidence"),
    ("regime", "regime"),
    ("event_risk_level", "event risk"),
)
OUTCOME_GROUP_NAMES = tuple(field for field, _ in OUTCOME_GROUP_FIELDS)


@dataclass(frozen=True, slots=True)
class OutcomeParameters:
    horizons: tuple[int, ...] = DEFAULT_HORIZONS
    outputsize: int = DEFAULT_REVIEW_OUTPUTSIZE

    def __post_init__(self) -> None:
        if not isinstance(self.horizons, tuple) or not self.horizons:
            raise ValueError("horizons must be a non-empty tuple.")
        seen: set[int] = set()
        for horizon in self.horizons:
            if (
                isinstance(horizon, bool)
                or not isinstance(horizon, int)
                or not 1 <= horizon <= MAX_HORIZON
            ):
                raise ValueError(
                    f"each horizon must be an integer from 1 to {MAX_HORIZON}."
                )
            if horizon in seen:
                raise ValueError("horizons must be unique.")
            seen.add(horizon)
        if (
            isinstance(self.outputsize, bool)
            or not isinstance(self.outputsize, int)
            or not 1 <= self.outputsize <= MAX_OUTPUTSIZE
        ):
            raise ValueError(
                f"outputsize must be an integer from 1 to {MAX_OUTPUTSIZE}."
            )
        if self.outputsize < max(self.horizons):
            raise ValueError("outputsize must be at least the largest horizon.")


@dataclass(frozen=True, slots=True)
class OutcomeStats:
    complete: int = 0
    pending: int = 0
    unavailable: int = 0
    directional_samples: int = 0
    directional_hits: int = 0
    average_return_pct: float | None = None
    median_return_pct: float | None = None

    @property
    def total(self) -> int:
        return self.complete + self.pending + self.unavailable

    @property
    def hit_rate(self) -> float | None:
        if self.directional_samples == 0:
            return None
        return self.directional_hits / self.directional_samples

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["total"] = self.total
        data["hit_rate"] = self.hit_rate
        return data


@dataclass(frozen=True, slots=True)
class OutcomeReport:
    outcomes: tuple[SnapshotOutcome, ...]
    warnings: tuple[str, ...]


def parse_horizons(value: str) -> tuple[int, ...]:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("horizons must look like 1,5.")
    horizons: list[int] = []
    for part in value.split(","):
        text = part.strip()
        if not text:
            raise ValueError("horizons must look like 1,5.")
        try:
            horizon = int(text)
        except ValueError:
            raise ValueError("horizons must look like 1,5.") from None
        horizons.append(horizon)
    params = OutcomeParameters(horizons=tuple(horizons))
    return params.horizons


__all__ = [
    "DEFAULT_HORIZONS",
    "DEFAULT_REVIEW_OUTPUTSIZE",
    "MAX_HORIZON",
    "OUTCOME_GROUP_FIELDS",
    "OUTCOME_GROUP_NAMES",
    "OutcomeParameters",
    "OutcomeReport",
    "OutcomeStats",
    "parse_horizons",
]

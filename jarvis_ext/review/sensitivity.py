"""Read-only near-miss and threshold-headroom report for saved snapshots."""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from statistics import median
from typing import Iterable

from jarvis_ext.history.types import SnapshotHistoryRecord
from jarvis_ext.review.diagnostics import (
    DIRECTIONAL_BIASES,
    GATE_LABELS,
    GATE_ORDER,
    classify_block,
    gate_results,
)
from jarvis_ext.snapshot.types import SnapshotParameters

POST_TA_BLOCKS = frozenset(
    {
        "macro_inverse_conflict",
        "macro_contradiction",
        "macro_unconfirmed",
        "weekly_veto",
    }
)
TECHNICAL_BLOCKS = frozenset(
    {
        "technical_conflict",
        "technical_neutral",
        "technical_weak",
        "volatility_extreme",
        "chaotic_regime",
    }
)
OPERATIONAL_BLOCKS = frozenset(
    {
        "calendar_unavailable",
        "data_quality",
        "event_blackout",
        "missing_macro",
        "other",
    }
)
SENSITIVITY_ORDER = (
    "directional",
    "post_ta_parameter",
    "technical_threshold",
    "operational",
)
SENSITIVITY_LABELS = {
    "directional": "Directional call",
    "post_ta_parameter": "Post-TA parameter candidate",
    "technical_threshold": "Technical threshold candidate",
    "operational": "Operational blocker",
}
NEAR_THRESHOLD = 0.5
LIMITATIONS = (
    "Saved payloads cannot vary ADX, RSI, or EMA thresholds without raw "
    "OHLC data; technical near-misses require a future replay from source "
    "bars.",
    "Failed gates are evaluated independently, so downstream gates can fail "
    "after an earlier blocker; near-miss classes are heuristic candidates, "
    "not decision replays.",
    "Threshold headroom uses the current SnapshotParameters defaults because "
    "saved payloads do not store the historical macro thresholds.",
    "This report does not replay decisions, fetch data, write state, alter "
    "configuration, or affect monitoring, bias, confidence, alerts, or "
    "trading.",
)

_DEFAULT_PARAMETERS = SnapshotParameters()
_PARAMETER_SPECS = (
    (
        "gold_move_pct",
        "Gold move",
        _DEFAULT_PARAMETERS.gold_move_pct,
    ),
    (
        "dxy_move_pct",
        "DXY move",
        _DEFAULT_PARAMETERS.dxy_move_pct,
    ),
    (
        "yield_move_bps",
        "US10Y move",
        _DEFAULT_PARAMETERS.yield_move_bps,
    ),
)


@dataclass(frozen=True, slots=True)
class SensitivitySnapshot:
    snapshot_id: int | None
    generated_at: str
    bias: str
    confidence: str
    primary_block: str
    sensitivity_class: str
    failed_gates: tuple[str, ...]
    near_miss: bool
    replayable: bool
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            **asdict(self),
            "failed_gates": list(self.failed_gates),
        }


@dataclass(frozen=True, slots=True)
class ParameterHeadroom:
    parameter: str
    label: str
    threshold: float
    observed: int
    near_threshold: int
    at_or_beyond: int
    far_from_threshold: int
    min_ratio: float | None
    median_ratio: float | None
    max_ratio: float | None
    near_snapshot_ids: tuple[int | None, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            **asdict(self),
            "near_snapshot_ids": list(self.near_snapshot_ids),
        }


@dataclass(frozen=True, slots=True)
class SensitivityReport:
    snapshots: tuple[SensitivitySnapshot, ...]
    blocking_gates: tuple[tuple[str, int], ...]
    sensitivity_classes: tuple[tuple[str, int], ...]
    parameters: tuple[ParameterHeadroom, ...]
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = LIMITATIONS

    @property
    def directional(self) -> int:
        return sum(
            1 for row in self.snapshots if row.bias in DIRECTIONAL_BIASES
        )

    @property
    def non_directional(self) -> int:
        return len(self.snapshots) - self.directional

    @property
    def near_misses(self) -> int:
        return sum(1 for row in self.snapshots if row.near_miss)

    @property
    def replayable_near_misses(self) -> int:
        return sum(1 for row in self.snapshots if row.replayable)

    def to_dict(self) -> dict[str, object]:
        return {
            "total": len(self.snapshots),
            "directional": self.directional,
            "non_directional": self.non_directional,
            "near_misses": self.near_misses,
            "replayable_near_misses": self.replayable_near_misses,
            "snapshots": [row.to_dict() for row in self.snapshots],
            "blocking_gates": [
                {
                    "gate": gate,
                    "label": GATE_LABELS.get(gate, gate),
                    "count": count,
                }
                for gate, count in self.blocking_gates
            ],
            "sensitivity_classes": dict(self.sensitivity_classes),
            "parameters": [item.to_dict() for item in self.parameters],
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
        }


def analyze_sensitivity(
    records: Iterable[SnapshotHistoryRecord],
) -> SensitivityReport:
    rows: list[SensitivitySnapshot] = []
    blocking: Counter[str] = Counter()
    classes: Counter[str] = Counter()
    observations: dict[str, list[tuple[int | None, float]]] = {
        name: [] for name, _, _ in _PARAMETER_SPECS
    }
    warnings: list[str] = []

    for record in records:
        payload, warning = _payload(record)
        if warning:
            warnings.append(warning)
        bias = _text(payload.get("bias"), record.bias)
        confidence = _text(payload.get("confidence"), record.confidence)
        reason = _text(payload.get("decision_reason"), "")
        primary_block = classify_block(
            payload,
            bias=bias,
            reason=reason,
            event_blackout=record.event_blackout,
        )
        sensitivity_class = _sensitivity_class(primary_block, bias)
        gates = gate_results(
            payload,
            bias=bias,
            reason=reason,
            event_blackout=record.event_blackout,
        )
        failed = tuple(
            gate for gate in GATE_ORDER[:-1] if not gates[gate]
        )
        blocking.update(failed)
        classes[sensitivity_class] += 1
        near_miss = sensitivity_class in (
            "post_ta_parameter",
            "technical_threshold",
        )
        rows.append(
            SensitivitySnapshot(
                snapshot_id=record.id,
                generated_at=record.generated_at,
                bias=bias,
                confidence=confidence,
                primary_block=primary_block,
                sensitivity_class=sensitivity_class,
                failed_gates=failed,
                near_miss=near_miss,
                replayable=sensitivity_class == "post_ta_parameter",
                reason=reason,
            )
        )
        for name, value in _threshold_observations(payload):
            observations[name].append((record.id, value))

    return SensitivityReport(
        snapshots=tuple(rows),
        blocking_gates=_count_items(blocking),
        sensitivity_classes=_ordered_sensitivity(classes),
        parameters=tuple(
            _headroom(name, label, threshold, observations[name])
            for name, label, threshold in _PARAMETER_SPECS
        ),
        warnings=tuple(warnings),
    )


def _sensitivity_class(primary_block: str, bias: str) -> str:
    if bias in DIRECTIONAL_BIASES:
        return "directional"
    if primary_block in POST_TA_BLOCKS:
        return "post_ta_parameter"
    if primary_block in TECHNICAL_BLOCKS:
        return "technical_threshold"
    if primary_block in OPERATIONAL_BLOCKS:
        return "operational"
    return "operational"


def _threshold_observations(
    payload: dict[str, object],
) -> tuple[tuple[str, float], ...]:
    technical = _mapping(payload.get("technical"))
    dxy = _percent_change(_macro_quote(payload, "DXY"))
    yield_change = _change_bps(_macro_quote(payload, "US10Y"))
    values = {
        "gold_move_pct": _number(technical.get("change_pct")),
        "dxy_move_pct": dxy,
        "yield_move_bps": yield_change,
    }
    return tuple(
        (name, value)
        for name, value in values.items()
        if value is not None
    )


def _headroom(
    parameter: str,
    label: str,
    threshold: float,
    observations: list[tuple[int | None, float]],
) -> ParameterHeadroom:
    ratios: list[tuple[int | None, float]] = [
        (snapshot_id, abs(value) / threshold)
        for snapshot_id, value in observations
    ]
    values = sorted(ratio for _, ratio in ratios)
    near_ids = tuple(
        snapshot_id
        for snapshot_id, ratio in ratios
        if NEAR_THRESHOLD <= ratio < 1.0
    )
    return ParameterHeadroom(
        parameter=parameter,
        label=label,
        threshold=threshold,
        observed=len(ratios),
        near_threshold=sum(
            1 for ratio in values if NEAR_THRESHOLD <= ratio < 1.0
        ),
        at_or_beyond=sum(1 for ratio in values if ratio >= 1.0),
        far_from_threshold=sum(
            1 for ratio in values if ratio < NEAR_THRESHOLD
        ),
        min_ratio=values[0] if values else None,
        median_ratio=median(values) if values else None,
        max_ratio=values[-1] if values else None,
        near_snapshot_ids=near_ids,
    )


def _macro_quote(
    payload: dict[str, object],
    key: str,
) -> dict[str, object] | None:
    macro = payload.get("macro")
    if not isinstance(macro, list):
        return None
    for item in macro:
        if isinstance(item, dict) and item.get("key") == key:
            return item
    return None


def _percent_change(
    quote: dict[str, object] | None,
) -> float | None:
    if quote is None:
        return None
    value = _number(quote.get("percent_change"))
    if value is not None:
        return value
    change = _number(quote.get("change"))
    previous = _number(quote.get("previous_close"))
    if change is None or previous is None or previous <= 0:
        return None
    return change / previous * 100.0


def _change_bps(quote: dict[str, object] | None) -> float | None:
    if quote is None:
        return None
    value = _number(quote.get("change_bps"))
    if value is not None:
        return value
    change = _number(quote.get("change"))
    if change is None:
        return None
    return change * 100.0


def _payload(
    record: SnapshotHistoryRecord,
) -> tuple[dict[str, object], str | None]:
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, json.JSONDecodeError):
        return {}, f"Snapshot #{record.id} payload could not be parsed."
    if not isinstance(payload, dict):
        return {}, f"Snapshot #{record.id} payload was not an object."
    return payload, None


def _ordered_sensitivity(
    counts: Counter[str],
) -> tuple[tuple[str, int], ...]:
    return tuple(
        (key, counts[key]) for key in SENSITIVITY_ORDER if counts[key]
    )


def _count_items(counts: Counter[str]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _text(value: object, fallback: str) -> str:
    if isinstance(value, str) and value:
        return value
    return fallback


__all__ = [
    "LIMITATIONS",
    "POST_TA_BLOCKS",
    "ParameterHeadroom",
    "SENSITIVITY_LABELS",
    "SENSITIVITY_ORDER",
    "SensitivityReport",
    "SensitivitySnapshot",
    "TECHNICAL_BLOCKS",
    "analyze_sensitivity",
]

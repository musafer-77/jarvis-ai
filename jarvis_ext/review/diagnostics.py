"""Deterministic diagnostics for saved snapshot decision blocks."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Iterable

from jarvis_ext.history.types import SnapshotHistoryRecord

DIRECTIONAL_BIASES = ("buy_bias", "sell_bias")
BIAS_ORDER = ("buy_bias", "sell_bias", "wait", "no_clear_direction")
CONFIDENCE_ORDER = ("high", "medium", "low")
GATE_ORDER = (
    "gold_data_usable",
    "calendar_available",
    "no_event_blackout",
    "required_macro_present",
    "no_macro_inverse_conflict",
    "volatility_safe",
    "technical_directional",
    "weekly_not_opposed",
    "directional_call",
)
GATE_LABELS = {
    "gold_data_usable": "Gold data usable",
    "calendar_available": "Calendar available",
    "no_event_blackout": "No event blackout",
    "required_macro_present": "Required macro present",
    "no_macro_inverse_conflict": "No macro inverse conflict",
    "volatility_safe": "Volatility/regime safe",
    "technical_directional": "Technical direction confirmed",
    "weekly_not_opposed": "Weekly not opposed",
    "directional_call": "Directional call produced",
}
BLOCK_LABELS = {
    "data_quality": "data quality",
    "calendar_unavailable": "calendar unavailable",
    "event_blackout": "event blackout",
    "missing_macro": "missing macro",
    "macro_inverse_conflict": "macro inverse conflict",
    "volatility_extreme": "extreme volatility",
    "chaotic_regime": "chaotic regime",
    "technical_conflict": "technical conflict",
    "technical_weak": "technical weak",
    "technical_neutral": "technical neutral",
    "weekly_veto": "weekly veto",
    "macro_contradiction": "macro contradiction",
    "macro_unconfirmed": "macro unconfirmed",
    "directional": "directional",
    "other": "other",
}


@dataclass(frozen=True, slots=True)
class DecisionDiagnostic:
    snapshot_id: int | None
    generated_at: str
    bias: str
    confidence: str
    primary_block: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class GateStat:
    gate: str
    passed: int
    failed: int

    @property
    def total(self) -> int:
        return self.passed + self.failed

    @property
    def pass_rate(self) -> float | None:
        if self.total == 0:
            return None
        return self.passed / self.total

    def to_dict(self) -> dict[str, object]:
        return {
            "gate": self.gate,
            "label": GATE_LABELS.get(self.gate, self.gate),
            "passed": self.passed,
            "failed": self.failed,
            "total": self.total,
            "pass_rate": self.pass_rate,
        }


@dataclass(frozen=True, slots=True)
class DecisionDiagnosticsReport:
    snapshots: tuple[DecisionDiagnostic, ...]
    biases: tuple[tuple[str, int], ...]
    confidence: tuple[tuple[str, int], ...]
    blocks: tuple[tuple[str, int], ...]
    gates: tuple[GateStat, ...]
    unknown_reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "snapshots": [row.to_dict() for row in self.snapshots],
            "biases": dict(self.biases),
            "confidence": dict(self.confidence),
            "blocks": dict(self.blocks),
            "gates": [gate.to_dict() for gate in self.gates],
            "unknown_reasons": list(self.unknown_reasons),
            "warnings": list(self.warnings),
        }


def diagnose_snapshots(
    records: Iterable[SnapshotHistoryRecord],
) -> DecisionDiagnosticsReport:
    rows: list[DecisionDiagnostic] = []
    biases: Counter[str] = Counter()
    confidence: Counter[str] = Counter()
    blocks: Counter[str] = Counter()
    passed: Counter[str] = Counter()
    failed: Counter[str] = Counter()
    unknown_reasons: set[str] = set()
    warnings: list[str] = []

    for record in records:
        payload, payload_warning = _payload(record)
        if payload_warning:
            warnings.append(payload_warning)
        row, gate_results = _diagnose(record, payload)
        rows.append(row)
        biases[row.bias] += 1
        confidence[row.confidence] += 1
        blocks[row.primary_block] += 1
        if row.primary_block == "other" and row.reason:
            unknown_reasons.add(row.reason)
        for gate, result in zip(GATE_ORDER, gate_results):
            if result:
                passed[gate] += 1
            else:
                failed[gate] += 1

    if unknown_reasons:
        warnings.append(
            "Unrecognized decision reasons were grouped under 'other'."
        )

    return DecisionDiagnosticsReport(
        snapshots=tuple(rows),
        biases=_ordered_counts(biases, BIAS_ORDER),
        confidence=_ordered_counts(confidence, CONFIDENCE_ORDER),
        blocks=_count_items(blocks),
        gates=tuple(
            GateStat(gate, passed[gate], failed[gate]) for gate in GATE_ORDER
        ),
        unknown_reasons=tuple(sorted(unknown_reasons)),
        warnings=tuple(warnings),
    )


def classify_block(
    payload: dict[str, object],
    *,
    bias: str,
    reason: str,
    event_blackout: bool = False,
) -> str:
    if bias in DIRECTIONAL_BIASES:
        return "directional"

    technical = _mapping(payload.get("technical"))
    quality = _mapping(technical.get("data_quality"))
    event = _mapping(payload.get("event_risk"))
    weekly = _mapping(payload.get("weekly_context"))

    if quality.get("usable") is False or reason.startswith(
        "Gold data is not usable"
    ):
        return "data_quality"
    if event.get("available") is False or reason.startswith(
        "Economic calendar is unavailable"
    ):
        return "calendar_unavailable"
    if event.get("blackout") is True or event_blackout:
        return "event_blackout"
    if reason.startswith("Required macro data is missing"):
        return "missing_macro"
    if reason.startswith("A required macro input moved with Gold"):
        return "macro_inverse_conflict"
    if reason.startswith("Volatility is extreme"):
        return "volatility_extreme"
    if reason.startswith("Volatility is elevated without a strong trend"):
        return "chaotic_regime"
    if reason.startswith("Technical evidence is mixed"):
        return "technical_conflict"
    if _technical_weak(reason):
        return "technical_weak"
    if reason.startswith("Technical evidence is weak or neutral"):
        return "technical_neutral"
    if weekly.get("alignment") == "opposes" and reason.startswith(
        "Weekly trend is strongly"
    ):
        return "weekly_veto"
    if reason.startswith("DXY or US10Y contradicts"):
        return "macro_contradiction"
    if _technical_lacks_confirmation(reason):
        return "macro_unconfirmed"
    return "other"


def gate_results(
    payload: dict[str, object],
    *,
    bias: str | None = None,
    reason: str | None = None,
    event_blackout: bool = False,
) -> dict[str, bool]:
    resolved_bias = bias if bias is not None else _text(
        payload.get("bias"), ""
    )
    resolved_reason = reason if reason is not None else _text(
        payload.get("decision_reason"), ""
    )
    return dict(
        zip(
            GATE_ORDER,
            _gate_results(
                payload,
                bias=resolved_bias,
                reason=resolved_reason,
                event_blackout=event_blackout,
            ),
        )
    )


def _diagnose(
    record: SnapshotHistoryRecord,
    payload: dict[str, object],
) -> tuple[DecisionDiagnostic, tuple[bool, ...]]:
    bias = _text(payload.get("bias"), record.bias)
    confidence = _text(payload.get("confidence"), record.confidence)
    reason = _text(payload.get("decision_reason"), "")
    primary_block = classify_block(
        payload,
        bias=bias,
        reason=reason,
        event_blackout=record.event_blackout,
    )
    row = DecisionDiagnostic(
        snapshot_id=record.id,
        generated_at=record.generated_at,
        bias=bias,
        confidence=confidence,
        primary_block=primary_block,
        reason=reason,
    )
    return row, _gate_results(
        payload,
        bias=bias,
        reason=reason,
        event_blackout=record.event_blackout,
    )


def _gate_results(
    payload: dict[str, object],
    *,
    bias: str,
    reason: str,
    event_blackout: bool,
) -> tuple[bool, ...]:
    technical = _mapping(payload.get("technical"))
    quality = _mapping(technical.get("data_quality"))
    event = _mapping(payload.get("event_risk"))
    weekly = _mapping(payload.get("weekly_context"))
    missing = payload.get("missing")

    if isinstance(missing, list):
        macro_present = not missing
    else:
        macro_present = not reason.startswith("Required macro data is missing")

    usable = quality.get("usable")
    if not isinstance(usable, bool):
        usable = not reason.startswith("Gold data is not usable")

    calendar_available = event.get("available")
    if not isinstance(calendar_available, bool):
        calendar_available = not reason.startswith(
            "Economic calendar is unavailable"
        )

    blackout = event.get("blackout")
    if not isinstance(blackout, bool):
        blackout = event_blackout

    volatility = technical.get("volatility")
    regime = technical.get("regime")
    trend_strength = technical.get("trend_strength")
    volatility_safe = volatility != "extreme" and not (
        regime == "high_volatility" and trend_strength != "strong"
    )

    technical_directional = bias in DIRECTIONAL_BIASES or reason.startswith(
        (
            "Strong bullish trend",
            "Strong bearish trend",
            "DXY or US10Y contradicts",
            "The bullish technical setup lacks",
            "The bearish technical setup lacks",
            "Weekly trend is strongly",
        )
    )
    weekly_not_opposed = weekly.get("alignment") != "opposes"

    return (
        usable,
        calendar_available,
        not blackout,
        macro_present,
        not reason.startswith("A required macro input moved with Gold"),
        volatility_safe,
        technical_directional,
        weekly_not_opposed,
        bias in DIRECTIONAL_BIASES,
    )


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


def _technical_weak(reason: str) -> bool:
    return reason.startswith(
        (
            "The trend is strongly bullish, but independent technical",
            "The trend is strongly bearish, but independent technical",
        )
    )


def _technical_lacks_confirmation(reason: str) -> bool:
    return reason.startswith(
        (
            "The bullish technical setup lacks DXY or US10Y confirmation",
            "The bearish technical setup lacks DXY or US10Y confirmation",
        )
    )


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _text(value: object, fallback: str) -> str:
    if isinstance(value, str) and value:
        return value
    return fallback


def _ordered_counts(
    counts: Counter[str],
    order: tuple[str, ...],
) -> tuple[tuple[str, int], ...]:
    seen = [(key, counts[key]) for key in order if counts[key]]
    extra = sorted(
        (key, value) for key, value in counts.items() if key not in order
    )
    return tuple(seen + extra)


def _count_items(counts: Counter[str]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


__all__ = [
    "BIAS_ORDER",
    "BLOCK_LABELS",
    "CONFIDENCE_ORDER",
    "DecisionDiagnostic",
    "DecisionDiagnosticsReport",
    "GATE_LABELS",
    "GATE_ORDER",
    "GateStat",
    "classify_block",
    "diagnose_snapshots",
    "gate_results",
]

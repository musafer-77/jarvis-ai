"""Deterministic comparisons between saved snapshot records."""

from __future__ import annotations

from jarvis_ext.history.types import (
    ChangeSeverity,
    SnapshotChange,
    SnapshotHistoryRecord,
)


def detect_changes(
    previous: SnapshotHistoryRecord,
    current: SnapshotHistoryRecord,
) -> tuple[SnapshotChange, ...]:
    changes: list[SnapshotChange] = []

    def add(
        field: str,
        label: str,
        old: object,
        new: object,
        severity: ChangeSeverity,
    ) -> None:
        if old == new:
            return
        changes.append(
            SnapshotChange(
                field=field,
                previous=old,
                current=new,
                severity=severity,
                detail=f"{label} changed from {_display(old)} to {_display(new)}.",
            )
        )

    add(
        "rules_version",
        "Rules version",
        previous.rules_version,
        current.rules_version,
        "high",
    )
    add("symbol", "Symbol", previous.symbol, current.symbol, "high")
    add("interval", "Interval", previous.interval, current.interval, "high")
    add("bias", "Bias", previous.bias, current.bias, "high")
    add(
        "confidence",
        "Confidence",
        previous.confidence,
        current.confidence,
        "medium",
    )
    add("regime", "Regime", previous.regime, current.regime, "medium")
    add(
        "event_risk_level",
        "Event risk",
        previous.event_risk_level,
        current.event_risk_level,
        "high",
    )
    add(
        "event_blackout",
        "Event blackout",
        previous.event_blackout,
        current.event_blackout,
        "high",
    )
    add(
        "missing_count",
        "Missing data count",
        previous.missing_count,
        current.missing_count,
        "medium",
    )
    add(
        "warning_count",
        "Warning count",
        previous.warning_count,
        current.warning_count,
        "low",
    )
    add(
        "surprise_events",
        "Surprise event count",
        previous.surprise_events,
        current.surprise_events,
        "low",
    )
    add(
        "reaction_events",
        "Observed reaction count",
        previous.reaction_events,
        current.reaction_events,
        "low",
    )
    return tuple(changes)


def _display(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


__all__ = ["detect_changes"]

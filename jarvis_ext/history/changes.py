"""Deterministic comparisons between saved snapshot records."""

from __future__ import annotations

from jarvis_ext.history.types import (
    ChangeSeverity,
    SnapshotChange,
    SnapshotComparison,
    SnapshotHistoryRecord,
)


_FIELDS: tuple[tuple[str, str, ChangeSeverity], ...] = (
    ("rules_version", "Rules version", "high"),
    ("symbol", "Symbol", "high"),
    ("interval", "Interval", "high"),
    ("bias", "Bias", "high"),
    ("confidence", "Confidence", "medium"),
    ("regime", "Regime", "medium"),
    ("event_risk_level", "Event risk", "high"),
    ("event_blackout", "Event blackout", "high"),
    ("missing_count", "Missing data count", "medium"),
    ("warning_count", "Warning count", "low"),
    ("surprise_events", "Surprise event count", "low"),
    ("reaction_events", "Observed reaction count", "low"),
)


def detect_changes(
    previous: SnapshotHistoryRecord,
    current: SnapshotHistoryRecord,
) -> tuple[SnapshotChange, ...]:
    changes: list[SnapshotChange] = []
    for field, label, severity in _FIELDS:
        old = getattr(previous, field)
        new = getattr(current, field)
        if old == new:
            continue
        changes.append(
            SnapshotChange(
                field=field,
                previous=old,
                current=new,
                severity=severity,
                detail=f"{label} changed from {_display(old)} to {_display(new)}.",
            )
        )
    return tuple(changes)


def compare_snapshots(
    base: SnapshotHistoryRecord,
    current: SnapshotHistoryRecord,
) -> SnapshotComparison:
    close_delta = round(current.close - base.close, 6)
    close_change_pct = (
        round((close_delta / base.close) * 100.0, 4)
        if base.close != 0
        else None
    )
    return SnapshotComparison(
        base=base,
        current=current,
        changes=detect_changes(base, current),
        close_delta=close_delta,
        close_change_pct=close_change_pct,
    )


def _display(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


__all__ = ["compare_snapshots", "detect_changes"]

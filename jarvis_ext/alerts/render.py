"""Render deterministic alert text from snapshot records."""

from __future__ import annotations

from jarvis_ext.history.types import SnapshotChange, SnapshotHistoryRecord
from jarvis_ext.snapshot.types import BIAS_LABELS


def render_alert_body(
    record: SnapshotHistoryRecord,
    changes: tuple[SnapshotChange, ...],
    *,
    severity: str,
    priority: str | None = None,
) -> str:
    event = record.event_risk_level or "unknown"
    blackout = "yes" if record.event_blackout else "no"
    label = priority or severity
    lines = [
        f"Gold Snapshot alert ({label.upper()})",
        f"Generated: {record.generated_at}",
        f"Symbol: {record.symbol} ({record.interval})",
        (
            f"Bias: {_bias_label(record.bias)} | "
            f"Confidence: {record.confidence.upper()} | "
            f"Regime: {record.regime}"
        ),
        (
            f"Close: {record.close:.2f} ({_pct(record.change_pct)}) | "
            f"Event risk: {event} | Blackout: {blackout}"
        ),
    ]
    if changes:
        lines.extend(["", "Changes since the previous snapshot:"])
        lines.extend(
            f"- {change.detail} [{change.severity}]" for change in changes
        )
    else:
        lines.extend(["", "Baseline snapshot for this symbol/timeframe."])
    lines.extend(
        [
            "",
            "Notification only. No trade was executed. No causal claim is made.",
        ]
    )
    return "\n".join(lines)


def render_alert_title(
    record: SnapshotHistoryRecord,
    *,
    severity: str,
    priority: str | None = None,
) -> str:
    label = priority or severity
    return (
        f"Gold Snapshot {label.upper()} alert: "
        f"{_bias_label(record.bias)}"
    )


def _bias_label(bias: str) -> str:
    return BIAS_LABELS.get(  # type: ignore[arg-type]
        bias,
        bias.replace("_", " ").upper(),
    )


def _pct(value: float | None) -> str:
    return "unavailable" if value is None else f"{value:+.2f}%"


__all__ = ["render_alert_body", "render_alert_title"]

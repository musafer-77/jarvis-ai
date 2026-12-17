"""Bounded, deduplicated alert construction for convergence conflicts."""

from __future__ import annotations

from jarvis_ext.alerts.types import Alert
from jarvis_ext.data.price import utc_now
from jarvis_ext.signals.types import CONTEXT_ONLY_NOTICE, ConvergenceReport

MAX_ALERT_CONFLICTS = 3


def build_convergence_alert(report: ConvergenceReport) -> Alert | None:
    if not report.conflicts:
        return None
    lines = [
        report.summary,
        "",
        "Conflicts (first "
        f"{min(len(report.conflicts), MAX_ALERT_CONFLICTS)} of "
        f"{len(report.conflicts)}):",
    ]
    for conflict in report.conflicts[:MAX_ALERT_CONFLICTS]:
        lines.append(f"- {conflict.title}: {conflict.detail}")
    lines.extend(("", CONTEXT_ONLY_NOTICE))
    return Alert(
        fingerprint=report.dedupe_key,
        severity="medium",
        priority="normal",
        title=f"JARVIS context conflict: {report.symbol} (context only)",
        body="\n".join(lines),
        record_id=None,
        generated_at=report.as_of or utc_now(),
        changes=(),
    )


__all__ = ["MAX_ALERT_CONFLICTS", "build_convergence_alert"]

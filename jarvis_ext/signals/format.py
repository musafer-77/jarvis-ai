"""Text and JSON rendering for context-only convergence reports."""

from __future__ import annotations

from jarvis_ext.signals.types import ConvergenceReport


def render_convergence(report: ConvergenceReport) -> str:
    lines = [
        "Context convergence (context only; not a decision input)",
        f"Symbol: {report.symbol}",
        f"As of: {report.as_of or 'unavailable'}",
        "",
        f"Summary: {report.summary}",
    ]
    if report.observations:
        lines.append("")
        lines.append("Observations:")
        for item in report.observations:
            lines.append(
                f"  - [{item.direction}] {item.label}: {item.detail}"
            )
    if report.conflicts:
        lines.append("")
        lines.append("Conflicts:")
        for item in report.conflicts:
            lines.append(f"  - {item.title}: {item.detail}")
    if report.missing:
        lines.append("")
        lines.append("Missing context:")
        for item in report.missing:
            lines.append(f"  - {item.label}: {item.detail}")
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        lines.extend(f"  - {warning}" for warning in report.warnings)
    lines.append("")
    lines.append(report.notice)
    return "\n".join(lines)


def convergence_json(report: ConvergenceReport) -> dict[str, object]:
    return report.to_dict()


__all__ = ["convergence_json", "render_convergence"]

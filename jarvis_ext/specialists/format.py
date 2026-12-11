"""Text and JSON rendering for deterministic specialist synthesis."""

from __future__ import annotations

from typing import Any

from jarvis_ext.snapshot.types import BIAS_LABELS

from .types import CONSENSUS_LABELS, MasterSynthesis, SpecialistView


def render_synthesis(synthesis: MasterSynthesis) -> str:
    lines = [
        f"Specialist synthesis: {synthesis.symbol} {synthesis.interval} "
        f"({synthesis.generated_at})",
        f"Bias: {_bias_label(synthesis.bias)}",
        f"Confidence: {synthesis.confidence}",
        f"Consensus: {CONSENSUS_LABELS[synthesis.consensus]} - "
        f"{synthesis.consensus_reason}",
        "",
        "Specialist views:",
    ]
    for view in synthesis.views:
        lines.extend(_view_lines(view))
    lines.extend(_section("Strongest evidence", synthesis.strongest))
    lines.extend(_section("Weakest or opposing", synthesis.weakest))
    lines.extend(_section("Conflicts", synthesis.conflicts))
    lines.extend(_section("Uncertainties", synthesis.uncertainties))
    lines.extend(_section("What would change", synthesis.what_would_change))
    lines.append("")
    lines.append(synthesis.disclaimer)
    return "\n".join(lines).strip()


def synthesis_payload(synthesis: MasterSynthesis) -> dict[str, Any]:
    return synthesis.to_dict()


def render_views(
    views: tuple[SpecialistView, ...],
    *,
    title: str = "Specialist views",
) -> str:
    lines = [f"{title}:"]
    for view in views:
        lines.extend(_view_lines(view))
    return "\n".join(lines)


def _view_lines(view: SpecialistView) -> list[str]:
    state = "available" if view.available else "unavailable"
    lines = [
        f"- {view.title} [{state}; {view.stance}; strength {view.strength}/3]: "
        f"{view.summary}"
    ]
    for item in view.evidence:
        lines.append(f"  * {item}")
    for item in view.caveats:
        lines.append(f"  ! {item}")
    return lines


def _section(title: str, items: tuple[str, ...]) -> list[str]:
    if not items:
        return []
    lines = ["", f"{title}:"]
    lines.extend(f"- {item}" for item in items)
    return lines


def _bias_label(bias: str) -> str:
    return BIAS_LABELS.get(bias, bias)


__all__ = ["render_synthesis", "render_views", "synthesis_payload"]

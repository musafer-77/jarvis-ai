"""Validated deterministic evidence-source and citation types."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

_SOURCE_ID = re.compile(r"^S[1-9][0-9]*$")


class EvidenceError(RuntimeError):
    """Raised when an evidence manifest or citation check is invalid."""


@dataclass(frozen=True, slots=True)
class EvidenceSource:
    id: str
    label: str
    detail: str
    source: str
    stance: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not _SOURCE_ID.fullmatch(self.id):
            raise ValueError("evidence source id must look like S1.")
        for name in ("label", "detail", "source"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"evidence source {name} must be non-empty text.")
        if self.stance is not None and (
            not isinstance(self.stance, str) or not self.stance.strip()
        ):
            raise ValueError("evidence source stance must be text or null.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> EvidenceSource:
        if not isinstance(value, Mapping):
            raise ValueError("evidence source must be an object.")
        return cls(
            id=value.get("id"),  # type: ignore[arg-type]
            label=value.get("label"),  # type: ignore[arg-type]
            detail=value.get("detail"),  # type: ignore[arg-type]
            source=value.get("source"),  # type: ignore[arg-type]
            stance=value.get("stance"),  # type: ignore[arg-type]
        )


@dataclass(frozen=True, slots=True)
class CitationAudit:
    cited: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()
    uncited: tuple[str, ...] = ()
    citation_count: int = 0

    def __post_init__(self) -> None:
        for name in ("cited", "unknown", "uncited"):
            value = getattr(self, name)
            if not isinstance(value, tuple) or any(
                not isinstance(item, str) or not item.strip() for item in value
            ):
                raise ValueError(f"{name} must be a tuple of source ids.")
        if (
            isinstance(self.citation_count, bool)
            or not isinstance(self.citation_count, int)
            or self.citation_count < 0
        ):
            raise ValueError("citation_count must be a non-negative integer.")
        if self.citation_count < len(self.unknown):
            raise ValueError("citation_count cannot be smaller than unknown count.")

    @property
    def ok(self) -> bool:
        return not self.unknown and self.citation_count > 0

    @property
    def warnings(self) -> tuple[str, ...]:
        messages: list[str] = []
        if self.unknown:
            messages.append(
                "Explanation cites unknown evidence sources: "
                + ", ".join(self.unknown)
                + "."
            )
        if self.citation_count == 0:
            messages.append("Explanation contains no evidence source citations.")
        return tuple(messages)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["ok"] = self.ok
        return data


@dataclass(frozen=True, slots=True)
class EvidenceManifest:
    sources: tuple[EvidenceSource, ...] = ()
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.sources, tuple) or any(
            not isinstance(source, EvidenceSource) for source in self.sources
        ):
            raise ValueError("evidence sources must be a tuple of EvidenceSource.")
        ids = [source.id for source in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("evidence source ids must be unique.")
        if not isinstance(self.warnings, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.warnings
        ):
            raise ValueError("evidence warnings must be a tuple of text.")

    def by_id(self, source_id: str) -> EvidenceSource:
        for source in self.sources:
            if source.id == source_id:
                return source
        raise KeyError(source_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sources": [source.to_dict() for source in self.sources],
            "warnings": list(self.warnings),
        }


__all__ = [
    "CitationAudit",
    "EvidenceError",
    "EvidenceManifest",
    "EvidenceSource",
]

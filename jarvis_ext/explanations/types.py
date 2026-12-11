"""Validated cached master-explanation types."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from jarvis_ext.evidence.types import EvidenceSource
from jarvis_ext.specialists.types import CONSENSUS_LABELS

CACHE_VERSION = 2
SUPPORTED_CACHE_VERSIONS = (1, 2)
_SOURCE_ID = re.compile(r"^S[1-9][0-9]*$")
_BASE_FIELDS = {
    "version",
    "snapshot_id",
    "payload_sha256",
    "generated_at",
    "recorded_at",
    "model",
    "content",
    "bias",
    "confidence",
    "consensus",
    "fallback",
    "error",
}
_SOURCE_FIELDS = {
    "sources",
    "cited_source_ids",
    "unknown_citations",
    "uncited_source_ids",
    "citation_count",
}


class ExplanationCacheError(RuntimeError):
    """Raised when a cached master explanation cannot be read or written."""


@dataclass(frozen=True, slots=True)
class ExplanationRecord:
    version: int
    snapshot_id: int
    payload_sha256: str
    generated_at: str
    recorded_at: str
    model: str
    content: str
    bias: str
    confidence: str
    consensus: str | None = None
    fallback: bool = False
    error: bool = False
    sources: tuple[EvidenceSource, ...] = ()
    cited_source_ids: tuple[str, ...] = ()
    unknown_citations: tuple[str, ...] = ()
    uncited_source_ids: tuple[str, ...] = ()
    citation_count: int = 0

    def __post_init__(self) -> None:
        if (
            isinstance(self.version, bool)
            or self.version not in SUPPORTED_CACHE_VERSIONS
        ):
            raise ValueError(f"unsupported explanation cache version {self.version}.")
        if (
            isinstance(self.snapshot_id, bool)
            or not isinstance(self.snapshot_id, int)
            or self.snapshot_id <= 0
        ):
            raise ValueError("snapshot_id must be a positive integer.")
        if (
            not isinstance(self.payload_sha256, str)
            or len(self.payload_sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.payload_sha256)
        ):
            raise ValueError("payload_sha256 must be a lowercase SHA-256 digest.")
        for name in ("generated_at", "recorded_at", "model", "bias", "confidence"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("content must be a non-empty string.")
        if self.consensus is not None and self.consensus not in CONSENSUS_LABELS:
            raise ValueError(f"unknown consensus value {self.consensus!r}.")
        if not isinstance(self.fallback, bool) or not isinstance(self.error, bool):
            raise ValueError("fallback and error must be booleans.")
        if not isinstance(self.sources, tuple) or any(
            not isinstance(source, EvidenceSource) for source in self.sources
        ):
            raise ValueError("sources must be a tuple of EvidenceSource.")
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source ids must be unique.")
        for name in ("cited_source_ids", "unknown_citations", "uncited_source_ids"):
            value = getattr(self, name)
            if not isinstance(value, tuple) or any(
                not isinstance(item, str) or not _SOURCE_ID.fullmatch(item)
                for item in value
            ):
                raise ValueError(f"{name} must be a tuple of source ids.")
        if (
            isinstance(self.citation_count, bool)
            or not isinstance(self.citation_count, int)
            or self.citation_count < 0
        ):
            raise ValueError("citation_count must be a non-negative integer.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> ExplanationRecord:
        if not isinstance(value, Mapping):
            raise ValueError("explanation cache must contain a JSON object.")
        version = value.get("version")
        if (
            isinstance(version, bool)
            or version not in SUPPORTED_CACHE_VERSIONS
        ):
            raise ValueError(f"unsupported explanation cache version {version!r}.")
        allowed = _BASE_FIELDS | _SOURCE_FIELDS
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown explanation cache fields: {sorted(unknown)}")
        missing = _BASE_FIELDS - set(value)
        if missing:
            raise ValueError(f"missing explanation cache fields: {sorted(missing)}")
        if version == CACHE_VERSION:
            missing_source = _SOURCE_FIELDS - set(value)
            if missing_source:
                raise ValueError(
                    "missing explanation cache fields: "
                    f"{sorted(missing_source)}"
                )
        sources_value = value.get("sources", [])
        if not isinstance(sources_value, (list, tuple)):
            raise ValueError("sources must be a list.")
        sources = tuple(
            EvidenceSource.from_dict(item)
            if isinstance(item, Mapping)
            else _invalid_source()
            for item in sources_value
        )
        return cls(
            version=version,
            snapshot_id=value["snapshot_id"],
            payload_sha256=value["payload_sha256"],
            generated_at=value["generated_at"],
            recorded_at=value["recorded_at"],
            model=value["model"],
            content=value["content"],
            bias=value["bias"],
            confidence=value["confidence"],
            consensus=value.get("consensus"),
            fallback=value.get("fallback", False),
            error=value.get("error", False),
            sources=sources,
            cited_source_ids=_source_tuple(
                value.get("cited_source_ids", [])
            ),
            unknown_citations=_source_tuple(
                value.get("unknown_citations", [])
            ),
            uncited_source_ids=_source_tuple(
                value.get("uncited_source_ids", [])
            ),
            citation_count=value.get("citation_count", 0),
        )


def _source_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise ValueError("citation source ids must be a list.")
    return tuple(value)  # type: ignore[return-value]


def _invalid_source() -> EvidenceSource:
    raise ValueError("evidence sources must be objects.")


__all__ = [
    "CACHE_VERSION",
    "ExplanationCacheError",
    "ExplanationRecord",
    "SUPPORTED_CACHE_VERSIONS",
]

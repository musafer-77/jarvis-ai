"""Validated cached master-explanation types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from jarvis_ext.specialists.types import CONSENSUS_LABELS

CACHE_VERSION = 1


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

    def __post_init__(self) -> None:
        if self.version != CACHE_VERSION:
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

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> ExplanationRecord:
        if not isinstance(value, Mapping):
            raise ValueError("explanation cache must contain a JSON object.")
        fields = {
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
        unknown = set(value) - fields
        if unknown:
            raise ValueError(f"unknown explanation cache fields: {sorted(unknown)}")
        missing = fields - set(value)
        if missing:
            raise ValueError(f"missing explanation cache fields: {sorted(missing)}")
        return cls(**{name: value[name] for name in fields})


__all__ = ["CACHE_VERSION", "ExplanationCacheError", "ExplanationRecord"]

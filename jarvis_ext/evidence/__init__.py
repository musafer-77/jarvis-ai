"""Deterministic evidence sources and citation auditing."""

from jarvis_ext.evidence.manifest import (
    MAX_DETAIL_CHARS,
    MAX_SOURCES,
    audit_citations,
    build_evidence_manifest,
)
from jarvis_ext.evidence.types import (
    CitationAudit,
    EvidenceError,
    EvidenceManifest,
    EvidenceSource,
)

__all__ = [
    "CitationAudit",
    "EvidenceError",
    "EvidenceManifest",
    "EvidenceSource",
    "MAX_DETAIL_CHARS",
    "MAX_SOURCES",
    "audit_citations",
    "build_evidence_manifest",
]

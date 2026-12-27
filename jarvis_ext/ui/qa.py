"""Local snapshot Q&A for the loopback dashboard."""

from __future__ import annotations

import ipaddress
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from jarvis_ext.analogs import AnalogError, find_analogs
from jarvis_ext.evidence import (
    EvidenceError,
    EvidenceSource,
    audit_citations,
    build_evidence_manifest,
)
from jarvis_ext.history import (
    HistoryError,
    SnapshotStore,
    default_history_path,
)
from jarvis_ext.routing import RouteDecision, route_query
from jarvis_ext.security.redaction import redact_text
from jarvis_ext.ui.data import CONFIG_PATH

MAX_QUESTION_CHARS = 500
MAX_ANSWER_CHARS = 4_000
MAX_BODY_BYTES = 4_096
MAX_OUTPUT_TOKENS = 512
HEALTH_TIMEOUT_SECONDS = 2.0
GENERATION_TIMEOUT_SECONDS = 120.0

_OUTCOME_LIMIT = 10_000


class QaError(RuntimeError):
    """Base error for snapshot Q&A."""


class QaQuestionError(QaError):
    """Raised when the dashboard question is invalid."""


class QaUnavailableError(QaError):
    """Raised when snapshot Q&A cannot answer locally."""


class QaBusyError(QaError):
    """Raised when another Q&A request is already in flight."""


@dataclass(frozen=True, slots=True)
class QaAnswer:
    snapshot_id: int
    generated_at: str
    model: str
    route: RouteDecision
    answer: str
    sources: tuple[EvidenceSource, ...]
    cited_source_ids: tuple[str, ...]
    unknown_citations: tuple[str, ...]
    uncited_source_ids: tuple[str, ...]
    citation_count: int
    fallback: bool
    error: bool
    latency_ms: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "generated_at": self.generated_at,
            "model": self.model,
            "route": self.route.to_dict(),
            "answer": self.answer,
            "sources": [source.to_dict() for source in self.sources],
            "cited_source_ids": list(self.cited_source_ids),
            "unknown_citations": list(self.unknown_citations),
            "uncited_source_ids": list(self.uncited_source_ids),
            "citation_count": self.citation_count,
            "fallback": self.fallback,
            "error": self.error,
            "latency_ms": self.latency_ms,
        }


class QaService(Protocol):
    def ask(self, question: str) -> QaAnswer: ...


class SnapshotQaService:
    """Answer questions from the latest saved snapshot using a local model."""

    def __init__(
        self,
        *,
        config_path: str | Path = CONFIG_PATH,
        history_store: SnapshotStore | None = None,
        store_factory: Callable[[], SnapshotStore] | None = None,
        engine_factory: Callable[..., Any] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._config_path = Path(config_path)
        self._history_store = history_store
        self._store_factory = store_factory or _open_default_store
        self._engine_factory = engine_factory or _build_engine
        self._clock = clock or time.monotonic
        self._busy = threading.Lock()

    def ask(self, question: str) -> QaAnswer:
        clean_question = _validate_question(question)
        if not self._busy.acquire(blocking=False):
            raise QaBusyError(
                "The local model is already answering another question."
            )
        try:
            started = self._clock()
            store = self._store()
            record = self._latest_record(store)
            payload = _decode_payload(record)
            analogs = _find_analogs_safely(store, payload, record.id)
            try:
                manifest = build_evidence_manifest(payload)
            except EvidenceError as exc:
                raise QaUnavailableError(
                    "Evidence sources are unavailable for this snapshot."
                ) from exc
            route = route_query(clean_question)
            model, host = self._local_model()
            self._require_healthy(host)
            result = self._run_agent(
                route.agent,
                host=host,
                model=model,
                payload=payload,
                question=clean_question,
                analogs=analogs,
            )
            content = getattr(result, "content", None)
            if not isinstance(content, str) or not content.strip():
                raise QaUnavailableError(
                    "The local model returned no content."
                )
            answer = _redact_answer(content)
            if not answer:
                raise QaUnavailableError(
                    "The local model returned no content."
                )
            try:
                audit = audit_citations(answer, manifest)
            except EvidenceError as exc:
                raise QaUnavailableError(
                    "Citation audit is unavailable for this answer."
                ) from exc
            metadata = getattr(result, "metadata", None)
            if not isinstance(metadata, dict):
                metadata = {}
            latency_ms = max(
                0,
                int(round((self._clock() - started) * 1000.0)),
            )
            return QaAnswer(
                snapshot_id=record.id,
                generated_at=str(
                    payload.get("generated_at") or record.generated_at
                ),
                model=model,
                route=route,
                answer=answer,
                sources=manifest.sources,
                cited_source_ids=audit.cited,
                unknown_citations=audit.unknown,
                uncited_source_ids=audit.uncited,
                citation_count=audit.citation_count,
                fallback=bool(metadata.get("fallback")),
                error=bool(metadata.get("error")),
                latency_ms=latency_ms,
            )
        finally:
            self._busy.release()

    def _store(self) -> SnapshotStore:
        if self._history_store is not None:
            return self._history_store
        try:
            return self._store_factory()
        except (HistoryError, OSError, ValueError) as exc:
            raise QaUnavailableError(
                "Snapshot history is unavailable."
            ) from exc

    @staticmethod
    def _latest_record(store: SnapshotStore) -> Any:
        try:
            record = store.latest()
        except (HistoryError, OSError, ValueError) as exc:
            raise QaUnavailableError(
                "Snapshot history is unavailable."
            ) from exc
        if record is None:
            raise QaUnavailableError(
                "No saved snapshot is available to ask about."
            )
        if (
            isinstance(record.id, bool)
            or not isinstance(record.id, int)
            or record.id < 1
        ):
            raise QaUnavailableError(
                "The latest saved snapshot has no history id."
            )
        return record

    def _local_model(self) -> tuple[str, str]:
        try:
            from openjarvis.core.config import load_config

            config = load_config(self._config_path)
        except Exception as exc:
            raise QaUnavailableError(
                "Local model configuration is unavailable."
            ) from exc
        model = getattr(config.intelligence, "default_model", None)
        if not isinstance(model, str) or not model.strip():
            raise QaUnavailableError(
                "No local explanation model is configured."
            )
        host = getattr(config.engine.llamacpp, "host", None)
        if not _is_loopback_url(host):
            raise QaUnavailableError(
                "Local Q&A requires a loopback llama.cpp endpoint."
            )
        return model.strip(), host.strip()

    def _require_healthy(self, host: str) -> None:
        engine = None
        healthy = False
        try:
            engine = self._engine_factory(
                host=host,
                timeout=HEALTH_TIMEOUT_SECONDS,
            )
            healthy = bool(engine.health())
        except Exception:
            healthy = False
        finally:
            _close_engine(engine)
        if not healthy:
            raise QaUnavailableError(
                "The local explanation engine is unavailable. "
                "Start llama.cpp and retry."
            )

    def _run_agent(
        self,
        agent_id: str,
        *,
        host: str,
        model: str,
        payload: dict[str, Any],
        question: str,
        analogs: Any,
    ) -> Any:
        engine = None
        try:
            engine = self._engine_factory(
                host=host,
                timeout=GENERATION_TIMEOUT_SECONDS,
            )
            agent_cls = _agent_class(agent_id)
            agent = agent_cls(
                engine,
                model,
                tools=[],
                max_tokens=MAX_OUTPUT_TOKENS,
                include_memory=False,
            )
            return agent.explain_payload(
                payload,
                question,
                analogs=analogs,
            )
        except Exception as exc:
            raise QaUnavailableError(
                "The local model could not produce an explanation."
            ) from exc
        finally:
            _close_engine(engine)


def _validate_question(question: object) -> str:
    if not isinstance(question, str):
        raise QaQuestionError("question must be text.")
    if len(question) > MAX_QUESTION_CHARS:
        raise QaQuestionError(
            f"question must be {MAX_QUESTION_CHARS} characters or fewer."
        )
    stripped = question.strip()
    if not stripped:
        raise QaQuestionError("question must not be empty.")
    clean = redact_text(stripped, limit=MAX_QUESTION_CHARS)
    if not clean:
        raise QaQuestionError("question must not be empty.")
    return clean


def _open_default_store() -> SnapshotStore:
    return SnapshotStore(default_history_path())


def _decode_payload(record: Any) -> dict[str, Any]:
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, ValueError) as exc:
        raise QaUnavailableError(
            "The latest saved snapshot payload is unreadable."
        ) from exc
    if not isinstance(payload, dict):
        raise QaUnavailableError(
            "The latest saved snapshot payload is unreadable."
        )
    return payload


def _find_analogs_safely(
    store: SnapshotStore,
    payload: dict[str, Any],
    snapshot_id: int | None,
) -> Any:
    try:
        outcomes = store.list_outcomes(limit=_OUTCOME_LIMIT)
        return find_analogs(payload, outcomes, snapshot_id=snapshot_id)
    except (AnalogError, HistoryError, OSError, ValueError):
        return None


def _build_engine(*, host: str, timeout: float) -> Any:
    from openjarvis.core.registry import EngineRegistry
    from openjarvis.engine.openai_compat_engines import (
        normalize_openai_base_url,
    )

    if not EngineRegistry.contains("llamacpp"):
        raise QaUnavailableError(
            "The local explanation engine is unavailable."
        )
    engine_cls = EngineRegistry.get("llamacpp")
    return engine_cls(
        host=normalize_openai_base_url(host),
        timeout=timeout,
    )


def _close_engine(engine: Any) -> None:
    if engine is None:
        return
    try:
        engine.close()
    except Exception:
        return


def _agent_class(agent_id: str) -> type[Any]:
    from jarvis_ext.agents.focused import (
        EventsAgent,
        NewsAgent,
        RegimeAgent,
        RiskAgent,
        TechnicalAgent,
        UsdRatesAgent,
    )
    from jarvis_ext.agents.master import MasterAgent

    classes: dict[str, type[Any]] = {
        "master": MasterAgent,
        "technical": TechnicalAgent,
        "usd_rates": UsdRatesAgent,
        "events": EventsAgent,
        "news": NewsAgent,
        "risk": RiskAgent,
        "regime": RegimeAgent,
    }
    return classes.get(agent_id, MasterAgent)


def _is_loopback_url(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parts = urlsplit(value.strip())
        hostname = parts.hostname
        _ = parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.query or parts.fragment:
        return False
    if hostname is None:
        return False
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _redact_answer(content: str) -> str:
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = []
    for block in normalized.split("\n\n"):
        if not block.strip():
            continue
        cleaned = redact_text(block, limit=None, preserve_newlines=True)
        if cleaned:
            paragraphs.append(cleaned)
    answer = "\n\n".join(paragraphs)
    if len(answer) > MAX_ANSWER_CHARS:
        answer = answer[: MAX_ANSWER_CHARS - 3] + "..."
    return answer


__all__ = [
    "GENERATION_TIMEOUT_SECONDS",
    "HEALTH_TIMEOUT_SECONDS",
    "MAX_ANSWER_CHARS",
    "MAX_BODY_BYTES",
    "MAX_QUESTION_CHARS",
    "QaAnswer",
    "QaBusyError",
    "QaError",
    "QaQuestionError",
    "QaService",
    "QaUnavailableError",
    "SnapshotQaService",
]

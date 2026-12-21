"""Load [companion] settings from the local runtime configuration."""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

from jarvis_ext.companion.policy import (
    APPROVAL_TIERS,
    validate_action_type,
)

_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "jarvis.toml"
_ALLOWED_KEYS = {
    "enabled",
    "voice",
    "stt",
    "memory",
    "memory_context",
    "db_path",
    "memory_db_path",
    "transcripts",
    "transcript_db_path",
    "tts_engine",
    "tts_model_path",
    "tts_voice",
    "tts_rate",
    "stt_language",
    "stt_timeout_seconds",
    "allowlist",
}
_TIER_PATTERN = re.compile(r"^[a-z]+$")
_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
TTS_ENGINES = ("sapi", "kokoro")
MAX_STT_TIMEOUT_SECONDS = 120.0


@dataclass(frozen=True, slots=True)
class CompanionConfig:
    enabled: bool = False
    voice: bool = False
    stt: bool = False
    db_path: str | None = None
    tts_engine: str = "sapi"
    tts_model_path: str = ""
    tts_voice: str = ""
    tts_rate: int = 0
    stt_language: str = ""
    stt_timeout_seconds: float = 30.0
    allowlist: tuple[tuple[str, str], ...] = ()
    memory: bool = False
    memory_context: bool = False
    memory_db_path: str | None = None
    transcripts: bool = False
    transcript_db_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[companion] enabled must be a boolean.")
        if not isinstance(self.voice, bool):
            raise ValueError("[companion] voice must be a boolean.")
        if not isinstance(self.stt, bool):
            raise ValueError("[companion] stt must be a boolean.")
        if not isinstance(self.memory, bool):
            raise ValueError("[companion] memory must be a boolean.")
        if not isinstance(self.memory_context, bool):
            raise ValueError(
                "[companion] memory_context must be a boolean."
            )
        if not isinstance(self.transcripts, bool):
            raise ValueError(
                "[companion] transcripts must be a boolean."
            )
        if self.db_path is not None:
            if not isinstance(self.db_path, str) or not self.db_path.strip():
                raise ValueError(
                    "[companion] db_path must be a non-empty string or null."
                )
        if self.memory_db_path is not None:
            if (
                not isinstance(self.memory_db_path, str)
                or not self.memory_db_path.strip()
            ):
                raise ValueError(
                    "[companion] memory_db_path must be a non-empty "
                    "string or null."
                )
        if self.transcript_db_path is not None:
            if (
                not isinstance(self.transcript_db_path, str)
                or not self.transcript_db_path.strip()
            ):
                raise ValueError(
                    "[companion] transcript_db_path must be a non-empty "
                    "string or null."
                )
        if not isinstance(self.tts_engine, str) or self.tts_engine not in TTS_ENGINES:
            raise ValueError(
                "[companion] tts_engine must be 'sapi' or 'kokoro'."
            )
        if not isinstance(self.tts_model_path, str):
            raise ValueError("[companion] tts_model_path must be a string.")
        if not isinstance(self.tts_voice, str):
            raise ValueError("[companion] tts_voice must be a string.")
        if (
            isinstance(self.tts_rate, bool)
            or not isinstance(self.tts_rate, int)
            or not -10 <= self.tts_rate <= 10
        ):
            raise ValueError(
                "[companion] tts_rate must be an integer between -10 and 10."
            )
        if not isinstance(self.stt_language, str):
            raise ValueError("[companion] stt_language must be a string.")
        if self.stt_language and not _LANGUAGE_PATTERN.match(
            self.stt_language
        ):
            raise ValueError(
                "[companion] stt_language must look like en-US or en."
            )
        if (
            isinstance(self.stt_timeout_seconds, bool)
            or not isinstance(self.stt_timeout_seconds, (int, float))
            or not math.isfinite(self.stt_timeout_seconds)
            or not 0 < self.stt_timeout_seconds <= MAX_STT_TIMEOUT_SECONDS
        ):
            raise ValueError(
                "[companion] stt_timeout_seconds must be a number between "
                f"0 and {int(MAX_STT_TIMEOUT_SECONDS)}."
            )
        seen: set[str] = set()
        for item in self.allowlist:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError(
                    "[companion.allowlist] entries must be action/tier pairs."
                )
            action_type, tier = item
            validate_action_type(action_type)
            if action_type in seen:
                raise ValueError(
                    f"[companion.allowlist] duplicate action: {action_type}."
                )
            seen.add(action_type)
            if (
                not isinstance(tier, str)
                or not _TIER_PATTERN.match(tier)
                or tier not in APPROVAL_TIERS
            ):
                raise ValueError(
                    f"[companion.allowlist] tier for {action_type} must be "
                    "trivial, low, medium or high."
                )

    def allowlist_items(self) -> tuple[tuple[str, str], ...]:
        return self.allowlist

    def to_dict(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "voice": self.voice,
            "stt": self.stt,
            "memory": self.memory,
            "memory_context": self.memory_context,
            "db_path": self.db_path,
            "memory_db_path": self.memory_db_path,
            "transcripts": self.transcripts,
            "transcript_db_path": self.transcript_db_path,
            "tts_engine": self.tts_engine,
            "tts_model_path": self.tts_model_path,
            "tts_voice": self.tts_voice,
            "tts_rate": self.tts_rate,
            "stt_language": self.stt_language,
            "stt_timeout_seconds": self.stt_timeout_seconds,
            "allowlist": {
                action_type: tier
                for action_type, tier in self.allowlist
            },
        }


def load_companion_config(
    path: str | Path | None = None,
) -> CompanionConfig:
    target = _resolve_path(path)
    if not target.exists():
        return CompanionConfig()
    try:
        with target.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(
            f"companion configuration could not be read: {exc}"
        ) from exc
    section = data.get("companion")
    if section is None:
        return CompanionConfig()
    if not isinstance(section, dict):
        raise ValueError("[companion] must be a table.")
    unknown = sorted(set(section) - _ALLOWED_KEYS)
    if unknown:
        raise ValueError(
            f"unknown [companion] key: {', '.join(unknown)}."
        )
    defaults = CompanionConfig()
    enabled = section.get("enabled", defaults.enabled)
    if not isinstance(enabled, bool):
        raise ValueError("[companion] enabled must be a boolean.")
    voice = section.get("voice", defaults.voice)
    if not isinstance(voice, bool):
        raise ValueError("[companion] voice must be a boolean.")
    stt = section.get("stt", defaults.stt)
    if not isinstance(stt, bool):
        raise ValueError("[companion] stt must be a boolean.")
    memory = section.get("memory", defaults.memory)
    if not isinstance(memory, bool):
        raise ValueError("[companion] memory must be a boolean.")
    memory_context = section.get(
        "memory_context",
        defaults.memory_context,
    )
    if not isinstance(memory_context, bool):
        raise ValueError(
            "[companion] memory_context must be a boolean."
        )
    transcripts = section.get("transcripts", defaults.transcripts)
    if not isinstance(transcripts, bool):
        raise ValueError("[companion] transcripts must be a boolean.")
    db_path = section.get("db_path", defaults.db_path)
    if db_path is not None:
        if not isinstance(db_path, str):
            raise ValueError(
                "[companion] db_path must be a non-empty string or null."
            )
        db_path = db_path.strip() or None
    memory_db_path = section.get("memory_db_path", defaults.memory_db_path)
    if memory_db_path is not None:
        if not isinstance(memory_db_path, str):
            raise ValueError(
                "[companion] memory_db_path must be a non-empty "
                "string or null."
            )
        memory_db_path = memory_db_path.strip() or None
    transcript_db_path = section.get(
        "transcript_db_path",
        defaults.transcript_db_path,
    )
    if transcript_db_path is not None:
        if not isinstance(transcript_db_path, str):
            raise ValueError(
                "[companion] transcript_db_path must be a non-empty "
                "string or null."
            )
        transcript_db_path = transcript_db_path.strip() or None
    tts_engine = section.get("tts_engine", defaults.tts_engine)
    if not isinstance(tts_engine, str):
        raise ValueError(
            "[companion] tts_engine must be 'sapi' or 'kokoro'."
        )
    tts_engine = tts_engine.strip().lower()
    if tts_engine not in TTS_ENGINES:
        raise ValueError(
            "[companion] tts_engine must be 'sapi' or 'kokoro'."
        )
    tts_model_path = section.get("tts_model_path", defaults.tts_model_path)
    if not isinstance(tts_model_path, str):
        raise ValueError("[companion] tts_model_path must be a string.")
    tts_model_path = tts_model_path.strip()
    tts_voice = section.get("tts_voice", defaults.tts_voice)
    if not isinstance(tts_voice, str):
        raise ValueError("[companion] tts_voice must be a string.")
    tts_voice = tts_voice.strip()
    tts_rate = section.get("tts_rate", defaults.tts_rate)
    if isinstance(tts_rate, bool) or not isinstance(tts_rate, int):
        raise ValueError(
            "[companion] tts_rate must be an integer between -10 and 10."
        )
    stt_language = section.get("stt_language", defaults.stt_language)
    if not isinstance(stt_language, str):
        raise ValueError("[companion] stt_language must be a string.")
    stt_language = stt_language.strip()
    stt_timeout_seconds = section.get(
        "stt_timeout_seconds",
        defaults.stt_timeout_seconds,
    )
    if (
        isinstance(stt_timeout_seconds, bool)
        or not isinstance(stt_timeout_seconds, (int, float))
    ):
        raise ValueError(
            "[companion] stt_timeout_seconds must be a number between "
            f"0 and {int(MAX_STT_TIMEOUT_SECONDS)}."
        )
    stt_timeout_seconds = float(stt_timeout_seconds)
    allowlist_raw = section.get("allowlist", {})
    if not isinstance(allowlist_raw, dict):
        raise ValueError("[companion.allowlist] must be a table.")
    allowlist: list[tuple[str, str]] = []
    for raw_type in sorted(allowlist_raw):
        action_type = str(raw_type).strip()
        try:
            validate_action_type(action_type)
        except ValueError as exc:
            raise ValueError(
                f"[companion.allowlist] invalid action type: {raw_type}."
            ) from exc
        tier = allowlist_raw[raw_type]
        if not isinstance(tier, str):
            raise ValueError(
                f"[companion.allowlist] tier for {action_type} must be "
                "trivial, low, medium or high."
            )
        allowlist.append((action_type, tier.strip()))
    return CompanionConfig(
        enabled=enabled,
        voice=voice,
        stt=stt,
        db_path=db_path,
        tts_engine=tts_engine,
        tts_model_path=tts_model_path,
        tts_voice=tts_voice,
        tts_rate=tts_rate,
        stt_language=stt_language,
        stt_timeout_seconds=stt_timeout_seconds,
        allowlist=tuple(allowlist),
        memory=memory,
        memory_context=memory_context,
        memory_db_path=memory_db_path,
        transcripts=transcripts,
        transcript_db_path=transcript_db_path,
    )


def _resolve_path(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path).expanduser()
    override = os.environ.get("JARVIS_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return _CONFIG_PATH


__all__ = [
    "CompanionConfig",
    "MAX_STT_TIMEOUT_SECONDS",
    "TTS_ENGINES",
    "load_companion_config",
]

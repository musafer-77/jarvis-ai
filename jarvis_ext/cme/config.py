"""Load the [cme] runtime configuration."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

from jarvis_ext.cme.provider import validate_cme_base_url
from jarvis_ext.cme.types import (
    CME_DEFAULT_BASE_URL,
    CME_DEFAULT_MAX_RESPONSE_BYTES,
    CME_DEFAULT_STALE_AFTER_DAYS,
    CME_DEFAULT_TIMEOUT_SECONDS,
    CME_MAX_RESPONSE_BYTES,
    CME_MAX_STALE_AFTER_DAYS,
    CME_MAX_TIMEOUT_SECONDS,
    CME_MIN_RESPONSE_BYTES,
    CME_MIN_STALE_AFTER_DAYS,
    CME_MIN_TIMEOUT_SECONDS,
)

_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "jarvis.toml"
_ALLOWED_CME_KEYS = {
    "enabled",
    "base_url",
    "timeout_seconds",
    "max_response_bytes",
    "stale_after_days",
    "cache_dir",
}


@dataclass(frozen=True, slots=True)
class CmeConfig:
    enabled: bool = True
    base_url: str = CME_DEFAULT_BASE_URL
    timeout_seconds: int = CME_DEFAULT_TIMEOUT_SECONDS
    max_response_bytes: int = CME_DEFAULT_MAX_RESPONSE_BYTES
    stale_after_days: int = CME_DEFAULT_STALE_AFTER_DAYS
    cache_dir: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[cme] enabled must be a boolean.")
        object.__setattr__(
            self, "base_url", validate_cme_base_url(self.base_url)
        )
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, int)
            or not CME_MIN_TIMEOUT_SECONDS
            <= self.timeout_seconds
            <= CME_MAX_TIMEOUT_SECONDS
        ):
            raise ValueError(
                "[cme] timeout_seconds must be between "
                f"{CME_MIN_TIMEOUT_SECONDS} and {CME_MAX_TIMEOUT_SECONDS}."
            )
        if (
            isinstance(self.max_response_bytes, bool)
            or not isinstance(self.max_response_bytes, int)
            or not CME_MIN_RESPONSE_BYTES
            <= self.max_response_bytes
            <= CME_MAX_RESPONSE_BYTES
        ):
            raise ValueError(
                "[cme] max_response_bytes must be between "
                f"{CME_MIN_RESPONSE_BYTES} and {CME_MAX_RESPONSE_BYTES}."
            )
        if (
            isinstance(self.stale_after_days, bool)
            or not isinstance(self.stale_after_days, int)
            or not CME_MIN_STALE_AFTER_DAYS
            <= self.stale_after_days
            <= CME_MAX_STALE_AFTER_DAYS
        ):
            raise ValueError(
                "[cme] stale_after_days must be between "
                f"{CME_MIN_STALE_AFTER_DAYS} and {CME_MAX_STALE_AFTER_DAYS}."
            )
        if self.cache_dir is not None:
            if not isinstance(self.cache_dir, str):
                raise ValueError(
                    "[cme] cache_dir must be a non-empty string or null."
                )
            object.__setattr__(
                self,
                "cache_dir",
                self.cache_dir.strip() or None,
            )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_cme_config(
    path: str | Path | None = None,
) -> CmeConfig:
    target = _resolve_path(path)
    if not target.exists():
        return CmeConfig()
    try:
        with target.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(
            f"CME configuration could not be read: {exc}"
        ) from exc
    table = data.get("cme")
    if table is None:
        return CmeConfig()
    if not isinstance(table, dict):
        raise ValueError("[cme] must be a table.")
    unknown = sorted(set(table) - _ALLOWED_CME_KEYS)
    if unknown:
        raise ValueError(f"unknown [cme] key: {', '.join(unknown)}.")
    defaults = CmeConfig()
    return CmeConfig(
        enabled=_bool(table, "enabled", defaults.enabled),
        base_url=_str(table, "base_url", defaults.base_url),
        timeout_seconds=_int(
            table, "timeout_seconds", defaults.timeout_seconds
        ),
        max_response_bytes=_int(
            table, "max_response_bytes", defaults.max_response_bytes
        ),
        stale_after_days=_int(
            table, "stale_after_days", defaults.stale_after_days
        ),
        cache_dir=_optional_str(table, "cache_dir", defaults.cache_dir),
    )


def _resolve_path(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path).expanduser()
    override = os.environ.get("JARVIS_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return _CONFIG_PATH


def _bool(value: dict[str, Any], key: str, default: bool) -> bool:
    raw = value.get(key, default)
    if not isinstance(raw, bool):
        raise ValueError(f"[cme] {key} must be a boolean.")
    return raw


def _int(value: dict[str, Any], key: str, default: int) -> int:
    raw = value.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"[cme] {key} must be an integer.")
    return raw


def _str(value: dict[str, Any], key: str, default: str) -> str:
    raw = value.get(key, default)
    if not isinstance(raw, str):
        raise ValueError(f"[cme] {key} must be a string.")
    return raw


def _optional_str(
    value: dict[str, Any],
    key: str,
    default: str | None,
) -> str | None:
    raw = value.get(key, default)
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError(
            f"[cme] {key} must be a non-empty string or null."
        )
    return raw.strip() or None


__all__ = [
    "CmeConfig",
    "load_cme_config",
]

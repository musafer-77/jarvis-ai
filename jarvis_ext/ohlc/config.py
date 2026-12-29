"""Load the [ohlc] runtime configuration."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

from jarvis_ext.ohlc.types import (
    OHLC_DEFAULT_OUTPUTSIZE,
    OHLC_DEFAULT_STALE_AFTER_DAYS,
    OHLC_MAX_OUTPUTSIZE,
)

_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "jarvis.toml"
_ALLOWED_OHLC_KEYS = {
    "enabled",
    "outputsize",
    "stale_after_days",
    "cache_dir",
}


@dataclass(frozen=True, slots=True)
class OhlcConfig:
    enabled: bool = True
    outputsize: int = OHLC_DEFAULT_OUTPUTSIZE
    stale_after_days: int = OHLC_DEFAULT_STALE_AFTER_DAYS
    cache_dir: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[ohlc] enabled must be a boolean.")
        if (
            isinstance(self.outputsize, bool)
            or not isinstance(self.outputsize, int)
            or not 1 <= self.outputsize <= OHLC_MAX_OUTPUTSIZE
        ):
            raise ValueError(
                f"[ohlc] outputsize must be between 1 and "
                f"{OHLC_MAX_OUTPUTSIZE}."
            )
        if (
            isinstance(self.stale_after_days, bool)
            or not isinstance(self.stale_after_days, int)
            or not 1 <= self.stale_after_days <= 365
        ):
            raise ValueError(
                "[ohlc] stale_after_days must be between 1 and 365."
            )
        if self.cache_dir is not None:
            if not isinstance(self.cache_dir, str):
                raise ValueError(
                    "[ohlc] cache_dir must be a non-empty string or null."
                )
            object.__setattr__(
                self,
                "cache_dir",
                self.cache_dir.strip() or None,
            )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_ohlc_config(
    path: str | Path | None = None,
) -> OhlcConfig:
    target = _resolve_path(path)
    if not target.exists():
        return OhlcConfig()
    try:
        with target.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(
            f"OHLC configuration could not be read: {exc}"
        ) from exc
    table = data.get("ohlc")
    if table is None:
        return OhlcConfig()
    if not isinstance(table, dict):
        raise ValueError("[ohlc] must be a table.")
    unknown = sorted(set(table) - _ALLOWED_OHLC_KEYS)
    if unknown:
        raise ValueError(f"unknown [ohlc] key: {', '.join(unknown)}.")
    defaults = OhlcConfig()
    return OhlcConfig(
        enabled=_bool(table, "enabled", defaults.enabled),
        outputsize=_int(table, "outputsize", defaults.outputsize),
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
        raise ValueError(f"[ohlc] {key} must be a boolean.")
    return raw


def _int(value: dict[str, Any], key: str, default: int) -> int:
    raw = value.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"[ohlc] {key} must be an integer.")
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
            f"[ohlc] {key} must be a non-empty string or null."
        )
    return raw.strip() or None


__all__ = [
    "OhlcConfig",
    "load_ohlc_config",
]

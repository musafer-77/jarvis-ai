"""Load [intel.gold] and [intel.fed] runtime configuration."""

from __future__ import annotations

import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "jarvis.toml"
_ALLOWED_INTEL_KEYS = {"gold", "fed"}
_ALLOWED_GOLD_KEYS = {
    "enabled",
    "cb_reserves",
    "cross_currency",
    "drivers",
    "timeout_seconds",
    "max_response_bytes",
    "stale_after_days",
    "cache_dir",
}
_ALLOWED_FED_KEYS = {
    "enabled",
    "timeout_seconds",
    "max_response_bytes",
    "stale_after_days",
    "cache_dir",
}


@dataclass(frozen=True, slots=True)
class IntelGoldConfig:
    enabled: bool = True
    cb_reserves: bool = True
    cross_currency: bool = True
    drivers: bool = True
    timeout_seconds: float = 20.0
    max_response_bytes: int = 2_000_000
    stale_after_days: int = 45
    cache_dir: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[intel.gold] enabled must be a boolean.")
        if not isinstance(self.cb_reserves, bool):
            raise ValueError("[intel.gold] cb_reserves must be a boolean.")
        if not isinstance(self.cross_currency, bool):
            raise ValueError("[intel.gold] cross_currency must be a boolean.")
        if not isinstance(self.drivers, bool):
            raise ValueError("[intel.gold] drivers must be a boolean.")
        timeout = self.timeout_seconds
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError(
                "[intel.gold] timeout_seconds must be a number."
            )
        if not math.isfinite(float(timeout)) or not 1 <= float(timeout) <= 120:
            raise ValueError(
                "[intel.gold] timeout_seconds must be between 1 and 120."
            )
        max_bytes = self.max_response_bytes
        if (
            isinstance(max_bytes, bool)
            or not isinstance(max_bytes, int)
            or not 1_024 <= max_bytes <= 50_000_000
        ):
            raise ValueError(
                "[intel.gold] max_response_bytes must be between 1024 and "
                "50000000."
            )
        stale = self.stale_after_days
        if (
            isinstance(stale, bool)
            or not isinstance(stale, int)
            or not 1 <= stale <= 365
        ):
            raise ValueError(
                "[intel.gold] stale_after_days must be between 1 and 365."
            )
        if self.cache_dir is not None:
            if (
                not isinstance(self.cache_dir, str)
                or not self.cache_dir.strip()
            ):
                raise ValueError(
                    "[intel.gold] cache_dir must be a non-empty string or null."
                )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class IntelFedConfig:
    enabled: bool = True
    timeout_seconds: float = 30.0
    max_response_bytes: int = 20_000_000
    stale_after_days: int = 5
    cache_dir: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[intel.fed] enabled must be a boolean.")
        timeout = self.timeout_seconds
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError(
                "[intel.fed] timeout_seconds must be a number."
            )
        if not math.isfinite(float(timeout)) or not 1 <= float(timeout) <= 120:
            raise ValueError(
                "[intel.fed] timeout_seconds must be between 1 and 120."
            )
        max_bytes = self.max_response_bytes
        if (
            isinstance(max_bytes, bool)
            or not isinstance(max_bytes, int)
            or not 1_024 <= max_bytes <= 50_000_000
        ):
            raise ValueError(
                "[intel.fed] max_response_bytes must be between 1024 and "
                "50000000."
            )
        stale = self.stale_after_days
        if (
            isinstance(stale, bool)
            or not isinstance(stale, int)
            or not 1 <= stale <= 365
        ):
            raise ValueError(
                "[intel.fed] stale_after_days must be between 1 and 365."
            )
        if self.cache_dir is not None:
            if (
                not isinstance(self.cache_dir, str)
                or not self.cache_dir.strip()
            ):
                raise ValueError(
                    "[intel.fed] cache_dir must be a non-empty string or null."
                )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _load_intel_table(path: str | Path | None) -> dict[str, Any]:
    target = _resolve_path(path)
    if not target.exists():
        return {}
    try:
        with target.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(
            f"intel configuration could not be read: {exc}"
        ) from exc
    intel = data.get("intel")
    if intel is None:
        return {}
    if not isinstance(intel, dict):
        raise ValueError("[intel] must be a table.")
    unknown_intel = sorted(set(intel) - _ALLOWED_INTEL_KEYS)
    if unknown_intel:
        raise ValueError(
            f"unknown [intel] key: {', '.join(unknown_intel)}."
        )
    return intel


def load_intel_gold_config(
    path: str | Path | None = None,
) -> IntelGoldConfig:
    intel = _load_intel_table(path)
    gold = intel.get("gold")
    if gold is None:
        return IntelGoldConfig()
    if not isinstance(gold, dict):
        raise ValueError("[intel.gold] must be a table.")
    unknown = sorted(set(gold) - _ALLOWED_GOLD_KEYS)
    if unknown:
        raise ValueError(
            f"unknown [intel.gold] key: {', '.join(unknown)}."
        )
    defaults = IntelGoldConfig()
    return IntelGoldConfig(
        enabled=_bool(gold, "enabled", defaults.enabled),
        cb_reserves=_bool(gold, "cb_reserves", defaults.cb_reserves),
        cross_currency=_bool(
            gold, "cross_currency", defaults.cross_currency
        ),
        drivers=_bool(gold, "drivers", defaults.drivers),
        timeout_seconds=_number(
            gold, "timeout_seconds", defaults.timeout_seconds
        ),
        max_response_bytes=_int(
            gold, "max_response_bytes", defaults.max_response_bytes
        ),
        stale_after_days=_int(
            gold, "stale_after_days", defaults.stale_after_days
        ),
        cache_dir=_optional_str(gold, "cache_dir", defaults.cache_dir),
    )


def load_intel_fed_config(
    path: str | Path | None = None,
) -> IntelFedConfig:
    intel = _load_intel_table(path)
    fed = intel.get("fed")
    if fed is None:
        return IntelFedConfig()
    if not isinstance(fed, dict):
        raise ValueError("[intel.fed] must be a table.")
    unknown = sorted(set(fed) - _ALLOWED_FED_KEYS)
    if unknown:
        raise ValueError(
            f"unknown [intel.fed] key: {', '.join(unknown)}."
        )
    defaults = IntelFedConfig()
    return IntelFedConfig(
        enabled=_bool(fed, "enabled", defaults.enabled, section="intel.fed"),
        timeout_seconds=_number(
            fed,
            "timeout_seconds",
            defaults.timeout_seconds,
            section="intel.fed",
        ),
        max_response_bytes=_int(
            fed,
            "max_response_bytes",
            defaults.max_response_bytes,
            section="intel.fed",
        ),
        stale_after_days=_int(
            fed,
            "stale_after_days",
            defaults.stale_after_days,
            section="intel.fed",
        ),
        cache_dir=_optional_str(
            fed,
            "cache_dir",
            defaults.cache_dir,
            section="intel.fed",
        ),
    )


def _resolve_path(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path).expanduser()
    override = os.environ.get("JARVIS_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return _CONFIG_PATH


def _bool(
    value: dict[str, Any],
    key: str,
    default: bool,
    *,
    section: str = "intel.gold",
) -> bool:
    raw = value.get(key, default)
    if not isinstance(raw, bool):
        raise ValueError(f"[{section}] {key} must be a boolean.")
    return raw


def _int(
    value: dict[str, Any],
    key: str,
    default: int,
    *,
    section: str = "intel.gold",
) -> int:
    raw = value.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"[{section}] {key} must be an integer.")
    return raw


def _number(
    value: dict[str, Any],
    key: str,
    default: float,
    *,
    section: str = "intel.gold",
) -> float:
    raw = value.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"[{section}] {key} must be a number.")
    return float(raw)


def _optional_str(
    value: dict[str, Any],
    key: str,
    default: str | None,
    *,
    section: str = "intel.gold",
) -> str | None:
    raw = value.get(key, default)
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(
            f"[{section}] {key} must be a non-empty string or null."
        )
    return raw.strip()


__all__ = [
    "IntelFedConfig",
    "IntelGoldConfig",
    "load_intel_fed_config",
    "load_intel_gold_config",
]

"""Load [forecast] settings from the local runtime configuration."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "jarvis.toml"
_ALLOWED_KEYS = {"enabled", "db_path"}


@dataclass(frozen=True, slots=True)
class ForecastConfig:
    enabled: bool = True
    db_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("[forecast] enabled must be a boolean.")
        if self.db_path is not None:
            if not isinstance(self.db_path, str) or not self.db_path.strip():
                raise ValueError(
                    "[forecast] db_path must be a non-empty string or null."
                )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_forecast_config(path: str | Path | None = None) -> ForecastConfig:
    target = _resolve_path(path)
    if not target.exists():
        return ForecastConfig()
    try:
        with target.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(
            f"forecast configuration could not be read: {exc}"
        ) from exc
    section = data.get("forecast")
    if section is None:
        return ForecastConfig()
    if not isinstance(section, dict):
        raise ValueError("[forecast] must be a table.")
    unknown = sorted(set(section) - _ALLOWED_KEYS)
    if unknown:
        raise ValueError(
            f"unknown [forecast] key: {', '.join(unknown)}."
        )
    defaults = ForecastConfig()
    enabled = section.get("enabled", defaults.enabled)
    if not isinstance(enabled, bool):
        raise ValueError("[forecast] enabled must be a boolean.")
    db_path = section.get("db_path", defaults.db_path)
    if db_path is not None:
        if not isinstance(db_path, str):
            raise ValueError(
                "[forecast] db_path must be a non-empty string or null."
            )
        db_path = db_path.strip() or None
    return ForecastConfig(enabled=enabled, db_path=db_path)


def _resolve_path(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path).expanduser()
    override = os.environ.get("JARVIS_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return _CONFIG_PATH


__all__ = ["ForecastConfig", "load_forecast_config"]

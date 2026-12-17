"""SQLite-backed append-only forecast journal."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import TypeVar

from jarvis_ext import db
from jarvis_ext.forecast.types import (
    FORECAST_SCHEMA_VERSION,
    Forecast,
    ForecastError,
    Resolution,
)

FORECAST_DB_ENV = "JARVIS_FORECAST_DB"
FORECAST_DB_FILENAME = "forecast.sqlite3"
SCHEMA_VERSION = FORECAST_SCHEMA_VERSION
_REPO_ROOT = Path(__file__).resolve().parents[2]
_T = TypeVar("_T")

_FORECAST_COLUMNS = (
    "forecast_id",
    "revision",
    "supersedes_id",
    "question",
    "rule_id",
    "rule_version",
    "domain",
    "probability",
    "deadline",
    "status",
    "evidence_json",
    "methodology_version",
    "symbol",
    "baseline_date",
    "baseline_close",
    "horizon_days",
    "issued_at",
)
_RESOLUTION_COLUMNS = (
    "forecast_id",
    "forecast_revision",
    "status",
    "resolved_at",
    "evidence_json",
    "methodology_version",
)

_FORECASTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    forecast_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    supersedes_id INTEGER,
    question TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    domain TEXT NOT NULL,
    probability REAL NOT NULL,
    deadline TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status = 'pending'),
    evidence_json TEXT NOT NULL,
    methodology_version TEXT NOT NULL,
    symbol TEXT NOT NULL,
    baseline_date TEXT NOT NULL,
    baseline_close REAL NOT NULL,
    horizon_days INTEGER NOT NULL,
    issued_at TEXT NOT NULL,
    UNIQUE(forecast_id, revision)
)
"""
_RESOLUTIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecast_resolutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    forecast_id TEXT NOT NULL,
    forecast_revision INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('yes', 'no', 'void')),
    resolved_at TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    methodology_version TEXT NOT NULL
)
"""
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_forecasts_family "
    "ON forecasts(forecast_id, revision DESC)",
    "CREATE INDEX IF NOT EXISTS idx_forecasts_deadline "
    "ON forecasts(deadline)",
    "CREATE INDEX IF NOT EXISTS idx_resolutions_family "
    "ON forecast_resolutions(forecast_id, forecast_revision, id DESC)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_resolutions_unique "
    "ON forecast_resolutions(forecast_id, forecast_revision)",
)


def default_forecast_path(
    configured: str | Path | None = None,
) -> Path:
    if configured is not None:
        text = str(configured).strip()
        if not text:
            raise ForecastError("forecast db_path must not be empty.")
        return _reject_repo_path(Path(text).expanduser())
    override = os.environ.get(FORECAST_DB_ENV, "").strip()
    if override:
        return _reject_repo_path(Path(override).expanduser())
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) if base else Path.home() / ".local" / "share"
    return _reject_repo_path(root / "JARVIS" / FORECAST_DB_FILENAME)


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise ForecastError(
        "forecast database must not live inside the repository."
    )


class ForecastStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def save(self, forecast: Forecast) -> tuple[Forecast, bool]:
        if not isinstance(forecast, Forecast):
            raise ValueError("forecast store requires a Forecast value.")
        if forecast.revision > 1 and forecast.supersedes_id is None:
            raise ValueError(
                "forecast revisions after the first must set supersedes_id."
            )

        def operation(conn: sqlite3.Connection) -> tuple[Forecast, bool]:
            existing = conn.execute(
                "SELECT * FROM forecasts WHERE forecast_id = ? AND revision = ?",
                (forecast.forecast_id, forecast.revision),
            ).fetchone()
            if existing is not None:
                return _row_to_forecast(existing), False
            values = tuple(
                _forecast_value(forecast, column)
                for column in _FORECAST_COLUMNS
            )
            placeholders = ", ".join("?" for _ in _FORECAST_COLUMNS)
            columns = ", ".join(_FORECAST_COLUMNS)
            cursor = conn.execute(
                f"INSERT INTO forecasts ({columns}) VALUES ({placeholders})",
                values,
            )
            row_id = cursor.lastrowid
            return replace(forecast, id=int(row_id)), True

        try:
            return db.run_write(
                self.path,
                operation,
                prepare=_ensure_schema,
            )
        except (db.DatabaseBusy, db.DatabaseOpenError, sqlite3.Error) as exc:
            raise ForecastError(
                f"forecast could not be saved: {exc}"
            ) from exc

    def revise(
        self,
        forecast: Forecast,
        *,
        supersedes_id: int,
    ) -> tuple[Forecast, bool]:
        if isinstance(supersedes_id, bool) or not isinstance(
            supersedes_id, int
        ) or supersedes_id < 1:
            raise ValueError("supersedes_id must be a positive integer.")
        previous = self.get(supersedes_id)
        if previous is None:
            raise ForecastError("superseded forecast row does not exist.")
        if previous.forecast_id != forecast.forecast_id:
            raise ValueError(
                "a revision must keep the same forecast_id."
            )
        revised = replace(
            forecast,
            revision=previous.revision + 1,
            supersedes_id=supersedes_id,
            id=None,
        )
        return self.save(revised)

    def get(self, row_id: int) -> Forecast | None:
        if isinstance(row_id, bool) or not isinstance(row_id, int):
            raise ValueError("row_id must be an integer.")
        rows = self._read(
            "SELECT * FROM forecasts WHERE id = ?",
            (row_id,),
        )
        return _row_to_forecast(rows[0]) if rows else None

    def latest(
        self,
        *,
        rule_id: str | None = None,
    ) -> tuple[Forecast, ...]:
        latest = self._latest_by_family(rule_id=rule_id)
        resolutions = self._latest_resolutions()
        result: list[Forecast] = []
        for forecast in latest:
            resolution = resolutions.get(
                (forecast.forecast_id, forecast.revision)
            )
            if resolution is not None:
                forecast = replace(forecast, status=resolution.status)
            result.append(forecast)
        result.sort(
            key=lambda item: (item.issued_at, item.forecast_id),
            reverse=True,
        )
        return tuple(result)

    def list(
        self,
        limit: int = 200,
        *,
        rule_id: str | None = None,
    ) -> tuple[Forecast, ...]:
        _validate_limit(limit)
        return self.latest(rule_id=rule_id)[:limit]

    def pending(self, limit: int = 500) -> tuple[Forecast, ...]:
        _validate_limit(limit)
        latest = self._latest_by_family()
        resolutions = self._latest_resolutions()
        result: list[Forecast] = []
        for forecast in latest:
            if (
                forecast.forecast_id,
                forecast.revision,
            ) in resolutions:
                continue
            result.append(forecast)
        result.sort(key=lambda item: (item.deadline, item.forecast_id))
        return tuple(result[:limit])

    def resolutions(self) -> tuple[Resolution, ...]:
        rows = self._read(
            "SELECT * FROM forecast_resolutions ORDER BY id ASC",
            (),
        )
        return tuple(_row_to_resolution(row) for row in rows)

    def latest_resolution(
        self,
        forecast_id: str,
        revision: int,
    ) -> Resolution | None:
        rows = self._read(
            "SELECT * FROM forecast_resolutions "
            "WHERE forecast_id = ? AND forecast_revision = ? "
            "ORDER BY id DESC LIMIT 1",
            (forecast_id, revision),
        )
        return _row_to_resolution(rows[0]) if rows else None

    def save_resolution(
        self,
        resolution: Resolution,
    ) -> tuple[Resolution, bool]:
        if not isinstance(resolution, Resolution):
            raise ValueError("forecast store requires a Resolution value.")

        def operation(conn: sqlite3.Connection) -> tuple[Resolution, bool]:
            owner = conn.execute(
                "SELECT 1 FROM forecasts "
                "WHERE forecast_id = ? AND revision = ?",
                (resolution.forecast_id, resolution.forecast_revision),
            ).fetchone()
            if owner is None:
                raise ForecastError(
                    "resolution does not match a stored forecast revision."
                )
            existing = conn.execute(
                "SELECT * FROM forecast_resolutions "
                "WHERE forecast_id = ? AND forecast_revision = ?",
                (resolution.forecast_id, resolution.forecast_revision),
            ).fetchone()
            if existing is not None:
                return _row_to_resolution(existing), False
            values = tuple(
                _resolution_value(resolution, column)
                for column in _RESOLUTION_COLUMNS
            )
            placeholders = ", ".join("?" for _ in _RESOLUTION_COLUMNS)
            columns = ", ".join(_RESOLUTION_COLUMNS)
            cursor = conn.execute(
                "INSERT INTO forecast_resolutions "
                f"({columns}) VALUES ({placeholders})",
                values,
            )
            return replace(resolution, id=int(cursor.lastrowid)), True

        try:
            return db.run_write(
                self.path,
                operation,
                prepare=_ensure_schema,
            )
        except (db.DatabaseBusy, db.DatabaseOpenError, sqlite3.Error) as exc:
            raise ForecastError(
                f"forecast resolution could not be saved: {exc}"
            ) from exc

    def family_revisions(self, forecast_id: str) -> tuple[Forecast, ...]:
        rows = self._read(
            "SELECT * FROM forecasts WHERE forecast_id = ? "
            "ORDER BY revision ASC, id ASC",
            (forecast_id,),
        )
        return tuple(_row_to_forecast(row) for row in rows)

    def _latest_by_family(
        self,
        *,
        rule_id: str | None = None,
    ) -> list[Forecast]:
        query = "SELECT * FROM forecasts"
        params: tuple[object, ...] = ()
        if rule_id is not None:
            query += " WHERE rule_id = ?"
            params = (rule_id,)
        query += " ORDER BY id DESC"
        rows = self._read(query, params)
        seen: set[str] = set()
        result: list[Forecast] = []
        for row in rows:
            forecast = _row_to_forecast(row)
            if forecast.forecast_id in seen:
                continue
            seen.add(forecast.forecast_id)
            result.append(forecast)
        return result

    def _latest_resolutions(self) -> dict[tuple[str, int], Resolution]:
        rows = self._read(
            "SELECT * FROM forecast_resolutions ORDER BY id DESC",
            (),
        )
        result: dict[tuple[str, int], Resolution] = {}
        for row in rows:
            resolution = _row_to_resolution(row)
            key = (resolution.forecast_id, resolution.forecast_revision)
            result.setdefault(key, resolution)
        return result

    def _read(
        self,
        query: str,
        params: tuple[object, ...],
    ) -> list[sqlite3.Row]:
        if not self.path.exists():
            return []
        try:
            with db.connection(self.path, write=False) as conn:
                return list(conn.execute(query, params).fetchall())
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return []
            raise ForecastError(f"forecast database read failed: {exc}") from exc
        except (sqlite3.Error, db.DatabaseOpenError) as exc:
            raise ForecastError(f"forecast database read failed: {exc}") from exc


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(_FORECASTS_SCHEMA)
    conn.execute(_RESOLUTIONS_SCHEMA)
    columns = {
        str(row["name"])
        for row in conn.execute("PRAGMA table_info(forecasts)").fetchall()
    }
    if "domain" not in columns:
        conn.execute(
            "ALTER TABLE forecasts ADD COLUMN domain TEXT NOT NULL "
            "DEFAULT 'gold'"
        )
    for statement in _INDEXES:
        conn.execute(statement)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _forecast_value(forecast: Forecast, column: str) -> object:
    if column == "evidence_json":
        return json.dumps(
            forecast.evidence,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
    return getattr(forecast, column)


def _resolution_value(resolution: Resolution, column: str) -> object:
    if column == "evidence_json":
        return json.dumps(
            resolution.evidence,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
    return getattr(resolution, column)


def _row_to_forecast(row: sqlite3.Row) -> Forecast:
    try:
        evidence = json.loads(row["evidence_json"])
    except (TypeError, ValueError) as exc:
        raise ForecastError("stored forecast evidence is invalid.") from exc
    return Forecast(
        id=int(row["id"]),
        forecast_id=str(row["forecast_id"]),
        question=str(row["question"]),
        rule_id=str(row["rule_id"]),
        rule_version=str(row["rule_version"]),
        domain=str(row["domain"]),
        probability=float(row["probability"]),
        deadline=str(row["deadline"]),
        status=str(row["status"]),  # type: ignore[arg-type]
        evidence=evidence,
        methodology_version=str(row["methodology_version"]),
        symbol=str(row["symbol"]),
        baseline_date=str(row["baseline_date"]),
        baseline_close=float(row["baseline_close"]),
        horizon_days=int(row["horizon_days"]),
        issued_at=str(row["issued_at"]),
        revision=int(row["revision"]),
        supersedes_id=(
            int(row["supersedes_id"])
            if row["supersedes_id"] is not None
            else None
        ),
    )


def _row_to_resolution(row: sqlite3.Row) -> Resolution:
    try:
        evidence = json.loads(row["evidence_json"])
    except (TypeError, ValueError) as exc:
        raise ForecastError("stored resolution evidence is invalid.") from exc
    return Resolution(
        id=int(row["id"]),
        forecast_id=str(row["forecast_id"]),
        forecast_revision=int(row["forecast_revision"]),
        status=str(row["status"]),  # type: ignore[arg-type]
        resolved_at=str(row["resolved_at"]),
        evidence=evidence,
        methodology_version=str(row["methodology_version"]),
    )


def _validate_limit(limit: int) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 1_000
    ):
        raise ValueError("forecast limit must be between 1 and 1000.")


__all__ = [
    "FORECAST_DB_ENV",
    "FORECAST_DB_FILENAME",
    "ForecastStore",
    "SCHEMA_VERSION",
    "default_forecast_path",
]

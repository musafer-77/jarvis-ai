from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "openjarvis" / "src"

for _path in (_SRC, _ROOT):
    if _path.is_dir() and str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


@pytest.fixture(autouse=True)
def _isolate_forecast_journal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_FORECAST_DB",
        str(tmp_path / "test-forecast.sqlite3"),
    )


@pytest.fixture(autouse=True)
def _isolate_twelve_data_rate_limiter(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_TWELVE_DATA_RATE_LIMIT_DB",
        str(tmp_path / "test-twelve-data-rate-limit.sqlite3"),
    )


@pytest.fixture(autouse=True)
def _isolate_ohlc_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_OHLC_CACHE_DIR",
        str(tmp_path / "test-ohlc-cache"),
    )


@pytest.fixture(autouse=True)
def _isolate_cme_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_CME_CACHE_DIR",
        str(tmp_path / "test-cme-cache"),
    )


@pytest.fixture(autouse=True)
def _isolate_companion_store(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_COMPANION_DB",
        str(tmp_path / "test-companion.sqlite3"),
    )
    monkeypatch.setenv(
        "JARVIS_COMPANION_MEMORY_DB",
        str(tmp_path / "test-companion-memory.sqlite3"),
    )
    monkeypatch.setenv(
        "JARVIS_COMPANION_TRANSCRIPT_DB",
        str(tmp_path / "test-companion-transcripts.sqlite3"),
    )

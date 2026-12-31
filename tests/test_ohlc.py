from __future__ import annotations

import html
import json
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.data.price import PriceBar, PriceSeries
from jarvis_ext.intel.types import DataState
from jarvis_ext.ohlc import (
    DEFAULT_OUTPUTSIZE,
    DEFAULT_STALE_AFTER_DAYS,
    MAX_OUTPUTSIZE,
    MISSING_OHLC_WARNING,
    OHLC_CACHE_VERSION,
    OHLC_INTERVAL,
    OHLC_SOURCE,
    OHLC_SYMBOL,
    OhlcCacheError,
    OhlcCacheRecord,
    OhlcConfig,
    OhlcContext,
    OhlcProviderError,
    apply_ohlc_staleness,
    build_ohlc_context,
    default_ohlc_cache_path,
    error_ohlc_context,
    load_ohlc_config,
    load_ohlc_context,
    normalize_bars,
    refresh_ohlc_context,
    render_ohlc_text,
    save_ohlc_context,
)
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.render import render_dashboard

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _isolate_openjarvis_home(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))


def _bar(
    day: int,
    *,
    open_: float = 3600.0,
    high: float | None = None,
    low: float | None = None,
    close: float | None = None,
    volume: float | None = 100.0,
) -> PriceBar:
    close_value = open_ + 5.0 if close is None else close
    high_value = max(open_, close_value) + 10.0 if high is None else high
    low_value = min(open_, close_value) - 10.0 if low is None else low
    return PriceBar(
        datetime=f"2026-12-{day:02d}",
        open=open_,
        high=high_value,
        low=low_value,
        close=close_value,
        volume=volume,
    )


def _series(
    bars: tuple[PriceBar, ...] | None = None,
    *,
    symbol: str = OHLC_SYMBOL,
    interval: str = OHLC_INTERVAL,
    source: str = "twelve_data",
    fetched_at: str = "2026-12-22T12:00:00+00:00",
) -> PriceSeries:
    values = bars if bars is not None else (_bar(21), _bar(18), _bar(17))
    return PriceSeries(
        symbol=symbol,
        interval=interval,
        source=source,
        fetched_at=fetched_at,
        bars=values,
    )


def _context(bars: tuple[PriceBar, ...] | None = None) -> OhlcContext:
    return build_ohlc_context(_series(bars), fetched_at=NOW)


def _recent_series() -> PriceSeries:
    today = datetime.now(timezone.utc).date()
    bars = tuple(
        PriceBar(
            datetime=(today - timedelta(days=offset)).isoformat(),
            open=3600.0 + index,
            high=3610.0 + index,
            low=3590.0 + index,
            close=3605.0 + index,
            volume=100.0,
        )
        for index, offset in enumerate((2, 1, 0))
    )
    return _series(bars)


class FakeProvider:
    name = "twelve_data"

    def __init__(
        self,
        result: PriceSeries | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.result = result if result is not None else _series()
        self.error = error
        self.calls: list[tuple[str, str, int]] = []
        self.closed = False

    def time_series(
        self,
        symbol: str,
        *,
        interval: str = OHLC_INTERVAL,
        outputsize: int = DEFAULT_OUTPUTSIZE,
    ) -> PriceSeries:
        self.calls.append((symbol, interval, outputsize))
        if self.error is not None:
            raise self.error
        return self.result

    def price(self, symbol: str) -> float:
        raise AssertionError("price should not be called")

    def quote(self, symbol: str):
        raise AssertionError("quote should not be called")

    def health(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def _config(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "jarvis.toml"
    path.write_text(body, encoding="utf-8")
    return path


def _dashboard(**overrides: object):
    defaults: dict[str, object] = {
        "config_path": CONFIG_PATH,
        "now": lambda: NOW,
        "task_loader": lambda: (),
        "activity_loader": lambda: (),
        "explanation_loader": lambda: None,
        "cot_loader": lambda: None,
    }
    defaults.update(overrides)
    return load_dashboard(**defaults)


def _embedded_ohlc(html_text: str) -> list[dict[str, object]]:
    match = re.search(
        r'class="ohlc-frame" data-ohlc-bars="([^"]+)"',
        html_text,
    )
    assert match is not None
    payload = json.loads(html.unescape(match.group(1)))
    assert isinstance(payload, list)
    return payload


def test_ohlc_constants_and_config_defaults_custom_and_invalid(
    tmp_path: Path,
) -> None:
    assert OHLC_CACHE_VERSION == 1
    assert DEFAULT_OUTPUTSIZE == 250
    assert MAX_OUTPUTSIZE == 500
    assert DEFAULT_STALE_AFTER_DAYS == 5
    assert load_ohlc_config(CONFIG_PATH) == OhlcConfig()
    assert load_ohlc_config(CONFIG_PATH).to_dict() == {
        "enabled": True,
        "outputsize": 250,
        "stale_after_days": 5,
        "cache_dir": None,
    }
    assert load_ohlc_config(tmp_path / "missing.toml") == OhlcConfig()
    custom = _config(
        tmp_path,
        "[ohlc]\n"
        "enabled = false\n"
        "outputsize = 40\n"
        "stale_after_days = 3\n"
        'cache_dir = "C:/tmp/ohlc-cache"\n',
    )
    loaded = load_ohlc_config(custom)
    assert loaded == OhlcConfig(
        enabled=False,
        outputsize=40,
        stale_after_days=3,
        cache_dir="C:/tmp/ohlc-cache",
    )
    blank = _config(tmp_path, '[ohlc]\ncache_dir = "  "\n')
    assert load_ohlc_config(blank).cache_dir is None
    assert OhlcConfig(cache_dir="") == OhlcConfig()
    assert OhlcConfig(cache_dir="  ").cache_dir is None
    unknown = _config(tmp_path, "[ohlc]\nbad_key = true\n")
    with pytest.raises(ValueError, match="unknown \\[ohlc\\] key"):
        load_ohlc_config(unknown)
    with pytest.raises(ValueError, match="outputsize"):
        OhlcConfig(outputsize=0)
    with pytest.raises(ValueError, match="outputsize"):
        OhlcConfig(outputsize=501)
    with pytest.raises(ValueError, match="stale_after_days"):
        OhlcConfig(stale_after_days=0)
    with pytest.raises(ValueError, match="enabled"):
        OhlcConfig(enabled=1)  # type: ignore[arg-type]


def test_ohlc_cache_paths_and_read_only_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "ohlc-cache"
    monkeypatch.setenv("JARVIS_OHLC_CACHE_DIR", str(cache_dir))
    expected = cache_dir.resolve() / "ohlc_daily.json"
    assert default_ohlc_cache_path() == expected
    assert default_ohlc_cache_path(tmp_path / "other") == (
        (tmp_path / "other").resolve() / "ohlc_daily.json"
    )
    assert load_ohlc_context(expected) is None
    assert not expected.exists()
    assert not cache_dir.exists()
    with pytest.raises(OhlcCacheError, match="must not be empty"):
        default_ohlc_cache_path("  ")
    with pytest.raises(OhlcCacheError, match="inside the repository"):
        default_ohlc_cache_path(Path(__file__).parent / "forbidden-ohlc")


def test_ohlc_context_round_trip_atomic_save_and_cache_errors(
    tmp_path: Path,
) -> None:
    context = _context()
    path = tmp_path / "ohlc_daily.json"
    assert save_ohlc_context(context, path) == path
    loaded = load_ohlc_context(path)
    assert loaded is not None
    assert loaded.state is DataState.OK
    assert loaded.bars == context.bars
    assert loaded.last_bar_at == "2026-12-21"
    assert loaded.saved_at is not None
    assert loaded.bars[0].datetime == "2026-12-17"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == OHLC_CACHE_VERSION
    assert payload["context"]["symbol"] == OHLC_SYMBOL
    assert payload["context"]["bar_count"] == 3
    assert loaded.to_dict()["last_bar_at"] == "2026-12-21"
    assert "\n" in path.read_text(encoding="utf-8")

    error = error_ohlc_context("upstream failed", fetched_at=NOW)
    with pytest.raises(OhlcCacheError, match="refusing to cache"):
        save_ohlc_context(error, tmp_path / "error.json")
    with pytest.raises(OhlcCacheError, match="inside the repository"):
        save_ohlc_context(context, Path(__file__).with_name("forbidden.json"))

    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(OhlcCacheError, match="could not be read"):
        load_ohlc_context(path)
    path.write_text('{"version": 999, "saved_at": "2026-12-22", "context": {}}')
    with pytest.raises(OhlcCacheError, match="invalid"):
        load_ohlc_context(path)
    path.write_text(json.dumps({"version": 1, "saved_at": "2026-12-22"}))
    with pytest.raises(OhlcCacheError, match="invalid"):
        load_ohlc_context(path)
    save_ohlc_context(context, path)
    tampered = json.loads(path.read_text(encoding="utf-8"))
    tampered["context"]["saved_at"] = "2026-12-23T00:00:00+00:00"
    path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(OhlcCacheError, match="saved_at"):
        load_ohlc_context(path)
    save_ohlc_context(context, path)
    with pytest.raises(OhlcCacheError, match="limit is 2"):
        load_ohlc_context(path, max_bars=2)
    with pytest.raises(OhlcCacheError, match="outputsize"):
        load_ohlc_context(path, max_bars=0)


def test_ohlc_failed_atomic_replace_preserves_existing_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "ohlc_daily.json"
    original = _context()
    save_ohlc_context(original, path)
    before = path.read_text(encoding="utf-8")
    loaded_before = load_ohlc_context(path)
    replacement = _context((_bar(22), _bar(21)))

    def fail_replace(source: object, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("jarvis_ext.ohlc.cache.os.replace", fail_replace)
    with pytest.raises(OhlcCacheError, match="could not be written"):
        save_ohlc_context(replacement, path)
    assert path.read_text(encoding="utf-8") == before
    assert load_ohlc_context(path) == loaded_before
    assert not list(tmp_path.glob("*.tmp"))


def test_ohlc_validation_rejects_bad_bars_and_normalizes_order() -> None:
    unsorted = _series((_bar(21), _bar(18), _bar(17)))
    context = build_ohlc_context(unsorted, fetched_at=NOW)
    assert [bar.datetime for bar in context.bars] == [
        "2026-12-17",
        "2026-12-18",
        "2026-12-21",
    ]
    assert normalize_bars((_bar(21), _bar(17)))[0].datetime == "2026-12-17"

    bad_bars = (
        (),
        (_bar(21), _bar(21)),
        (_bar(21, open_=0.0),),
        (_bar(21, open_=-1.0),),
        (_bar(21, high=float("nan")),),
        (_bar(21, high=float("inf")),),
        (_bar(21, high=3590.0, open_=3600.0, close=3610.0, low=3580.0),),
        (_bar(21, low=3611.0, open_=3600.0, high=3620.0, close=3610.0),),
        (_bar(21, high=3590.0, low=3600.0, open_=3595.0, close=3595.0),),
        (
            PriceBar(
                datetime="not-a-date",
                open=1.0,
                high=2.0,
                low=0.5,
                close=1.5,
            ),
        ),
    )
    for bars in bad_bars:
        with pytest.raises(ValueError):
            build_ohlc_context(_series(bars), fetched_at=NOW)
    too_many = tuple(_bar(1) for _ in range(501))
    with pytest.raises(ValueError, match="at most"):
        normalize_bars(too_many)
    with pytest.raises(ValueError, match="at least one"):
        normalize_bars(())
    with pytest.raises(ValueError, match="unique"):
        normalize_bars((_bar(1), _bar(1)))

    with pytest.raises(ValueError, match="symbol"):
        build_ohlc_context(_series(symbol="XAG/USD"), fetched_at=NOW)
    with pytest.raises(ValueError, match="interval"):
        build_ohlc_context(_series(interval="1h"), fetched_at=NOW)
    with pytest.raises(ValueError, match="Twelve Data"):
        build_ohlc_context(_series(source="yahoo"), fetched_at=NOW)
    with pytest.raises(ValueError, match="limit is"):
        build_ohlc_context(
            _series(tuple(_bar(day) for day in range(1, 6))),
            fetched_at=NOW,
            max_bars=3,
        )
    with pytest.raises(ValueError, match="outputsize"):
        build_ohlc_context(_series(), fetched_at=NOW, max_bars=0)
    with pytest.raises(ValueError, match="at least one"):
        build_ohlc_context(_series(()), fetched_at=NOW)


def test_ohlc_context_rejects_mismatched_state_payloads() -> None:
    bars = (_bar(21),)
    with pytest.raises(ValueError, match="must omit bars"):
        OhlcContext(
            symbol=OHLC_SYMBOL,
            interval=OHLC_INTERVAL,
            source=OHLC_SOURCE,
            source_url="https://twelvedata.com",
            bars=bars,
            fetched_at="2026-12-22T12:00:00+00:00",
            state=DataState.ERROR,
            warnings=("failed",),
        )
    with pytest.raises(ValueError, match="requires a warning"):
        OhlcContext(
            symbol=OHLC_SYMBOL,
            interval=OHLC_INTERVAL,
            source=OHLC_SOURCE,
            source_url="https://twelvedata.com",
            bars=(),
            fetched_at="2026-12-22T12:00:00+00:00",
            state=DataState.ERROR,
            warnings=(),
        )
    with pytest.raises(ValueError, match="ok, stale, or error"):
        OhlcContext(
            symbol=OHLC_SYMBOL,
            interval=OHLC_INTERVAL,
            source=OHLC_SOURCE,
            source_url="https://twelvedata.com",
            bars=(),
            fetched_at="2026-12-22T12:00:00+00:00",
            state=DataState.MISSING,
            warnings=("missing",),
        )
    with pytest.raises(ValueError, match="source"):
        OhlcContext(
            symbol=OHLC_SYMBOL,
            interval=OHLC_INTERVAL,
            source="other",
            source_url="https://twelvedata.com",
            bars=bars,
            fetched_at="2026-12-22T12:00:00+00:00",
            state=DataState.OK,
        )
    with pytest.raises(ValueError, match="unsupported OHLC cache version"):
        OhlcCacheRecord(
            version=2,
            saved_at="2026-12-22T12:00:00+00:00",
            context=_context(),
        )


def test_ohlc_staleness_recomputes_and_warns() -> None:
    context = _context((_bar(18), _bar(17)))
    fresh = apply_ohlc_staleness(context, now=NOW, stale_after_days=5)
    assert fresh.state is DataState.OK
    assert fresh.warnings == ()
    stale = apply_ohlc_staleness(
        context,
        now=datetime(2026, 12, 29, 12, tzinfo=timezone.utc),
        stale_after_days=5,
    )
    assert stale.state is DataState.STALE
    assert any("2026-12-18" in item for item in stale.warnings)
    assert any("OHLC staleness" in item for item in stale.warnings)
    with_base = replace(context, warnings=("keep me",))
    stale_base = apply_ohlc_staleness(
        with_base,
        now=datetime(2026, 12, 29, 12, tzinfo=timezone.utc),
        stale_after_days=5,
    )
    assert stale_base.warnings[0] == "keep me"
    refreshed = apply_ohlc_staleness(
        stale_base,
        now=NOW,
        stale_after_days=5,
    )
    assert refreshed.state is DataState.OK
    assert refreshed.warnings == ("keep me",)
    error = error_ohlc_context("boom", fetched_at=NOW)
    assert apply_ohlc_staleness(error, now=NOW, stale_after_days=5) == error
    with pytest.raises(ValueError, match="stale_after_days"):
        apply_ohlc_staleness(context, now=NOW, stale_after_days=0)
    with pytest.raises(ValueError, match="OhlcContext"):
        apply_ohlc_staleness("bad", now=NOW)  # type: ignore[arg-type]


def test_refresh_calls_provider_once_and_redacts_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = FakeProvider()
    context = refresh_ohlc_context(
        provider,
        outputsize=42,
        now=lambda: NOW,
    )
    assert provider.calls == [(OHLC_SYMBOL, OHLC_INTERVAL, 42)]
    assert context.state is DataState.OK
    assert context.fetched_at == NOW.isoformat(timespec="seconds")
    assert [bar.datetime for bar in context.bars] == [
        "2026-12-17",
        "2026-12-18",
        "2026-12-21",
    ]

    monkeypatch.setenv("TWELVE_DATA_API_KEY", "super-secret-key-123456")
    failing = FakeProvider(error=RuntimeError("upstream failed key=abc123456"))
    with pytest.raises(OhlcProviderError) as excinfo:
        refresh_ohlc_context(failing, now=lambda: NOW)
    assert "abc123456" not in str(excinfo.value)
    assert "***" in str(excinfo.value)
    failing_secret = FakeProvider(error=RuntimeError("super-secret-key-123456"))
    with pytest.raises(OhlcProviderError) as excinfo:
        refresh_ohlc_context(failing_secret, now=lambda: NOW)
    assert "super-secret-key-123456" not in str(excinfo.value)
    assert "[REDACTED]" in str(excinfo.value)
    with pytest.raises(ValueError, match="outputsize"):
        refresh_ohlc_context(FakeProvider(), outputsize=501)


def test_render_ohlc_text_ok_stale_error_missing() -> None:
    context = _context()
    text = render_ohlc_text(context)
    assert "Daily OHLC (cached context)" in text
    assert "state ok" in text
    assert "Bars: 3 | last bar 2026-12-21" in text
    assert "Latest: open 3600.00 | high 3615.00 | low 3590.00 | close 3605.00" in text
    assert "| volume 100" in text
    assert "Context only:" in text
    assert "Source: Twelve Data /time_series" in text
    assert "License:" in text
    stale = apply_ohlc_staleness(
        context,
        now=datetime(2026, 12, 29, 12, tzinfo=timezone.utc),
        stale_after_days=5,
    )
    stale_text = render_ohlc_text(stale)
    assert "state stale" in stale_text
    assert "OHLC staleness" in stale_text
    error_text = render_ohlc_text(error_ohlc_context("boom", fetched_at=NOW))
    assert "State: error" in error_text
    assert "No numeric values are shown" in error_text
    assert "boom" in error_text
    missing_text = render_ohlc_text(None)
    assert "State: missing" in missing_text
    assert MISSING_OHLC_WARNING in missing_text


def test_cli_ohlc_refresh_save_read_and_refresh_without_save(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.data as data_package

    provider = FakeProvider(_recent_series())
    monkeypatch.setattr(data_package, "get_price_provider", lambda: provider)
    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[ohlc]\n"
        "enabled = true\n"
        "outputsize = 42\n"
        "stale_after_days = 5\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))

    code = main(["ohlc", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["state"] == "ok"
    assert payload["symbol"] == OHLC_SYMBOL
    assert payload["bar_count"] == 3
    today = datetime.now(timezone.utc).date()
    assert payload["bars"][0]["datetime"] == (today - timedelta(days=2)).isoformat()
    assert "saved_path" not in payload
    assert "saved daily OHLC context" in captured.err
    assert provider.calls == [(OHLC_SYMBOL, OHLC_INTERVAL, 42)]
    assert provider.closed is True
    assert load_ohlc_context(cache_dir / "ohlc_daily.json") is not None

    code = main(["ohlc"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Daily OHLC (cached context)" in captured.out
    assert "state ok" in captured.out
    assert provider.calls == [(OHLC_SYMBOL, OHLC_INTERVAL, 42)]

    path = cache_dir / "ohlc_daily.json"
    before = path.read_text(encoding="utf-8")
    refreshed_provider = FakeProvider(_recent_series())
    monkeypatch.setattr(
        data_package,
        "get_price_provider",
        lambda: refreshed_provider,
    )
    code = main(["ohlc", "--refresh", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["state"] == "ok"
    assert "saved_path" not in payload
    assert refreshed_provider.closed is True
    assert path.read_text(encoding="utf-8") == before


def test_cli_ohlc_failed_refresh_preserves_cache_and_redacts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.data as data_package

    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[ohlc]\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    path = cache_dir / "ohlc_daily.json"
    save_ohlc_context(_context(), path)
    before = path.read_text(encoding="utf-8")
    monkeypatch.setenv("TWELVE_DATA_API_KEY", "super-secret-key-123456")
    failing = FakeProvider(error=RuntimeError("auth failed super-secret-key-123456"))
    monkeypatch.setattr(data_package, "get_price_provider", lambda: failing)
    code = main(["ohlc", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert "super-secret-key-123456" not in captured.err
    assert "[REDACTED]" in captured.err
    assert path.read_text(encoding="utf-8") == before
    assert failing.closed is True
    assert failing.calls == [(OHLC_SYMBOL, OHLC_INTERVAL, DEFAULT_OUTPUTSIZE)]

    def raise_provider() -> object:
        raise RuntimeError("provider setup key=secret-value")

    monkeypatch.setattr(data_package, "get_price_provider", raise_provider)
    code = main(["ohlc", "--refresh"])
    captured = capsys.readouterr()
    assert code == 1
    assert "secret-value" not in captured.err
    assert "***" in captured.err
    assert path.read_text(encoding="utf-8") == before


def test_cli_ohlc_rejects_missing_corrupt_disabled_and_bad_usage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.data as data_package

    def fail_provider() -> object:
        raise AssertionError("provider should not be created")

    monkeypatch.setattr(data_package, "get_price_provider", fail_provider)
    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[ohlc]\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    path = cache_dir / "ohlc_daily.json"

    code = main(["ohlc"])
    captured = capsys.readouterr()
    assert code == 1
    assert MISSING_OHLC_WARNING in captured.err
    assert not path.exists()

    code = main(["ohlc", "--save"])
    captured = capsys.readouterr()
    assert code == 1
    assert "--save requires --refresh" in captured.err

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{bad", encoding="utf-8")
    code = main(["ohlc"])
    captured = capsys.readouterr()
    assert code == 1
    assert "could not be read" in captured.err
    assert "Traceback" not in captured.err

    disabled = _config(tmp_path, "[ohlc]\nenabled = false\n")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(disabled))
    code = main(["ohlc", "--refresh"])
    captured = capsys.readouterr()
    assert code == 1
    assert "disabled" in captured.err


def test_dashboard_loads_ohlc_read_only_renders_svg_and_escapes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "ohlc-cache"
    monkeypatch.setenv("JARVIS_OHLC_CACHE_DIR", str(cache_dir))
    save_ohlc_context(_context(), cache_dir / "ohlc_daily.json")
    data = _dashboard()
    assert data.ohlc is not None
    assert data.ohlc.state is DataState.OK
    payload = data.to_dict()
    assert payload["ohlc"]["bar_count"] == 3
    assert payload["ohlc"]["bars"][0]["datetime"] == "2026-12-17"
    assert not any("OHLC" in item for item in data.warnings)
    html_text = render_dashboard(data)
    assert "Daily OHLC candles" in html_text
    assert 'class="ohlc-chart"' in html_text
    assert 'role="img"' in html_text
    assert 'aria-label="Daily candlestick chart for XAU/USD; 3 bars' in html_text
    assert "candle-wick is-up" in html_text
    assert "candle-body is-up" in html_text
    assert "2026-12-17" in html_text
    assert "2026-12-21" in html_text
    assert "3 daily bars" in html_text
    assert "Twelve Data /time_series" in html_text
    assert "Cached daily OHLC chart context only" in html_text
    assert '<canvas class="ohlc-canvas" aria-hidden="true"></canvas>' in html_text
    assert '<div class="chart-tip" aria-hidden="true" hidden></div>' in html_text
    assert "drag to pan across all cached bars" in html_text
    assert "arrow keys pan" in html_text
    assert "<form" not in html_text
    embedded = _embedded_ohlc(html_text)
    assert [bar["datetime"] for bar in embedded] == [
        "2026-12-17",
        "2026-12-18",
        "2026-12-21",
    ]
    assert embedded[0] == {
        "datetime": "2026-12-17",
        "open": 3600.0,
        "high": 3615.0,
        "low": 3590.0,
        "close": 3605.0,
        "volume": 100.0,
    }

    hostile = replace(
        data.ohlc,
        warnings=("<script>alert(1)</script>",),
    )
    hostile_html = render_dashboard(_dashboard(ohlc_loader=lambda: hostile))
    assert "<script>alert" not in hostile_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in hostile_html


def test_dashboard_ohlc_limits_chart_to_latest_60_bars(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JARVIS_OHLC_CACHE_DIR", str(tmp_path / "cache"))
    start = datetime(2026, 9, 1, tzinfo=timezone.utc)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(days=index)).date().isoformat(),
            open=3600.0 + index,
            high=3610.0 + index,
            low=3590.0 + index,
            close=3605.0 + index,
            volume=10.0,
        )
        for index in range(75)
    )
    context = build_ohlc_context(_series(bars), fetched_at=NOW)
    data = _dashboard(ohlc_loader=lambda: context)
    html_text = render_dashboard(data)
    assert "75 daily bars" in html_text
    assert "Chart shows the latest 60 of 75 daily bars" in html_text
    assert "drag to pan across all cached bars" in html_text
    assert html_text.count('class="candle-body') == 60
    assert html_text.count('class="candle-wick') == 60
    embedded = _embedded_ohlc(html_text)
    assert len(embedded) == 75
    assert embedded[0]["datetime"] == "2026-09-01"
    assert embedded[-1]["datetime"] == "2026-11-14"


def test_dashboard_ohlc_embedded_payload_respects_500_bar_cap() -> None:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(days=index)).date().isoformat(),
            open=3600.0 + index,
            high=3610.0 + index,
            low=3590.0 + index,
            close=3605.0 + index,
            volume=None if index % 2 else float(index),
        )
        for index in range(MAX_OUTPUTSIZE)
    )
    context = build_ohlc_context(_series(bars), fetched_at=NOW)
    html_text = render_dashboard(_dashboard(ohlc_loader=lambda: context))
    embedded = _embedded_ohlc(html_text)
    assert len(embedded) == MAX_OUTPUTSIZE
    assert embedded[0]["datetime"] == "2025-01-01"
    assert embedded[-1]["datetime"] == "2026-05-15"
    assert embedded[0]["volume"] == 0.0
    assert embedded[1]["volume"] is None
    assert html_text.count('class="candle-body') == 60


def test_ohlc_chart_escapes_embedded_bar_data() -> None:
    from jarvis_ext.ui.render import _ohlc_chart

    hostile = replace(
        _bar(21),
        datetime='2026-12-21"><script>alert(1)</script>',
    )
    html_text = _ohlc_chart((_bar(17), hostile))
    assert "<script>alert" not in html_text
    assert '"><script>' not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text
    embedded = _embedded_ohlc(html_text)
    assert embedded[-1]["datetime"] == '2026-12-21"><script>alert(1)</script>'


def test_dashboard_assets_define_interactive_ohlc_chart() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.js"
    ).read_text(encoding="utf-8")
    css = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")
    assert "class PriceChart" in script
    assert "class OhlcChart" in script
    assert "data-ohlc-bars" in script
    assert "dataset.ohlcBars" in script
    assert "OHLC chart zoom" in script
    assert "formatOhlcDate" in script
    assert "formatOhlcAxisDate" in script
    assert "OHLC_MONTHS" in script
    assert "compactAxis" in script
    assert "formatOhlcVolume" in script
    assert "OHLC_DEFAULT_VISIBLE = 60" in script
    assert "ArrowLeft" in script
    assert "ArrowRight" in script
    assert "setPointerCapture" in script
    assert "ResizeObserver" in script
    assert "this.tip.textContent" in script
    assert '"/api/ohlc' not in script
    assert ".ohlc-canvas" in css
    assert ".ohlc-frame.is-interactive .ohlc-canvas" in css
    assert ".ohlc-frame.is-dragging .ohlc-canvas" in css


def test_dashboard_ohlc_disabled_missing_stale_and_corrupt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "ohlc-cache"
    monkeypatch.setenv("JARVIS_OHLC_CACHE_DIR", str(cache_dir))
    missing = _dashboard()
    assert missing.ohlc is None
    assert not cache_dir.exists()
    missing_html = render_dashboard(missing)
    assert "No cached daily OHLC" in missing_html
    assert "jarvis ohlc --refresh --save" in missing_html
    assert "data-ohlc-bars" not in missing_html

    save_ohlc_context(_context((_bar(17), _bar(18))), cache_dir / "ohlc_daily.json")
    stale = _dashboard(
        now=lambda: datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
    )
    assert stale.ohlc is not None
    assert stale.ohlc.state is DataState.STALE
    stale_html = render_dashboard(stale)
    assert "OHLC staleness" in stale_html

    disabled_path = _config(tmp_path, "[ohlc]\nenabled = false\n")
    disabled = _dashboard(config_path=disabled_path)
    assert disabled.ohlc is None

    (cache_dir / "ohlc_daily.json").write_text("{bad", encoding="utf-8")
    corrupt = _dashboard()
    assert corrupt.ohlc is None
    assert any("Daily OHLC is unavailable" in item for item in corrupt.warnings)
    corrupt_html = render_dashboard(corrupt)
    assert "Daily OHLC is unavailable" in corrupt_html

    error = _dashboard(
        ohlc_loader=lambda: error_ohlc_context("upstream failed", fetched_at=NOW)
    )
    error_html = render_dashboard(error)
    assert "No numeric values are shown" in error_html
    assert "upstream failed" in error_html
    assert "data-ohlc-bars" not in error_html
    assert 'class="ohlc-chart"' not in error_html


def test_dashboard_ohlc_config_error_degrades_to_warning(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "ohlc-cache"
    monkeypatch.setenv("JARVIS_OHLC_CACHE_DIR", str(cache_dir))
    save_ohlc_context(_context(), cache_dir / "ohlc_daily.json")
    bad_config = _config(
        tmp_path,
        "[ohlc]\n"
        "outputsize = 0\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    data = _dashboard(config_path=bad_config)
    assert data.ohlc is None
    assert any("OHLC configuration" in item for item in data.warnings)
    assert any("outputsize" in item for item in data.warnings)
    html_text = render_dashboard(data)
    assert "No cached daily OHLC" in html_text


def test_cli_ohlc_text_refresh_and_provider_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.data as data_package

    config = _config(tmp_path, "[ohlc]\nenabled = true\n")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    provider = FakeProvider(_recent_series())
    monkeypatch.setattr(data_package, "get_price_provider", lambda: provider)
    code = main(["ohlc", "--refresh"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Daily OHLC (cached context)" in captured.out
    assert "state ok" in captured.out
    assert provider.closed is True
    assert "saved_path" not in captured.out

    def failing_close() -> None:
        raise RuntimeError("close secret super-secret-key-123456")

    monkeypatch.setenv("TWELVE_DATA_API_KEY", "super-secret-key-123456")
    provider2 = FakeProvider(_recent_series())
    provider2.close = failing_close  # type: ignore[method-assign]
    monkeypatch.setattr(data_package, "get_price_provider", lambda: provider2)
    code = main(["ohlc", "--refresh"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Daily OHLC (cached context)" in captured.out
    assert "super-secret-key-123456" not in captured.err
    assert "[REDACTED]" in captured.err
    assert "provider close failed" in captured.err

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.cme import (
    CME_CACHE_VERSION,
    CME_DEFAULT_BASE_URL,
    CME_DEFAULT_MAX_RESPONSE_BYTES,
    CME_DEFAULT_STALE_AFTER_DAYS,
    CME_DEFAULT_TIMEOUT_SECONDS,
    CME_DELAY_NOTE,
    CME_SCOPE_CAVEAT,
    CME_SOURCE,
    MISSING_CME_WARNING,
    CmeCacheError,
    CmeCacheRecord,
    CmeConfig,
    CmeContext,
    CmeProviderError,
    LocalCmeProvider,
    apply_cme_staleness,
    build_cme_context,
    default_cme_cache_path,
    error_cme_context,
    load_cme_config,
    load_cme_context,
    refresh_cme_context,
    render_cme_text,
    save_cme_context,
    validate_cme_base_url,
)
from jarvis_ext.intel.types import DataState
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.render import render_dashboard

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _isolate_local_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv(
        "JARVIS_INTEL_CACHE_DIR", str(tmp_path / "intel-cache")
    )


def _gold_payload() -> dict[str, Any]:
    def symbol(name: str, last: float) -> dict[str, Any]:
        return {
            "product": "Gold Futures" if name == "GC" else "Micro Gold Futures",
            "quote": {
                "quoteCode": f"{name}F1",
                "last": last,
                "change": 1.25,
                "prior_settle": last - 1.25,
                "volume": 1234,
                "updated": "12/30/2026 08:15:00 CT",
            },
            "settlement_trade_date": "12/29/2026",
            "term_structure": [
                {
                    "month": "FEB 27",
                    "settle": last + 2.0,
                    "volume": 1000,
                    "open_interest": 5000,
                },
                {
                    "month": "APR 27",
                    "settle": last + 5.0,
                    "volume": 200,
                    "open_interest": 800,
                },
            ],
            "roll_to_next": 3.0,
            "total_future_volume": 1200,
            "total_open_interest": 5800,
            "basis_vs_spot": {"basis": 999.0},
        }

    return {
        "symbols": {
            "GC": symbol("GC", 2050.5),
            "MGC": symbol("MGC", 2051.0),
        },
        "spot_xau_usd": {"price": 2040.0, "source": "third-party"},
    }


def _fedwatch_payload() -> dict[str, Any]:
    return {
        "source": "CME FedWatch",
        "delay_note": "ignored service note",
        "meetings": [
            {
                "meeting": "2027-03-17",
                "as_of": "2026-12-29",
                "current": {"range": "350-375", "probability": 0.6},
                "probabilities": {"350-375": 0.6, "375-400": 0.4},
                "expected_target_rate_pct": 3.68,
                "repricing": {
                    "1d": {
                        "date": "12/28/2026",
                        "expected_target_rate_pct": 3.66,
                        "change_bp": 2.0,
                    },
                    "1w": {
                        "date": "12/22/2026",
                        "expected_target_rate_pct": 3.70,
                        "change_bp": -2.0,
                    },
                },
            },
            {
                "meeting": "2027-01-27",
                "as_of": "2026-12-29",
                "current": {"range": "350-375", "probability": 0.9},
                "probabilities": {"350-375": 0.9, "375-400": 0.1},
                "expected_target_rate_pct": 3.53,
                "repricing": {},
            },
        ],
    }


def _sofr_payload() -> dict[str, Any]:
    return {
        "note": "ignored",
        "SR3": [
            {
                "quote_code": "SR3H7",
                "expiration_month": "MAR 2027",
                "last": 96.3,
                "prior_settle": 96.28,
                "implied_rate_pct": 3.7,
                "volume": 50,
            }
        ],
        "SR1": [
            {
                "quote_code": "SR1H7",
                "expiration_month": "MAR 2027",
                "last": 96.4,
                "prior_settle": 96.41,
                "implied_rate_pct": 3.6,
                "volume": 10,
            }
        ],
        "ZQ": [
            {
                "quote_code": "ZQH7",
                "expiration_month": "MAR 2027",
                "last": 96.5,
                "prior_settle": 96.49,
                "implied_rate_pct": 3.5,
                "volume": 5000,
            }
        ],
    }


class FakeProvider:
    def __init__(
        self,
        responses: dict[str, object] | None = None,
        *,
        errors: dict[str, Exception] | None = None,
    ) -> None:
        self.responses = responses or {
            "/gold": _gold_payload(),
            "/fedwatch": _fedwatch_payload(),
            "/sofr-curve": _sofr_payload(),
        }
        self.errors = errors or {}
        self.calls: list[str] = []

    def get_json(self, path: str) -> object:
        self.calls.append(path)
        if path in self.errors:
            raise self.errors[path]
        return self.responses[path]


def _context() -> CmeContext:
    return refresh_cme_context(FakeProvider(), now=lambda: NOW)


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


def test_cme_config_defaults_custom_and_invalid(tmp_path: Path) -> None:
    assert CME_CACHE_VERSION == 1
    assert CME_DEFAULT_BASE_URL == "http://127.0.0.1:8787"
    assert CME_DEFAULT_TIMEOUT_SECONDS == 10
    assert CME_DEFAULT_MAX_RESPONSE_BYTES == 1_000_000
    assert CME_DEFAULT_STALE_AFTER_DAYS == 1
    assert load_cme_config(CONFIG_PATH) == CmeConfig()
    assert load_cme_config(CONFIG_PATH).to_dict() == {
        "enabled": True,
        "base_url": "http://127.0.0.1:8787",
        "timeout_seconds": 10,
        "max_response_bytes": 1_000_000,
        "stale_after_days": 1,
        "cache_dir": None,
    }
    assert load_cme_config(tmp_path / "missing.toml") == CmeConfig()
    custom = _config(
        tmp_path,
        "[cme]\n"
        "enabled = false\n"
        'base_url = "http://localhost:9000/"\n'
        "timeout_seconds = 5\n"
        "max_response_bytes = 2048\n"
        "stale_after_days = 3\n"
        'cache_dir = "C:/tmp/cme-cache"\n',
    )
    assert load_cme_config(custom) == CmeConfig(
        enabled=False,
        base_url="http://localhost:9000",
        timeout_seconds=5,
        max_response_bytes=2048,
        stale_after_days=3,
        cache_dir="C:/tmp/cme-cache",
    )
    blank = _config(tmp_path, '[cme]\ncache_dir = "  "\n')
    assert load_cme_config(blank).cache_dir is None
    assert CmeConfig(cache_dir="") == CmeConfig()
    unknown = _config(tmp_path, "[cme]\nbad_key = true\n")
    with pytest.raises(ValueError, match="unknown \\[cme\\] key"):
        load_cme_config(unknown)
    with pytest.raises(ValueError, match="timeout_seconds"):
        CmeConfig(timeout_seconds=0)
    with pytest.raises(ValueError, match="max_response_bytes"):
        CmeConfig(max_response_bytes=10)
    with pytest.raises(ValueError, match="stale_after_days"):
        CmeConfig(stale_after_days=31)
    with pytest.raises(ValueError, match="enabled"):
        CmeConfig(enabled=1)  # type: ignore[arg-type]


def test_cme_base_url_and_provider_validation() -> None:
    assert validate_cme_base_url("http://127.0.0.1:8787/") == (
        "http://127.0.0.1:8787"
    )
    assert validate_cme_base_url("HTTP://LOCALHOST:8787") == (
        "http://localhost:8787"
    )
    assert validate_cme_base_url("http://[::1]:8787") == "http://[::1]:8787"
    bad_urls = (
        "",
        "https://127.0.0.1:8787",
        "http://example.com:8787",
        "http://127.0.0.2:8787",
        "http://user:pass@127.0.0.1:8787",
        "http://127.0.0.1:8787/api",
        "http://127.0.0.1:8787?x=1",
        "http://127.0.0.1:8787#frag",
        "http://127.0.0.1:0",
        "http://127.0.0.1:99999",
        "not a url",
    )
    for value in bad_urls:
        with pytest.raises(ValueError, match="base_url"):
            validate_cme_base_url(value)
    with pytest.raises(ValueError, match="timeout_seconds"):
        LocalCmeProvider(timeout_seconds=0)
    with pytest.raises(ValueError, match="max_response_bytes"):
        LocalCmeProvider(max_response_bytes=100)
    provider = LocalCmeProvider()
    with pytest.raises(CmeProviderError, match="unsupported"):
        provider.get_json("/reference")
    with pytest.raises(CmeProviderError, match="unsupported"):
        provider.get_json("http://example.com/gold")


@dataclass
class _CmeServer:
    url: str
    responses: dict[str, tuple[int, bytes, dict[str, str]]]
    delay: dict[str, float]
    drip: dict[str, tuple[bytes, float]]


@pytest.fixture
def cme_server() -> Iterator[_CmeServer]:
    responses: dict[str, tuple[int, bytes, dict[str, str]]] = {
        "/gold": (
            200,
            json.dumps(_gold_payload()).encode("utf-8"),
            {"Content-Type": "application/json"},
        ),
        "/fedwatch": (
            200,
            json.dumps(_fedwatch_payload()).encode("utf-8"),
            {"Content-Type": "application/json"},
        ),
        "/sofr-curve": (
            500,
            b'{"error":"secret-body-content"}',
            {"Content-Type": "application/json"},
        ),
        "/bad-json": (200, b"{bad", {"Content-Type": "application/json"}),
        "/redirect": (
            302,
            b"",
            {"Location": "http://example.com/gold"},
        ),
        "/large": (200, b"x" * 5000, {}),
    }
    delay: dict[str, float] = {}
    drip: dict[str, tuple[bytes, float]] = {}

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
            time.sleep(delay.get(self.path, 0))
            if self.path in drip:
                body, interval = drip[self.path]
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    for index in range(len(body)):
                        self.wfile.write(body[index : index + 1])
                        self.wfile.flush()
                        if index + 1 < len(body):
                            time.sleep(interval)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            status, body, headers = responses.get(
                self.path, (404, b"{}", {})
            )
            try:
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield _CmeServer(
            url=f"http://127.0.0.1:{server.server_address[1]}",
            responses=responses,
            delay=delay,
            drip=drip,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_local_cme_provider_loopback_transport_errors_and_guards(
    cme_server: _CmeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    provider = LocalCmeProvider(cme_server.url)
    assert provider.get_json("/gold")["symbols"]["GC"]["product"]
    with pytest.raises(CmeProviderError) as excinfo:
        provider.get_json("/sofr-curve")
    assert "HTTP 500" in str(excinfo.value)
    assert "secret-body-content" not in str(excinfo.value)

    small = LocalCmeProvider(cme_server.url, max_response_bytes=1024)
    with pytest.raises(CmeProviderError, match="exceeded 1024 bytes"):
        small.get_json("/gold")

    cme_server.responses["/gold"] = (
        200,
        b"{bad",
        {"Content-Type": "application/json"},
    )
    with pytest.raises(CmeProviderError, match="invalid JSON"):
        provider.get_json("/gold")
    cme_server.responses["/gold"] = (
        200,
        b'{"ok": true}',
        {"Content-Type": "application/json"},
    )
    assert provider.get_json("/gold") == {"ok": True}
    cme_server.responses["/gold"] = (
        302,
        b"",
        {"Location": "http://example.com/gold"},
    )
    with pytest.raises(CmeProviderError) as excinfo:
        provider.get_json("/gold")
    assert "HTTP 302" in str(excinfo.value)

    cme_server.responses["/gold"] = (
        200,
        b'{"ok": true}',
        {"Content-Type": "application/json"},
    )
    cme_server.delay["/sofr-curve"] = 1.2
    slow = LocalCmeProvider(cme_server.url, timeout_seconds=1)
    cme_server.responses["/sofr-curve"] = (
        200,
        json.dumps(_sofr_payload()).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    with pytest.raises(CmeProviderError, match="request failed"):
        slow.get_json("/sofr-curve")

    cme_server.delay.clear()
    cme_server.drip["/gold"] = (b'{"ok": true, "x": 0}', 0.1)
    started = time.monotonic()
    with pytest.raises(CmeProviderError, match="request failed"):
        slow.get_json("/gold")
    assert time.monotonic() - started < 1.5


def test_cme_cache_paths_and_read_only_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "cme-cache"
    monkeypatch.setenv("JARVIS_CME_CACHE_DIR", str(cache_dir))
    expected = cache_dir.resolve() / "cme_context.json"
    assert default_cme_cache_path() == expected
    assert default_cme_cache_path(tmp_path / "other") == (
        (tmp_path / "other").resolve() / "cme_context.json"
    )
    assert load_cme_context(expected) is None
    assert not expected.exists()
    assert not cache_dir.exists()
    with pytest.raises(CmeCacheError, match="must not be empty"):
        default_cme_cache_path("  ")
    with pytest.raises(CmeCacheError, match="inside the repository"):
        default_cme_cache_path(Path(__file__).parent / "forbidden-cme")


def test_refresh_parses_sections_bounds_and_partial_failures() -> None:
    provider = FakeProvider()
    context = refresh_cme_context(provider, now=lambda: NOW)
    assert provider.calls == ["/gold", "/fedwatch", "/sofr-curve"]
    assert context.state is DataState.OK
    assert context.warnings == ()
    assert context.fetched_at == NOW.isoformat(timespec="seconds")
    assert context.section_states == {
        "gold": "ok",
        "fedwatch": "ok",
        "sofr_curve": "ok",
    }
    assert [item.symbol for item in context.gold.symbols] == ["GC", "MGC"]
    assert context.gold.symbols[0].quote.quote_code == "GCF1"
    assert context.gold.symbols[0].settlement_trade_date == "2026-12-29"
    assert context.gold.symbols[0].term_structure[0].settle == 2052.5
    assert "spot_xau_usd" not in context.gold.to_dict()
    assert "basis_vs_spot" not in context.gold.to_dict()["symbols"][0]
    assert [item.meeting for item in context.fedwatch.meetings] == [
        "2027-01-27",
        "2027-03-17",
    ]
    march = context.fedwatch.meetings[1]
    assert [item.window for item in march.repricing] == ["1d", "1w"]
    assert march.repricing[0].date == "2026-12-28"
    assert context.sofr_curve.symbols[0].contracts[0].quote_code == "SR3H7"

    partial = refresh_cme_context(
        FakeProvider(
            errors={
                "/fedwatch": RuntimeError(
                    "upstream failed key=abc123456 super-secret-key-123456"
                )
            }
        ),
        now=lambda: NOW,
    )
    assert partial.state is DataState.OK
    assert partial.gold is not None
    assert partial.fedwatch is None
    assert partial.sofr_curve is not None
    assert any("FedWatch section unavailable" in item for item in partial.warnings)
    assert "abc123456" not in partial.warnings[0]
    assert partial.section_states["fedwatch"] == "error"

    all_failed = refresh_cme_context(
        FakeProvider(
            errors={
                "/gold": CmeProviderError("gold down"),
                "/fedwatch": CmeProviderError("fed down"),
                "/sofr-curve": CmeProviderError("curve down"),
            }
        ),
        now=lambda: NOW,
    )
    assert all_failed.state is DataState.ERROR
    assert all_failed.gold is None
    assert all_failed.fedwatch is None
    assert all_failed.sofr_curve is None
    assert all_failed.warnings
    assert "No numeric values" in render_cme_text(all_failed)


def test_parsing_rejects_malformed_and_bounds_large_payloads() -> None:
    gold = _gold_payload()
    gold["symbols"]["GC"]["term_structure"] = [
        {
            "month": f"M{index}",
            "settle": 2000.0 + index,
            "volume": 1,
            "open_interest": 2,
        }
        for index in range(20)
    ]
    parsed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": gold,
                "/fedwatch": _fedwatch_payload(),
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert len(parsed.gold.symbols[0].term_structure) == 12

    live_shaped_gold = _gold_payload()
    live_shaped_gold["symbols"]["GC"]["quote"].update(
        {"priorSettle": "-", "prior_settle": None}
    )
    live_gold = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": live_shaped_gold,
                "/fedwatch": _fedwatch_payload(),
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert live_gold.gold is not None
    assert live_gold.gold.symbols[0].quote is not None
    assert live_gold.gold.symbols[0].quote.prior_settle is None

    padded_probabilities = _fedwatch_payload()
    padded_probabilities["meetings"][0]["probabilities"] = {
        f"{rate}-{rate + 25}": (0.6 if rate == 350 else 0.4 if rate == 375 else 0.0)
        for rate in range(25, 650, 25)
    }
    padded_fed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": _gold_payload(),
                "/fedwatch": padded_probabilities,
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert padded_fed.fedwatch is not None
    padded_meeting = padded_fed.fedwatch.meetings[0]
    assert [item.rate_range for item in padded_meeting.probabilities] == [
        "350-375",
        "375-400",
    ]

    bad_probabilities = _fedwatch_payload()
    bad_probabilities["meetings"][0]["probabilities"] = {
        "350-375": 0.5,
        "375-400": 0.1,
    }
    fed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": _gold_payload(),
                "/fedwatch": bad_probabilities,
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert fed.fedwatch is None
    assert any("FedWatch section unavailable" in item for item in fed.warnings)

    bad_gold = _gold_payload()
    bad_gold["symbols"]["GC"]["quote"]["last"] = float("nan")
    gold_failed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": bad_gold,
                "/fedwatch": _fedwatch_payload(),
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert gold_failed.gold is None
    assert any("Gold section unavailable" in item for item in gold_failed.warnings)

    empty_sofr = _sofr_payload()
    empty_sofr["SR3"] = []
    empty_sofr["SR1"] = []
    empty_sofr["ZQ"] = []
    sofr_failed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": _gold_payload(),
                "/fedwatch": _fedwatch_payload(),
                "/sofr-curve": empty_sofr,
            }
        ),
        now=lambda: NOW,
    )
    assert sofr_failed.sofr_curve is None
    assert any("SOFR curve section unavailable" in item for item in sofr_failed.warnings)

    bad_gold_date = _gold_payload()
    bad_gold_date["symbols"]["GC"]["settlement_trade_date"] = "2026-13-40"
    date_failed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": bad_gold_date,
                "/fedwatch": _fedwatch_payload(),
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert date_failed.gold is None
    assert any("Gold section unavailable" in item for item in date_failed.warnings)

    def meeting_row(index: int) -> dict[str, Any]:
        meeting_date = (
            datetime(2027, 1, 27, tzinfo=timezone.utc)
            + timedelta(days=30 * index)
        ).date().isoformat()
        return {
            "meeting": meeting_date,
            "as_of": "2026-12-29",
            "current": {"range": "350-375", "probability": 1.0},
            "probabilities": {"350-375": 1.0},
            "repricing": {},
        }

    selected_payload = _fedwatch_payload()
    selected_payload["meetings"] = [
        {
            "meeting": "2026-11-18",
            "as_of": "2026-11-18",
            "current": {"range": "350-375", "probability": 1.0},
            "probabilities": {},
        },
        {"meeting": "not-a-date"},
        {
            "meeting": (
                datetime(2027, 1, 27, tzinfo=timezone.utc)
                + timedelta(days=30 * 9)
            ).date().isoformat(),
            "as_of": "2026-12-29",
            "current": {"range": "350-375", "probability": 1.0},
            "probabilities": {"350-375": 0.5},
        },
        *[meeting_row(index) for index in reversed(range(8))],
    ]
    selected = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": _gold_payload(),
                "/fedwatch": selected_payload,
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert selected.fedwatch is not None
    assert len(selected.fedwatch.meetings) == 8
    assert selected.fedwatch.meetings[0].meeting == "2027-01-27"
    assert selected.fedwatch.meetings[-1].meeting == (
        datetime(2027, 1, 27, tzinfo=timezone.utc)
        + timedelta(days=30 * 7)
    ).date().isoformat()
    assert all(item >= "2027-01-27" for item in (
        meeting.meeting for meeting in selected.fedwatch.meetings
    ))
    assert selected.warnings == ()

    past_only = _fedwatch_payload()
    past_only["meetings"] = past_only["meetings"][:1]
    past_only["meetings"][0]["meeting"] = "2026-12-29"
    past_failed = refresh_cme_context(
        FakeProvider(
            responses={
                "/gold": _gold_payload(),
                "/fedwatch": past_only,
                "/sofr-curve": _sofr_payload(),
            }
        ),
        now=lambda: NOW,
    )
    assert past_failed.fedwatch is None
    assert any("FedWatch section unavailable" in item for item in past_failed.warnings)


def test_cme_context_round_trip_cache_and_atomic_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    context = _context()
    payload = context.to_dict()
    assert payload["source"] == CME_SOURCE
    assert payload["section_states"]["gold"] == "ok"
    assert CmeContext.from_dict(payload).to_dict() == payload
    path = tmp_path / "cme_context.json"
    assert save_cme_context(context, path) == path
    loaded = load_cme_context(path)
    assert loaded is not None
    assert loaded.gold == context.gold
    assert loaded.fedwatch == context.fedwatch
    assert loaded.sofr_curve == context.sofr_curve
    assert loaded.saved_at is not None
    wire = json.loads(path.read_text(encoding="utf-8"))
    assert wire["version"] == CME_CACHE_VERSION
    assert wire["context"]["saved_at"] == wire["saved_at"]
    assert "\n" in path.read_text(encoding="utf-8")

    error = error_cme_context("upstream failed", fetched_at=NOW)
    with pytest.raises(CmeCacheError, match="refusing to cache"):
        save_cme_context(error, tmp_path / "error.json")
    with pytest.raises(CmeCacheError, match="inside the repository"):
        save_cme_context(context, Path(__file__).with_name("forbidden.json"))

    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(CmeCacheError, match="could not be read"):
        load_cme_context(path)
    path.write_text(
        '{"version": 999, "saved_at": "2026-12-22", "context": {}}'
    )
    with pytest.raises(CmeCacheError, match="invalid"):
        load_cme_context(path)
    save_cme_context(context, path)
    tampered = json.loads(path.read_text(encoding="utf-8"))
    tampered["context"]["saved_at"] = "2026-12-31T00:00:00+00:00"
    path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(CmeCacheError, match="saved_at"):
        load_cme_context(path)
    save_cme_context(context, path)
    missing_section = json.loads(path.read_text(encoding="utf-8"))
    del missing_section["context"]["gold"]
    path.write_text(json.dumps(missing_section), encoding="utf-8")
    with pytest.raises(CmeCacheError, match="missing gold"):
        load_cme_context(path)

    save_cme_context(context, path)
    before = path.read_text(encoding="utf-8")
    replacement = refresh_cme_context(FakeProvider(), now=lambda: NOW)
    replacement = replace(
        replacement,
        gold=replacement.gold,
        fedwatch=None,
    )

    def fail_replace(source: object, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("jarvis_ext.cme.cache.os.replace", fail_replace)
    with pytest.raises(CmeCacheError, match="could not be written"):
        save_cme_context(replacement, path)
    assert path.read_text(encoding="utf-8") == before
    assert not list(tmp_path.glob("*.tmp"))


def test_cme_context_invariants_and_staleness() -> None:
    context = _context()
    fresh = apply_cme_staleness(context, now=NOW, stale_after_days=1)
    assert fresh.state is DataState.OK
    boundary = apply_cme_staleness(
        context,
        now=NOW + timedelta(days=1),
        stale_after_days=1,
    )
    assert boundary.state is DataState.OK
    over_boundary = apply_cme_staleness(
        context,
        now=NOW + timedelta(days=1, seconds=1),
        stale_after_days=1,
    )
    assert over_boundary.state is DataState.STALE
    stale = apply_cme_staleness(
        context,
        now=NOW + timedelta(days=2),
        stale_after_days=1,
    )
    assert stale.state is DataState.STALE
    assert any("CME staleness" in item for item in stale.warnings)
    with_base = replace(context, warnings=("keep me",))
    stale_base = apply_cme_staleness(
        with_base,
        now=NOW + timedelta(days=2),
        stale_after_days=1,
    )
    assert stale_base.warnings[0] == "keep me"
    refreshed = apply_cme_staleness(stale_base, now=NOW, stale_after_days=1)
    assert refreshed.state is DataState.OK
    assert refreshed.warnings == ("keep me",)
    error = error_cme_context("boom", fetched_at=NOW)
    assert error.state is DataState.ERROR
    assert error.section_states == {
        "gold": "error",
        "fedwatch": "error",
        "sofr_curve": "error",
    }
    assert apply_cme_staleness(error, now=NOW) == error
    with pytest.raises(ValueError, match="stale_after_days"):
        apply_cme_staleness(context, now=NOW, stale_after_days=0)
    with pytest.raises(ValueError, match="CmeContext"):
        apply_cme_staleness("bad", now=NOW)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="omit sections"):
        CmeContext(
            source=CME_SOURCE,
            source_url="https://www.cmegroup.com",
            fetched_at=NOW.isoformat(),
            state=DataState.ERROR,
            gold=context.gold,
            warnings=("failed",),
        )
    with pytest.raises(ValueError, match="requires a warning"):
        CmeContext(
            source=CME_SOURCE,
            source_url="https://www.cmegroup.com",
            fetched_at=NOW.isoformat(),
            state=DataState.ERROR,
            warnings=(),
        )
    with pytest.raises(ValueError, match="requires a warning"):
        build_cme_context(
            gold=None,
            fedwatch=None,
            sofr_curve=None,
            fetched_at=NOW,
        )
    with pytest.raises(ValueError, match="unsupported CME cache version"):
        CmeCacheRecord(
            version=2,
            saved_at=NOW.isoformat(),
            context=context,
        )


def test_render_cme_text_ok_partial_error_and_missing() -> None:
    text = render_cme_text(_context())
    assert "CME market context (cached, manual)" in text
    assert "State: ok" in text
    assert "Sections: gold=ok | fedwatch=ok | sofr_curve=ok" in text
    assert "GCF1" in text
    assert "2027-03-17" in text
    assert "SR3H7" in text
    assert "Source: CME Group delayed web data via local CME service" in text
    assert CME_DELAY_NOTE in text
    assert CME_SCOPE_CAVEAT in text
    partial = refresh_cme_context(
        FakeProvider(errors={"/gold": CmeProviderError("down")}),
        now=lambda: NOW,
    )
    partial_text = render_cme_text(partial)
    assert "Sections: gold=unavailable | fedwatch=ok | sofr_curve=ok" in partial_text
    assert "Gold section unavailable" in partial_text
    error_text = render_cme_text(error_cme_context("boom", fetched_at=NOW))
    assert "State: error" in error_text
    assert "No numeric values are shown" in error_text
    assert "boom" in error_text
    missing_text = render_cme_text(None)
    assert "State: missing" in missing_text
    assert MISSING_CME_WARNING in missing_text


def test_cli_cme_refresh_save_read_and_refresh_without_save(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.cme as cme_package

    created: list[FakeLocalProvider] = []

    class FakeLocalProvider:
        def __init__(
            self,
            base_url: str,
            *,
            timeout_seconds: int = 10,
            max_response_bytes: int = 1_000_000,
        ) -> None:
            self.base_url = base_url
            self.timeout_seconds = timeout_seconds
            self.max_response_bytes = max_response_bytes
            self.provider = FakeProvider()
            created.append(self)

        def get_json(self, path: str) -> object:
            return self.provider.get_json(path)

    monkeypatch.setattr(cme_package, "LocalCmeProvider", FakeLocalProvider)
    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[cme]\n"
        "enabled = true\n"
        'base_url = "http://127.0.0.1:8787"\n'
        "timeout_seconds = 5\n"
        "max_response_bytes = 2048\n"
        "stale_after_days = 1\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))

    code = main(["cme", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["state"] == "ok"
    assert payload["section_states"]["gold"] == "ok"
    assert payload["gold"]["symbols"][0]["symbol"] == "GC"
    assert "saved_path" not in payload
    assert "saved CME market context" in captured.err
    assert created[0].timeout_seconds == 5
    assert created[0].max_response_bytes == 2048
    assert load_cme_context(cache_dir / "cme_context.json") is not None

    code = main(["cme"])
    captured = capsys.readouterr()
    assert code == 0
    assert "CME market context (cached, manual)" in captured.out
    assert "State: ok" in captured.out
    assert len(created) == 1

    path = cache_dir / "cme_context.json"
    before = path.read_text(encoding="utf-8")
    code = main(["cme", "--refresh", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 0
    assert json.loads(captured.out)["state"] == "ok"
    assert path.read_text(encoding="utf-8") == before
    assert len(created) == 2


def test_cli_cme_failed_refresh_preserves_cache_and_redacts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.cme as cme_package

    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[cme]\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    path = cache_dir / "cme_context.json"
    save_cme_context(_context(), path)
    before = path.read_text(encoding="utf-8")
    monkeypatch.setenv("TWELVE_DATA_API_KEY", "super-secret-key-123456")

    class FailingProvider:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def get_json(self, path: str) -> object:
            raise RuntimeError(
                "auth failed super-secret-key-123456 body key=body-secret"
            )

    monkeypatch.setattr(cme_package, "LocalCmeProvider", FailingProvider)
    code = main(["cme", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert "super-secret-key-123456" not in captured.err
    assert "body-secret" not in captured.err
    assert "[REDACTED]" in captured.err
    assert path.read_text(encoding="utf-8") == before


def test_cli_cme_rejects_missing_corrupt_disabled_and_bad_usage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cache_dir = tmp_path / "cache"
    config = _config(
        tmp_path,
        "[cme]\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n',
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    path = cache_dir / "cme_context.json"

    code = main(["cme"])
    captured = capsys.readouterr()
    assert code == 1
    assert MISSING_CME_WARNING in captured.err
    assert not path.exists()

    code = main(["cme", "--save"])
    captured = capsys.readouterr()
    assert code == 1
    assert "--save requires --refresh" in captured.err

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{bad", encoding="utf-8")
    code = main(["cme"])
    captured = capsys.readouterr()
    assert code == 1
    assert "could not be read" in captured.err
    assert "Traceback" not in captured.err

    disabled = _config(tmp_path, "[cme]\nenabled = false\n")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(disabled))
    code = main(["cme", "--refresh"])
    captured = capsys.readouterr()
    assert code == 1
    assert "disabled" in captured.err

    bad = _config(
        tmp_path,
        "[cme]\nbase_url = \"http://example.com:8787\"\n",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(bad))
    code = main(["cme", "--refresh"])
    captured = capsys.readouterr()
    assert code == 1
    assert "loopback" in captured.err


def test_dashboard_loads_cme_cache_read_only_and_escapes() -> None:
    path = default_cme_cache_path()
    save_cme_context(_context(), path)
    data = _dashboard()
    assert data.cme is not None
    assert data.cme.state is DataState.OK
    payload = data.to_dict()
    assert payload["cme"]["section_states"]["gold"] == "ok"
    assert payload["cme"]["gold"]["symbols"][0]["quote"]["quote_code"] == "GCF1"
    assert "cme" not in (payload["latest_payload"] or {})
    assert not any("CME" in item for item in data.warnings)
    html = render_dashboard(data)
    assert "CME market context" in html
    assert "Gold futures" in html
    assert "FedWatch single-meeting odds" in html
    assert "SOFR implied curve" in html
    assert "GCF1" in html
    assert "2027-03-17" in html
    assert "SR3H7" in html
    assert CME_SCOPE_CAVEAT in html
    assert "jarvis cme --refresh --save" not in html

    hostile_context = replace(
        data.cme,
        warnings=("<script>alert(1)</script>",),
    )
    hostile_html = render_dashboard(
        _dashboard(cme_loader=lambda: hostile_context)
    )
    assert "<script>alert" not in hostile_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in hostile_html


def test_dashboard_cme_disabled_missing_stale_corrupt_and_partial(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "test-cme-cache"
    monkeypatch.setenv("JARVIS_CME_CACHE_DIR", str(cache_dir))
    missing = _dashboard()
    assert missing.cme is None
    assert not cache_dir.exists()
    missing_html = render_dashboard(missing)
    assert "No cached CME market context" in missing_html
    assert "jarvis cme --refresh --save" in missing_html

    save_cme_context(_context(), cache_dir / "cme_context.json")
    stale = _dashboard(now=lambda: NOW + timedelta(days=2))
    assert stale.cme is not None
    assert stale.cme.state is DataState.STALE
    stale_html = render_dashboard(stale)
    assert "CME staleness" in stale_html

    disabled_path = _config(tmp_path, "[cme]\nenabled = false\n")
    disabled = _dashboard(config_path=disabled_path)
    assert disabled.cme is None

    bad_config = _config(
        tmp_path,
        "[cme]\nmax_response_bytes = 10\n",
    )
    bad = _dashboard(config_path=bad_config)
    assert bad.cme is None
    assert any("CME configuration" in item for item in bad.warnings)

    partial = refresh_cme_context(
        FakeProvider(errors={"/fedwatch": CmeProviderError("fed down")}),
        now=lambda: NOW,
    )
    partial_data = _dashboard(cme_loader=lambda: partial)
    partial_html = render_dashboard(partial_data)
    assert "FedWatch section: " in partial_html
    assert "unavailable" in partial_html
    assert "fed down" in partial_html
    assert "Gold futures" in partial_html

    (cache_dir / "cme_context.json").write_text("{bad", encoding="utf-8")
    corrupt = _dashboard()
    assert corrupt.cme is None
    assert any("CME market context is unavailable" in item for item in corrupt.warnings)
    corrupt_html = render_dashboard(corrupt)
    assert "CME market context is unavailable" in corrupt_html

"""Command-line entry point for the JARVIS extension."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

import jarvis_ext  # noqa: F401

if TYPE_CHECKING:
    from jarvis_ext.monitor.health import MonitorHealth

_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = _ROOT / "config" / "jarvis.toml"
_SNAPSHOT_AGENTS = (
    "gold",
    "master",
    "technical",
    "usd_rates",
    "events",
    "news",
    "risk",
    "regime",
)


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, TypeError, ValueError):
            continue


def _config_path() -> Path:
    override = os.environ.get("JARVIS_CONFIG_PATH")
    return Path(override).expanduser() if override else _CONFIG_PATH


def _cmd_doctor(args: argparse.Namespace) -> int:
    from openjarvis.core.config import load_config
    from openjarvis.core.registry import AgentRegistry, ToolRegistry
    from openjarvis.engine import get_engine

    from jarvis_ext.data.twelve_data import resolve_api_key

    config = load_config(_config_path())
    print(f"engine.default: {config.engine.default}")
    print(f"engine.llamacpp.host: {config.engine.llamacpp.host}")
    print(f"intelligence.default_model: {config.intelligence.default_model}")
    key_state = "set" if resolve_api_key() else "missing"
    print(f"twelve_data_key: {key_state}")
    for name in (
        "market_price",
        "macro",
        "economic_calendar",
        "news",
        "technical_analysis",
        "gold_snapshot",
    ):
        state = "registered" if ToolRegistry.contains(name) else "missing"
        print(f"tool.{name}: {state}")
    for name in (
        "gold",
        "master",
        "technical",
        "usd_rates",
        "events",
        "news",
        "risk",
        "regime",
    ):
        agent_state = "registered" if AgentRegistry.contains(name) else "missing"
        print(f"agent.{name}: {agent_state}")
    resolved = get_engine(config, "llamacpp")
    if resolved is None:
        print("engine: unavailable")
        return 1
    engine_key, engine = resolved
    try:
        models = engine.list_models()
    except Exception as exc:
        print(f"engine: {engine_key} (model listing failed: {exc})")
        return 1
    print(f"engine: {engine_key} healthy")
    print(f"models: {', '.join(models) if models else '(none)'}")
    return 0


def _cmd_price(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_price_provider
    from jarvis_ext.data.price import PriceError, validate_quote, validate_series

    provider = get_price_provider()
    try:
        if args.action == "price":
            payload = {
                "symbol": args.symbol,
                "action": args.action,
                "price": provider.price(args.symbol),
                "source": provider.name,
            }
        elif args.action == "quote":
            payload = asdict(validate_quote(provider.quote(args.symbol)))
            payload["action"] = args.action
        else:
            series = validate_series(
                provider.time_series(
                    args.symbol, interval=args.interval, outputsize=args.outputsize
                )
            )
            payload = asdict(series)
            payload["action"] = args.action
    except (PriceError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 0


def _cmd_macro(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_macro_provider
    from jarvis_ext.data.macro import normalize_macro
    from jarvis_ext.data.price import (
        PriceError,
        validate_macro_quote,
        validate_macro_series,
    )

    provider = get_macro_provider()
    try:
        symbol = normalize_macro(args.symbol)
        if args.action == "quote":
            payload = asdict(validate_macro_quote(provider.quote(symbol)))
        else:
            payload = asdict(
                validate_macro_series(
                    provider.time_series(
                        symbol, range_=args.range, interval=args.interval
                    )
                )
            )
        payload["action"] = args.action
    except (PriceError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 0


def _cmd_calendar(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_calendar_provider
    from jarvis_ext.tools.calendar import EconomicCalendarTool

    provider = get_calendar_provider()
    try:
        tool = EconomicCalendarTool(provider=provider)
        result = tool.execute(
            action=args.action,
            currency=args.currency,
            impact=args.impact,
            hours=args.hours,
            lookback_hours=args.lookback_hours,
        )
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    if not result.success:
        print(f"error: {result.content}", file=sys.stderr)
        return 1
    payload = json.loads(result.content)
    print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 0


def _cmd_news(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_news_provider
    from jarvis_ext.tools.news import NewsTool

    provider = get_news_provider()
    try:
        tool = NewsTool(provider=provider)
        result = tool.execute(
            action=args.action,
            hours=args.hours,
            limit=args.limit,
        )
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    if not result.success:
        print(f"error: {result.content}", file=sys.stderr)
        return 1
    payload = json.loads(result.content)
    print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 0


def _cmd_surprises(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_price_provider, get_release_provider
    from jarvis_ext.data.price import utc_now
    from jarvis_ext.data.releases import ReleaseError
    from jarvis_ext.snapshot import (
        ReactionParameters,
        SnapshotError,
        SurpriseParameters,
        attach_release_reactions,
        build_surprise_context,
        load_reaction_series,
    )

    provider = get_release_provider()
    price_provider = None
    try:
        params = SurpriseParameters(
            lookback_hours=args.lookback_hours,
            max_events=args.limit,
        )
        generated_at = utc_now()
        releases = provider.releases(
            currency="USD",
            impact="high",
            lookback_hours=params.lookback_hours,
            as_of=generated_at,
        )
        context = build_surprise_context(
            releases,
            generated_at=generated_at,
            params=params,
        )
        if args.with_reactions and context.events:
            reaction_params = ReactionParameters()
            price_provider = get_price_provider()
            intraday, reason = load_reaction_series(
                price_provider,
                "XAU/USD",
                reaction_params,
            )
            context = attach_release_reactions(
                context,
                intraday,
                generated_at=generated_at,
                all_releases=releases.events,
                params=reaction_params,
                unavailable_reason=reason,
            )
    except (ReleaseError, SnapshotError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        for item in (provider, price_provider):
            close = getattr(item, "close", None)
            if callable(close):
                close()
    print(
        json.dumps(
            asdict(context), ensure_ascii=True, indent=2, default=str
        )
    )
    return 0


def _cmd_cot(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from jarvis_ext.cot import (
        CotCacheError,
        build_cot_context,
        load_cot_cache,
        render_cot_text,
        save_cot_context,
    )
    from jarvis_ext.data import get_cot_provider
    from jarvis_ext.data.cot import CotError

    if args.cache_only and args.save:
        print("error: --cache-only cannot be combined with --save.", file=sys.stderr)
        return 1

    saved_path = None
    try:
        if args.cache_only:
            record = load_cot_cache()
            if record is None or record.context is None:
                print(
                    "error: no cached COT context; run `jarvis cot --save` first.",
                    file=sys.stderr,
                )
                return 1
            context = record.context
        else:
            provider = get_cot_provider()
            try:
                result = provider.fetch(weeks=args.weeks)
            finally:
                close = getattr(provider, "close", None)
                if callable(close):
                    close()
            context = build_cot_context(
                result,
                as_of=datetime.now(timezone.utc),
                symbol="XAU/USD",
            )
            if args.save:
                saved_path = save_cot_context(context)
                print(f"saved COT context to {saved_path}", file=sys.stderr)
    except (CotCacheError, CotError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        payload = context.to_dict()
        payload["saved_path"] = str(saved_path) if saved_path else None
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_cot_text(context), end="")
    return 0


def _cmd_intel_gold(args: argparse.Namespace) -> int:
    import jarvis_ext.intel.gold as gold_package
    from jarvis_ext.intel.config import load_intel_gold_config
    from jarvis_ext.intel.errors import IntelCacheError, IntelError
    from jarvis_ext.intel.paths import (
        default_cb_reserves_cache_path,
        default_cross_currency_cache_path,
        default_drivers_cache_path,
    )
    from jarvis_ext.intel.store import (
        save_cb_reserves,
        save_cross_currency,
        save_drivers,
    )
    from jarvis_ext.intel.types import DataState
    from jarvis_ext.security.redaction import redact_text

    if args.save and not args.refresh:
        print("error: --save requires --refresh.", file=sys.stderr)
        return 1
    try:
        config = load_intel_gold_config(_config_path())
    except ValueError as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if not config.enabled or not any(
        (config.cb_reserves, config.cross_currency, config.drivers)
    ):
        print(
            "error: [intel.gold] is disabled in configuration.",
            file=sys.stderr,
        )
        return 1
    cb_provider = None
    cross_provider = None
    drivers_provider = None
    saved_cb = None
    saved_cross = None
    saved_drivers = None
    try:
        cb_path = default_cb_reserves_cache_path(config.cache_dir)
        cross_path = default_cross_currency_cache_path(config.cache_dir)
        drivers_path = default_drivers_cache_path(config.cache_dir)
        if args.refresh:
            if config.cb_reserves:
                cb_provider = gold_package.ImfIrfclProvider(
                    timeout_seconds=config.timeout_seconds,
                    max_response_bytes=config.max_response_bytes,
                    stale_after_days=config.stale_after_days,
                )
            if config.cross_currency:
                try:
                    cross_provider = (
                        gold_package.build_cross_currency_provider(
                            timeout_seconds=config.timeout_seconds,
                            max_response_bytes=config.max_response_bytes,
                        )
                    )
                except Exception as exc:
                    print(
                        "warning: cross-currency provider is unavailable: "
                        f"{redact_text(str(exc))}",
                        file=sys.stderr,
                    )
            if config.drivers:
                try:
                    drivers_provider = gold_package.build_drivers_provider()
                except Exception as exc:
                    print(
                        "warning: market drivers provider is unavailable: "
                        f"{redact_text(str(exc))}",
                        file=sys.stderr,
                    )
        service = gold_package.GoldContextService(
            provider=cb_provider,
            cb_reserves_path=cb_path,
            stale_after_days=config.stale_after_days,
            include_cb_reserves=config.cb_reserves,
            cross_currency_provider=cross_provider,
            cross_currency_path=cross_path,
            include_cross_currency=config.cross_currency,
            drivers_provider=drivers_provider,
            drivers_path=drivers_path,
            include_drivers=config.drivers,
        )
        report = service.build(refresh=args.refresh)
    except (IntelCacheError, IntelError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    finally:
        for provider in (cb_provider, cross_provider, drivers_provider):
            if provider is not None:
                close = getattr(provider, "close", None)
                if callable(close):
                    close()
    section = report.cb_reserves
    cb_error: str | None = None
    if config.cb_reserves:
        if section is None:
            cb_error = (
                "no cached central-bank reserves; run "
                "`jarvis intel gold --refresh --save` first."
            )
        elif section.state is DataState.ERROR:
            cb_error = (
                section.warnings[0]
                if section.warnings
                else "IMF IRFCL is unavailable."
            )
    if args.save:
        try:
            if (
                config.cb_reserves
                and section is not None
                and section.state is not DataState.ERROR
            ):
                saved_cb = save_cb_reserves(section, cb_path)
                print(
                    f"saved central-bank reserves to {saved_cb}",
                    file=sys.stderr,
                )
            if config.cross_currency:
                entries = report.cross_currency
                if entries and not any(
                    entry.state is DataState.ERROR for entry in entries
                ):
                    saved_cross = save_cross_currency(entries, cross_path)
                    print(
                        f"saved cross-currency gold context to {saved_cross}",
                        file=sys.stderr,
                    )
                elif entries:
                    print(
                        "warning: cross-currency cache was not saved because "
                        "one or more entries are in error state.",
                        file=sys.stderr,
                    )
            if config.drivers:
                drivers = report.drivers
                if drivers and not any(
                    driver.state is DataState.ERROR for driver in drivers
                ):
                    saved_drivers = save_drivers(drivers, drivers_path)
                    print(
                        f"saved gold market drivers to {saved_drivers}",
                        file=sys.stderr,
                    )
                elif drivers:
                    print(
                        "warning: drivers cache was not saved because one or "
                        "more entries are in error state.",
                        file=sys.stderr,
                    )
        except IntelCacheError as exc:
            print(f"error: {redact_text(str(exc))}", file=sys.stderr)
            return 1
    if cb_error is not None:
        print(f"error: {redact_text(cb_error)}", file=sys.stderr)
        return 1
    if args.format == "json":
        payload = report.to_dict()
        payload["saved_path"] = str(saved_cb) if saved_cb else None
        payload["saved_paths"] = {
            "cb_reserves": str(saved_cb) if saved_cb else None,
            "cross_currency": str(saved_cross) if saved_cross else None,
            "drivers": str(saved_drivers) if saved_drivers else None,
        }
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(gold_package.render_gold_text(report), end="")
    return 0

def _cmd_intel_fed(args: argparse.Namespace) -> int:
    import jarvis_ext.intel.fed as fed_package
    from jarvis_ext.intel.config import load_intel_fed_config
    from jarvis_ext.intel.errors import IntelCacheError, IntelError
    from jarvis_ext.intel.paths import default_fed_market_path_cache_path
    from jarvis_ext.intel.types import DataState
    from jarvis_ext.security.redaction import redact_text

    if args.save and not args.refresh:
        print("error: --save requires --refresh.", file=sys.stderr)
        return 1
    try:
        config = load_intel_fed_config(_config_path())
    except ValueError as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if not config.enabled:
        print(
            "error: [intel.fed] is disabled in configuration.",
            file=sys.stderr,
        )
        return 1
    mpt_provider = None
    effr_provider = None
    saved_path = None
    try:
        path = default_fed_market_path_cache_path(config.cache_dir)
        if args.refresh:
            mpt_provider = fed_package.AtlantaFedMptProvider(
                timeout_seconds=config.timeout_seconds,
                max_response_bytes=config.max_response_bytes,
            )
            effr_provider = fed_package.NyFedEffrProvider(
                timeout_seconds=config.timeout_seconds,
                max_response_bytes=config.max_response_bytes,
            )
        service = fed_package.FedMarketService(
            mpt_provider=mpt_provider,
            effr_provider=effr_provider,
            cache_path=path,
            stale_after_days=config.stale_after_days,
        )
        report = service.build(refresh=args.refresh)
    except (IntelCacheError, IntelError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    finally:
        for provider in (mpt_provider, effr_provider):
            if provider is not None:
                close = getattr(provider, "close", None)
                if callable(close):
                    close()
    section = report.market_path
    if section is None:
        message = (
            report.provenance.warnings[0]
            if report.provenance.warnings
            else fed_package.MISSING_FED_PATH_WARNING
        )
        print(f"error: {redact_text(message)}", file=sys.stderr)
        return 1
    if section.state is DataState.ERROR:
        message = (
            section.warnings[0]
            if section.warnings
            else "Fed market path is unavailable."
        )
        print(f"error: {redact_text(message)}", file=sys.stderr)
        return 1
    if args.save:
        try:
            saved_path = fed_package.save_fed_market_path(section, path)
        except IntelCacheError as exc:
            print(f"error: {redact_text(str(exc))}", file=sys.stderr)
            return 1
        print(
            f"saved Fed market path to {saved_path}",
            file=sys.stderr,
        )
    if args.format == "json":
        payload = report.to_dict()
        payload["saved_path"] = str(saved_path) if saved_path else None
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(fed_package.render_fed_market_text(report), end="")
    return 0


def _cmd_ohlc(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from jarvis_ext.data import get_price_provider
    from jarvis_ext.intel.types import DataState
    from jarvis_ext.ohlc import (
        MISSING_OHLC_WARNING,
        OhlcContext,
        apply_ohlc_staleness,
        default_ohlc_cache_path,
        load_ohlc_config,
        load_ohlc_context,
        refresh_ohlc_context,
        render_ohlc_text,
        save_ohlc_context,
    )
    from jarvis_ext.security.redaction import redact_text

    if args.save and not args.refresh:
        print("error: --save requires --refresh.", file=sys.stderr)
        return 1
    try:
        config = load_ohlc_config(_config_path())
    except ValueError as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if not config.enabled:
        print("error: [ohlc] is disabled in configuration.", file=sys.stderr)
        return 1
    provider = None

    def _current(context: OhlcContext) -> OhlcContext:
        return apply_ohlc_staleness(
            context,
            now=datetime.now(timezone.utc),
            stale_after_days=config.stale_after_days,
        )

    try:
        path = default_ohlc_cache_path(config.cache_dir)
        if args.refresh:
            provider = get_price_provider()
            context = _current(
                refresh_ohlc_context(
                    provider,
                    outputsize=config.outputsize,
                )
            )
        else:
            cached = load_ohlc_context(path, max_bars=config.outputsize)
            if cached is None:
                print(
                    f"error: {redact_text(MISSING_OHLC_WARNING)}",
                    file=sys.stderr,
                )
                return 1
            context = _current(cached)
        if context.state is DataState.ERROR:
            message = (
                context.warnings[0]
                if context.warnings
                else "Daily OHLC is unavailable."
            )
            print(f"error: {redact_text(message)}", file=sys.stderr)
            return 1
        if args.save:
            saved_path = save_ohlc_context(context, path)
            print(
                f"saved daily OHLC context to {saved_path}",
                file=sys.stderr,
            )
    except Exception as exc:
        message = redact_text(str(exc)) or type(exc).__name__
        print(f"error: {message}", file=sys.stderr)
        return 1
    finally:
        if provider is not None:
            try:
                close = getattr(provider, "close", None)
                if callable(close):
                    close()
            except Exception as exc:
                message = redact_text(str(exc)) or type(exc).__name__
                print(
                    f"warning: provider close failed: {message}",
                    file=sys.stderr,
                )
    if args.format == "json":
        print(
            json.dumps(
                context.to_dict(),
                ensure_ascii=True,
                indent=2,
                default=str,
            )
        )
    else:
        print(render_ohlc_text(context), end="")
    return 0


def _cmd_cme(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from jarvis_ext.cme import (
        MISSING_CME_WARNING,
        CmeContext,
        LocalCmeProvider,
        apply_cme_staleness,
        default_cme_cache_path,
        load_cme_config,
        load_cme_context,
        refresh_cme_context,
        render_cme_text,
        save_cme_context,
    )
    from jarvis_ext.intel.types import DataState
    from jarvis_ext.security.redaction import redact_text

    if args.save and not args.refresh:
        print("error: --save requires --refresh.", file=sys.stderr)
        return 1
    try:
        config = load_cme_config(_config_path())
    except ValueError as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if not config.enabled:
        print("error: [cme] is disabled in configuration.", file=sys.stderr)
        return 1

    def _current(context: CmeContext) -> CmeContext:
        return apply_cme_staleness(
            context,
            now=datetime.now(timezone.utc),
            stale_after_days=config.stale_after_days,
        )

    try:
        path = default_cme_cache_path(config.cache_dir)
        if args.refresh:
            provider = LocalCmeProvider(
                config.base_url,
                timeout_seconds=config.timeout_seconds,
                max_response_bytes=config.max_response_bytes,
            )
            context = _current(refresh_cme_context(provider))
        else:
            cached = load_cme_context(path)
            if cached is None:
                print(
                    f"error: {redact_text(MISSING_CME_WARNING)}",
                    file=sys.stderr,
                )
                return 1
            context = _current(cached)
        if context.state is DataState.ERROR:
            message = (
                context.warnings[0]
                if context.warnings
                else "CME market context is unavailable."
            )
            print(f"error: {redact_text(message)}", file=sys.stderr)
            return 1
        if args.save:
            saved_path = save_cme_context(context, path)
            print(
                f"saved CME market context to {saved_path}",
                file=sys.stderr,
            )
    except Exception as exc:
        message = redact_text(str(exc)) or type(exc).__name__
        print(f"error: {message}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                context.to_dict(),
                ensure_ascii=True,
                indent=2,
                default=str,
            )
        )
    else:
        print(render_cme_text(context), end="")
    return 0


def _cmd_ta(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_price_provider
    from jarvis_ext.tools.technical import TechnicalAnalysisTool

    provider = get_price_provider()
    try:
        tool = TechnicalAnalysisTool(provider=provider)
        result = tool.execute(
            action="analyze",
            symbol=args.symbol,
            interval=args.interval,
            outputsize=args.outputsize,
        )
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    if not result.success:
        print(f"error: {result.content}", file=sys.stderr)
        return 1
    payload = json.loads(result.content)
    print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 0


def _cmd_snapshot(args: argparse.Namespace) -> int:
    from jarvis_ext.data.price import PriceError
    from jarvis_ext.snapshot import SnapshotError, render_text
    from jarvis_ext.snapshot.run import build_snapshot
    from jarvis_ext.ta import TAError

    try:
        snapshot = build_snapshot(
            symbol=args.symbol,
            interval=args.interval,
            outputsize=args.outputsize,
        )
    except (PriceError, SnapshotError, TAError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"error: Gold Snapshot failed unexpectedly ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1

    save_failed = False
    if args.save:
        from jarvis_ext.history import (
            HistoryError,
            SnapshotStore,
            default_history_path,
            detect_changes,
            record_from_snapshot,
        )

        try:
            store = SnapshotStore(default_history_path())
            previous = store.latest(
                symbol=snapshot.symbol, interval=snapshot.interval
            )
            saved, created = store.save(record_from_snapshot(snapshot))
            changes = (
                detect_changes(previous, saved)
                if created and previous is not None
                else ()
            )
        except HistoryError as exc:
            print(f"error: {exc}", file=sys.stderr)
            save_failed = True
        else:
            if created:
                print(f"saved snapshot #{saved.id}", file=sys.stderr)
                if previous is not None:
                    print(
                        f"changes since #{previous.id}: {len(changes)}",
                        file=sys.stderr,
                    )
            else:
                print(
                    f"snapshot already saved as #{saved.id}",
                    file=sys.stderr,
                )

    if args.format == "text":
        print(render_text(snapshot), end="")
    else:
        payload = asdict(snapshot)
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    return 1 if save_failed else 0


def _cmd_history(args: argparse.Namespace) -> int:
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        compare_snapshots,
        default_history_path,
        detect_changes,
    )

    if getattr(args, "json", False):
        args.format = "json"
    compare_id = getattr(args, "compare", None)
    if compare_id is not None and compare_id < 1:
        print(
            "error: snapshot id must be a positive integer.",
            file=sys.stderr,
        )
        return 1
    try:
        store = SnapshotStore(default_history_path())
        records = store.list(limit=args.limit)
        comparison = None
        if compare_id is not None:
            base = store.get(compare_id)
            if base is None:
                print(
                    f"error: snapshot #{compare_id} was not found in history.",
                    file=sys.stderr,
                )
                return 1
            if not records:
                print(
                    "error: no saved snapshots are available to compare.",
                    file=sys.stderr,
                )
                return 1
            comparison = compare_snapshots(base, records[0])
    except (HistoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    changes = (
        detect_changes(records[1], records[0])
        if len(records) >= 2
        else ()
    )
    if args.format == "json":
        payload: dict[str, object] = {
            "records": [record.to_dict() for record in records],
            "changes": [change.to_dict() for change in changes],
        }
        if comparison is not None:
            payload["comparison"] = comparison.to_dict()
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
        return 0

    if not records:
        print("No saved snapshots.")
        return 0
    suffix = "" if len(records) == 1 else "s"
    print(f"Snapshot history ({len(records)} record{suffix})")
    for record in records:
        event = record.event_risk_level or "unknown"
        blackout = " blackout" if record.event_blackout else ""
        change_text = (
            f" ({record.change_pct:+.2f}%)"
            if record.change_pct is not None
            else ""
        )
        print(
            f"#{record.id} {record.generated_at} {record.symbol} "
            f"{record.interval} {record.bias}/{record.confidence} "
            f"{record.regime} close={record.close:g}{change_text} "
            f"event={event}{blackout} warnings={record.warning_count}"
        )
    if len(records) >= 2:
        if changes:
            print("Latest changes:")
            for change in changes:
                print(f"- {change.detail} [{change.severity}]")
        else:
            print("No changes between the latest two snapshots.")
    if comparison is not None:
        base = comparison.base
        current = comparison.current
        pct_text = (
            f" ({comparison.close_change_pct:+.2f}%)"
            if comparison.close_change_pct is not None
            else ""
        )
        print(
            f"Compared with snapshot #{base.id} "
            f"(latest #{current.id}): close "
            f"{base.close:g} -> {current.close:g} "
            f"delta {comparison.close_delta:+g}{pct_text}"
        )
        if comparison.changes:
            for change in comparison.changes:
                print(f"- {change.detail} [{change.severity}]")
        else:
            print(f"No changes between #{base.id} and #{current.id}.")
    return 0


def _forecast_store():
    from jarvis_ext.forecast import (
        ForecastStore,
        default_forecast_path,
        load_forecast_config,
    )

    config = load_forecast_config(_config_path())
    if not config.enabled:
        raise ValueError("[forecast] is disabled in configuration.")
    return ForecastStore(default_forecast_path(config.db_path))


def _cmd_forecast_issue(args: argparse.Namespace) -> int:
    from jarvis_ext.forecast import (
        ForecastError,
        issue_forecasts,
        render_forecast_list,
    )
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = _forecast_store()
        history_store = SnapshotStore(default_history_path())
        record = history_store.latest()
    except (HistoryError, ForecastError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    try:
        report = issue_forecasts(
            record,
            store,
            rule_ids=args.rule,
            persist=args.save,
        )
    except (ForecastError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.save:
        print(
            f"forecast journal: {report.created} created, "
            f"{report.existing} existing",
            file=sys.stderr,
        )
    elif report.forecasts:
        print("Dry run; use --save to append to the journal.", file=sys.stderr)
    for warning in report.warnings:
        print(f"warning: {redact_text(str(warning))}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(report.to_dict(), ensure_ascii=True, indent=2))
    else:
        print(render_forecast_list(report.forecasts))
    return 0


def _cmd_forecast_list(args: argparse.Namespace) -> int:
    from jarvis_ext.forecast import (
        ForecastError,
        forecast_list_json,
        render_forecast_list,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = _forecast_store()
        forecasts = store.list(limit=args.limit, rule_id=args.rule)
    except (ForecastError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                forecast_list_json(forecasts),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_forecast_list(forecasts))
    return 0


def _cmd_forecast_resolve(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_price_provider
    from jarvis_ext.forecast import (
        ForecastError,
        ForecastResolver,
        render_resolution_report,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = _forecast_store()
        pending = store.pending(limit=args.limit)
    except (ForecastError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if not pending:
        report = None
    else:
        try:
            provider = get_price_provider()
        except Exception as exc:
            print(f"error: {redact_text(str(exc))}", file=sys.stderr)
            return 1
        report = ForecastResolver(provider).resolve(pending)
    from jarvis_ext.forecast import ForecastResolutionReport

    if report is None:
        report = ForecastResolutionReport()
    saved = 0
    if args.save and report.resolutions:
        try:
            for resolution in report.resolutions:
                _, created = store.save_resolution(resolution)
                if created:
                    saved += 1
        except (ForecastError, ValueError) as exc:
            print(f"error: {redact_text(str(exc))}", file=sys.stderr)
            return 1
        print(
            f"forecast journal: saved {saved} resolution(s)",
            file=sys.stderr,
        )
    for warning in report.warnings:
        print(f"warning: {redact_text(str(warning))}", file=sys.stderr)
    if args.format == "json":
        print(
            json.dumps(
                report.to_dict(),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_resolution_report(report))
    return 0


def _cmd_forecast_scorecard(args: argparse.Namespace) -> int:
    from jarvis_ext.forecast import (
        ForecastError,
        load_scorecard,
        render_scorecard,
        scorecard_json,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = _forecast_store()
        card = load_scorecard(
            store,
            min_families=args.min_families,
            min_yes=args.min_yes,
            min_no=args.min_no,
        )
    except (ForecastError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                scorecard_json(card),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_scorecard(card))
    return 0


def _companion_service():
    from jarvis_ext.companion import (
        CompanionService,
        load_companion_config,
    )

    config = load_companion_config(_config_path())
    return CompanionService(config)


def _companion_memory_service():
    from jarvis_ext.companion import (
        CompanionMemoryService,
        load_companion_config,
    )

    config = load_companion_config(_config_path())
    return CompanionMemoryService(config)


def _companion_transcript_service():
    from jarvis_ext.companion import (
        CompanionTranscriptService,
        load_companion_config,
    )

    config = load_companion_config(_config_path())
    return CompanionTranscriptService(config)


def _cmd_companion_status(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        render_status,
        status_json,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        status = _companion_service().status()
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                status_json(status),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_status(status))
    return 0


def _cmd_companion_pending(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        pending_json,
        render_pending,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        actions = _companion_service().pending(limit=args.limit)
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                pending_json(actions),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_pending(actions))
    return 0


def _cmd_companion_approve(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError, render_action
    from jarvis_ext.security.redaction import redact_text

    try:
        action = _companion_service().approve(
            args.action_id,
            remember=args.remember,
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    print(render_action(action))
    return 0


def _cmd_companion_deny(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError, render_action
    from jarvis_ext.security.redaction import redact_text

    try:
        action = _companion_service().deny(
            args.action_id,
            remember=args.remember,
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    print(render_action(action))
    return 0


def _cmd_companion_permissions(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        permissions_json,
        render_permissions,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        permissions = _companion_service().permissions()
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                permissions_json(permissions),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_permissions(permissions))
    return 0


def _cmd_companion_revoke(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError
    from jarvis_ext.security.redaction import redact_text

    try:
        removed = _companion_service().revoke_permission(
            args.permission_key
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if removed:
        print(
            "Revoked permission: "
            f"{redact_text(args.permission_key)}"
        )
    else:
        print("Permission not found.")
    return 0


def _cmd_companion_speak(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        LocalVoice,
        VoiceError,
        load_companion_config,
    )
    from jarvis_ext.security.redaction import redact_text

    try:
        config = load_companion_config(_config_path())
        LocalVoice(config).speak(" ".join(args.text))
    except (VoiceError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    print("Spoke local companion message.")
    return 0


def _cmd_companion_transcribe(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        LocalSpeechToText,
        SpeechToTextError,
        load_companion_config,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        config = load_companion_config(_config_path())
        transcript = LocalSpeechToText(config).transcribe_file(args.wav)
    except (SpeechToTextError, ValueError, TypeError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                {"transcript": transcript, "source": "file"},
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(transcript)
    return 0


def _cmd_companion_listen(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        LocalSpeechToText,
        SpeechToTextError,
        load_companion_config,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        config = load_companion_config(_config_path())
        transcript = LocalSpeechToText(config).listen()
    except (SpeechToTextError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                {"transcript": transcript, "source": "microphone"},
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(transcript)
    return 0


def _cmd_companion_memory_add(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        memory_json,
        render_memory,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        entry = _companion_memory_service().add(
            " ".join(args.content),
            kind=args.kind,
            tags=args.tag or (),
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                {"memory": memory_json(entry)},
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print("Added companion memory.")
        print(render_memory(entry))
    return 0


def _cmd_companion_memory_list(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        memories_json,
        render_memories,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        entries = _companion_memory_service().list(
            kind=args.kind,
            limit=args.limit,
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                memories_json(entries),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_memories(entries))
    return 0


def _cmd_companion_memory_search(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        memories_json,
        render_memories,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        entries = _companion_memory_service().search(
            " ".join(args.query),
            kind=args.kind,
            limit=args.limit,
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                memories_json(entries),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(
            render_memories(
                entries,
                heading="Matching companion memories",
                empty="No matching companion memories.",
            )
        )
    return 0


def _cmd_companion_memory_delete(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        removed = _companion_memory_service().delete(args.memory_id)
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                {"deleted": removed, "id": args.memory_id},
                ensure_ascii=True,
                indent=2,
            )
        )
    elif removed:
        print(f"Deleted companion memory #{args.memory_id}.")
    else:
        print(f"Companion memory #{args.memory_id} was not found.")
    return 0


def _cmd_companion_memory_clear(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    if not args.yes:
        print(
            "error: clearing companion memories requires --yes.",
            file=sys.stderr,
        )
        return 1
    try:
        count = _companion_memory_service().clear()
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps({"cleared": count}, ensure_ascii=True, indent=2))
    else:
        print(f"Cleared {count} companion memories.")
    return 0


def _cmd_companion_transcript_list(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        render_transcripts,
        transcripts_json,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        entries = _companion_transcript_service().list(limit=args.limit)
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                transcripts_json(entries),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(render_transcripts(entries))
    return 0


def _cmd_companion_transcript_search(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionError,
        render_transcripts,
        transcripts_json,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        entries = _companion_transcript_service().search(
            " ".join(args.query),
            limit=args.limit,
        )
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                transcripts_json(entries),
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(
            render_transcripts(
                entries,
                heading="Matching companion transcripts",
                empty="No matching companion transcripts.",
            )
        )
    return 0


def _cmd_companion_transcript_delete(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        removed = _companion_transcript_service().delete(args.transcript_id)
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(
            json.dumps(
                {"deleted": removed, "id": args.transcript_id},
                ensure_ascii=True,
                indent=2,
            )
        )
    elif removed:
        print(f"Deleted companion transcript #{args.transcript_id}.")
    else:
        print(f"Companion transcript #{args.transcript_id} was not found.")
    return 0


def _cmd_companion_transcript_clear(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import CompanionError
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    if not args.yes:
        print(
            "error: clearing companion transcripts requires --yes.",
            file=sys.stderr,
        )
        return 1
    try:
        count = _companion_transcript_service().clear()
    except (CompanionError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps({"cleared": count}, ensure_ascii=True, indent=2))
    else:
        print(f"Cleared {count} companion transcripts.")
    return 0


def _cmd_signals(args: argparse.Namespace) -> int:
    from jarvis_ext.alerts import (
        AlertError,
        AlertPolicy,
        AlertService,
        AlertStateStore,
        build_sinks,
        default_alert_state_path,
    )
    from jarvis_ext.signals import (
        build_convergence_alert,
        convergence_json,
        render_convergence,
    )
    from jarvis_ext.security.redaction import redact_text
    from jarvis_ext.ui.data import load_dashboard
    from jarvis_ext.ui.types import DashboardError

    if getattr(args, "json", False):
        args.format = "json"
    try:
        data = load_dashboard()
    except (DashboardError, ValueError) as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    report = data.convergence
    if report is None:
        print("error: convergence report is unavailable.", file=sys.stderr)
        return 1
    alert_payload: dict[str, object] | None = None
    if args.alert:
        alert = build_convergence_alert(report)
        if alert is None:
            alert_payload = {
                "sent": False,
                "reason": "No convergence conflict was detected.",
                "deliveries": [],
            }
            print(
                "No convergence conflict alert was sent.",
                file=sys.stderr,
            )
        else:
            try:
                service = AlertService(
                    AlertPolicy(data.config.alerts.alert_parameters()),
                    AlertStateStore(default_alert_state_path()),
                    build_sinks(
                        telegram_enabled=data.config.alerts.telegram_enabled
                    ),
                )
                result = service.send_system_alert(alert)
            except (AlertError, ValueError) as exc:
                print(f"error: {redact_text(str(exc))}", file=sys.stderr)
                return 1
            alert_payload = result.to_dict()
            outcome = (
                f"sent to {len(result.delivered)} sink(s)"
                if result.delivered
                else (
                    "suppressed"
                    if result.suppressed
                    else "not delivered"
                )
            )
            print(f"convergence alert: {outcome}", file=sys.stderr)
    if args.format == "json":
        payload = convergence_json(report)
        if args.alert:
            payload["alert"] = alert_payload
        print(json.dumps(payload, ensure_ascii=True, indent=2))
    else:
        print(render_convergence(report))
        if args.alert and alert_payload is not None:
            print("")
            print(f"Alert: {alert_payload}")
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    from jarvis_ext.data import get_price_provider
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.review import (
        OutcomeEngine,
        OutcomeParameters,
        outcome_report_json,
        parse_horizons,
        render_outcome_report,
    )

    if getattr(args, "json", False):
        args.format = "json"
    try:
        params = OutcomeParameters(horizons=parse_horizons(args.horizons))
        store = SnapshotStore(default_history_path())
        records = store.list(limit=args.limit)
    except (HistoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not records:
        print("No saved snapshots to review.")
        return 0
    try:
        provider = get_price_provider()
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = OutcomeEngine(provider, params).compute(records)
    if args.save:
        try:
            saved = store.save_outcomes(report.outcomes)
        except (HistoryError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(
            f"saved {saved} outcome rows",
            file=sys.stderr,
        )
    if args.format == "json":
        payload = outcome_report_json(report)
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_outcome_report(report))
    return 0


def _cmd_review_analytics(args: argparse.Namespace) -> int:
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.review import (
        analytics_report_json,
        analyze_outcomes,
        parse_horizons,
        render_analytics_report,
    )

    if getattr(args, "json", False):
        args.format = "json"
    try:
        horizons = (
            parse_horizons(args.horizons) if args.horizons else None
        )
        store = SnapshotStore(default_history_path())
        outcomes = store.list_outcomes(
            limit=args.limit, symbol=args.symbol
        )
    except (HistoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if horizons is not None:
        wanted = set(horizons)
        outcomes = tuple(
            outcome
            for outcome in outcomes
            if outcome.horizon_days in wanted
        )
    if not outcomes:
        print("No stored outcomes to analyze.")
        return 0
    report = analyze_outcomes(outcomes, min_samples=args.min_samples)
    if args.format == "json":
        payload = analytics_report_json(report)
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_analytics_report(report))
    return 0


def _cmd_review_diagnostics(args: argparse.Namespace) -> int:
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.review import (
        diagnose_snapshots,
        diagnostics_report_json,
        render_diagnostics_report,
    )

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = SnapshotStore(default_history_path())
        records = store.list(limit=args.limit)
    except (HistoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = diagnose_snapshots(records)
    if args.format == "json":
        payload = diagnostics_report_json(report)
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_diagnostics_report(report))
    return 0


def _cmd_review_sensitivity(args: argparse.Namespace) -> int:
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.review import (
        analyze_sensitivity,
        render_sensitivity_report,
        sensitivity_report_json,
    )

    if getattr(args, "json", False):
        args.format = "json"
    try:
        store = SnapshotStore(default_history_path())
        records = store.list(limit=args.limit)
    except (HistoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = analyze_sensitivity(records)
    if args.format == "json":
        payload = sensitivity_report_json(report)
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_sensitivity_report(report))
    return 0


def _print_schedule(decision: object | None, *, checked: bool) -> None:
    if decision is None:
        print("monitor skipped: no schedule decision.", file=sys.stderr)
        return
    if getattr(decision, "due", False):
        label = "due" if checked else "ready"
    else:
        label = "not due"
    next_due = getattr(decision, "next_due_at", None)
    next_due_text = next_due.isoformat() if next_due else "none"
    print(
        f"monitor {label}: {decision.reason} "
        f"session={decision.session} "
        f"credits={decision.credits_today}/"
        f"{decision.credits_today + decision.credits_remaining} "
        f"next_due={next_due_text}"
    )


def _cmd_monitor_run(args: argparse.Namespace) -> int:
    from jarvis_ext.alerts import AlertError
    from jarvis_ext.data.price import PriceError
    from jarvis_ext.history import HistoryError
    from jarvis_ext.monitor import (
        MonitorError,
        MonitorRunner,
        load_monitor_config,
    )
    from jarvis_ext.snapshot import SnapshotError, render_text
    from jarvis_ext.ta import TAError

    try:
        config = load_monitor_config(_config_path())
        result = MonitorRunner(config).run(
            dry_run=args.dry_run,
            notify=not args.no_alert,
            force=args.force,
            ignore_budget=args.ignore_budget,
            check=args.check,
        )
    except (
        AlertError,
        HistoryError,
        MonitorError,
        PriceError,
        SnapshotError,
        TAError,
        ValueError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"error: monitor run failed unexpectedly ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1

    if args.format == "json":
        print(
            json.dumps(
                result.to_dict(),
                ensure_ascii=True,
                indent=2,
                default=str,
            )
        )
        return 0 if _monitor_ok(result) else 1

    if result.skipped or result.snapshot is None:
        _print_schedule(result.decision, checked=args.check)
        _print_monitor_health(result.health)
        _report_alerts(result.health_alert)
        return 0 if _monitor_ok(result) else 1

    print(render_text(result.snapshot), end="")
    _print_monitor_health(result.health)
    if result.saved is None:
        print("dry run: snapshot was not saved.", file=sys.stderr)
    elif result.created:
        print(f"saved snapshot #{result.saved.id}", file=sys.stderr)
        if result.previous is not None:
            print(
                f"changes since #{result.previous.id}: "
                f"{len(result.changes)}",
                file=sys.stderr,
            )
    else:
        print(
            f"snapshot already saved as #{result.saved.id}",
            file=sys.stderr,
        )
    _report_alerts(result.health_alert)
    _report_alerts(result.alerts)
    return 0 if _monitor_ok(result) else 1


def _print_monitor_health(health: MonitorHealth | None) -> None:
    if health is None:
        return
    age_text = (
        f"{health.age_hours:.1f}h"
        if health.age_hours is not None
        else "unknown"
    )
    print(
        f"monitor health: {health.status} "
        f"({health.reason}) "
        f"session={health.session} "
        f"age={age_text} "
        f"errors={health.consecutive_errors}"
    )


def _cmd_monitor_status(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from jarvis_ext.alerts import (
        AlertError,
        AlertStateStore,
        default_alert_state_path,
        telegram_configured,
    )
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.monitor import (
        MonitorError,
        MonitorStateStore,
        SchedulingPolicy,
        default_monitor_state_path,
        evaluate_monitor_health,
        load_monitor_config,
    )

    try:
        config = load_monitor_config(_config_path())
        history = SnapshotStore(default_history_path())
        latest = history.latest()
        count = history.count()
        state = AlertStateStore(default_alert_state_path())
        pending = state.pending_count()
        conditions = state.condition_count()
        last_sent = state.latest_sent_at()
        monitor_state = MonitorStateStore(
            default_monitor_state_path()
        ).load()
        now = datetime.now(timezone.utc)
        decision = SchedulingPolicy(config.schedule).evaluate(
            now=now,
            state=monitor_state,
            latest=latest,
        )
        health = evaluate_monitor_health(
            now=now,
            state=monitor_state,
            session=decision.session,
            params=config.health.health_parameters(),
            schedule_reason=decision.reason,
        )
    except (
        AlertError,
        HistoryError,
        MonitorError,
        ValueError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    payload = {
        "config": config.to_dict(),
        "telegram_configured": telegram_configured(),
        "history": {
            "count": count,
            "latest": latest.to_dict() if latest else None,
        },
        "alerts": {
            "pending": pending,
            "conditions": conditions,
            "last_sent_at": last_sent.isoformat() if last_sent else None,
        },
        "schedule": config.schedule.to_dict(),
        "schedule_state": monitor_state.to_dict(),
        "decision": decision.to_dict(),
        "monitor_health": health.to_dict(),
    }
    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=True, indent=2, default=str))
        return 0

    monitor = config.monitor
    schedule = config.schedule
    alerts = config.alerts
    print(f"Monitor: {monitor.symbol} {monitor.interval}")
    print(
        f"Alerts: min_severity={alerts.min_severity} "
        f"log>={alerts.log_min_priority} "
        f"telegram>={alerts.telegram_min_priority} "
        f"cooldowns="
        f"critical:{alerts.critical_cooldown_minutes}m/"
        f"high:{alerts.high_cooldown_minutes}m/"
        f"normal:{alerts.normal_cooldown_minutes}m/"
        f"info:{alerts.info_cooldown_minutes}m"
    )
    print(
        f"Escalation: after={alerts.escalate_after_suppressions} "
        f"floor={alerts.escalation_floor_minutes}m"
    )
    print(
        f"Schedule: {'enabled' if schedule.enabled else 'disabled'} "
        f"session_aware={schedule.session_aware} "
        f"base={schedule.base_interval_minutes}m "
        f"hot={schedule.hot_interval_minutes}m "
        f"budget={schedule.max_credits_per_day}/day"
    )
    health_config = config.health
    print(
        f"Health: {'enabled' if health_config.enabled else 'disabled'} "
        f"stale_after={health_config.stale_after_hours}h "
        f"after_errors={health_config.after_consecutive_errors} "
        f"recovery_notice={health_config.recovery_notice}"
    )
    print(
        f"Session: {decision.session} | "
        f"due={'yes' if decision.due else 'no'} ({decision.reason}) | "
        f"next_due={_fmt_time(decision.next_due_at)} | "
        f"next_event={_fmt_time(decision.next_event_at)}"
    )
    print(
        f"Runs today: {monitor_state.runs_today} | "
        f"Credits today: {decision.credits_today}/"
        f"{schedule.max_credits_per_day}"
    )
    print(
        f"Last attempt: {_fmt_time(monitor_state.last_attempt_at)} | "
        f"Last success: {_fmt_time(monitor_state.last_success_at)}"
    )
    print(
        f"Last error: {_fmt_time(monitor_state.last_error_at)}"
        + (
            f" ({monitor_state.last_error})"
            if monitor_state.last_error
            else ""
        )
    )
    _print_monitor_health(health)
    print(
        f"Telegram: "
        f"{'enabled' if alerts.telegram_enabled else 'disabled'} "
        f"({'configured' if telegram_configured() else 'not configured'})"
    )
    print(f"History: {count} record{'s' if count != 1 else ''}")
    if latest is not None:
        print(
            f"Latest: #{latest.id} {latest.generated_at} "
            f"{latest.bias}/{latest.confidence} {latest.regime}"
        )
    else:
        print("Latest: none")
    print(f"Pending alerts: {pending} | Conditions: {conditions}")
    print(
        "Last alert sent: "
        + (last_sent.isoformat() if last_sent else "never")
    )
    return 0


def _fmt_time(value: object | None) -> str:
    if value is None:
        return "never"
    iso = getattr(value, "isoformat", None)
    return iso() if callable(iso) else str(value)


def _monitor_ok(result: object) -> bool:
    reports = (
        getattr(result, "alerts", None),
        getattr(result, "health_alert", None),
    )
    for alerts in reports:
        if alerts is None:
            continue
        deliveries = getattr(alerts, "deliveries", ()) + getattr(
            alerts, "retried", ()
        )
        if any(not item.ok for item in deliveries):
            return False
    return True


def _report_alerts(alerts: object | None) -> None:
    if alerts is None:
        return
    suppressed = getattr(alerts, "suppressed", None)
    if suppressed:
        priority = getattr(alerts, "suppressed_priority", None)
        suffix = f" ({priority})" if priority else ""
        print(
            f"alert suppressed: {suppressed}{suffix}",
            file=sys.stderr,
        )
        return
    deliveries = getattr(alerts, "deliveries", ())
    retried = getattr(alerts, "retried", ())
    for label, items in (("alert", deliveries), ("retried", retried)):
        for item in items:
            state = "ok" if item.ok else f"failed: {item.error}"
            print(f"{label} {item.sink}: {state}", file=sys.stderr)


def _cmd_dashboard(args: argparse.Namespace) -> int:
    from jarvis_ext.ui import DashboardError, DashboardServer

    try:
        server = DashboardServer(
            host=args.host,
            port=args.port,
            refresh_seconds=args.refresh_seconds,
        )
        server.bind()
    except (DashboardError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"JARVIS dashboard: {server.url}")
    print(
        "Local dashboard (GET panels read-only; guarded POST actions). "
        "Press Ctrl+C to stop."
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
    finally:
        server.close()
    return 0


def _ask_local(
    query: str,
    *,
    agent: str | None,
    tools: str | None,
    max_tokens: int,
    emit_route: bool = True,
) -> tuple[str, str | None, str | None]:
    from openjarvis import Jarvis

    from jarvis_ext.routing import route_query

    route: str | None = None
    if agent == "auto":
        decision = route_query(query)
        agent = decision.agent
        route = decision.reason
        if emit_route:
            print(f"route: {route}", file=sys.stderr)

    client = Jarvis(config_path=str(_config_path()), engine_key="llamacpp")
    try:
        tool_list = tools.split(",") if tools else None
        if agent in _SNAPSHOT_AGENTS and not tool_list:
            tool_list = ["gold_snapshot"]
        answer = client.ask(
            query,
            agent=agent,
            tools=tool_list,
            max_tokens=max_tokens,
        )
    finally:
        client.close()
    return answer, agent, route


def _cmd_ask(args: argparse.Namespace) -> int:
    answer, _, _ = _ask_local(
        args.query,
        agent=args.agent,
        tools=args.tools,
        max_tokens=args.max_tokens,
    )
    print(answer)
    return 0 if answer.strip() else 1


def _cmd_companion_converse(args: argparse.Namespace) -> int:
    from jarvis_ext.companion import (
        CompanionTranscriptService,
        LocalSpeechToText,
        load_companion_config,
    )
    from jarvis_ext.security.redaction import redact_text

    if getattr(args, "json", False):
        args.format = "json"
    try:
        config = load_companion_config(_config_path())
        transcripts = (
            CompanionTranscriptService(config)
            if config.enabled and config.transcripts
            else None
        )
        if transcripts is not None:
            transcripts.validate()
        transcript = LocalSpeechToText(config).listen()
        answer, agent, route = _ask_local(
            transcript,
            agent=args.agent,
            tools=args.tools,
            max_tokens=args.max_tokens,
            emit_route=False,
        )
    except Exception as exc:
        print(f"error: {redact_text(str(exc))}", file=sys.stderr)
        return 1
    route_label = route if route is not None else "explicit"
    if transcripts is not None and answer.strip():
        try:
            transcripts.record(
                transcript,
                answer,
                agent=agent if agent is not None else "unknown",
                route=route_label,
            )
        except Exception as exc:
            print(
                "warning: transcript was not saved: "
                f"{redact_text(str(exc))}",
                file=sys.stderr,
            )
    if args.format == "json":
        print(
            json.dumps(
                {
                    "transcript": transcript,
                    "agent": agent,
                    "route": route_label,
                    "answer": answer,
                },
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(f"transcript: {transcript}", file=sys.stderr)
        print(f"route: {route_label}", file=sys.stderr)
        print(answer)
    return 0 if answer.strip() else 1


def _cmd_route(args: argparse.Namespace) -> int:
    from jarvis_ext.routing import route_query

    decision = route_query(args.query)
    if args.format == "json":
        print(json.dumps(decision.to_dict(), ensure_ascii=True, indent=2))
    else:
        print(f"agent: {decision.agent}")
        print(f"matched: {decision.matched_phrase or '(none)'}")
        print(f"reason: {decision.reason}")
    return 0


def _cmd_synthesize(args: argparse.Namespace) -> int:
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )
    from jarvis_ext.specialists import (
        SynthesisError,
        analyze_snapshot,
        render_synthesis,
        synthesis_payload,
    )

    try:
        record = SnapshotStore(default_history_path()).latest(
            symbol=args.symbol, interval=args.interval
        )
    except HistoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if record is None:
        print(
            "error: no saved snapshot found; run `jarvis snapshot --save` first.",
            file=sys.stderr,
        )
        return 1
    try:
        payload = json.loads(record.payload_json)
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        print("error: saved snapshot payload is unreadable.", file=sys.stderr)
        return 1
    try:
        synthesis = analyze_snapshot(payload)
    except SynthesisError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        data = {"snapshot_id": record.id, **synthesis_payload(synthesis)}
        print(json.dumps(data, ensure_ascii=True, indent=2, default=str))
    else:
        print(render_synthesis(synthesis))
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from openjarvis.core.config import load_config
    from openjarvis.engine import get_engine

    from jarvis_ext.agents.master import MasterAgent
    from jarvis_ext.analogs import AnalogError, find_analogs
    from jarvis_ext.evidence import audit_citations, build_evidence_manifest
    from jarvis_ext.explanations import (
        CACHE_VERSION,
        ExplanationCacheError,
        ExplanationRecord,
        save_explanation,
    )
    from jarvis_ext.history import (
        HistoryError,
        SnapshotStore,
        default_history_path,
    )

    try:
        store = SnapshotStore(default_history_path())
        record = store.latest(
            symbol=args.symbol, interval=args.interval
        )
    except HistoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if record is None:
        print(
            "error: no saved snapshot found; run `jarvis snapshot --save` first.",
            file=sys.stderr,
        )
        return 1
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, ValueError):
        payload = None
    if not isinstance(payload, dict):
        print("error: saved snapshot payload is unreadable.", file=sys.stderr)
        return 1
    if record.id is None:
        print("error: saved snapshot has no history id.", file=sys.stderr)
        return 1

    analogs = None
    try:
        outcomes = store.list_outcomes(limit=10_000)
        analogs = find_analogs(
            payload,
            outcomes,
            snapshot_id=record.id,
        )
    except (HistoryError, AnalogError, ValueError) as exc:
        print(f"warning: historical analogs unavailable: {exc}", file=sys.stderr)

    try:
        config = load_config(_config_path())
        resolved = get_engine(config, "llamacpp")
    except Exception as exc:
        print(f"error: local engine setup failed: {exc}", file=sys.stderr)
        return 1
    if resolved is None:
        print(
            "error: local explanation engine is unavailable; start llama.cpp "
            "and retry.",
            file=sys.stderr,
        )
        return 1
    _, engine = resolved
    model = config.intelligence.default_model
    try:
        agent = MasterAgent(engine, model, tools=[])
        result = agent.explain_payload(
            payload,
            args.question,
            analogs=analogs,
        )
    except Exception as exc:
        print(f"error: saved snapshot explanation failed: {exc}", file=sys.stderr)
        return 1
    if not result.content.strip():
        print("error: the explanation model returned no content.", file=sys.stderr)
        return 1

    manifest = build_evidence_manifest(payload)
    audit = audit_citations(result.content, manifest)
    explanation = ExplanationRecord(
        version=CACHE_VERSION,
        snapshot_id=record.id,
        payload_sha256=record.payload_sha256,
        generated_at=str(payload.get("generated_at") or record.generated_at),
        recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        model=model,
        content=result.content,
        bias=str(result.metadata.get("bias") or payload.get("bias") or "unknown"),
        confidence=str(
            result.metadata.get("confidence")
            or payload.get("confidence")
            or "unknown"
        ),
        consensus=result.metadata.get("consensus"),
        fallback=bool(result.metadata.get("fallback")),
        error=bool(result.metadata.get("error")),
        sources=manifest.sources,
        cited_source_ids=audit.cited,
        unknown_citations=audit.unknown,
        uncited_source_ids=audit.uncited,
        citation_count=audit.citation_count,
    )
    saved_path = None
    if args.save:
        try:
            saved_path = save_explanation(explanation)
        except ExplanationCacheError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(
            f"saved explanation for #{record.id} to {saved_path}",
            file=sys.stderr,
        )

    if args.format == "json":
        data = explanation.to_dict()
        data["saved_path"] = str(saved_path) if saved_path else None
        data["analogs"] = analogs.to_dict() if analogs is not None else None
        data["citation_target"] = result.metadata.get("citation_target")
        data["citation_repair_attempted"] = bool(
            result.metadata.get("citation_repair_attempted")
        )
        data["citation_repair_succeeded"] = bool(
            result.metadata.get("citation_repair_succeeded")
        )
        data["citation_compliance"] = result.metadata.get("citation_compliance")
        print(json.dumps(data, ensure_ascii=True, indent=2, default=str))
    else:
        print(explanation.content)
    return 1 if explanation.error else 0


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    parser = argparse.ArgumentParser(
        prog="jarvis_ext", description="JARVIS local extension CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="Check engine, model and tool wiring")
    doctor.set_defaults(func=_cmd_doctor)

    price = sub.add_parser("price", help="Fetch a price, quote or time series")
    price.add_argument("symbol")
    price.add_argument(
        "--action", choices=["price", "quote", "time_series"], default="quote"
    )
    price.add_argument("--interval", default="1day")
    price.add_argument("--outputsize", type=int, default=30)
    price.set_defaults(func=_cmd_price)

    macro = sub.add_parser("macro", help="Fetch DXY or US Treasury yields")
    macro.add_argument("symbol")
    macro.add_argument("--action", choices=["quote", "series"], default="quote")
    macro.add_argument("--range", default="5d")
    macro.add_argument("--interval", default="1d")
    macro.set_defaults(func=_cmd_macro)

    calendar = sub.add_parser("calendar", help="Fetch upcoming economic events")
    calendar.add_argument("--action", choices=["upcoming"], default="upcoming")
    calendar.add_argument("--currency", default="USD")
    calendar.add_argument("--impact", default="high,medium")
    calendar.add_argument("--hours", type=int, default=24)
    calendar.add_argument("--lookback-hours", type=int, default=6)
    calendar.set_defaults(func=_cmd_calendar)

    news = sub.add_parser("news", help="Fetch recent news headlines")
    news.add_argument("--action", choices=["headlines"], default="headlines")
    news.add_argument("--hours", type=int, default=24)
    news.add_argument("--limit", type=int, default=20)
    news.set_defaults(func=_cmd_news)

    surprises = sub.add_parser(
        "surprises", help="Fetch recent economic release surprises"
    )
    surprises.add_argument("--lookback-hours", type=int, default=72)
    surprises.add_argument("--limit", type=int, default=8)
    surprises.add_argument(
        "--with-reactions",
        action="store_true",
        help="Include observed 15-minute post-release moves.",
    )
    surprises.set_defaults(func=_cmd_surprises)

    cot = sub.add_parser(
        "cot", help="Fetch official CFTC gold positioning context"
    )
    cot.add_argument("--weeks", type=int, default=12)
    cot.add_argument(
        "--save",
        action="store_true",
        help="Atomically cache the context for the read-only dashboard.",
    )
    cot.add_argument(
        "--cache-only",
        action="store_true",
        help="Read the cached context without fetching CFTC.",
    )
    cot.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    cot.set_defaults(func=_cmd_cot)

    intel = sub.add_parser(
        "intel", help="Read-only gold intelligence context"
    )
    intel_sub = intel.add_subparsers(dest="intel_command", required=True)
    intel_gold = intel_sub.add_parser(
        "gold", help="Context-only IMF reserves, cross-currency and drivers"
    )
    intel_gold.add_argument(
        "--refresh",
        action="store_true",
        help="Fetch IMF reserves, XAU/USD crosses and market drivers.",
    )
    intel_gold.add_argument(
        "--save",
        action="store_true",
        help=(
            "Atomically cache refreshed context for the read-only "
            "dashboard (requires --refresh)."
        ),
    )
    intel_gold.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    intel_gold.set_defaults(func=_cmd_intel_gold)

    intel_fed = intel_sub.add_parser(
        "fed",
        help="Context-only quarterly SOFR-implied Fed path and EFFR",
    )
    intel_fed.add_argument(
        "--refresh",
        action="store_true",
        help="Fetch Atlanta Fed MPT and NY Fed EFFR context.",
    )
    intel_fed.add_argument(
        "--save",
        action="store_true",
        help=(
            "Atomically cache refreshed Fed context for the read-only "
            "dashboard (requires --refresh)."
        ),
    )
    intel_fed.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    intel_fed.set_defaults(func=_cmd_intel_fed)

    ohlc = sub.add_parser(
        "ohlc", help="Cached daily OHLC context for the read-only chart"
    )
    ohlc.add_argument(
        "--refresh",
        action="store_true",
        help="Fetch daily XAU/USD OHLC bars from Twelve Data (one credit).",
    )
    ohlc.add_argument(
        "--save",
        action="store_true",
        help=(
            "Atomically cache refreshed daily OHLC context for the "
            "read-only dashboard (requires --refresh)."
        ),
    )
    ohlc.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    ohlc.set_defaults(func=_cmd_ohlc)

    cme = sub.add_parser(
        "cme",
        help="Cached CME market context from the local CME service",
    )
    cme.add_argument(
        "--refresh",
        action="store_true",
        help=(
            "Fetch /gold, /fedwatch, and /sofr-curve from the local "
            "loopback CME service."
        ),
    )
    cme.add_argument(
        "--save",
        action="store_true",
        help=(
            "Atomically cache refreshed CME context for the read-only "
            "dashboard (requires --refresh)."
        ),
    )
    cme.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    cme.set_defaults(func=_cmd_cme)

    ta = sub.add_parser("ta", help="Run deterministic technical analysis")
    ta.add_argument("symbol")
    ta.add_argument("--interval", default="1day")
    ta.add_argument("--outputsize", type=int, default=250)
    ta.set_defaults(func=_cmd_ta)

    snapshot = sub.add_parser("snapshot", help="Build the Gold Snapshot briefing")
    snapshot.add_argument("symbol", nargs="?", default="XAU/USD")
    snapshot.add_argument("--interval", default="1day")
    snapshot.add_argument("--outputsize", type=int, default=250)
    snapshot.add_argument("--format", choices=["text", "json"], default="text")
    snapshot.add_argument(
        "--save",
        action="store_true",
        help="Save this snapshot to local history.",
    )
    snapshot.set_defaults(func=_cmd_snapshot)

    history = sub.add_parser("history", help="Show saved Gold Snapshot history")
    history.add_argument("--limit", type=int, default=10)
    history.add_argument(
        "--compare",
        type=int,
        default=None,
        metavar="SNAPSHOT_ID",
        help="Compare the latest saved snapshot with an earlier snapshot id.",
    )
    history.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    history.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    history.set_defaults(func=_cmd_history)

    forecast = sub.add_parser(
        "forecast", help="Fixed-rule forecast journal and scorecard"
    )
    forecast_sub = forecast.add_subparsers(
        dest="forecast_command", required=True
    )
    forecast_issue = forecast_sub.add_parser(
        "issue", help="Issue pending forecasts from the latest saved snapshot"
    )
    forecast_issue.add_argument(
        "--rule",
        action="append",
        default=None,
        help="Rule id to apply; repeat to select multiple rules.",
    )
    forecast_issue.add_argument(
        "--save",
        action="store_true",
        help="Append issued forecasts to the forecast journal.",
    )
    forecast_issue.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    forecast_issue.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    forecast_issue.set_defaults(func=_cmd_forecast_issue)

    forecast_list = forecast_sub.add_parser(
        "list", help="List forecast journal families"
    )
    forecast_list.add_argument("--limit", type=int, default=200)
    forecast_list.add_argument("--rule", default=None)
    forecast_list.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    forecast_list.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    forecast_list.set_defaults(func=_cmd_forecast_list)

    forecast_resolve = forecast_sub.add_parser(
        "resolve", help="Resolve matured forecasts YES/NO/VOID"
    )
    forecast_resolve.add_argument("--limit", type=int, default=500)
    forecast_resolve.add_argument(
        "--save",
        action="store_true",
        help="Append resolutions to the forecast journal.",
    )
    forecast_resolve.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    forecast_resolve.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    forecast_resolve.set_defaults(func=_cmd_forecast_resolve)

    forecast_scorecard = forecast_sub.add_parser(
        "scorecard",
        help="Show family-level Brier/Wilson scorecard",
    )
    forecast_scorecard.add_argument("--min-families", type=int, default=30)
    forecast_scorecard.add_argument("--min-yes", type=int, default=5)
    forecast_scorecard.add_argument("--min-no", type=int, default=5)
    forecast_scorecard.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    forecast_scorecard.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    forecast_scorecard.set_defaults(func=_cmd_forecast_scorecard)

    companion = sub.add_parser(
        "companion",
        help="Default-off companion approvals, policy, voice and STT",
    )
    companion_sub = companion.add_subparsers(
        dest="companion_command", required=True
    )
    companion_status = companion_sub.add_parser(
        "status", help="Show companion configuration and approval counts"
    )
    companion_status.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_status.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    companion_status.set_defaults(func=_cmd_companion_status)

    companion_pending = companion_sub.add_parser(
        "pending", help="List pending companion approval requests"
    )
    companion_pending.add_argument("--limit", type=int, default=100)
    companion_pending.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_pending.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    companion_pending.set_defaults(func=_cmd_companion_pending)

    companion_approve = companion_sub.add_parser(
        "approve", help="Approve one pending companion action"
    )
    companion_approve.add_argument("action_id", type=int)
    companion_approve.add_argument(
        "--remember",
        action="store_true",
        help="Remember approval for this low/medium tier permission key.",
    )
    companion_approve.set_defaults(func=_cmd_companion_approve)

    companion_deny = companion_sub.add_parser(
        "deny", help="Deny one pending companion action"
    )
    companion_deny.add_argument("action_id", type=int)
    companion_deny.add_argument(
        "--remember",
        action="store_true",
        help="Remember denial for this low/medium tier permission key.",
    )
    companion_deny.set_defaults(func=_cmd_companion_deny)

    companion_permissions = companion_sub.add_parser(
        "permissions", help="List remembered companion permissions"
    )
    companion_permissions.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_permissions.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    companion_permissions.set_defaults(func=_cmd_companion_permissions)

    companion_revoke = companion_sub.add_parser(
        "revoke", help="Revoke one remembered companion permission"
    )
    companion_revoke.add_argument("permission_key")
    companion_revoke.set_defaults(func=_cmd_companion_revoke)

    companion_speak = companion_sub.add_parser(
        "speak",
        help="Speak redacted text through local Windows SAPI or Kokoro",
    )
    companion_speak.add_argument("text", nargs="+")
    companion_speak.set_defaults(func=_cmd_companion_speak)

    companion_transcribe = companion_sub.add_parser(
        "transcribe",
        help="Transcribe a local WAV file through offline Windows SAPI",
    )
    companion_transcribe.add_argument("wav")
    companion_transcribe.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_transcribe.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    companion_transcribe.set_defaults(func=_cmd_companion_transcribe)

    companion_listen = companion_sub.add_parser(
        "listen",
        help="Transcribe one utterance from the default microphone",
    )
    companion_listen.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_listen.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    companion_listen.set_defaults(func=_cmd_companion_listen)

    companion_converse = companion_sub.add_parser(
        "converse",
        help="Listen once, route the transcript, and print the answer",
    )
    companion_converse.add_argument(
        "--agent",
        default="auto",
        help="Agent name, or 'auto' for deterministic phrase routing.",
    )
    companion_converse.add_argument("--tools", default=None)
    companion_converse.add_argument("--max-tokens", type=int, default=256)
    companion_converse.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    companion_converse.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    companion_converse.set_defaults(func=_cmd_companion_converse)

    companion_memory = companion_sub.add_parser(
        "memory",
        help="Default-off explicit local companion facts and preferences",
    )
    memory_sub = companion_memory.add_subparsers(
        dest="memory_command", required=True
    )
    memory_add = memory_sub.add_parser(
        "add", help="Save one explicit companion memory"
    )
    memory_add.add_argument("content", nargs="+")
    memory_add.add_argument(
        "--kind", choices=["fact", "preference"], default="fact"
    )
    memory_add.add_argument(
        "--tag", action="append", default=[], metavar="TAG"
    )
    memory_add.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    memory_add.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    memory_add.set_defaults(func=_cmd_companion_memory_add)

    memory_list = memory_sub.add_parser(
        "list", help="List saved companion memories"
    )
    memory_list.add_argument(
        "--kind", choices=["fact", "preference"], default=None
    )
    memory_list.add_argument("--limit", type=int, default=50)
    memory_list.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    memory_list.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    memory_list.set_defaults(func=_cmd_companion_memory_list)

    memory_search = memory_sub.add_parser(
        "search", help="Search saved companion memories"
    )
    memory_search.add_argument("query", nargs="+")
    memory_search.add_argument(
        "--kind", choices=["fact", "preference"], default=None
    )
    memory_search.add_argument("--limit", type=int, default=10)
    memory_search.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    memory_search.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    memory_search.set_defaults(func=_cmd_companion_memory_search)

    memory_delete = memory_sub.add_parser(
        "delete", help="Delete one saved companion memory"
    )
    memory_delete.add_argument("memory_id", type=int)
    memory_delete.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    memory_delete.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    memory_delete.set_defaults(func=_cmd_companion_memory_delete)

    memory_clear = memory_sub.add_parser(
        "clear", help="Delete every saved companion memory"
    )
    memory_clear.add_argument(
        "--yes",
        action="store_true",
        help="Confirm deletion of all companion memories.",
    )
    memory_clear.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    memory_clear.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    memory_clear.set_defaults(func=_cmd_companion_memory_clear)

    companion_transcript = companion_sub.add_parser(
        "transcript",
        help="Default-off local companion conversation transcripts",
    )
    transcript_sub = companion_transcript.add_subparsers(
        dest="transcript_command", required=True
    )
    transcript_list = transcript_sub.add_parser(
        "list", help="List recent saved companion transcripts"
    )
    transcript_list.add_argument("--limit", type=int, default=50)
    transcript_list.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    transcript_list.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    transcript_list.set_defaults(func=_cmd_companion_transcript_list)

    transcript_search = transcript_sub.add_parser(
        "search", help="Search saved companion transcripts"
    )
    transcript_search.add_argument("query", nargs="+")
    transcript_search.add_argument("--limit", type=int, default=10)
    transcript_search.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    transcript_search.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    transcript_search.set_defaults(func=_cmd_companion_transcript_search)

    transcript_delete = transcript_sub.add_parser(
        "delete", help="Delete one saved companion transcript"
    )
    transcript_delete.add_argument("transcript_id", type=int)
    transcript_delete.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    transcript_delete.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    transcript_delete.set_defaults(func=_cmd_companion_transcript_delete)

    transcript_clear = transcript_sub.add_parser(
        "clear", help="Delete every saved companion transcript"
    )
    transcript_clear.add_argument(
        "--yes",
        action="store_true",
        help="Confirm deletion of all companion transcripts.",
    )
    transcript_clear.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    transcript_clear.add_argument(
        "--json", action="store_true", help="Alias for --format json."
    )
    transcript_clear.set_defaults(func=_cmd_companion_transcript_clear)

    signals = sub.add_parser(
        "signals", help="Show deterministic context-only convergence"
    )
    signals.add_argument(
        "--alert",
        action="store_true",
        help="Send one bounded conflict alert when context conflicts.",
    )
    signals.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    signals.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    signals.set_defaults(func=_cmd_signals)

    review = sub.add_parser(
        "review", help="Review saved Gold Snapshot outcomes"
    )
    review_sub = review.add_subparsers(
        dest="review_command", required=True
    )
    review_outcomes = review_sub.add_parser(
        "outcomes", help="Measure saved snapshot direction and returns"
    )
    review_outcomes.add_argument("--limit", type=int, default=500)
    review_outcomes.add_argument("--horizons", default="1,5")
    review_outcomes.add_argument(
        "--save",
        action="store_true",
        help="Save computed outcomes to the history database.",
    )
    review_outcomes.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    review_outcomes.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    review_outcomes.set_defaults(func=_cmd_review)

    review_analytics = review_sub.add_parser(
        "analytics",
        help="Summarize stored outcome calibration and context patterns",
    )
    review_analytics.add_argument("--limit", type=int, default=5000)
    review_analytics.add_argument(
        "--horizons",
        default="",
        help="Comma-separated horizons to include; empty means all stored.",
    )
    review_analytics.add_argument("--min-samples", type=int, default=10)
    review_analytics.add_argument("--symbol", default=None)
    review_analytics.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    review_analytics.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    review_analytics.set_defaults(func=_cmd_review_analytics)

    review_diagnostics = review_sub.add_parser(
        "diagnostics",
        help="Explain why saved snapshots produced no directional call",
    )
    review_diagnostics.add_argument("--limit", type=int, default=500)
    review_diagnostics.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    review_diagnostics.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    review_diagnostics.set_defaults(func=_cmd_review_diagnostics)

    review_sensitivity = review_sub.add_parser(
        "sensitivity",
        help="Report near-miss blockers and parameter threshold headroom",
    )
    review_sensitivity.add_argument("--limit", type=int, default=500)
    review_sensitivity.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    review_sensitivity.add_argument(
        "--json",
        action="store_true",
        help="Alias for --format json.",
    )
    review_sensitivity.set_defaults(func=_cmd_review_sensitivity)

    monitor = sub.add_parser(
        "monitor", help="Run scheduled Gold Snapshot monitoring and alerts"
    )
    monitor_sub = monitor.add_subparsers(
        dest="monitor_command", required=True
    )
    monitor_run = monitor_sub.add_parser(
        "run", help="Build, save and alert on one snapshot"
    )
    monitor_run.add_argument(
        "--dry-run",
        action="store_true",
        help="Build only; do not save or alert.",
    )
    monitor_run.add_argument(
        "--no-alert",
        action="store_true",
        help="Save the snapshot but do not deliver alerts.",
    )
    monitor_run.add_argument(
        "--check",
        action="store_true",
        help="Report whether the schedule is due without fetching.",
    )
    monitor_run.add_argument(
        "--force",
        action="store_true",
        help="Ignore the schedule interval and market session.",
    )
    monitor_run.add_argument(
        "--ignore-budget",
        action="store_true",
        help="Ignore the daily credit budget.",
    )
    monitor_run.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    monitor_run.set_defaults(func=_cmd_monitor_run)

    monitor_status = monitor_sub.add_parser(
        "status", help="Show monitor configuration and alert state"
    )
    monitor_status.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    monitor_status.set_defaults(func=_cmd_monitor_status)

    dashboard = sub.add_parser(
        "dashboard", help="Serve the local dashboard"
    )
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=8765)
    dashboard.add_argument("--refresh-seconds", type=float, default=20.0)
    dashboard.set_defaults(func=_cmd_dashboard)

    ask = sub.add_parser("ask", help="Ask the local model")
    ask.add_argument("query")
    ask.add_argument(
        "--agent",
        default=None,
        help="Agent name, or 'auto' for deterministic phrase routing.",
    )
    ask.add_argument("--tools", default=None)
    ask.add_argument("--max-tokens", type=int, default=256)
    ask.set_defaults(func=_cmd_ask)

    route = sub.add_parser(
        "route",
        help="Show which specialist agent a query would use",
    )
    route.add_argument("query")
    route.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    route.set_defaults(func=_cmd_route)

    synthesize = sub.add_parser(
        "synthesize",
        help="Explain the latest saved snapshot with deterministic specialists",
    )
    synthesize.add_argument("symbol", nargs="?", default="XAU/USD")
    synthesize.add_argument("--interval", default="1day")
    synthesize.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    synthesize.set_defaults(func=_cmd_synthesize)

    explain = sub.add_parser(
        "explain",
        help="Generate an explanation for the latest saved snapshot and cache it",
    )
    explain.add_argument("symbol", nargs="?", default="XAU/USD")
    explain.add_argument("--interval", default="1day")
    explain.add_argument(
        "--question",
        default="Summarize this saved Gold Snapshot and the specialist panel.",
    )
    explain.add_argument(
        "--save",
        action="store_true",
        help="Atomically save the explanation for the read-only dashboard.",
    )
    explain.add_argument(
        "--format", choices=["text", "json"], default="text"
    )
    explain.set_defaults(func=_cmd_explain)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

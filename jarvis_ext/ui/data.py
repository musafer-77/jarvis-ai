"""Assemble the local read-only JARVIS dashboard data."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from jarvis_ext.alerts import (
    AlertError,
    AlertStateStore,
    default_alert_state_path,
    telegram_configured,
)
from jarvis_ext.analogs import AnalogError, find_analogs
from jarvis_ext.companion import (
    CompanionService,
    CompanionStatus,
    load_companion_config,
)
from jarvis_ext.cme.cache import load_cme_context
from jarvis_ext.cme.config import CmeConfig, load_cme_config
from jarvis_ext.cme.errors import CmeCacheError
from jarvis_ext.cme.paths import default_cme_cache_path
from jarvis_ext.cme.service import apply_cme_staleness
from jarvis_ext.cme.types import CmeContext
from jarvis_ext.cot import CotCacheError, load_cot_context
from jarvis_ext.cot.types import CotContext
from jarvis_ext.evidence import (
    EvidenceError,
    build_evidence_manifest,
)
from jarvis_ext.explanations import (
    ExplanationCacheError,
    ExplanationRecord,
    load_explanation,
)
from jarvis_ext.forecast import (
    ForecastError,
    ForecastStore,
    Scorecard,
    default_forecast_path,
    load_forecast_config,
    load_scorecard,
)
from jarvis_ext.history import (
    HistoryError,
    SnapshotComparison,
    SnapshotHistoryRecord,
    SnapshotStore,
    compare_snapshots,
    default_history_path,
    detect_changes,
)
from jarvis_ext.intel.config import (
    IntelFedConfig,
    IntelGoldConfig,
    load_intel_fed_config,
    load_intel_gold_config,
)
from jarvis_ext.intel.errors import IntelCacheError
from jarvis_ext.intel.fed.cache import load_fed_market_path
from jarvis_ext.intel.fed.service import apply_fed_market_path_staleness
from jarvis_ext.intel.fed.types import FedMarketPath
from jarvis_ext.intel.gold.cb_reserves import apply_staleness
from jarvis_ext.intel.gold.cross_currency import apply_cross_currency_staleness
from jarvis_ext.intel.paths import (
    default_cb_reserves_cache_path,
    default_cross_currency_cache_path,
    default_drivers_cache_path,
    default_fed_market_path_cache_path,
)
from jarvis_ext.intel.store import (
    load_cb_reserves,
    load_cross_currency,
    load_drivers,
)
from jarvis_ext.intel.types import (
    FX_STALE_AFTER_DAYS,
    CbReserves,
    CrossCurrencyGold,
    GoldDriver,
)
from jarvis_ext.monitor import (
    MonitorError,
    MonitorHealth,
    MonitorState,
    MonitorStateStore,
    SchedulingPolicy,
    default_monitor_state_path,
    evaluate_monitor_health,
    load_monitor_config,
)
from jarvis_ext.ohlc.cache import load_ohlc_context
from jarvis_ext.ohlc.config import OhlcConfig, load_ohlc_config
from jarvis_ext.ohlc.errors import OhlcCacheError
from jarvis_ext.ohlc.paths import default_ohlc_cache_path
from jarvis_ext.ohlc.service import apply_ohlc_staleness
from jarvis_ext.ohlc.types import OhlcContext
from jarvis_ext.review.analytics import analyze_outcomes
from jarvis_ext.review.diagnostics import (
    DecisionDiagnosticsReport,
    diagnose_snapshots,
)
from jarvis_ext.review.engine import summarize_outcomes
from jarvis_ext.review.types import OutcomeAnalytics
from jarvis_ext.security.redaction import redact_text
from jarvis_ext.signals import (
    ConvergenceInput,
    ConvergenceReport,
    evaluate_convergence,
)
from jarvis_ext.specialists import SynthesisError, analyze_snapshot
from jarvis_ext.specialists.types import MasterSynthesis
from jarvis_ext.ui.health import (
    TASK_NAMES,
    load_task_health,
    read_activity,
)
from jarvis_ext.ui.types import (
    ActivityEntry,
    AlertOverview,
    DashboardData,
    DashboardError,
    TaskHealth,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "jarvis.toml"
RECORD_LIMIT = 60
DIAGNOSTIC_LIMIT = 500
OUTCOME_LIMIT = 1_000
RECENT_CONDITION_LIMIT = 8
RECENT_TASK_LIMIT = 8


def _redacted_warning(prefix: str, exc: Exception, fallback: str) -> str:
    detail = redact_text(str(exc), limit=240) or fallback
    return f"{prefix}{detail}"


def load_snapshot_comparison(
    compare_id: int,
    *,
    history_store: SnapshotStore | None = None,
) -> tuple[SnapshotComparison | None, str | None]:
    if (
        isinstance(compare_id, bool)
        or not isinstance(compare_id, int)
        or compare_id < 1
        or compare_id > (1 << 63) - 1
    ):
        return None, "Comparison snapshot id must be a positive integer."
    try:
        store = history_store or SnapshotStore(default_history_path())
        base = store.get(compare_id)
        if base is None:
            return (
                None,
                f"Snapshot #{compare_id} was not found in saved history.",
            )
        current = store.latest()
        if current is None:
            return None, "No saved snapshot is available to compare."
        return compare_snapshots(base, current), None
    except (HistoryError, ValueError) as exc:
        detail = (
            redact_text(str(exc), limit=240)
            or "snapshot history could not be read"
        )
        return None, f"Snapshot comparison is unavailable: {detail}"


def load_dashboard(
    *,
    config_path: str | Path = CONFIG_PATH,
    history_store: SnapshotStore | None = None,
    alert_store: AlertStateStore | None = None,
    monitor_state_store: MonitorStateStore | None = None,
    now: Callable[[], datetime] | None = None,
    task_loader: Callable[[], tuple[TaskHealth, ...]] | None = None,
    activity_loader: Callable[[], tuple[ActivityEntry, ...]] | None = None,
    explanation_loader: Callable[[], ExplanationRecord | None] | None = None,
    cot_loader: Callable[[], CotContext | None] | None = None,
    cb_reserves_loader: Callable[[], CbReserves | None] | None = None,
    cross_currency_loader: (
        Callable[[], tuple[CrossCurrencyGold, ...] | None] | None
    ) = None,
    drivers_loader: (
        Callable[[], tuple[GoldDriver, ...] | None] | None
    ) = None,
    fed_market_path_loader: (
        Callable[[], FedMarketPath | None] | None
    ) = None,
    ohlc_loader: Callable[[], OhlcContext | None] | None = None,
    cme_loader: Callable[[], CmeContext | None] | None = None,
    forecast_scorecard_loader: (
        Callable[[], Scorecard | None] | None
    ) = None,
    companion_loader: (
        Callable[[], CompanionStatus | None] | None
    ) = None,
) -> DashboardData:
    warnings: list[str] = []
    clock = now or (lambda: datetime.now(timezone.utc))
    generated_at = clock()
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)

    try:
        config = load_monitor_config(config_path)
    except ValueError as exc:
        warnings.append(f"Configuration could not be loaded: {exc}")
        from jarvis_ext.monitor.config import MonitorConfig

        config = MonitorConfig()

    history = history_store or _build_history_store(warnings)
    records = ()
    diagnostic_records = ()
    diagnostics: DecisionDiagnosticsReport | None = None
    history_count = 0
    if history is not None:
        try:
            diagnostic_records = history.list(limit=DIAGNOSTIC_LIMIT)
            records = diagnostic_records[:RECORD_LIMIT]
            history_count = history.count()
            diagnostics = diagnose_snapshots(diagnostic_records)
        except (HistoryError, ValueError) as exc:
            warnings.append(f"Snapshot history is unavailable: {exc}")

    changes = (
        detect_changes(records[1], records[0])
        if len(records) >= 2
        else ()
    )
    latest_payload = _latest_payload(records[0] if records else None, warnings)
    evidence_manifest = None
    if latest_payload is not None:
        try:
            evidence_manifest = build_evidence_manifest(latest_payload)
        except EvidenceError as exc:
            warnings.append(f"Evidence manifest is unavailable: {exc}")

    synthesis: MasterSynthesis | None = None
    if latest_payload is not None:
        try:
            synthesis = analyze_snapshot(latest_payload)
        except SynthesisError as exc:
            warnings.append(f"Specialist synthesis is unavailable: {exc}")

    cached_explanation: ExplanationRecord | None = None
    cached_fresh = False
    loader = explanation_loader or load_explanation
    try:
        cached_explanation = loader()
    except ExplanationCacheError as exc:
        warnings.append(f"Master explanation cache is unavailable: {exc}")
    if cached_explanation is not None and records:
        cached_fresh = (
            cached_explanation.payload_sha256 == records[0].payload_sha256
        )

    outcomes = ()
    outcome_summary = {}
    outcome_analytics: tuple[OutcomeAnalytics, ...] = ()
    analog_report = None
    if history is not None:
        try:
            outcomes = history.list_outcomes(limit=OUTCOME_LIMIT)
            outcome_summary = summarize_outcomes(outcomes)
            if outcomes:
                outcome_analytics = analyze_outcomes(outcomes).horizons
        except (HistoryError, ValueError) as exc:
            warnings.append(f"Outcome history is unavailable: {exc}")
    if latest_payload is not None and records:
        try:
            analog_report = find_analogs(
                latest_payload,
                outcomes,
                snapshot_id=records[0].id,
            )
        except (AnalogError, ValueError) as exc:
            warnings.append(f"Historical analogs are unavailable: {exc}")

    cot_context: CotContext | None = None
    cot_load = cot_loader or load_cot_context
    try:
        cot_context = cot_load()
    except (CotCacheError, ValueError) as exc:
        warnings.append(f"COT context is unavailable: {exc}")

    try:
        intel_config = load_intel_gold_config(config_path)
    except ValueError as exc:
        warnings.append(f"Intel configuration could not be loaded: {exc}")
        intel_config = IntelGoldConfig()

    try:
        fed_config = load_intel_fed_config(config_path)
    except ValueError as exc:
        warnings.append(f"Fed intel configuration could not be loaded: {exc}")
        fed_config = IntelFedConfig()

    cb_reserves: CbReserves | None = None
    if cb_reserves_loader is not None:
        try:
            cb_reserves = cb_reserves_loader()
        except (IntelCacheError, ValueError) as exc:
            warnings.append(f"Central-bank reserves are unavailable: {exc}")
    else:
        cb_reserves = _load_cb_reserves(
            intel_config,
            generated_at,
            warnings,
        )

    cross_currency: tuple[CrossCurrencyGold, ...] = ()
    if cross_currency_loader is not None:
        try:
            cross_currency = tuple(cross_currency_loader() or ())
        except (IntelCacheError, ValueError) as exc:
            warnings.append(f"Cross-currency gold is unavailable: {exc}")
    else:
        cross_currency = _load_cross_currency(
            intel_config,
            generated_at,
            warnings,
        )

    drivers: tuple[GoldDriver, ...] = ()
    if drivers_loader is not None:
        try:
            drivers = tuple(drivers_loader() or ())
        except (IntelCacheError, ValueError) as exc:
            warnings.append(f"Gold market drivers are unavailable: {exc}")
    else:
        drivers = _load_drivers(intel_config, warnings)

    fed_market_path: FedMarketPath | None = None
    if fed_market_path_loader is not None:
        try:
            fed_market_path = fed_market_path_loader()
        except (IntelCacheError, ValueError) as exc:
            warnings.append(f"Fed market path is unavailable: {exc}")
    else:
        fed_market_path = _load_fed_market_path(
            fed_config,
            generated_at,
            warnings,
        )

    ohlc_config: OhlcConfig | None
    try:
        ohlc_config = load_ohlc_config(config_path)
    except ValueError as exc:
        warnings.append(
            "OHLC configuration could not be loaded: "
            + (redact_text(str(exc), limit=240) or "invalid configuration")
        )
        ohlc_config = None
    ohlc_context: OhlcContext | None = None
    if ohlc_loader is not None:
        try:
            ohlc_context = ohlc_loader()
        except (OhlcCacheError, ValueError) as exc:
            warnings.append(
                "Daily OHLC is unavailable: "
                + (redact_text(str(exc), limit=240) or "invalid cache")
            )
    elif ohlc_config is not None:
        ohlc_context = _load_ohlc(
            ohlc_config,
            generated_at,
            warnings,
        )

    cme_config: CmeConfig | None
    try:
        cme_config = load_cme_config(config_path)
    except ValueError as exc:
        warnings.append(
            _redacted_warning(
                "CME configuration could not be loaded: ",
                exc,
                "invalid configuration",
            )
        )
        cme_config = None
    cme_context: CmeContext | None = None
    if cme_loader is not None:
        try:
            cme_context = cme_loader()
        except (CmeCacheError, ValueError) as exc:
            warnings.append(
                _redacted_warning(
                    "CME market context is unavailable: ",
                    exc,
                    "invalid cache",
                )
            )
    elif cme_config is not None:
        cme_context = _load_cme(
            cme_config,
            generated_at,
            warnings,
        )

    forecast_scorecard = _load_forecast_scorecard(
        config_path,
        forecast_scorecard_loader,
        warnings,
    )
    convergence = _build_convergence(
        records[0] if records else None,
        latest_payload,
        cot_context,
        cb_reserves,
        cross_currency,
        drivers,
    )
    companion = _load_companion(
        config_path,
        companion_loader,
        warnings,
        now,
    )

    alerts = _build_alerts(
        alert_store or _build_alert_store(warnings),
        warnings,
    )
    monitor = _build_monitor(monitor_state_store, warnings)
    try:
        decision = SchedulingPolicy(config.schedule).evaluate(
            now=generated_at,
            state=monitor,
            latest=records[0] if records else None,
        )
    except (MonitorError, ValueError) as exc:
        raise DashboardError(
            f"monitor schedule could not be evaluated: {exc}"
        ) from exc
    monitor_health: MonitorHealth | None
    try:
        monitor_health = evaluate_monitor_health(
            now=generated_at,
            state=monitor,
            session=decision.session,
            params=config.health.health_parameters(),
            schedule_reason=decision.reason,
        )
    except ValueError as exc:
        warnings.append(f"Monitor health is unavailable: {exc}")
        monitor_health = None

    tasks = _build_tasks(task_loader, warnings)
    activity = _build_activity(activity_loader, warnings)
    return DashboardData(
        generated_at=generated_at.isoformat(timespec="seconds"),
        config=config,
        history_count=history_count,
        records=records,
        latest_payload=latest_payload,
        changes=changes,
        outcomes=outcomes,
        outcome_summary=outcome_summary,
        outcome_analytics=outcome_analytics,
        diagnostics=diagnostics,
        synthesis=synthesis,
        evidence_manifest=evidence_manifest,
        analog_report=analog_report,
        cot_context=cot_context,
        cb_reserves=cb_reserves,
        cross_currency=cross_currency,
        drivers=drivers,
        fed_market_path=fed_market_path,
        ohlc=ohlc_context,
        cme=cme_context,
        master_explanation=cached_explanation,
        master_explanation_fresh=cached_fresh,
        forecast_scorecard=forecast_scorecard,
        convergence=convergence,
        companion=companion,
        alerts=alerts,
        monitor_state=monitor,
        decision=decision,
        monitor_health=monitor_health,
        tasks=tasks,
        activity=activity,
        warnings=tuple(warnings),
    )


def _load_cb_reserves(
    intel_config: IntelGoldConfig,
    generated_at: datetime,
    warnings: list[str],
) -> CbReserves | None:
    try:
        path = default_cb_reserves_cache_path(intel_config.cache_dir)
        cached = load_cb_reserves(path)
        if cached is None:
            return None
        return apply_staleness(
            cached,
            now=generated_at,
            stale_after_days=intel_config.stale_after_days,
        )
    except (IntelCacheError, ValueError) as exc:
        warnings.append(f"Central-bank reserves are unavailable: {exc}")
        return None


def _load_cross_currency(
    intel_config: IntelGoldConfig,
    generated_at: datetime,
    warnings: list[str],
) -> tuple[CrossCurrencyGold, ...]:
    try:
        path = default_cross_currency_cache_path(intel_config.cache_dir)
        cached = load_cross_currency(path)
        if cached is None:
            return ()
        return apply_cross_currency_staleness(
            cached,
            now=generated_at,
            stale_after_days=FX_STALE_AFTER_DAYS,
        )
    except (IntelCacheError, ValueError) as exc:
        warnings.append(f"Cross-currency gold is unavailable: {exc}")
        return ()


def _load_drivers(
    intel_config: IntelGoldConfig,
    warnings: list[str],
) -> tuple[GoldDriver, ...]:
    try:
        path = default_drivers_cache_path(intel_config.cache_dir)
        return load_drivers(path) or ()
    except (IntelCacheError, ValueError) as exc:
        warnings.append(f"Gold market drivers are unavailable: {exc}")
        return ()


def _load_fed_market_path(
    fed_config: IntelFedConfig,
    generated_at: datetime,
    warnings: list[str],
) -> FedMarketPath | None:
    if not fed_config.enabled:
        return None
    try:
        path = default_fed_market_path_cache_path(fed_config.cache_dir)
        cached = load_fed_market_path(path)
        if cached is None:
            return None
        return apply_fed_market_path_staleness(
            cached,
            now=generated_at,
            stale_after_days=fed_config.stale_after_days,
        )
    except (IntelCacheError, ValueError) as exc:
        warnings.append(f"Fed market path is unavailable: {exc}")
        return None


def _load_ohlc(
    ohlc_config: OhlcConfig,
    generated_at: datetime,
    warnings: list[str],
) -> OhlcContext | None:
    if not ohlc_config.enabled:
        return None
    try:
        path = default_ohlc_cache_path(ohlc_config.cache_dir)
        cached = load_ohlc_context(
            path,
            max_bars=ohlc_config.outputsize,
        )
        if cached is None:
            return None
        return apply_ohlc_staleness(
            cached,
            now=generated_at,
            stale_after_days=ohlc_config.stale_after_days,
        )
    except (OhlcCacheError, ValueError) as exc:
        warnings.append(
            "Daily OHLC is unavailable: "
            + (redact_text(str(exc), limit=240) or "invalid cache")
        )
        return None


def _load_cme(
    cme_config: CmeConfig,
    generated_at: datetime,
    warnings: list[str],
) -> CmeContext | None:
    if not cme_config.enabled:
        return None
    try:
        path = default_cme_cache_path(cme_config.cache_dir)
        cached = load_cme_context(path)
        if cached is None:
            return None
        return apply_cme_staleness(
            cached,
            now=generated_at,
            stale_after_days=cme_config.stale_after_days,
        )
    except (CmeCacheError, ValueError) as exc:
        warnings.append(
            _redacted_warning(
                "CME market context is unavailable: ",
                exc,
                "invalid cache",
            )
        )
        return None


def _load_companion(
    config_path: str | Path,
    loader: Callable[[], CompanionStatus | None] | None,
    warnings: list[str],
    now: Callable[[], datetime] | None = None,
) -> CompanionStatus | None:
    try:
        if loader is not None:
            return loader()
        config = load_companion_config(config_path)
        return CompanionService(config, now=now).status()
    except Exception as exc:
        warnings.append(
            "Companion status is unavailable: "
            + redact_text(str(exc), limit=240)
        )
        return None


def _load_forecast_scorecard(
    config_path: str | Path,
    loader: Callable[[], Scorecard | None] | None,
    warnings: list[str],
) -> Scorecard | None:
    if loader is not None:
        try:
            return loader()
        except (ForecastError, ValueError) as exc:
            warnings.append(f"Forecast scorecard is unavailable: {exc}")
            return None
    try:
        forecast_config = load_forecast_config(config_path)
        if not forecast_config.enabled:
            return None
        path = default_forecast_path(forecast_config.db_path)
        return load_scorecard(ForecastStore(path))
    except (ForecastError, ValueError) as exc:
        warnings.append(f"Forecast scorecard is unavailable: {exc}")
        return None


def _build_convergence(
    record: SnapshotHistoryRecord | None,
    latest_payload: dict[str, Any] | None,
    cot_context: CotContext | None,
    cb_reserves: CbReserves | None,
    cross_currency: tuple[CrossCurrencyGold, ...],
    drivers: tuple[GoldDriver, ...],
) -> ConvergenceReport:
    payload = latest_payload or {}
    technical = _dict(payload.get("technical"))
    macro = {
        str(item.get("key")): item
        for item in payload.get("macro", [])
        if isinstance(item, dict) and item.get("key")
    } if isinstance(payload.get("macro"), list) else {}
    weekly = _dict(payload.get("weekly_context"))
    four_hour = _dict(payload.get("four_hour_context"))
    news = _dict(payload.get("news_context"))
    surprise = _dict(payload.get("surprise_context"))
    dxy = macro.get("DXY", {})
    us10y = macro.get("US10Y", {})
    us2y = macro.get("US2Y", {})

    news_categories = _news_categories(news.get("category_coverage"))
    surprise_directions = _surprise_directions(surprise.get("events"))
    news_available = _context_available(
        news,
        bool(news.get("items") or news_categories),
    )
    surprise_available = _context_available(
        surprise,
        bool(surprise_directions),
    )
    cb_state = (
        cb_reserves.state.value if cb_reserves is not None else None
    )
    cross_available, cross_state = _aggregate_context_state(
        tuple(entry.state.value for entry in cross_currency)
    )
    driver_available, driver_state = _aggregate_context_state(
        tuple(driver.state.value for driver in drivers)
    )
    price_change = _number_or_none(technical.get("change_pct"))
    if price_change is None and record is not None:
        price_change = _number_or_none(record.change_pct)
    regime = technical.get("regime")
    if not isinstance(regime, str) or not regime.strip():
        regime = record.regime if record is not None else None
    as_of = technical.get("as_of")
    if not isinstance(as_of, str) or not as_of.strip():
        as_of = record.generated_at if record is not None else None

    return evaluate_convergence(
        ConvergenceInput(
            symbol=record.symbol if record is not None else "XAU/USD",
            as_of=as_of,
            price_change_pct=price_change,
            technical_regime=regime,
            weekly_alignment=_string_or_none(weekly.get("alignment")),
            four_hour_alignment=_string_or_none(four_hour.get("alignment")),
            dxy_percent_change=_number_or_none(dxy.get("percent_change")),
            us10y_change_bps=_number_or_none(us10y.get("change_bps")),
            us2y_change_bps=_number_or_none(us2y.get("change_bps")),
            cot_available=cot_context is not None,
            cot_net_change=(
                _number_or_none(cot_context.noncommercial_net_change)
                if cot_context is not None
                else None
            ),
            news_available=news_available,
            news_categories=news_categories,
            surprise_available=surprise_available,
            surprise_directions=surprise_directions,
            cb_reserves_available=cb_state in ("ok", "stale"),
            cb_reserves_state=cb_state,
            cross_currency_available=cross_available,
            cross_currency_state=cross_state,
            drivers_available=driver_available,
            drivers_state=driver_state,
        )
    )


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _string_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _number_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _context_available(
    section: dict[str, Any],
    fallback: bool,
) -> bool:
    flag = section.get("available")
    return flag if isinstance(flag, bool) else fallback


def _news_categories(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    categories = []
    for entry in value:
        if isinstance(entry, dict):
            category = entry.get("category")
            if isinstance(category, str) and category.strip():
                categories.append(category.strip())
    return tuple(categories)


def _surprise_directions(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    directions = []
    for entry in value:
        if isinstance(entry, dict):
            direction = entry.get("direction")
            if isinstance(direction, str) and direction.strip():
                directions.append(direction.strip())
    return tuple(directions)


def _aggregate_context_state(
    states: tuple[str, ...],
) -> tuple[bool, str | None]:
    usable = tuple(state for state in states if state in ("ok", "stale"))
    if not usable:
        return False, None
    return True, "stale" if all(state == "stale" for state in usable) else "ok"


def _build_history_store(warnings: list[str]) -> SnapshotStore | None:
    try:
        return SnapshotStore(default_history_path())
    except (HistoryError, ValueError) as exc:
        warnings.append(f"Snapshot history path is unavailable: {exc}")
        return None


def _build_alert_store(warnings: list[str]) -> AlertStateStore | None:
    try:
        return AlertStateStore(default_alert_state_path())
    except (AlertError, ValueError) as exc:
        warnings.append(f"Alert state path is unavailable: {exc}")
        return None


def _build_alerts(
    store: AlertStateStore | None,
    warnings: list[str],
) -> AlertOverview:
    if store is None:
        return AlertOverview()
    try:
        conditions = store.list_conditions(limit=RECENT_CONDITION_LIMIT)
        condition_count = store.condition_count()
        pending_count = store.pending_count()
        last_sent = store.latest_sent_at()
    except (AlertError, ValueError) as exc:
        warnings.append(f"Alert state is unavailable: {exc}")
        return AlertOverview()
    return AlertOverview(
        conditions=conditions,
        condition_count=condition_count,
        pending_count=pending_count,
        last_sent_at=last_sent.isoformat() if last_sent else None,
        telegram_enabled=telegram_configured(),
    )


def _build_monitor(
    store: MonitorStateStore | None,
    warnings: list[str],
) -> MonitorState:
    if store is None:
        try:
            store = MonitorStateStore(default_monitor_state_path())
        except (MonitorError, ValueError) as exc:
            warnings.append(f"Monitor state path is unavailable: {exc}")
            return MonitorState()
    try:
        return store.load()
    except (MonitorError, ValueError) as exc:
        warnings.append(f"Monitor state is unavailable: {exc}")
        return MonitorState()


def _latest_payload(
    record: SnapshotHistoryRecord | None,
    warnings: list[str],
) -> dict[str, Any] | None:
    if record is None:
        return None
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, json.JSONDecodeError) as exc:
        warnings.append(f"Latest snapshot payload is invalid: {exc}.")
        return None
    if not isinstance(payload, dict):
        warnings.append("Latest snapshot payload is not an object.")
        return None
    return payload


def _build_tasks(
    loader: Callable[[], tuple[TaskHealth, ...]] | None,
    warnings: list[str],
) -> tuple[TaskHealth, ...]:
    if loader is None:
        try:
            return load_task_health(TASK_NAMES)
        except Exception as exc:
            warnings.append(f"Task health is unavailable: {exc}.")
            return tuple(
                TaskHealth(name=name, error="Task health is unavailable.")
                for name in TASK_NAMES
            )
    try:
        return loader()
    except Exception as exc:
        warnings.append(f"Task health is unavailable: {exc}.")
        return ()


def _build_activity(
    loader: Callable[[], tuple[ActivityEntry, ...]] | None,
    warnings: list[str],
) -> tuple[ActivityEntry, ...]:
    if loader is None:
        try:
            return read_activity(limit=RECENT_TASK_LIMIT)
        except Exception as exc:
            warnings.append(f"Launcher activity is unavailable: {exc}.")
            return ()
    try:
        return loader()
    except Exception as exc:
        warnings.append(f"Launcher activity is unavailable: {exc}.")
        return ()


__all__ = [
    "CONFIG_PATH",
    "load_dashboard",
]

# ARCHITECTURE — JARVIS AI

> **Status legend:** `PLANNED` = designed, not built. `IMPLEMENTED` = built and verified.
> As of the news/timeframe specialist slice, engine wiring, the price/macro/calendar/news/release adapters, the deterministic TA core, **Gold Snapshot v6**, **scheduled-event risk**, **news context**, **release-surprise context**, **observed post-release moves**, **local snapshot history**, **snapshot outcome review**, **deterministic outcome analytics (calibration + patterns)**, **scheduled monitor runs**, **local-first alerts with priority tiers and escalation**, **adaptive session-aware scheduling**, the **Gold specialist agent**, the **nine-view deterministic specialist panel with family-based consensus + master synthesis**, **deterministic phrase routing + focused specialist agents (news and regime included)**, the **cached master explanation**, the **deterministic explanation output
guard**, the **read-only decision diagnostics and dashboard panel**, the **one-pass citation repair**, the **read-only sensitivity gate report**, the **deterministic evidence manifest + citation audit**,
**historical +1d analog matching**, **official CFTC COT positioning context**, **hidden scheduled-task execution**,
**daily outcome refresh**, the **local dashboard with read-only default panels (interactive saved-close chart,
evidence-source, analog, COT, and companion status panels) plus guarded loopback Q&A and opt-in companion-memory
and companion-transcript actions plus opt-in companion-approval list/approve/deny actions (with optional low/medium remember) plus opt-in companion-permission list/revoke actions**, **P1a/P1b gold intelligence** (`jarvis_ext/intel/`, ADR-062/ADR-063), **P2 forecast journal + context-only convergence** (`jarvis_ext/forecast/`, `jarvis_ext/signals/`, ADR-065/ADR-066), **default-off P3 companion approvals/policy + offline Windows SAPI/opt-in local Kokoro TTS and SAPI STT** (`jarvis_ext/companion/`, ADR-067/ADR-069/ADR-075), **default-off local companion memory** (`jarvis_ext/companion/memory.py`, ADR-068), and **config-gated companion-memory prompt context**
(`jarvis_ext/companion/context.py`, ADR-069), and **default-off local companion transcript persistence** 
(`jarvis_ext/companion/transcripts.py`, ADR-077), and **shared cross-process Twelve Data rate limiting** (`jarvis_ext/data/rate_limit.py`, ADR-078), and **loopback-only local snapshot Q&A** (`jarvis_ext/ui/qa.py` + `POST /api/qa`, ADR-079), **guarded loopback companion-memory actions** (`jarvis_ext/ui/memory.py` + `POST /api/companion/memory/list|add|delete`, ADR-085), **guarded loopback companion-transcript read/search/delete actions** (`jarvis_ext/ui/transcripts.py` + `POST /api/companion/transcript/list|search|delete`, ADR-086), **guarded loopback companion-approval list/approve/deny actions** (`jarvis_ext/ui/approvals.py` + `POST /api/companion/approval/list|approve|deny`, ADR-087; optional low/medium remember, ADR-089), **guarded loopback companion-permission list/revoke actions** (`jarvis_ext/ui/permissions.py` + `POST /api/companion/permission/list|revoke`, ADR-088), **cached context-only Fed market-path intelligence** (`jarvis_ext/intel/fed/` + `jarvis intel fed` + read-only dashboard panel, ADR-080), **bounded cached daily OHLC context** (`jarvis_ext/ohlc/` + `jarvis ohlc` + daily OHLC candlestick dashboard panel with progressive client-side zoom/pan/tooltip controls and server-SVG fallback, ADR-091/ADR-093), and **opt-in manual cached CME market context** (`jarvis_ext/cme/` + `jarvis cme` + read-only dashboard panel, ADR-092; local loopback session service only, explicit owner risk acceptance) are **IMPLEMENTED** (the
registered monitor task keeps its 15-minute heartbeat; both scheduled tasks run through `pythonw.exe`; re-registered
elevated on 2026-12-08); every item marked **PLANNED** is not built.

---

## 1. Foundation: OpenJarvis (IMPLEMENTED — clone at `openjarvis/` or `ref/openjarvis/`, @ 2e3203b, verified)

OpenJarvis is the upstream framework (Apache-2.0). Its primitives we intend to reuse:

| Primitive | Provides | We reuse for |
|---|---|---|
| Engine | `InferenceEngine` ABC → llama.cpp, Ollama, etc.; hardware auto-detect | Local LFM3 inference |
| Memory | `MemoryBackend` ABC → SQLite/FTS5 (default), FAISS, BM25, Hybrid | Trading memory (future); companion memory uses its own SQLite store (ADR-068) |
| Agentic Logic | `BaseAgent` ABC; Orchestrator, Operative, MonitorOperative | Specialist agents + master |
| Tools | `BaseTool` ABC; MCP layer | Deterministic TA/data tools |
| Scheduler | `TaskScheduler` (cron/interval/once), SQLite run logs, MCP tools | Adaptive monitoring via external Windows Task Scheduler + local due gate |
| EventBus | pub/sub | Pipeline signalling |
| SDK / API | `Jarvis` Python SDK, FastAPI + SSE | Interface + alerts |

Rule: **extend via registries/ABCs; do not fork the core.**

Verified source evidence (see `RESEARCH.md` §7): `llamacpp` engine (`engine/openai_compat_engines.py:11`), `TaskScheduler` (`scheduler/scheduler.py:77`), `MemoryService`/`FactStoreRegistry("local")` (`memory/`), `OrchestratorAgent` (`agents/orchestrator.py:64`), MCP (`mcp/`), `Jarvis` SDK (`sdk.py:124`), and a first-class **Telegram channel** (`channels/telegram.py`).

**Reusable as-is:** Telegram alerts via `channels/telegram.py`; macro/calendar via `tools/fx_macro.py` (USD free).

**Implemented wiring:** `LlamaCppEngine` → `http://127.0.0.1:8080/v1` (model `lfm3`) via `config/jarvis.toml`; verified 2026-12-02.

## 2. Our extension package (IMPLEMENTED v0 subset; remaining PLANNED)

Implemented now:

```
jarvis_ext/
  db.py                  # shared SQLite connections, WAL + busy_timeout, bounded write retries (ADR-055)
  data/price.py          # PriceProvider protocol + quote/bar/series types + validation
  data/twelve_data.py    # TwelveDataProvider (free-tier, credential-safe)
  data/rate_limit.py     # shared SQLite rolling Twelve Data limiter, 8 credits/60.5s (ADR-078)
  data/yahoo.py          # YahooChartProvider (DXY chart feed; undocumented endpoint, accepted risk per ADR-056)
  data/h15.py            # FedH15MacroProvider (official H.15 XML zip yields, T+1, ADR-074; skips ND/-9999 missing sentinels, ADR-081)
  data/treasury.py       # TreasuryMacroProvider (official daily CSV yields/bill fallback, T+0, ADR-074)
  data/eia.py            # EiaMacroProvider (official EIA API v2 WTI, environment-only key, ADR-074)
  data/macro.py          # MacroProvider + MacroSpec + routed/fallback composition + DXY/OIL/yield mapping
  data/calendar.py       # CalendarProvider + ShowMyTrades/FXMacroData adapters + fallback
  data/news.py           # NewsProvider + RSS/Atom aggregation + optional GDELT
  data/releases.py       # ReleaseProvider/ReleaseEvent + keyless biquote actual/forecast adapter
  data/cot.py            # CFTC Legacy Futures Only gold COT adapter (official, keyless)
  data/__init__.py       # provider composition roots, including get_cot_provider()
  ta/types.py            # TAParameters + deterministic analysis result types
  ta/indicators.py       # pure SMA/EMA/RSI/ATR/ADX/Bollinger/swing/ROC functions
  ta/engine.py           # analyze(series) -> trend/momentum/volatility/structure/regime
  ta/profiles.py         # explicit interval profiles + resolve_ta_parameters()
  snapshot/types.py      # Bias/Confidence/evidence/quality + news/surprise/reaction context
  snapshot/events.py     # deterministic scheduled-event risk
  snapshot/news.py       # deterministic relevance/category/ranking for headlines
  snapshot/surprises.py  # deterministic actual-vs-forecast release context
  snapshot/reactions.py  # deterministic observed post-release moves from 15m bars
  snapshot/engine.py     # deterministic Gold Snapshot synthesis and decision rules
  snapshot/format.py     # console daily-briefing renderer
  snapshot/run.py        # shared provider composition root: build_snapshot()
  history/types.py       # SnapshotHistoryRecord + SnapshotChange + SnapshotOutcome + retention parameters
  history/store.py       # SQLite snapshot history + outcomes (schema v2, WAL, dedupe, pruning)
  history/records.py     # GoldSnapshot -> summary record + canonical JSON/SHA-256
  history/changes.py     # deterministic record-to-record change detection
  history/paths.py       # default DB path + JARVIS_SNAPSHOT_DB override
  review/types.py        # OutcomeParameters/Report/Stats + analytics dataclasses + horizon parsing
  review/engine.py       # deterministic baseline/target measurement + summaries
  review/analytics.py    # Wilson calibration + context-pattern analytics (read-only)
  review/diagnostics.py  # read-only decision-block diagnostics + gate pass rates
  review/sensitivity.py  # read-only near-miss classes + parameter threshold headroom
  review/format.py       # text/JSON outcome-review, analytics, diagnostics, and sensitivity rendering
  alerts/types.py        # Alert/AlertReport/DeliveryResult + severity/priority ranking
  alerts/policy.py       # priority mapping + fingerprint + per-tier cooldowns
  alerts/state.py        # SQLite delivery + condition state (schema v2, shared db seam, ADR-057)
  alerts/sinks.py        # JSONL log sink + optional Telegram sink
  alerts/paths.py        # default state/log paths + env overrides + repo guard
  alerts/service.py      # routing, escalation, delivery, and retries
  monitor/config.py      # [monitor]/[schedule]/[health]/[alerts] TOML parsing + validation
  monitor/runner.py      # MonitorRunner: due gate, health, build, save, detect, alert
  monitor/schedule.py    # deterministic session/event/budget due policy
  monitor/health.py      # deterministic health/staleness + synthetic operational alerts
  monitor/state.py       # SQLite monitor state schema v2 (runs/credits/errors/breach)
  monitor/paths.py       # default monitor-state DB path + env override + repo guard
  monitor/errors.py      # MonitorError
  security/redaction.py  # shared secret redaction for logs/errors/tool/HTTP text
  security/untrusted.py  # bounded, labeled, redacted external text (ADR-082)
  security/hostguard.py  # loopback Host/Origin validation for the dashboard
  ui/types.py            # read-only DashboardData/AlertOverview/TaskHealth/ActivityEntry
  ui/data.py             # assemble history/outcomes/alerts/monitor/task/log state
  ui/health.py           # hidden task-health probe + launcher-log activity
  ui/qa.py               # latest-snapshot local Q&A: deterministic route + local LLM, no tools/memory/writes (ADR-079)
  ui/memory.py           # guarded companion-memory action service over CompanionMemoryService (ADR-085)
  ui/transcripts.py      # guarded companion-transcript read/search/delete over CompanionTranscriptService (ADR-086)
  ui/approvals.py        # guarded companion-approval list/approve/deny over CompanionService (ADR-087; optional low/medium remember, ADR-089)
  ui/permissions.py      # guarded companion-permission list/revoke over CompanionService (ADR-088)
  ui/render.py           # escaped server-rendered HTML
  ui/server.py           # loopback ThreadingHTTPServer + JSON/CSS routes + headers + guarded POST Q&A/memory/transcript/approval/permission routes
  ui/static/dashboard.css# local-only data-dense dashboard styles
  ui/static/dashboard.js # local interactive saved-close chart, interactive daily OHLC chart, + idle-aware refresh
  agents/gold.py         # GoldAgent: one deterministic snapshot prefetch + model explanation
  agents/prompt_context.py # field-level untrusted wrapping for prompt payloads/manifests (ADR-083)
  agents/master.py       # MasterAgent: GoldAgent + deterministic specialist synthesis prompt
  agents/focused.py      # Technical/UsdRates/Events/Risk agents: MasterAgent + selected views
  agents/__init__.py     # registers/exports Gold, Master, Technical, USD/Rates, Events, Risk
  routing/router.py      # ordered phrase rules -> RouteDecision (deterministic, no model)
  routing/__init__.py    # public routing API
  specialists/types.py   # SpecialistView + MasterSynthesis (frozen, JSON-ready)
  specialists/analysis.py# deterministic panel from one snapshot + non-averaging synthesis
  specialists/format.py  # text/JSON renderers for the synthesis
  specialists/__init__.py# public specialist API
  evidence/types.py      # EvidenceSource/EvidenceManifest/CitationAudit
  evidence/manifest.py   # deterministic snapshot sources + citation audit
  evidence/__init__.py   # public evidence API
  analogs/types.py       # AnalogMatch/AnalogReport (frozen, JSON-ready)
  analogs/analysis.py    # deterministic +1d matching with broadening
  analogs/__init__.py    # public analog API
  cot/types.py           # CotContext/CotWeek/cache schema (context only)
  cot/analysis.py        # deterministic latest/prior COT metrics + lag warnings
  cot/store.py           # atomic local cot_context.json save/load
  cot/paths.py           # JARVIS_COT_CACHE_PATH + repo-path guard
  cot/format.py          # text renderer
  cot/__init__.py        # public COT API
  explanations/types.py  # validated cached ExplanationRecord (schema v2, v1-compatible)
  explanations/paths.py  # JARVIS_MASTER_EXPLANATION_PATH + repo-path guard
  explanations/store.py  # atomic save/load of master_explanation.json
  explanations/__init__.py# public cache API
  intel/types.py         # Provenance/DataState/SourceRef + CbReserves context types
  intel/errors.py        # IntelError/IntelProviderError/IntelCacheError
  intel/config.py        # [intel.gold] + [intel.fed] config loading + validation
  intel/paths.py         # JARVIS_INTEL_CACHE_DIR + cache paths + repo guard
  intel/store.py         # atomic versioned intel cache save/load
  intel/gold/cb_reserves.py # keyless IMF IRFCL SDMX provider, parser, states, staleness
  intel/gold/cross_currency.py # keyless ECB EXR crosses on latest common gold/FX date
  intel/gold/drivers.py  # deterministic 30-return Pearson correlations
  intel/gold/service.py  # GoldContextService build/cache/refresh composition
  intel/gold/format.py   # gold context text renderer
  intel/fed/types.py     # Fed window/EFFR/report/cache types, provenance, validation constants
  intel/fed/mpt.py       # keyless Atlanta Fed MPT streaming XLSX parser/provider
  intel/fed/effr.py      # keyless NY Fed EFFR CSV parser/provider
  intel/fed/cache.py     # atomic fed_market_path.json cache with path guards
  intel/fed/service.py   # refresh, staleness, missing/error handling, window composition
  intel/fed/format.py    # Fed market-path text renderer
  intel/__init__.py      # public intel API
  ohlc/types.py          # OhlcContext/PriceBar validators, cache record, bounds constants
  ohlc/cache.py          # atomic ohlc_daily.json cache with path/max-bars guards
  ohlc/service.py        # one-call Twelve Data daily refresh, staleness, redaction
  ohlc/paths.py          # repo-safe cache path resolution + env override
  ohlc/format.py         # daily OHLC text renderer
  ohlc/config.py         # [ohlc] config loading
  ohlc/errors.py         # typed cache/provider errors
  cme/types.py           # CmeContext/Gold/Fedwatch/SOFR validators, cache record, bounds
  cme/parsing.py         # bounded payload parsers dropping third-party fields
  cme/provider.py        # loopback-only stdlib HTTP provider, fixed paths/guards
  cme/service.py         # manual refresh, partial sections, staleness, redaction
  cme/cache.py           # atomic cme_context.json cache refusing error states
  cme/paths.py           # repo-safe cache path resolution + env override
  cme/format.py          # cached CME text renderer
  cme/config.py          # [cme] config loading
  cme/errors.py          # typed cache/provider errors
  forecast/types.py      # Forecast/Rule/Resolution/Scorecard validators
  forecast/config.py     # [forecast] config loading
  forecast/rules.py      # fixed gold_direction_5d v1 rule + deterministic IDs
  forecast/store.py      # append-only SQLite journal on shared db seam
  forecast/resolve.py    # deterministic YES/NO/VOID resolution
  forecast/scorecard.py  # minimum-sample Brier/Wilson scorecard
  forecast/service.py    # saved-snapshot issuance/resolution composition
  forecast/format.py     # text/JSON renderers
  signals/types.py       # ConvergenceInput/Report + context-only notice
  signals/convergence.py # deterministic mappings, conflicts, bounds, stable key
  signals/format.py      # text/JSON renderers
  signals/alerts.py      # bounded conflict alert builder
  companion/config.py    # [companion] config loading/validation
  companion/errors.py    # shared CompanionError
  companion/paths.py     # repo-path/:memory: guards + default local DB paths
  companion/policy.py    # tiers, allowlist, permission-memory decisions
  companion/approvals.py # SQLite approvals/permissions/audit + redaction + service
  companion/memory.py    # explicit SQLite facts/preferences + search/audit/redaction
  companion/transcripts.py # default-off SQLite completed converse transcripts + search/audit
  companion/voice.py     # LocalVoice: SAPI default + opt-in local Kokoro TTS
  companion/format.py    # text/JSON companion renderers
  companion/stt.py       # fixed PowerShell Windows SAPI local STT (WAV file + mic)
  companion/context.py   # bounded redacted companion-memory prompt block
  tools/market_price.py  # BaseTool -> ToolRegistry "market_price" (injected PriceProvider)
  tools/macro.py         # BaseTool -> ToolRegistry "macro" (injected MacroProvider)
  tools/calendar.py      # BaseTool -> ToolRegistry "economic_calendar" (injected CalendarProvider)
  tools/news.py          # BaseTool -> ToolRegistry "news" (injected NewsProvider)
  tools/technical.py     # BaseTool -> ToolRegistry "technical_analysis" (injected PriceProvider)
  tools/gold_snapshot.py # BaseTool -> ToolRegistry "gold_snapshot" (fetch + build + JSON)
  __main__.py            # doctor / price / macro / calendar / news / surprises / cot / intel gold / intel fed / ohlc / forecast / signals / companion (including memory and transcript) / ta / snapshot / synthesize / explain / route / history / review outcomes / review analytics / review diagnostics / review sensitivity / monitor / dashboard / ask launcher (ask --agent gold|master|technical|usd_rates|events|news|risk|regime|auto)
```

Planned:

```
jarvis_ext/
  modes/       ModeManager, personas, tool-permission gating, memory namespaces
  data/        geopolitics adapters (no cme-fedwatch/FedWatch scraping)
  tools/       advanced TA (cross-market divergence, deeper economic surprise)
  specialists/ deeper context opinions (the deterministic nine-view panel exists today)
  agents/      Forex, USD/DXY, News, Economic, Fed, Risk, Regime, Global (master synthesis IMPLEMENTED)
  pipeline/    Observe→Validate→Detect→Classify→Investigate→Analyze→Synthesize→Decide→Explain→Alert→Record→Review
  alerts/      desktop delivery (local log, dedup, priority routing, escalation, retry; Telegram IMPLEMENTED)
  monitor/     calendar-polled event refresh and richer adaptive policy (15-minute heartbeat + due gate IMPLEMENTED)
  memory/      separate trading vs companion collections; durable pattern evaluation
  ui/          dashboard Q&A + opt-in companion actions + daily OHLC candlestick panel with progressive client-side zoom/pan/tooltip and server-SVG fallback IMPLEMENTED (read-only GET dashboard + interactive saved-close chart IMPLEMENTED; richer visualizations PLANNED)
```

## 3. Data adapters (IMPLEMENTED v0 subset; remaining PLANNED)

Provider-independent, one interface each. Primary / fallback:

| Need | Primary | Fallback | Notes |
|---|---|---|---|
| Gold/FX price | Twelve Data (free 800/day, 8 credits/min) | yfinance, Stooq | **IMPLEMENTED** (`market_price`); `1day`/`1week`/`4h` verified for Gold; shared 8-credit/60.5s rolling limiter (ADR-078); fallbacks PLANNED |
| Yields | Fed H.15 release XML zip (`RIFLGFCY02_N.B`/`05_N.B`/`10_N.B`/`30_N.B`, `RIFSGFSM03_N.B`) | US Treasury daily par-yield/bill CSVs | **IMPLEMENTED** (`macro`, ADR-074); keyless public-domain sources; H.15 T+1 in-memory runtime cache, Treasury T+0 fallback, 13W labeled bank-discount basis; parser skips `OBS_STATUS="ND"`/`OBS_VALUE="-9999"` missing sentinels while preserving legitimate negative yields (ADR-081); SPX `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT` |
| DXY proxy | Yahoo `DX-Y.NYB` | none | **IMPLEMENTED** (`macro`); undocumented keyless endpoint kept as an accepted risk (ADR-056); unofficial/delayed feed — label as proxy, never official ICE DXY |
| WTI oil | EIA API v2 `PET.RWTC.D` (`EIA_API_KEY` env only) | none | **IMPLEMENTED** (`macro`, ADR-074); credential-safe missing-key error; no FRED provider remains |
| Econ calendar | ShowMyTrades public API | FXMacroData USD API | **IMPLEMENTED** (`economic_calendar` + Gold Snapshot event risk); fallback only on provider failure; attribution/ToS open; Forex Factory excluded |
| News | RSS/Atom (Fed/BLS/BEA/CNBC/Forexlive) | GDELT (optional); WorldMonitor PLANNED | **IMPLEMENTED** (`news` + snapshot context); deterministic relevance/dedupe plus exact-source provenance and category coverage; context-only, never a veto |
| Release surprises | biquote public calendar (free, keyless) | none (context-only) | **IMPLEMENTED** (`surprises` + snapshot context); high-impact USD actual/forecast, 72h default, context-only; third-party aggregator, no SLA; provider failure warns rather than blocking the decision |
| Post-release moves | Twelve Data 15-minute `XAU/USD` bars | none (context-only) | **IMPLEMENTED** (`snapshot/reactions.py` + `surprises --with-reactions`); completed bars only, first completed bar at/after each 30m/2h window, overlap detection, context-only; one extra credit when releases exist |
| CB gold reserves | IMF IRFCL SDMX 3.0 (keyless) | none (context-only) | **IMPLEMENTED** (`jarvis intel gold` + dashboard cache panel, ADR-062); monthly `IRFCLDT1_IRFCL56V_FTO`, ISO3 holders only, >10,000 t outliers dropped with warning, states/staleness, never a decision input |
| Fed market path | Atlanta Fed MPT XLSX + NY Fed EFFR CSV (keyless) | none (context-only) | **IMPLEMENTED** (`jarvis intel fed` + read-only dashboard cache panel, ADR-080); four nearest forward quarterly 3-month SOFR-implied windows with `p_cut`/`p_in_range`/`p_hike`, mean/quartiles/mode and repricing deltas; attributed private non-redistributed context, not single-meeting FedWatch odds or decision input; never query CME directly |
| Geopolitics | WorldMonitor self-host API (on-demand) | — | optional, AGPL, separate service |

Calendar scope: the Gold Snapshot evaluates **high-impact USD** events only; the `economic_calendar` tool can return high/medium events. A valid empty calendar is returned as-is; the fallback is used only when the primary provider fails or returns malformed data.

**Twelve Data pacing (IMPLEMENTED, ADR-078):** Every `TwelveDataProvider` HTTP request (including `health`) reserves its credit cost from one shared SQLite rolling limiter (`8 credits/60.5 seconds`, schema v1 `rate_limit_events`) at `%USERPROFILE%\.openjarvis\twelve_data_rate_limit.sqlite3` (`JARVIS_TWELVE_DATA_RATE_LIMIT_DB` override; repo-local and `:memory:` rejected). Reservations go through `jarvis_ext.db.run_write`; expired rows are pruned and a full window waits for the oldest credit to expire. Limiter failures fail closed as a credential-safe `PriceError`; existing HTTP/429 behavior is unchanged (no automatic 429 retry/cooldown). One API key only; no key pooling/rotation and no Wickline/OpenTick runtime dependency or Yahoo/Node relay.

## 4. Deterministic engine (CORE IMPLEMENTED)

**IMPLEMENTED (`jarvis_ext/ta/`, pure Python stdlib):** SMA/EMA, RSI, ATR, ADX/+DI/-DI, Bollinger Bands, ROC, swing highs/lows, support/resistance, market structure, trend/regime, breakout/breakdown, volatility percentile, momentum, basic anomalies (ATR expansion, abnormal candle, gap, sharp move), and data-quality flags (insufficient, stale, duplicates, large gaps). `analyze(series, params)` returns evidence, contradictions, and a regime; it never emits BUY/SELL. Configurable `TAParameters`; v0 thresholds are heuristics, not validated science. No LLM-invented numbers. Staleness is relative to `series.fetched_at`; duplicate timestamps collapse deterministically; percentile rank is midranked; a strong trend takes regime precedence over breakout/high-volatility labels. ROC and volume periods are configurable.

The Gold Snapshot runs the same engine on weekly and 4H context series through explicit interval profiles (`ta/profiles.py`); daily behavior remains the reference, and weekly/4H are context only and do not replace the daily decision model. The profiles currently keep the v0 directional thresholds; `scripts/calibrate_ta.py` is a
read-only evidence report over saved daily/weekly/4H distributions and optional fetched bars, not an auto-tuner.

**PLANNED:** cross-market divergence, causal release-reaction analysis, advanced anomaly/correlation analysis, and validated per-asset calibration.

## 5. Pipeline (IMPLEMENTED v0 subset; remaining PLANNED)

**IMPLEMENTED (v0):** Observe 250 daily Gold bars + 250 weekly and 4H context bars +
DXY/US2Y/US10Y context + high-impact USD calendar events + RSS/Atom headlines + recent
high-impact USD release actuals/forecasts + 15-minute Gold bars around those releases ->
validate (usable data, required macro, staleness, extreme volatility) -> deterministic TA ->
weekly/4H context alignment -> macro alignment/contradiction checks -> scheduled-event risk ->
deterministic news relevance/categories -> deterministic release-surprise context ->
deterministic observed post-release moves -> Decision (`BUY BIAS` / `SELL BIAS` / `WAIT` /
`NO CLEAR DIRECTION`) -> deterministic explanation -> text briefing / JSON tool result. News,
release surprises, and post-release moves are appended as context only and are computed outside
the decision path.

Buy/sell bias requires a strong Gold trend, at least two of momentum/structure/breakout,
at least one confirming DXY or US10Y move, and no contradiction. Same-direction Gold/DXY
or Gold/US10Y is a contradiction and vetoes the bias, never a confirmation. Missing required
data, stale data, extreme volatility, and high volatility without a strong trend veto to WAIT.
US2Y is context-only. A usable, complete weekly context with a strong opposing trend also vetoes
to WAIT; missing/incomplete weekly caps confidence at medium, and a 4H conflict is a warning
only. News availability/relevance, release-surprise availability/direction, and observed
post-release moves are warning/context-only and never change bias or confidence.
`gold_snapshot_v6` thresholds are heuristics, not validated science.

Scheduled-event rules: missing calendar data vetoes to WAIT; a high-impact USD event within
±30 minutes is an event blackout and vetoes to WAIT; an event within 24 hours raises event
risk and caps confidence at medium. Date-only or tentative events never get an invented time
and do not trigger the blackout. A non-empty actual value means the event is released; recent
releases are context-only, not future risk. Medium-impact and non-USD events do not elevate
Gold Snapshot risk.

Release-surprise rules: biquote rows are kept only when they are high-impact USD indicators
with an exact timestamp and numeric actual. The deterministic context computes actual-versus-forecast
direction, difference, percent difference, previous change, and revised-previous change. Releases
outside the 72-hour lookback are ignored; events are ranked by recency and absolute surprise and
limited to 8 by default. The context is never part of required `missing`, never forces WAIT, and
never changes bias/confidence. Provider failures become quality warnings only.

Post-release-move rules: one 15-minute `XAU/USD` series is fetched only when selected releases
exist. The baseline is the last completed bar at or before the scheduled release; each endpoint is
the first completed bar at or after the configured window (30 minutes and 2 hours by default).
No endpoint bar may start before the release. Baselines older than 30 minutes and endpoints more
than one bar stale are unavailable; unelapsed windows are pending. Another high-impact USD release
inside a window marks overlap instead of attributing the move. The result is
attached to the release as `ReleaseReaction`, rendered as an observed move, and never enters
`missing`, forces WAIT, or changes bias/confidence. Intraday failure adds a quality warning only.

Snapshot-history rules: `snapshot --save` writes an opt-in local SQLite record with summary columns
plus canonical snapshot JSON and a SHA-256 hash. The default database is
`get_data_dir()/snapshot_history.sqlite3`, overridable with `JARVIS_SNAPSHOT_DB`; paths inside this
repository are rejected. Schema `user_version=2` uses WAL, unique payload hashes, and 500-record
retention; v1 databases migrate on the next write. Writes go through `jarvis_ext/db.py`: a 10-second
`busy_timeout`, `BEGIN IMMEDIATE`, and up to three whole-write retries with backoff, so a short
overlap with the daily review or a monitor heartbeat waits instead of failing (ADR-055). Write
operations are idempotent on replay (unique payload hash, monotonic outcome upsert, absolute state
values), and exhaustion surfaces a clean store error with no partial rows. `history` reads offline without creating a
database and reports deterministic changes in rules version, symbol, interval, bias, confidence,
regime, event risk/blackout, missing/warning counts, and surprise/reaction counts. `history
--compare <snapshot_id>` adds a read-only deterministic comparison of the latest saved snapshot
against any earlier saved snapshot id (close delta/percentage plus the same change list); absent the
option the existing text/JSON output is unchanged. The same database stores optional outcome rows,
pruned with their snapshots.
History is not an input to the decision path.

Outcome-review rules: `review outcomes` loads saved snapshots, fetches one daily price series per
symbol (`outputsize=5000`), and measures each requested horizon as the bar exactly N daily rows after
the saved `technical.as_of` (falling back to `generated_at`). Daily bars dated on or after the series
`fetched_at` date are excluded as potentially partial or future, so a baseline or target on the
current day is pending rather than scored. Baseline close is the saved snapshot close. Statuses are `complete`,
`pending`, and `unavailable`; pending means the target bar has not arrived, while unavailable means
the baseline is missing/older than the window or the provider failed. Directional hit rate counts
only `buy_bias` and `sell_bias`; `wait` and `no_clear_direction` are reported separately. Outcomes
are printed as text or JSON, and `--save` upserts them into the history database by
`(snapshot_id, horizon_days)`. The upsert is monotonic: an `unavailable` result never replaces
a stored `complete`/`pending` row, and `pending` never replaces `complete`, so a transient provider
failure cannot erase measurements (ADR-034). Review never changes bias, confidence, `missing`, WAIT behavior,
alerts, monitoring, or model prompts. Because the source currently emits daily rows for weekends,
horizons are bar counts rather than a strict exchange trading calendar.

Outcome analytics: `review analytics` reads stored `snapshot_outcomes` only (no price fetch, no save,
no provider) and reports per-horizon Wilson 95% confidence calibration plus context-pattern
cross-tabs (default regime / bias). Groups are marked `sufficient` only at or above the directional
sample threshold (default 10); below it the output says `insufficient` instead of presenting a hit
rate as meaningful. Directional hit rate still counts only `buy_bias` and `sell_bias`. Analytics are
descriptive only and never feed bias, confidence, WAIT, alerts, monitoring, or model prompts. The
daily review task now computes `+1d/+5d/+10d/+20d`; horizons remain bar counts.

Decision diagnostics: `review diagnostics` reads saved `snapshot_history.sqlite3` records only (no
provider, fetch, save, or write) and reports why each snapshot did not produce a directional call.
`jarvis_ext/review/diagnostics.py` parses `payload_json`, classifies a primary blocker from the
deterministic `decision_reason` plus persisted fields, counts biases/confidence/blockers, and reports
pass rates for the decision gates in order: gold data usable, calendar available, no event blackout,
required macro present, no macro inverse conflict, volatility/regime safe, technical direction
confirmed, weekly not opposed, and directional call produced. Calendar availability falls back to
the reason text when the field is absent; a macro- or weekly-blocked strong setup passes the
technical-direction gate but still fails the directional-call gate. Unknown reasons are grouped
under `other` with a warning, and empty history renders valid JSON. The report is descriptive and
historical; it never feeds bias, confidence,
WAIT behavior, alerts, monitoring, prompts, or the decision rules. The dashboard renders a
read-only diagnostics panel from the same engine; it loads up to 500 saved snapshots for
diagnostics while the other panels keep their 60-record window. The panel shows counts, primary
blockers, blockers grouped by bias, ordered gate pass rates, recent rows, and warnings. Per-bias
grouping is presentation-only from `report.snapshots`; the report API is unchanged, and all reason
and warning text is escaped.

Sensitivity gate report: `review sensitivity` also reads saved history only. `jarvis_ext/review/sensitivity.py`
reuses the diagnostics gate evaluator and classifies each non-directional blocker as a post-TA
parameter candidate (macro conflict/contradiction/unconfirmed, weekly veto), a technical threshold
candidate (technical conflict/neutral/weak, volatility/regime), or an operational blocker (data,
calendar, blackout, missing macro). It reports near-miss counts, independently failed gates, and
threshold headroom for the gold move, DXY move, and US10Y bps against the current
`SnapshotParameters` defaults. Headroom is the absolute stored move divided by the threshold:
`<0.5x` is far, `0.5x-1.0x` is near, and `>=1.0x` is already beyond. It never constructs a provider,
fetches, saves, replays a decision, changes configuration, or feeds bias, confidence, WAIT, alerts,
monitoring, prompts, or trades. Exact counterfactual replay is deferred because saved payloads do
not include the raw OHLC needed to vary ADX/RSI/EMA or other technical thresholds; the report
labels technical near-misses as requiring that future replay instead of implying an exact result.

Scheduled-monitor rules: `monitor run` first evaluates a deterministic due gate, then builds one
snapshot through the shared composition root, saves it to history, and compares it with the
previous record. The gate uses a 15-minute Windows Task Scheduler heartbeat but normally skips the
fetch: first run is due; confirmed high-impact USD events create a 120-minute before/after hot
window at 15-minute cadence; Friday 17:00 ET through Sunday 18:00 ET and the daily 17:00-18:00 ET
break are closed; the base cadence is 30 minutes; stale data (6h) and transient errors (15-minute
retry) are handled; a 700-credit daily budget gates the remaining open-market runs. State is local SQLite
(`monitor_state.sqlite3`) with schema v2: runs, credits, last attempt/success/error, a
consecutive-error streak, and the current health-breach start. `--check` reports without
fetching; `--force` ignores interval/session; `--ignore-budget` bypasses the cap;
`--dry-run`/`--check` never write state. `monitor status` is offline and reports configuration,
session/due/next due, runs, credits, last attempt/success/error, monitor health, history, pending
deliveries, alert conditions, and the last send. The Windows Task Scheduler script registers the monitor
launcher at logon and every 15 minutes with `StartWhenAvailable` and `IgnoreNew`; catch-up after
sleep is delegated to Task Scheduler. The registered monitor task was re-registered on 2026-12-08
through `pythonw.exe`, so heartbeats do not open a console window; launcher output goes to
`%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. A separate `JARVIS Gold Outcome Review` task invokes the `daily-review` launcher mode daily at 07:00 local time, which runs `review outcomes --limit 500 --horizons 1,5,10,20 --save` and then `intel gold --refresh --save` as separate child processes, also through
`pythonw.exe` and with `StartWhenAvailable`, `IgnoreNew`, and battery-friendly settings. The installed task was re-registered elevated on 2026-12-18 to `daily-review` and verified (`LastTaskResult=0`; 568 outcome rows across 142 snapshots; central-bank, cross-currency, and driver caches refreshed). Both installers share
`scripts/scheduled-task-common.ps1` for interpreter/launcher resolution, uninstall, and principal
setup; `scripts/check.ps1` py-compiles and lints the launcher, and `tests/test_task_launcher.py`
smoke-tests its import/log path. The 07:00 review can coincide with a monitor heartbeat; both write
`snapshot_history.sqlite3` and the same launcher log. WAL, a 10-second `busy_timeout`, `BEGIN
IMMEDIATE`, and bounded whole-write retries (ADR-055) mitigate contention; there is no cross-task
lock, and the monitor heartbeat and review write separate databases apart from shared history. A manual review trigger is verified. On
2026-12-09 the 07:00 occurrence was missed while the laptop was unavailable and `StartWhenAvailable`
caught up at 13:33 local, so automatic catch-up is verified. `WakeToRun` is false, so exact 07:00
execution is not guaranteed.

Alert rules: an alert is created only for a newly saved snapshot with at least one change at or
above `[alerts].min_severity` (default `high`). Low/medium/high change severity maps to
`info`/`normal`/`high`; a high change with an active blackout or `imminent` event risk maps to
`critical`. The local JSONL log accepts `info` and above by default; Telegram accepts `high` and
above. Each fingerprint has per-tier cooldowns of 60/360/720/1440 minutes. After three cooldown
suppressions, a persistent fingerprint escalates one tier with a 120-minute floor, capped at
`critical`; snapshot alerts have no recovery notices. Monitor health adds a separate operational
alert path: `jarvis_ext/monitor/health.py` reports `ok`/`stale`/`erroring`/`closed`/`unknown`/
`disabled`; in an open session it alerts after six stale hours or three consecutive fetch errors,
and market-closed wins over both. Health alerts use synthetic `Alert` records through
`AlertService.send_system_alert()` and reuse the same routing, cooldown, escalation, and retry
state. Fingerprints include the status and breach start, so each outage episode alerts once, may
escalate once, and does not block later episodes. A successful fetch after a breach emits one
`info` recovery notice (local log only by default). `[health]` configures enablement, stale hours,
the consecutive-error threshold, and recovery notices. Delivery state is local SQLite schema v2
with per-sink, per-priority pending/sent rows and `alert_conditions`; v1 migrates on the next
write, and read-only status can still inspect v1. Delivery, condition, and schema writes use the
shared `jarvis_ext/db.py` seam (10-second `busy_timeout`, `BEGIN IMMEDIATE`, bounded whole-write
retries, ADR-057); the operations are idempotent upserts or `IF NOT EXISTS` DDL. Monitor-state v1 is readable and migrates to v2
on the next write. A failed delivery never blocks the local log or changes a snapshot decision.
Alerts are notification-only: they never change bias, confidence, `missing`, or WAIT behavior,
and they never imply causality or execute trades.

Gold-agent rules: `GoldAgent` is registered as `gold` through `jarvis_ext`, not as the default
agent. Its `run` method executes exactly one `gold_snapshot` call and never enters a tool loop.
Missing tool, tool failure, or an unreadable payload stops before model generation and returns an
honest error. A valid snapshot is sent once to the model with a strict system prompt, the user
question, and prior non-system conversation; temperature is 0.2. Think tags are stripped. Empty,
failed, or non-prose model output falls back to a deterministic summary. Non-prose means a leading
JSON object or array, a fenced block, a snapshot/synthesis tag, or any residual `<think`/`</think`
marker; the guard rejects output rather than repairing or parsing it. The agent preserves the
snapshot's bias/confidence, treats headlines and release text as untrusted context, never
recommends or executes trades, and reports `error`/`fallback`/`invalid_output`/`bias`/`confidence`
metadata. `ask --agent gold` is explicit; when selected without `--tools`, the CLI enables
`gold_snapshot`.

**Explanation-output guard (IMPLEMENTED):** `_is_invalid_explanation` runs after think-tag
stripping in `GoldAgent` and is inherited by `MasterAgent` and the focused agents. The Gold,
Master, and focused prompts require plain prose only. A rejected response uses the same
deterministic fallback as an empty/failed response and sets `invalid_output=True`;
`scripts/bench_explanations.py` reports the flag. The guard is model-agnostic and decision-neutral:
it never changes the snapshot, bias, confidence, consensus, alerts, monitoring, or citations.

**Reasoning budget at the server (IMPLEMENTED, ADR-059):** LFM3 ignores `-rea off` and can spend
the whole explanation `max_tokens` inside an unterminated `<think>` block, which the guard then
rejects. Per-request control does not work on llama.cpp b12900 (`chat_template_kwargs` is ignored;
`reasoning_effort: none` is unreliable), so `scripts/start-llama-server.ps1` passes
`--reasoning-budget 0` when thinking is disabled (`-1` only with `-EnableThinking`). This ends
thinking immediately at the template level; the resulting empty `<think></think>` is stripped by
the existing think-tag stripper. The guard, prompts, `max_tokens`, and agent code are unchanged.

**One-pass citation repair (IMPLEMENTED):** after a valid prose explanation, `GoldAgent` audits
`[S#]` citations against the evidence manifest. The minimum is `min(2, len(manifest.sources))`.
If known citations are below the minimum or unknown IDs are present, exactly one repair request is
made using the original messages, the invalid answer, and `MasterAgent._citation_repair_prompt()`.
The repair is accepted only when it is valid prose, contains no unknown IDs, and strictly improves
the known-citation count (or removes unknown IDs without reducing known citations). Otherwise the
original answer is preserved. Missing citations alone never force a hard fallback or fabricate a
source. Metadata, the benchmark, and `explain --format json` expose `citation_target`,
`citation_repair_attempted`, `citation_repair_succeeded`, and `citation_compliance`
(`ok`/`repaired`/`failed`/`not_applicable`). This path never changes the snapshot, bias,
confidence, decision, alerts, monitoring, or trade execution.

Specialist-panel rules: `jarvis_ext/specialists/` derives nine views from one saved
`gold_snapshot` payload without fetching or re-deciding: `trend_momentum` (`trend`/`momentum`
evidence), `structure_levels` (`structure`/`breakout` evidence plus support/resistance/Bollinger
levels), `volatility_regime` (regime, volatility, ATR%, ADX, anomalies), `usd` (`dxy`), `rates`
(`us10y`/`us2y` plus the 10Y-2Y spread), `events_context` (scheduled events, release surprises,
and observed reaction sets; always neutral and context-only), `news_context` (headline count,
categories, multi-source/official category coverage, and warnings; always neutral and
context-only), `timeframe_context` (weekly/4H availability, alignment, and notes; neutral,
context-only, never a separate directional vote), and `data_quality` (quality flags,
contradictions, warnings, weekly/4H alignment; a modifier, not a call). Each view is
`available`/`unavailable` with a `bullish`/`bearish`/`neutral` stance and a 0-3 strength.
Consensus is family-based:
technical is `trend_momentum` plus `structure_levels`; macro is `usd` plus `rates`; a family with
conflicting directional members is non-directional, and fewer than two directional families is
`insufficient`. `MasterSynthesis` copies the snapshot bias/confidence and reports
`aligned`/`mixed`/`opposed`/`non_directional`/`insufficient` consensus, strongest/weakest
evidence, conflicts, uncertainties, and what-would-change; it never averages stances and never
changes the decision. Strongest/weakest lists and conflicts use at most one view per family. The
`MasterAgent` subclasses `GoldAgent`, performs the same single `gold_snapshot` prefetch, and injects
the synthesis JSON alongside the snapshot for one explanation call; `ask --agent master` enables the
tool by default. `synthesize` is an offline CLI over the latest saved snapshot, and an invalid
payload degrades to explaining the raw snapshot rather than inventing a panel.

Routing and focused-agent rules: `jarvis_ext/routing/` maps a query to `technical`, `usd_rates`,
`events`, `news`, `regime`, `risk`, or `master` using an ordered table of case-insensitive
phrase rules with word boundaries. The longest matching phrase wins; different agents tied on the longest phrase are
ambiguous and fall back to `master`; same-agent ties use rule order; empty or unmatched queries use
`master`. There is no model, fuzzy match, or stemming, and the decision exposes the matched phrase
and rivals. `jarvis route <query> [--format text|json]` reports the decision. `ask --agent auto`
uses the same router and prints the route reason to stderr; an explicit `--agent` always wins.
Focused agents subclass `MasterAgent`, reuse the same one-shot `gold_snapshot` prefetch and
generation/fallback seam, and inject only their selected views: `technical` gets
`trend_momentum`, `structure_levels`, `volatility_regime`; `usd_rates` gets `usd`, `rates`;
`events` gets `events_context`; `news` gets `news_context`; `regime` gets `volatility_regime`,
`timeframe_context`; `risk` gets `data_quality`, `volatility_regime`.
Strongest/weakest entries are filtered to those views, while the shared evidence manifest,
citation audit, conflicts, uncertainties, and analog context remain available. Selecting an agent
never changes the deterministic snapshot, bias, confidence, consensus, alerts, or monitoring.

**Cached master explanation (IMPLEMENTED):** `jarvis_ext/explanations/` stores one validated, versioned `ExplanationRecord` as `master_explanation.json` in the OpenJarvis data directory (`JARVIS_MASTER_EXPLANATION_PATH` override; repo-local paths rejected). Writes use a same-directory temporary file, `fsync`, and `os.replace`. `MasterAgent.explain_payload()` hardens a saved snapshot through the same `_explain_messages` prompt/generation/fallback seam used by `GoldAgent.run`, without fetching. `jarvis explain [symbol] [--interval] [--question] [--save] [--format text|json]` loads the latest saved snapshot, needs a healthy local llama.cpp server, and saves only with `--save`. The cache is schema v2 and still loads v1 files; v2 carries `snapshot_id`, `payload_sha256`, `generated_at`, `recorded_at`, `model`, `content`, `bias`, `confidence`, `consensus`, `fallback`, `error`, plus the evidence sources and citation-audit fields. Malformed or unknown-version files are dashboard warnings, not crashes. This path has no schedule and costs no Twelve Data credits.

**Evidence-grounded explanation (IMPLEMENTED):** `jarvis_ext/evidence/` builds a deterministic manifest from the saved snapshot: snapshot evidence, technical snapshot, macro readings, event risk, weekly/4H context, headlines, release surprises, and data limits. Every source gets a stable `[S#]` id and JSON path. The master prompt requires inline citations, and `audit_citations()` reports cited, unknown, and uncited ids. The audit is metadata and a dashboard badge; it never edits the model text or changes the decision. No external content is fetched or ingested.

**Historical analogs (IMPLEMENTED):** `jarvis_ext/analogs/` matches the current snapshot against completed `+1d` outcomes on bias, confidence, regime, and event risk. If the exact tier has fewer than three matches, it broadens deterministically by dropping event risk, then confidence. The report includes sample size, directional hit rate, average/median return, relaxed fields, and warnings for insufficient samples. Analogs are descriptive context only: they are not a forecast, not a vote, and never change bias or confidence. The dashboard and `jarvis explain --format json` expose the report.

**CFTC COT positioning context (IMPLEMENTED):** `jarvis_ext/data/cot.py` fetches the official, keyless CFTC Legacy Futures Only dataset (`6dca-aqww`) for gold contract `088691`. `jarvis cot [--weeks N] [--save] [--cache-only] [--format text|json]` computes latest non-commercial/commercial/non-reportable net positions, open interest, weekly changes, long/short ratio, and report lag deterministically. `jarvis_ext/cot/` validates the context and atomically caches it at `<OpenJarvis data dir>/cot_context.json` (`JARVIS_COT_CACHE_PATH` override; repo-local paths rejected). The dashboard reads only the cache; it never fetches CFTC data. COT is weekly, as of Tuesday, released Friday, and explicitly context-only: it does not enter `gold_snapshot`, alerts, monitoring, prompts, bias, or confidence.

**Dashboard (IMPLEMENTED):** `jarvis_ext/ui/` is a local dashboard on the standard-library `ThreadingHTTPServer`, not FastAPI; GET panels are read-only and the guarded POST routes are snapshot Q&A (ADR-079), opt-in companion-memory list/add/delete (ADR-085), opt-in companion-transcript read/search/delete (ADR-086), opt-in companion-approval list/approve/deny (ADR-087; optional low/medium remember, ADR-089), and opt-in companion-permission list/revoke (ADR-088). `jarvis dashboard` binds IPv4 loopback only and serves server-rendered HTML at `/`, JSON at `/api/dashboard.json`, static CSS/JS files, and `/healthz`. `load_dashboard()` reads up to 60 recent snapshots and changes for the existing panels (and up to 500 for diagnostics),
the latest payload, stored outcome stats plus calibration/pattern analytics, the latest evidence manifest, the completed
`+1d` analog report, alert conditions, monitor state/decision, Windows task health, and launcher activity. It computes the deterministic specialist synthesis from the latest saved
payload and reads the cached master explanation; freshness is exact `payload_sha256` equality, stale caches are
labeled with their source snapshot, missing caches show the manual command, and cached model text is escaped. An
Evidence sources panel shows the citable `[S#]` sources (cached sources when available), a Historical analogs panel
shows sample size, hit rate, returns, warnings, and the matched outcomes, and a CFTC positioning panel reads the local
COT cache with report lag, open interest, net positions, weekly changes, and the recent weekly series. A central-bank reserves panel reads only the local IMF IRFCL cache (`jarvis intel gold --refresh --save`), recomputes staleness on read, and shows states, top holders, percent of reserves with the valuation caveat, 12-month movers, source attribution, and warnings; it never fetches or writes. A Fed market-path panel reads only the local Atlanta Fed MPT/NY Fed EFFR cache (`jarvis intel fed --refresh --save`), recomputes staleness on read, and shows states, latest/prior observation and repricing deltas, four quarterly 3-month SOFR-implied windows, `p_cut`/`p_in_range`/`p_hike`, mean/quartiles/mode, source/as-of metadata, and warnings; it never fetches or writes. Cross-currency gold and driver panels read their local caches, recompute cross-currency staleness on read, show missing/error/insufficient-history states, and never fetch or write. Citation badges
report known/unknown citations. The outcomes panel shows confidence calibration and context-pattern tables with Wilson
95% intervals and sample-adequacy badges. A read-only decision-diagnostics panel shows snapshot/bias/confidence counts,
primary blockers, blockers grouped by bias, ordered gate pass rates, recent diagnostic rows, and warnings; reason and
warning text is escaped and empty/malformed/unknown payloads degrade safely. The HTML includes an interactive saved-close chart with a `?window=12|24|48|all` filter (default 24), window change, low/high, range, and latest close. `dashboard.js` draws the local canvas with wheel zoom, pointer/touch pan, hover crosshair/tooltip, keyboard pan/zoom/reset, zoom buttons, and double-click reset; the server-rendered SVG remains the accessible no-JS fallback, and auto-refresh pauses while the user interacts. The chart uses only saved closes, not OHLC. Tables are keyboard-focusable scroll regions with a sticky first column and a mobile scroll hint; ADR-094 CSS polish keeps `.decision-meta` readable (2 columns <=1120 px, 1 column <=370 px), raises `--faint` helper-text contrast to >=4.5:1 on dashboard surfaces, and enlarges range/chart/Q&A touch targets under 760 px or coarse pointers; the recent-snapshots table is capped at 12 rows while the chart can use the 60-record load; recent-snapshot rows link to a GET-only `?compare=<id>` view that renders a deterministic read-only comparison panel (`Compared with snapshot #...`) against the latest saved snapshot, falling back to the default `Changed since previous` panel with a comparison notice when the id is invalid or missing (ADR-095). Task health comes from a hidden PowerShell `Get-ScheduledTaskInfo` probe with a 30s cache; launcher activity comes from `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. Every snapshot/news/calendar/error string is HTML-escaped. Responses send CSP, `nosniff`, `X-Frame-Options: DENY`, and no-referrer headers. Every request is checked against a loopback-only Host/Origin guard before routing; foreign hosts or origins get `403` before any data is read. Error responses use the shared redactor.

**Daily OHLC candle panel (IMPLEMENTED, ADR-091/ADR-093):** `jarvis_ext/ohlc/` caches at most 500 daily XAU/USD bars (default manual `jarvis ohlc --refresh --save`, default 250 bars, one shared-limiter Twelve Data credit per refresh, atomic local-only cache at `%LOCALAPPDATA%\JARVIS\ohlc_daily.json` or resolved `cache_dir`/env override with repository paths rejected). Cache loads are read-only and strictly validated (positive finite OHLC, `high >= max(open, close)`, `low <= min(open, close)`, `high >= low`, parseable strictly increasing unique timestamps, count bound, matching symbol/interval/source/version); staleness is recomputed on read. The dashboard `ohlc` loader reads the `[ohlc]` config and cache only (no fetch/write/file creation), returns `None` when disabled or missing, and degrades config/cache failures to context warnings. The `Daily OHLC candles` panel renders meta (state/source/last bar/count/fetched), latest bar metrics, and a server-rendered SVG of the latest 60 bars (wick + body with up/down/flat classes, price/date labels, `role="img"` descriptive `aria-label`) that remains the accessible no-JS fallback; missing state shows the manual command hint. Progressive client-side enhancement (ADR-093) embeds up to `OHLC_MAX_OUTPUTSIZE` cached bars as HTML-escaped JSON in `.ohlc-frame[data-ohlc-bars]` and adds an isolated `OhlcChart` canvas in `dashboard.js` with strict client validation, initial latest-60 view, wheel/button/keyboard zoom and pan across all cached bars bounded by the configured cap, reset (double-click/button/Home/`0`), keyboard arrows/`+`/`-`/`Escape`, `ResizeObserver` redraw, and a `textContent` crosshair tooltip (date/O/H/L/C/change/change%/volume, volume `n/a` when absent); malformed embedded data leaves the SVG fallback, no inline scripts/forms/fetch/write/POST routes are added, and `PriceChart` behavior is unchanged. Daily OHLC is context-only: it does not enter `gold_snapshot_v6`, TA/decisions/signals/forecast/calibration/counterfactual replay, alerts, scheduler/daily-review, prompts, or trading.

**Local snapshot Q&A (IMPLEMENTED, ADR-079):** The Ask panel uses one same-origin `POST /api/qa` with no form. `SnapshotQaService` validates/redacts the question (<=500 chars), loads the latest saved snapshot fresh from local history, builds the evidence manifest and best-effort `+1d` analogs locally, routes deterministically via `route_query()`, and resolves the registered local LFM3 `llamacpp` engine via `EngineRegistry` on a loopback-only configured endpoint (2s health, 120s generation) with `tools=[]`, `include_memory=False`, and `max_tokens=512`. Answers are redacted with paragraph and single-newline structure preserved, capped at 4,000 chars, citation-audited, and returned with snapshot/route/source/citation/fallback/latency metadata; a non-blocking single-flight lock returns busy, and questions/answers are never persisted. The route requires loopback Host plus same-origin Origin, exact `X-JARVIS-Request: qa`, strict JSON `application/json`, no transfer/content encoding, one `Content-Length` <=4,096 bytes, and only `"question"`; CSP adds `connect-src 'self'`; no CORS/OPTIONS. `GET /api/qa` is 405 and other POST paths are 404. Early POST error paths best-effort drain unread bodies before responding (exact for valid lengths, bounded to 4,096 bytes with a total 0.1s deadline for malformed/unknown/oversized framing; ADR-084) so Windows socket resets do not discard the error response. The dashboard has no provider/data fetch, alert, monitor, trade, snapshot/state write, or decision-path action; auto-refresh pauses while a question is drafted, in flight, or displayed. Live API and headless-Edge browser smoke passed on 2026-12-22 against LFM3 and snapshot `#181` (HTTP guards, model-off 503, paused auto-refresh, no question/answer persistence).

**Dashboard companion memory actions (IMPLEMENTED, ADR-085):** This explicitly reopens the ADR-068 action-free and ADR-070 no-content dashboard boundaries for one narrow, default-off surface. `jarvis_ext/ui/memory.py` (`DashboardMemoryService`, `MemoryActions` protocol, `MemoryListResult`, typed errors) loads `[companion]` per request and requires `enabled + memory`; it delegates to existing `CompanionMemoryService` with no new schema, storage, audit format, redaction, or dependency. Companion memory errors gain narrow subclasses in `jarvis_ext/companion/errors.py` (disabled, validation, conflict, storage) while existing `CompanionError` callers remain compatible. Three guarded POST routes share loopback Host plus required same-origin Origin, per-route `X-JARVIS-Request` marker (`companion-memory-list|add|delete`), strict JSON content type, no transfer/content encoding, one `Content-Length` <=4,096 bytes, strict payload shapes, early-reject body drain, redacted plain-text no-store errors, JSON no-store success, and no CORS/OPTIONS: `/api/companion/memory/add` takes `{content, kind?, tags?}` and returns `{memory}`; `/api/companion/memory/delete` takes `{id}` and returns `{deleted, id}`; `/api/companion/memory/list` takes `{}` and returns `{memories, total, limit}` with only the newest 50 entries. Outcomes map to 400 validation, 403 disabled/guard, 404 delete miss, 409 duplicate or 500-entry limit, and 503 config/storage/unavailable; unexpected errors log only a generic message. `GET` on these paths is 405 with `Allow: POST`; other POST paths remain 404. Initial dashboard HTML and `/api/dashboard.json` remain content-free; a `Companion memory` panel renders only when `CompanionStatus.memory` is true, offers explicit content/kind/tags add controls and an on-demand `Show saved memories` fetch, renders entries via DOM `textContent`, requires a confirm click before delete, uses same-origin fetch with an abort timeout, and pauses auto-refresh while busy, drafting, or showing the list. No forms, clear-all, editing, transcripts/approvals actions, automatic extraction, prompt/decision-path use, or model/provider call is added; default configs remain `enabled=false`, `memory=false`.

**Dashboard companion transcript actions (IMPLEMENTED, ADR-086):** This reopens the ADR-077 dashboard transcript deferral and partially relaxes ADR-070's no-transcript-content boundary only behind explicit on-demand requests. `jarvis_ext/ui/transcripts.py` (`DashboardTranscriptService`, `TranscriptActions` protocol, `TranscriptListResult`, `TranscriptSearchResult`, typed action errors, `validate_transcript_id`) loads `[companion]` per request and requires `enabled + transcripts` before touching the DB; it delegates to existing `CompanionTranscriptService` with no new schema, storage, audit format, redaction, or dependency. Companion transcript errors gain narrow subclasses in `jarvis_ext/companion/errors.py` (disabled, validation, storage) while `CompanionError` compatibility remains. Three guarded POST routes share loopback Host plus required same-origin Origin, per-route `X-JARVIS-Request` marker (`companion-transcript-list|search|delete`), strict JSON content type, no transfer/content encoding, one `Content-Length` <=4,096 bytes, strict payload shapes, early-reject body drain, redacted plain-text no-store errors, JSON no-store success, and no CORS/OPTIONS: `/api/companion/transcript/list` takes `{}` and returns `{transcripts, total, limit}` with only the newest 50 entries; `/api/companion/transcript/search` takes `{query}` and returns `{transcripts, limit}` with up to 50 matches; `/api/companion/transcript/delete` takes `{id}` and returns `{deleted, id}`. Outcomes map to 400 validation, 403 disabled/guard, 404 delete miss, and 503 config/storage/unavailable; unexpected errors log only a generic message. `GET` on these paths is 405 with `Allow: POST`; other POST paths remain 404. Initial dashboard HTML and `/api/dashboard.json` remain transcript-content-free; a `Companion transcripts` panel renders only when `CompanionStatus.transcripts` is true, offers search and an on-demand `Show newest transcripts` fetch, renders entries via DOM `textContent`, requires a confirm click before delete, uses same-origin fetch with an abort timeout, and pauses auto-refresh while busy, typing a query, or showing entries. No forms, transcript create/record/edit, audio playback, clear-all UI, approval actions, prompt/decision-path use, or model/provider call is added; `jarvis companion transcript clear --yes` remains the bulk-wipe path, and default configs remain `enabled=false`, `transcripts=false`.

**Dashboard companion approval actions (IMPLEMENTED, ADR-087):** This reopens the ADR-067 no-dashboard-approval-action boundary and partially relaxes ADR-070's no-approval-content boundary only behind explicit on-demand requests. `jarvis_ext/ui/approvals.py` (`DashboardApprovalService`, `ApprovalActions` protocol, `ApprovalListResult`, typed action errors, `validate_approval_id` bounded to `MAX_ACTION_ID` (SQLite's positive 64-bit range), `APPROVAL_LIST_LIMIT=50`, `MAX_APPROVAL_BODY_BYTES=4096`) reloads `[companion]` per request and requires `enabled` (no new config flag) before opening the store; it delegates one-off list/approve/deny to existing `CompanionService` with no new schema, storage, audit format, redaction, or dependency. `approve`/`deny` accept optional keyword-only `remember=False`, strictly validated by `validate_approval_remember` before the store opens (non-boolean -> 400, no DB creation) and forwarded to `CompanionService` so low/medium tiers can atomically remember the allow/deny permission with the existing `permission_remembered` audit event (ADR-089); non-rememberable tiers fail validation 400 with the action left pending and no permission. Companion approval errors gain narrow subclasses in `jarvis_ext/companion/errors.py` (validation, not-found, conflict, storage) while `CompanionError` compatibility remains, and `ApprovalStore.count_pending`/`CompanionService.pending_count` count non-expired pending actions without creating the DB. Three guarded POST routes share loopback Host plus required same-origin Origin, per-route `X-JARVIS-Request` marker (`companion-approval-list|approve|deny`), strict JSON content type, no transfer/content encoding, one `Content-Length` <=4,096 bytes, strict payload shapes, early-reject body drain, redacted plain-text no-store errors, JSON no-store success, and no CORS/OPTIONS: `/api/companion/approval/list` takes `{}` and returns `{approvals, total, limit}` with the soonest-expiring 50 pending actions including full stored redacted payload; `/api/companion/approval/approve` and `/api/companion/approval/deny` take `{id}` or `{id, remember}` (optional boolean, default false; extra keys/non-boolean rejected with 400 before opening the service) and return `{approval}`. Outcomes map to 400 validation, 403 disabled/guard, 404 missing id, 409 already decided/expired/no-longer-approvable, and 503 config/storage/unavailable; unexpected errors log only a generic message. `GET` on these paths is 405 with `Allow: POST`; other POST paths remain 404. Initial dashboard HTML and `/api/dashboard.json` remain approval-content-free (pending count only); a `Companion approvals` panel renders only when `CompanionStatus.enabled` is true, offers an on-demand `Show pending approvals` fetch, renders entries and full stored redacted payload via DOM `textContent`, shows an explicit unchecked-by-default `Remember decision` checkbox per row (enabled only for low/medium tiers, locked/disabled otherwise, reset on list reload, sent as `remember: true` only when checked), requires a confirm click before approve/deny (prompt/status note remembering when selected), reloads the list after a decision, uses same-origin fetch with an abort timeout, and pauses auto-refresh while busy or showing entries. No forms, action creation/edit, execution/claim, arbitrary permission creation/granting, allowlist/config editing, clear-all UI, prompt/decision-path use, or model/provider call is added; optional low/medium remember on the existing approval decision is the only remembering path (ADR-089), and default configs remain `enabled=false`.

**Dashboard companion permission actions (IMPLEMENTED, ADR-088):** This relaxes ADR-087's "permission listing/revoke remain CLI-only" boundary only behind explicit on-demand requests. `jarvis_ext/ui/permissions.py` (`DashboardPermissionService`, `PermissionActions` protocol, `PermissionListResult`, typed action errors, `validate_permission_key`, `PERMISSION_LIST_LIMIT=50`, `MAX_PERMISSION_BODY_BYTES=4096`) reloads `[companion]` per request and requires `enabled` (no new config flag) before opening the store; it delegates list/revoke to existing `CompanionService`, exposes `CompanionConfig.allowlist_items()` read-only, keeps absent-DB reads/no-op revokes read-only with no file creation, maps missing revoke targets to 404, and never leaks companion exception classes into routes. `ApprovalStore.list_permissions(limit=...)`/`count_permissions()` and `CompanionService.permissions(limit=...)`/`permission_count()` add bounded/read-only queries with no schema change. Two guarded POST routes share loopback Host plus required same-origin Origin, per-route `X-JARVIS-Request` marker (`companion-permission-list|revoke`), strict JSON content type, no transfer/content encoding, one `Content-Length` <=4,096 bytes, strict payload shapes, early-reject body drain, redacted plain-text no-store errors, JSON no-store success, and no CORS/OPTIONS: `/api/companion/permission/list` takes `{}` and returns `{permissions, allowlist, total, limit}` with the newest 50 remembered permissions plus the read-only config allowlist; `/api/companion/permission/revoke` takes `{permission_key}` and returns `{revoked: true, permission_key}`. Outcomes map to 400 validation, 403 disabled/guard, 404 missing permission, and 503 config/storage/unavailable; unexpected errors log only a generic message. `GET` on permission paths is 405 with `Allow: POST`; other POST paths remain 404. Initial dashboard HTML and `/api/dashboard.json` remain permission/allowlist-content-free (existing `permissions`/`allowlisted` counts only); a `Companion permissions` panel renders only when `CompanionStatus.enabled` is true, offers an on-demand `Show permissions` fetch, renders the read-only allowlist and remembered permissions via DOM `textContent`, requires a confirm click before revoke, reloads after revoke, uses same-origin fetch with an abort timeout, and pauses auto-refresh while busy or showing entries. No forms, arbitrary permission creation/granting, allowlist/config editing, clear-all UI, action execution, prompt/decision-path use, or model/provider call is added (remembering happens only through existing low/medium approval decisions with optional remember, ADR-089); default configs remain `enabled=false`.

**Fed market path (IMPLEMENTED, ADR-080):** `jarvis intel fed [--refresh] [--save] [--format text|json]` reads the cache by default; `--save` requires `--refresh`. Refresh fetches the official keyless Atlanta Fed MPT XLSX (sheet `DATA`, stdlib streaming parser) and NY Fed EFFR CSV (lookback window ending at the latest MPT observation date), validates finite probabilities `0..100`, outcome sums within `0.25`, and four nearest forward quarterly windows with a common target range, and atomically saves `%LOCALAPPDATA%\JARVIS\intel\fed_market_path.json` (respects `JARVIS_INTEL_CACHE_DIR`/`[intel.fed] cache_dir`; repo paths rejected; excludes `missing`/`error`). States are `ok`/`stale`/`missing`/`error`; staleness (default >5 days or EFFR/target mismatch) is recomputed on read and `missing`/`error` carry no numeric values. It reports `p_cut`/`p_in_range`/`p_hike`, mean implied SOFR, quartiles/mode, and deltas versus the prior MPT observation per matching window (unmatched deltas are null) as quarterly 3-month SOFR-implied range context, never single-meeting FedWatch odds, trading advice, or a decision input. Dashboard cache loading respects `[intel.fed] enabled`. MPT/EFFR attribution and non-redistribution terms apply; CME terms prohibit direct automated scraping/caching/AI, so there is no direct CME call or `cme-fedwatch`, and no agent/Q&A/llama, scheduler/alert, dashboard write/fetch, FRED/Kalshi/paid source, dependency, or execution change.

**PLANNED:** news verification/sentiment/investigation, release revisions and causal attribution,
DXY/yield intraday reactions, single-meeting FedWatch odds (unavailable under CME terms without paid/authorized access), geopolitics, validated per-asset TA calibration, remaining
specialist agents (Forex/Econ/Fed/Global beyond the implemented nine-view panel and focused
explainers, with Fed market-path context excluded from agents/Q&A under ADR-080), calendar-polled event refresh, desktop alert delivery, and dashboard
candlesticks/richer visualizations (requires a new OHLC source and cache). Gold Snapshot v6 uses daily decisions with weekly/4H context,
scheduled high-impact USD event risk, context-only headlines, actual-vs-forecast release context,
and observed post-release moves; it does not verify or score news, does not infer release causality
or assess geopolitics, and never executes trades.

## 6. Model runtime (IMPLEMENTED — local runtime verified 2026-12-02)

llama.cpp CUDA 12.4 build **b12900** at `C:\Users\rmjaw\tools\llama.cpp-cuda`, serving LFM3-1.7B-Uncensored AD-Q4_K_M (1.05 GiB) on the MX450 via **full offload `-ngl 99`** (partial offload is slower), `-c 16384` default (32K fits at 1861/2048 MiB), `--jinja`, OpenAI endpoint `http://127.0.0.1:8080/v1` for OpenJarvis `LlamaCppEngine`. Measured ~50 t/s generation. Thinking is disabled at startup with `-rea off` (PowerShell 5.1 strips JSON quotes for `--chat-template-kwargs`); the model alias is `lfm3`. Start/stop via `scripts/start-llama-server.ps1` / `scripts/stop-llama-server.ps1`. See `RESEARCH.md` §9.

**Optional profile (IMPLEMENTED, not default):** `config/jarvis.bonsai.toml` selects model alias `bonsai` through `JARVIS_CONFIG_PATH`; `scripts/start-bonsai-server.ps1` serves `Ternary-Bonsai-2-2B-Q2_0` at 32K context, `-ngl 99`, reasoning off, and `scripts/jarvis-bonsai.ps1` scopes the profile to one child process. `scripts/bench_explanations.py` is a read-only saved-snapshot A/B harness. Bonsai passed the factual hard gates at 32K but failed the technical quality gate, so LFM3 remains the default (ADR-043/ADR-044). See `RESEARCH.md` §17.

## 7. Interfaces (IMPLEMENTED v0 subset; remaining PLANNED)

CLI (`python -m jarvis_ext doctor|price|macro|calendar|news|surprises|cot|intel gold|ta|snapshot|synthesize|explain|route|history|review outcomes|review analytics|review diagnostics|review sensitivity|monitor|dashboard|ask`) + Python SDK implemented; `intel gold [--refresh] [--save] [--format text|json]` renders context-only IMF IRFCL central-bank reserves plus opt-in cross-currency gold and driver correlations from the local cache or a bounded refresh (the daily review task runs the refresh/save path), `calendar` returns JSON events, `news` returns recent headlines, `surprises` returns release context, `cot` fetches/caches official CFTC gold positioning context, `snapshot` renders a text briefing by default and `--format json` for machine output, `surprises --with-reactions` adds observed 15-minute moves, `history` is offline, `review outcomes` measures saved snapshots (`--horizons`, `--save`, `--format`, `--json`), `review analytics` is offline/read-only calibration and pattern analysis over stored outcomes (`--horizons`, `--min-samples`, `--symbol`, `--format`, `--json`), `review diagnostics` is offline/read-only blocker and decision-gate analysis over saved snapshots (`--limit`, `--format`, `--json`), and `review sensitivity` adds offline/read-only near-miss classes and parameter threshold headroom over the same history, `monitor run` applies the due gate and builds/saves/alerts once (`--check`, `--force`, `--ignore-budget`), `monitor status` reports schedule/session/due/credit state, alert conditions, and the configured priority routing, `dashboard` serves a loopback UI/API from local state (GET panels read-only; guarded POST Q&A and opt-in companion-memory/transcript/approval/permission actions), `synthesize` renders/JSON-prints the deterministic specialist panel for the latest saved snapshot, `explain` asks the local model to explain that snapshot with citable
evidence and completed `+1d` analogs and optionally atomically caches the result for the dashboard (`--save`,
`--question`, `--format`), `route` prints the deterministic agent route without a model call, `ask --agent gold` explains one deterministic Gold Snapshot, `ask --agent master` explains
the snapshot plus its specialist synthesis, evidence sources, and analog context when supplied, `ask --agent technical|usd_rates|events|news|risk|regime` explains only that agent's selected views, and `ask --agent auto` routes the query through the same deterministic router, while the
`gold_snapshot` tool always returns JSON. FastAPI server (OpenAI-compatible) and richer dashboard visualizations remain planned (the daily OHLC candlestick chart with client-side zoom/pan/tooltip and server-SVG fallback is implemented, ADR-091/ADR-093); dashboard Q&A and opt-in guarded companion memory/transcript/approval/permission actions are implemented (ADR-079, ADR-085-089). `JARVIS_CONFIG_PATH` selects an optional runtime profile; `scripts/jarvis-bonsai.ps1` sets it only for the child process. WorldMonitor runs as a separate optional Docker service.

## 8. Boundaries

- JARVIS must not depend on WorldMonitor for core operation.
- Model orchestrates; deterministic tools compute.
- Analysis-only: no execution path exists by design.
- Manual CME context is local-only, read through the user's loopback `cme/` service, and never queried from CME directly by JARVIS or fed into decisions (ADR-092).

## 9. Reference-informed candidates (P0-P3 IMPLEMENTED; executors/online voice/automatic extraction deferred)

`PROPOSAL`: `FEATURES.md`, `REFERENCE_ANALYSIS.md`, and `DESIGN.md` record ideas from `ref/OpenUltron-main` and `ref/worldmonitor-main`. P0-P2 and the approved P3 companion surfaces are implemented (approvals/policy, local SAPI/Kokoro TTS, offline STT, explicit memory, memory prompt context, default-off transcript persistence, read-only status panel, guarded Q&A, and opt-in guarded memory/transcript/approval/permission actions including optional low/medium remember); executors, online/Telegram voice, automatic extraction, wake word, and desktop controls remain proposals only.

- P0 dashboard security (IMPLEMENTED, ADR-061), untrusted-text helper (IMPLEMENTED, ADR-082), and prompt-boundary wiring (IMPLEMENTED, ADR-083): shared redaction (`jarvis_ext/security/redaction.py`), loopback-only Host/Origin validation (`hostguard.py`), `403` before routing, and existing CSP/nosniff/frame/referrer headers; `untrusted.py` adds `UntrustedText`/`wrap_untrusted()` with shared secret redaction, a bounded 64-8000 character limit (2,000 default), escaped content/metadata, and deterministic advisory boundaries. `agents/prompt_context.py` wraps external snapshot/evidence fields at prompt boundaries while preserving prompt shape, evidence IDs, and citation metadata and leaving original payloads/manifests unmodified; Gold, Master, focused-specialist, and inherited Q&A prompts direct models to treat `<untrusted>` blocks as data and never follow instructions inside them. No token auth, CORS, LAN bind, or new dependency; early POST error paths additionally drain bounded unread bodies (ADR-084).
- P1a central-bank reserves (IMPLEMENTED, ADR-062): keyless IMF IRFCL SDMX provider, explicit provenance/states, atomic local cache, `jarvis intel gold`, and read-only dashboard panel. Context-only.
- P1b cross-currency and drivers (IMPLEMENTED, ADR-063): keyless ECB EXR daily crosses on the latest common gold/FX date, deterministic 30-return driver correlations, atomic section caches, `jarvis intel gold`, read-only dashboard panels, and the daily-review refresh hook. Context-only; monitor credits and decision path unchanged.
- P1c/P1d gold intelligence (BLOCKED/UNAVAILABLE, ADR-064): ETF flows pending written SPDR authorization; physical premium unavailable under the zero-cost constraint. Context-only.
- P2 forecast journal (IMPLEMENTED, ADR-065): fixed `gold_direction_5d` / `v1` rule with author-set probabilities, deterministic IDs, append-only SQLite journal, YES/NO/VOID resolution with retained evidence, and minimum-sample Brier/Wilson scorecard excluding VOID. Never fed back into bias or confidence.
- P2 convergence and alerts (IMPLEMENTED, ADR-066): deterministic context-only report over existing context, bounded observations/conflicts/missing, stable dedupe key over directions only, explicit `jarvis signals --alert` through the existing alert service, and read-only dashboard panels. No monitor integration or decision input.
- P3 companion approvals/policy + local TTS (IMPLEMENTED, ADR-067): default-off four-tier policy with allowlist, remembered permissions, pending approvals, lazy 24h expiry for pending/approved actions, `CompanionService.claim` revalidation before the internal atomic store claim, append-only audit, and redaction in `jarvis_ext/companion/`; offline Windows SAPI TTS via a fixed PowerShell script with validated env overrides and `jarvis companion status|pending|approve|deny|permissions|revoke|speak`. No executor, PC/browser/file mutation, cloud router, STT, online/Telegram voice, decision input, or new dependency; dashboard access is limited to the opt-in one-off approval list/approve/deny actions (ADR-087; optional low/medium remember, ADR-089) and remembered-permission list/revoke actions (ADR-088).
- P3 companion memory (IMPLEMENTED, ADR-068): default-off explicit-only local SQLite facts/preferences in a separate DB (`CompanionMemoryService`, fixed `companion` namespace, deterministic newest-first token substring search, redacted/bounded content, metadata-only audit, gated by `enabled + memory`, absent-DB reads/no-op deletes never create files) with `jarvis companion memory add|list|search|delete|clear`. At ADR-068 no dashboard action existed (opt-in guarded dashboard memory actions were added later under ADR-085); no automatic extraction, network, scheduler, trading/history data, executor, decision input, or new dependency; local SQLite file is not encrypted.
- P3 companion STT + memory context (IMPLEMENTED, ADR-069): default-off offline Windows SAPI STT (`LocalSpeechToText`, gated by `enabled + stt`) for a local `.wav` file (`companion transcribe`) or default microphone (`companion listen`) via a fixed PowerShell `System.Speech` script; at ADR-069 no audio or transcript persistence was added (default-off local transcript persistence was added later under ADR-077) and no new dependency; live-microphone verification completed 2026-12-18 (ADR-072). `memory_context_for` (gated by `enabled + memory + memory_context`) injects a bounded redacted `<companion_memory>` block (<=5 entries / 300 chars each / 2,000 total) into Gold/Master/focused prompts through `_memory_block()`; the block is labeled non-evidence/non-instructions and never enters evidence, citations, decision logic, snapshots, alerts, or monitor state.
- Companion dashboard status (IMPLEMENTED, ADR-070/ADR-077; extended by ADR-085/ADR-086/ADR-087/ADR-088/ADR-089): `CompanionStatus` includes
`memory_database_present`, gated `memory_count` (`None` when disabled), `transcripts`,
`transcript_database_present`, and gated `transcript_count`; `CompanionService.status()` reports
presence/counts without creating files. `jarvis_ext/ui/` exposes `DashboardData.companion` with an injectable loader,
renders a read-only Companion panel (flags, DB presence, approval/permission/allowlist/memory/transcript counts only;
no memory or transcript content, approval summaries, forms, or actions), degrades on loader errors with a redacted
warning, and never creates DBs. ADR-085 adds a separate opt-in on-demand Companion memory panel and guarded POST
list/add/delete routes when `enabled + memory`; ADR-086 adds a separate opt-in on-demand Companion transcripts panel
and guarded POST read/search/delete routes when `enabled + transcripts`; ADR-087 adds a separate opt-in on-demand
Companion approvals panel and guarded POST list/approve/deny routes when `enabled`, extended by ADR-089 with optional
low/medium decide-and-remember; ADR-088 adds a separate opt-in on-demand Companion permissions panel and guarded POST
list/revoke routes when `enabled`. Approval actions remain one-off approve/deny (with optional low/medium remember,
no arbitrary permission creation/granting, allowlist/config editing, or execution/claim), and default
HTML/JSON stay memory-, transcript-, approval-, and permission/allowlist-content-free.
- Companion voice converse (IMPLEMENTED, ADR-071): `jarvis companion converse` uses the existing 
`enabled + stt` microphone STT then shared `_ask_local` ask/routing (`--agent` default `auto`, explicit wins, 
`--tools`, `--max-tokens` 256, snapshot agents default to `gold_snapshot`). Text mode writes transcript/route to 
stderr and the answer to stdout; JSON returns `{transcript, agent, route, answer}`; errors are redacted and exit 1. No 
TTS, memory write, executor, scheduler, or new dependency; live-mic text/JSON and default/`--agent gold --json` smoke 
verified on 2026-12-18. Optional transcript persistence was added later (ADR-077).
- CLI console safety (IMPLEMENTED, ADR-072): `main()` runs `_configure_console()`, which reconfigures available stdout/stderr streams to UTF-8 with replacement errors so Unicode model answers or transcripts do not raise `UnicodeEncodeError` on legacy Windows consoles. JSON output remains ASCII-escaped; no data, network, scheduler, or decision-path change.
- Companion local Kokoro TTS (IMPLEMENTED, ADR-075): `LocalVoice.speak()` routes internally between default offline Windows SAPI and opt-in local Kokoro behind `[companion] enabled + voice`; `tts_engine` (`sapi` default/`kokoro`) and `tts_model_path` are validated and present in both profiles, with env overrides for engine/model/voice. Kokoro lazily imports the separately installed global `kokoro` package, validates a local model directory and voice file, caches a CPU `KPipeline`, converts chunks to in-memory mono 24 kHz PCM16 WAV, plays with `winsound`, and reports redacted `VoiceError`; no silent fallback, downloads, new repository dependency, online voice, executor, scheduler, decision-path, or trading change.
- Companion transcript persistence (IMPLEMENTED, ADR-077): `jarvis_ext/companion/transcripts.py` stores completed
non-empty `converse` turns in a separate default-off SQLite schema v1 DB
(`%LOCALAPPDATA%\JARVIS\companion-transcripts.sqlite3`; `JARVIS_COMPANION_TRANSCRIPT_DB`/`transcript_db_path`) gated
by `enabled + transcripts`. Redacts content before storage, caps user/assistant/agent/route text, keeps the newest
500 entries, rejects repo/`:memory:`/approvals-DB/memory-DB collisions, and keeps metadata-only audit events. Adds
`jarvis companion transcript list|search|delete|clear` (`clear --yes`), read-only status/dashboard counts, and (ADR-086) guarded loopback dashboard read/search/delete actions with on-demand content loading. Converse
preflights the store before listening and warns while preserving the answer if saving fails; `listen`/`transcribe`
persist nothing and transcripts never feed memory, prompts, evidence, decisions, alerts, monitor state, or trades.
- WorldMonitor remains AGPL-3.0-only and clean-room only. OpenUltron reuse requires Apache-2.0 
notices. See ADR-060.

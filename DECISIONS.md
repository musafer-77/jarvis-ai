# DECISIONS — Architecture Decision Records

Format: ID · date · status · context · decision · consequences.

---

## ADR-001 — Foundation is OpenJarvis (extend, do not fork)
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Need a local-first agent framework with engines, memory, tools, scheduler, MCP.
- **Decision:** Build JARVIS as extensions on OpenJarvis (Apache-2.0) via its registries/ABCs. Keep the core minimally modified.
- **Consequences:** Reuse proven primitives; must respect upstream compatibility; our code lives in `jarvis_ext/`.

## ADR-002 — Local model: LFM3-1.7B-Uncensored
- **Date:** 2026-12-01
- **Status:** Accepted (license VERIFIED — LFM Open License v1.0, personal/research use free)
- **Context:** ~1.7B local model; candidates LFM3-1.7B-Uncensored vs Qwen3.5-2B-MoE-A1.3B-abliterated.
- **Decision:** LFM3-1.7B-Uncensored (Q4 GGUF). Purpose-built for agentic tool-calling/structured output; proven on MX550-class GPU (~60 tok/s, ~2.3 GB peak); dense, well supported in llama.cpp.
- **Rejected:** Qwen MoE-ified model — untrained community conversion, bleeding-edge llama.cpp, quality risk.
- **Consequences:** Not suited to complex multi-step reasoning → deterministic tools do the heavy lifting.

## ADR-003 — Inference runtime: llama.cpp
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** 2 GB VRAM MX450; need partial offload + CPU fallback.
- **Decision:** llama.cpp via OpenJarvis Engine; OpenAI-compatible server.
- **Consequences:** Partial GPU offload; AVX-512 CPU fallback; benchmark before fixing quant.

## ADR-004 — DXY via proxy
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** DXY is an ICE proprietary index; no free official API.
- **Decision:** Primary yfinance `DX-Y.NYB` (delayed); fallback FRED `DTWEXBGS` (broad dollar). Label all values "derived/delayed proxy."
- **Consequences:** Never present as official ICE DXY; cross-check the two.

## ADR-005 — WorldMonitor as optional on-demand service
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** WorldMonitor (AGPL-3.0) is a heavy full web stack; must not be a core dependency.
- **Decision:** Run separately via Docker on demand; consume via its API through a data adapter. JARVIS remains independent.
- **Consequences:** Global intelligence optional; avoid 24/7 resource load.

## ADR-006 — Alerts channel: Telegram (deferred)
- **Date:** 2026-12-01
- **Status:** Accepted (implementation deferred)
- **Context:** Preferred initial channel is Telegram; user will create bot token later.
- **Decision:** Design alert layer provider-independent; wire Telegram when token exists.
- **Consequences:** No blocking dependency on Telegram during v0.

## ADR-007 — Twelve Data free tier accepted
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Need gold/FX prices within zero-cost.
- **Decision:** Twelve Data free tier (800 req/day) as primary price adapter; yfinance/Stooq fallback.
- **Consequences:** Respect rate limits; free-tier signup required.

## ADR-008 — Documentation set and separation
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Base spec lists 8 docs; user added AGENTS/HANDOFF/TODO/PROGRESS.
- **Decision:** 12 docs. `AGENTS.md` and `HANDOFF.md` in repo root as living files. `TASKS.md` = phase backlog; `TODO.md` = live checklist; `PROGRESS.md` = state snapshot; `CHANGELOG.md` = history; `DECISIONS.md` = ADRs.
- **Consequences:** Clear, non-duplicated roles; state files updated every feature.

## ADR-009 — Use OpenJarvis Telegram channel for alerts
- **Date:** 2026-12-01
- **Status:** Accepted (verified channel exists)
- **Context:** Alerts need a free channel; OpenJarvis ships `channels/telegram.py` and `python-telegram-bot`.
- **Decision:** Reuse the OpenJarvis Telegram channel rather than building a bespoke client; still keep the alert layer provider-independent.
- **Consequences:** Less custom code; wire the bot token when provided.

## ADR-010 — FXMacroData tool as a candidate macro/econ source
- **Date:** 2026-12-01
- **Status:** Accepted (candidate)
- **Context:** OpenJarvis ships `tools/fx_macro.py` backed by FXMacroData REST; USD releases/calendar answer without a key.
- **Decision:** Evaluate `fx_macro` as a free USD economic-data source alongside Forex Factory/FRED; document any key requirement.
- **Consequences:** Possible simplification of the economic-calendar adapter; verify coverage and ToS before relying on it.

## ADR-011 — Pin llama.cpp >= v0.8.0 (b11960) for LFM3
- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** LFM3 (`lfm3` arch) was added to llama.cpp in v0.8.0 (b11960, 2026-10-28). Older builds cannot load LFM3.
- **Decision:** Use a llama.cpp build >= v0.8.0/b11960 (Windows CUDA cu12 build for MX450); document the version in `RESEARCH.md` §9.
- **Consequences:** No "latest random" builds; record the exact build used for reproducibility. MX450 offload via `-ngl N` (partial) to be benchmarked.

## ADR-012 — Local runtime: CUDA b12900, full offload, ctx 16384
- **Date:** 2026-12-02
- **Status:** Accepted (verified)
- **Context:** MX450 (2 GB); LFM3 needs >= b11960; benchmarked `-ngl` and context sizes.
- **Decision:** Use official CUDA 12.4 build **b12900** at `C:\Users\rmjaw\tools\llama.cpp-cuda`; serve `-ngl 99 -c 16384 --jinja -a lfm3 --port 8080`; disable thinking at startup with `-rea off`. Scripts in `scripts/`.
- **Consequences:** ~50 t/s generation; full offload beats partial; 32K fits but is tight (1861/2048 MiB), so 16K is the safe default. PowerShell 5.1 strips JSON quotes, so `-rea off` is preferred over `--chat-template-kwargs`.

## ADR-013 — Extension package + launcher (no core fork)
- **Date:** 2026-12-02
- **Status:** Accepted (verified)
- **Context:** OpenJarvis discovers tools only from its built-in import list (`tools/__init__.py`); it has no plugin or entry-point loader.
- **Decision:** Add `jarvis_ext/` that imports `openjarvis.tools` and registers tools via `ToolRegistry`; provide a thin `python -m jarvis_ext` launcher (`scripts/jarvis.ps1`). Do not edit `openjarvis/`.
- **Consequences:** Tools work through our launcher/SDK; the upstream `jarvis` CLI does not auto-load them. Revisit MCP if upstream CLI compatibility becomes required.

## ADR-014 — Price data behind a provider-neutral adapter
- **Date:** 2026-12-02
- **Status:** Accepted (verified)
- **Context:** Twelve Data is the first price source; yfinance/Stooq fallbacks are planned.
- **Decision:** Define a `PriceProvider` protocol and `PriceQuote`/`PriceBar`/`PriceSeries` types; implement `TwelveDataProvider`; expose `market_price` as a `BaseTool` that depends on the protocol, not the vendor. `get_price_provider()` is the composition root; the tool accepts an injected provider.
- **Consequences:** Adapter is testable with `httpx.MockTransport` and fake providers; future providers plug in without changing the tool. The tool reports the active provider's `source` and free-plan limits.

## ADR-015 � Keyless Yahoo chart feed for DXY and yields
- **Date:** 2026-12-02
- **Status:** Accepted (verified live)
- **Context:** Phase 1 needs DXY and US Treasury yields. FRED's public CSV endpoint timed out from this network; `yfinance` would add a heavy pandas/numpy dependency. Yahoo's chart endpoint exposes `DX-Y.NYB`, `^TNX`, `^TYX`, `^FVX` and `^IRX` without a key.
- **Decision:** Use the Yahoo chart endpoint via `httpx` behind `YahooChartProvider` and `YahooMacroProvider`; expose it as the `macro` tool. Keep FRED (`DTWEXBGS`, DGS series) as the planned fallback/primary when reachable. Label the feed unofficial/delayed.
- **Consequences:** Zero-key, zero-cost DXY/yield data with no new dependencies; tests use `httpx.MockTransport`. Quotes request `range=1d` for a correct 1-day change, and intervals are normalized to the shared `1day`/`1week`/`1month` domain. The endpoint is undocumented and may change or rate-limit. Never present the DXY feed as official ICE data; ToS/automated access is tracked in OPEN_QUESTIONS #12.
- **Superseded for yields (2026-12-02):** ADR-017 makes FRED the primary yields source; Yahoo remains the DXY primary and the yields fallback.

## ADR-016 — Pure-Python deterministic TA core
- **Date:** 2026-12-02
- **Status:** Accepted (verified)
- **Context:** Phase 1 needs a deterministic TA engine before the Gold Snapshot pipeline. NumPy/pandas are installed, but the current data volume (250 daily bars) is small and the project prefers standard library unless justified.
- **Decision:** Implement `jarvis_ext/ta/` as pure Python stdlib: `TAParameters`, `IndicatorSet`, `DataQuality`, `TechnicalAnalysis`, pure indicator functions, and `analyze(series, params)`. Expose it as the `technical_analysis` tool behind the existing `PriceProvider`. TA returns evidence, contradictions, and a regime; it never emits BUY/SELL. Defaults (EMA 20/50/200, RSI/ATR/ADX 14, BB 20/2, 60/250 bar thresholds, 4-bar staleness, 5-bar gap threshold) are documented v0 heuristics.
- **Consequences:** No new dependencies; indicators are unit-tested against hand-computed fixtures and synthetic regimes. The engine accepts descending provider bars, sorts ascending for calculation, collapses duplicate timestamps deterministically, validates OHLC, and flags stale/insufficient/gapped data. The Gold Snapshot pipeline must treat `data_quality.usable=False` as a veto. Thresholds remain configurable through `TAParameters`; per-asset calibration and advanced cross-market analysis remain future work.
- **Review refinements (2026-12-02):** Staleness is measured from `PriceSeries.fetched_at` rather than wall clock, so identical inputs reproduce. Percentile rank uses a midrank, so flat/equal volatility maps to ~50 instead of 100. Regime precedence favors a strong trend over breakout/high-volatility labels; `breakout` and `volatility` stay separate fields. `roc_fast`, `roc_slow`, and `volume_sma_period` are configurable. Multi-timeframe context remains deferred.

## ADR-017 — FRED primary for yields, Yahoo fallback
- **Date:** 2026-12-02
- **Status:** Accepted (verified live)
- **Context:** Phase 1 needs reliable US Treasury yields for the Gold Snapshot. FRED's public `fredgraph.csv` endpoint is reachable again and needs no key; Yahoo remains a keyless fallback but is undocumented. Yields and spreads can be negative, so the positive-price validator is too strict.
- **Decision:** Add `FredMacroProvider` as the primary yields source for `US2Y`, `US5Y`, `US10Y`, `US30Y`, and `US13W`, with Yahoo fallback via `FallbackMacroProvider`. Map `US2Y→DGS2`, `US5Y→DGS5`, `US10Y→DGS10`, `US30Y→DGS30`, and `US13W→DTB3` (3-month T-bill, discount basis, labeled). Keep DXY on Yahoo; `DTWEXBGS` is not a DXY substitute. FRED is daily-only; reject intraday intervals. Add `validate_macro_quote`/`validate_macro_series` so finite negative yields and spreads are valid.
- **Consequences:** No new dependencies; tests use `httpx.MockTransport`. FRED failures fall back to Yahoo; `US2Y` uses `2YY=F` (2-year T-note yield futures) as a labeled fallback because Yahoo has no constant-maturity 2Y series. DXY naturally routes to Yahoo because FRED has no DXY series. Treasury CSV remains unused. The `macro` tool and CLI report the actual source (`fred_macro` or `yahoo_macro`). FRED terms were verified for personal, non-commercial use with attribution and no bulk extraction; the adapter fetches one series on demand. Yahoo ToS/automated access remains tracked in `OPEN_QUESTIONS #12`.

## ADR-018 — Gold Snapshot v0: deterministic briefing, conservative vetoes
- **Date:** 2026-12-03
- **Status:** Accepted (verified live)
- **Context:** Phase 1 needs an end-to-end daily Gold briefing without paid APIs or trade execution. The data needed is available: 250 daily `XAU/USD` bars (Twelve Data), DXY (Yahoo proxy), and US2Y/US10Y (FRED primary, Yahoo fallback). News, economic calendars, FedWatch, and geopolitics are not yet implemented and must not be implied.
- **Decision:** Add `jarvis_ext/snapshot/` with deterministic types, decision rules, and a text renderer; add the `gold_snapshot` tool and `snapshot` CLI (`text` default, `--format json`). Rules (`gold_snapshot_v1`): buy/sell bias requires a strong Gold trend, at least two of momentum/structure/breakout, at least one confirming DXY (>=0.20%) or US10Y (>=4.0 bps) move, and no contradiction. Missing required DXY/US10Y, stale/insufficient Gold data, extreme volatility, or high volatility without a strong trend veto to WAIT. US2Y is context-only. Same-direction Gold/DXY or Gold/yields is treated as a contradiction, not confirmation. Weak/neutral evidence returns NO CLEAR DIRECTION. Confidence reflects evidence/data quality, never profit probability.
- **Consequences:** One deterministic daily briefing with no LLM-invented numbers; the tool returns JSON and the CLI renders text. The snapshot explicitly reports missing/limitations, never claims news/catalyst knowledge, and never executes trades. Thresholds are v0 heuristics requiring later calibration. Multi-timeframe, news/calendar, FedWatch/geopolitics, alerts, history/outcome memory, and review remain PLANNED. Twelve Data/Yahoo ToS questions remain open.
- **Review refinements (2026-12-03):** Same-direction Gold/DXY or Gold/US10Y is neutral evidence plus a hard macro-conflict veto, never confirmation. US2Y remains context-only and cannot confirm or veto. The tool always returns JSON (including errors), enforces XAU/USD, daily bars and at least 250 requested bars, and confidence requires 2-3 technical confirmations. The CLI renders text by default; `--format json` is machine output.
- **Calendar exception (2026-12-03):** ADR-019 adds scheduled high-impact USD event risk; the “news/calendar” line above is superseded for scheduled events. News, release surprises, FedWatch, and geopolitics remain PLANNED.

## ADR-019 — Economic-calendar sources and deterministic scheduled-event risk
- **Date:** 2026-12-03
- **Status:** Accepted (live verified; ToS follow-ups open)
- **Context:** Gold Snapshot v0 needed honest awareness of scheduled economic risk without paid data. Forex Factory was rejected because its terms prohibit copying/redistribution and its export lacks actuals. ShowMyTrades exposes a keyless public calendar; FXMacroData exposes a keyless USD calendar suitable as a fallback. Calendar data is third-party, can change, and must never be presented as certainty.
- **Decision:** Add `jarvis_ext/data/calendar.py` with a provider-neutral `CalendarProvider` and validated `CalendarEvent`. Use ShowMyTrades as primary and FXMacroData USD as fallback; fall back only on provider failure/malformed data, never on a valid empty response. Add the `economic_calendar` tool and `calendar` CLI. In the Gold Snapshot, evaluate **high-impact USD** events only: a ±30-minute window is a blackout and forces WAIT; a 24-hour window raises event risk and caps confidence at medium; missing calendar data forces WAIT. Date-only/tentative events never receive an invented time and do not trigger blackout. A non-empty actual means released; recent releases are context-only. External text is normalized and truncated. The tool defaults to high/medium impacts while the snapshot requests only high.
- **Consequences:** The snapshot now distinguishes scheduled event risk from news and release surprises; it still does not predict event outcomes or assess news, FedWatch, or geopolitics. Calendar failure disables directional bias rather than silently assuming safety. ShowMyTrades attribution/redistribution terms and FXMacroData ToS remain unresolved (`OPEN_QUESTIONS` #13/#14); the FXMacroData terms page returned HTTP 403 and its free tier is rate-limited/delayed. Provider coverage can change, so health checks and live verification remain required.

## ADR-020 — Multi-timeframe context: daily decision + weekly/4H
- **Date:** 2026-12-04
- **Status:** Accepted (live verified)
- **Context:** The daily Gold Snapshot ignored higher- and lower-timeframe context. Twelve Data Basic supports 250 `1week` and `4h` bars for `XAU/USD`, and a 3-credit snapshot fits the 8/minute, 800/day allowance. Adding context can improve explanation quality, but higher-timeframe data can be missing, stale, or conflicting and must not silently override the primary daily model.
- **Decision:** Keep the daily timeframe as the sole decision timeframe and add weekly/4H as deterministic context (`gold_snapshot_v2`). Fetch 250 bars per timeframe. A usable, complete weekly context with a strong opposing trend vetoes a directional daily bias to WAIT. Missing or incomplete weekly context caps confidence at medium but never forces WAIT; a weak/neutral weekly context has no effect. A 4H trend or momentum opposing the daily setup is recorded as a contradiction/warning only and never changes bias or confidence. Store each context as a `TimeframeContext` wrapper plus the full `TechnicalAnalysis`; absence is `null`. Use `timezone=UTC` on `/time_series`. 4H uses `stale_after_bars=20` (~80 hours) for weekend/holiday tolerance; weekly uses the shared TA staleness threshold. Weekly/4H fetch, validation, interval, symbol, staleness, or incompleteness failures degrade to warnings; only daily failure is fatal.
- **Consequences:** The snapshot now has honest multi-timeframe context without weakening the daily veto model. Weekly and 4H reuse the v0 TA thresholds, so per-timeframe calibration remains planned. Context fetches add 2 Twelve Data credits per snapshot; rate limits are the practical ceiling. The 4H staleness override is intentionally coarse and should be revisited with real market-calendar data.

## ADR-021 — News context: RSS-first, optional GDELT, never a veto
- **Date:** 2026-12-04
- **Status:** Accepted (live verified; feed ToS/attribution follow-ups open)
- **Context:** The Gold Snapshot needed honest headline awareness without paid news APIs or unverified sentiment. Official and market RSS feeds are free and reachable, but they vary in format/encoding and can fail independently. GDELT is free but returned HTTP 429 in a live check, so it cannot be a default dependency. Headlines are untrusted third-party text and must never influence tool permissions or override rules.
- **Decision:** Add `jarvis_ext/data/news.py` with a provider-neutral `NewsProvider`, an `RSSNewsProvider` aggregating a default set of Federal Reserve, BLS CPI/Employment, BEA, CNBC Economy, and Forexlive feeds, and an optional `GDELTNewsProvider` that is not in the default composition. Normalize RSS 2.0, RSS 1.0/RDF, and Atom; follow redirects; strip HTML; canonicalize URLs and remove tracking parameters; dedupe by URL/title; filter by recency; and report per-feed warnings. Add deterministic `jarvis_ext/snapshot/news.py` scoring/categories/ranking. Bump rules to `gold_snapshot_v3`. News is a `NewsContext` attached to the snapshot and rendered as text/JSON, but it is never part of `missing`, never forces WAIT, and never changes bias or confidence. Unavailable news produces a quality warning only. Add the `news` tool/CLI and doctor/config wiring. Treat all headline text as untrusted context; sanitize/truncate it and keep it out of control flow.
- **Consequences:** The snapshot can show relevant recent headlines without pretending to verify, sentiment-score, or trade on them. News failures degrade gracefully and cannot silently suppress a directional bias. Feed availability, encoding, redirects, and terms can change; the adapter reports warnings and must be live-checked. No source is described as official sentiment or a complete news picture. RSS/GDELT terms, automated access, and attribution remain open questions.

## ADR-022 - Economic release surprises: biquote, context only
- **Date:** 2026-12-04
- **Status:** Accepted (live verified; third-party caveat)
- **Context:** The calendar slice could describe scheduled risk but could not measure actual-versus-forecast surprises. ShowMyTrades only exposes a short past window (about 6 hours) and returned no historical actuals in a live check; FXMacroData's current calendar endpoint is schedule-only. A free source with recent actuals and forecasts was required. biquote.io exposes a keyless public calendar with recent actual/forecast values, and its terms permit internal use and derived analysis with no raw-feed redistribution.
- **Decision:** Add `jarvis_ext/data/releases.py` with a provider-neutral `ReleaseProvider` and `BiquoteReleaseProvider`. Query high-impact USD indicator rows for a 72-hour lookback by default, require an exact timestamp and numeric actual, normalize to UTC, dedupe by event ID, ignore non-USD/approximate/malformed rows with warnings, and keep `limit=500`. Use `revisedPrevious` only when present; do not use the observed `revision` counter. Add deterministic `jarvis_ext/snapshot/surprises.py` (`SurpriseContext`, `ReleaseSurprise`, `SurpriseParameters`) that computes direction, rounded difference/percent difference, previous change, and revised-previous change. Bump rules to `gold_snapshot_v4` and attach `surprise_context` as context only. Add the `surprises` CLI and release-provider injection into `gold_snapshot`.
- **Consequences:** The snapshot now shows recent release surprises without claiming to predict gold's reaction or direction. Release surprises never enter required `missing`, never force WAIT, and never change bias/confidence; unavailable releases produce a quality warning only, while a valid empty result remains available. biquote is a third-party aggregator with no SLA and is not official BLS/BEA consensus data; treat its values as unverified context, monitor field stability, and degrade gracefully. Release revisions and causal inference remain out of scope; observed post-release moves are added separately in ADR-023.

## ADR-023 - Observed post-release moves: 15-minute bars, context only
- **Date:** 2026-12-04
- **Status:** Accepted (live verified; third-party caveat)
- **Context:** The release-surprise slice could show actual-versus-forecast values but not what gold did after the scheduled time. Twelve Data Basic supplies 15-minute `XAU/USD` bars; a 500-bar request covers roughly five days, enough for the default 72-hour lookback plus the reaction windows. The feature must not introduce lookahead bias, imply causality, hide overlapping events, or affect the deterministic decision.
- **Decision:** Add `jarvis_ext/snapshot/reactions.py` and `ReactionParameters`/`ReactionPoint`/`ReleaseReaction`. Fetch one 15-minute `XAU/USD` series only when selected releases exist. Use only completed bars: the baseline is the last completed bar at or before the scheduled release, and each endpoint is the first completed bar at or after `release + window`; no bar may start before the release for the endpoint. Default windows are 30 and 120 minutes, configurable in 15-minute multiples. Reject a baseline older than 30 minutes and an endpoint gap larger than one 15-minute bar. Mark windows pending when they have not elapsed or the next bar is not complete, unavailable when data is missing or stale, and overlap when another high-impact USD release falls inside the window. Attach the result to each `ReleaseSurprise`, bump rules to `gold_snapshot_v5`, and render it as "post-release move" rather than "reaction" or causality.
- **Consequences:** The snapshot now shows descriptive observed moves after scheduled releases without changing bias, confidence, required data, or WAIT behavior. The feature costs one extra Twelve Data credit per snapshot when releases are present; `surprises --with-reactions` is opt-in to avoid that cost in the standalone CLI. Intraday failure degrades to a quality warning and an unavailable reaction. biquote timestamps remain third-party; 15-minute bars are third-party and delayed. Releases beyond the 500-bar window, DXY/yield reactions, release revisions, and causal attribution remain out of scope.

## ADR-024 - Local snapshot history: SQLite, opt-in save, deterministic changes
- **Date:** 2026-12-04
- **Status:** Accepted (implemented; tests passing)
- **Context:** Gold Snapshot v5 is still a one-shot briefing. Scheduler-driven monitoring and alerts need a durable series of runs, but the project must stay zero-cost, local-only, and independent of any hosted service. The history must not become a hidden input to the deterministic decision path.
- **Decision:** Add `jarvis_ext/history/` using the standard-library `sqlite3` module. Store each saved snapshot as summary columns plus canonical JSON and a SHA-256 payload hash. The default database is `get_data_dir() / "snapshot_history.sqlite3"` (OpenJarvis root, normally `~/.openjarvis`), overridable with `JARVIS_SNAPSHOT_DB`; paths inside this repository are rejected. Saving is opt-in through `snapshot --save`, while `history` reads records without network access and does not create a database when none exists. Use schema `user_version=1`, WAL mode, a unique payload hash for idempotent saves, and a default retention of 500 records. Add deterministic `detect_changes` for rules version, symbol, interval, bias, confidence, regime, event risk, blackout, missing count, warning count, and surprise/reaction counts. Keep history out of bias, confidence, WAIT, required `missing`, and explanation generation.
- **Consequences:** Snapshots can now be reviewed as a local audit trail and compared across runs without new dependencies, paid storage, or network calls. The database may contain public headlines, URLs, and market data from the snapshot, but no API keys or secrets. There is no scheduler, alert delivery, outcome scoring, trend analytics, or causal attribution in this slice; those remain later work. If the schema changes, a new migration/version is required rather than silently reinterpreting old rows.

## ADR-025 - Scheduled monitoring and local-first alerts
- **Date:** 2026-12-05
- **Status:** Accepted (implemented; tests passing; Telegram live send not verified)
- **Context:** Snapshot history gave the project a durable run series, but there was still no way to run the pipeline on a schedule or surface material changes. The laptop is not always on, the project must remain zero-cost and local-first, and alerts must never become a trade instruction or a decision input. OpenJarvis `TaskScheduler` is designed for prompt jobs and needs a long-running process plus the `JarvisSystem`; using it here would add machinery without making the one-shot CLI more reliable.
- **Decision:** Use the external Windows Task Scheduler for scheduling `jarvis monitor run`, registered by `scripts/install-monitor-task.ps1` with an at-logon trigger, a 30-minute repetition, `StartWhenAvailable`, `IgnoreNew`, and a limited interactive principal. Add `jarvis_ext/monitor/` for TOML configuration and the one-shot orchestration, and `jarvis_ext/alerts/` for deterministic high-severity selection, SHA-256 fingerprints, per-fingerprint cooldown, SQLite delivery state, retries, a JSONL local log, and an optional Telegram sink. The local log is always written; Telegram is opt-in through `[alerts] telegram_enabled` plus `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Defaults are high-severity only, a 360-minute cooldown, and no first-run alert. Store alert state under the OpenJarvis data directory and reject repository-local paths. Keep alerts outside `gold_snapshot_v5`; they may describe a saved snapshot but must never change bias, confidence, `missing`, or WAIT behavior.
- **Consequences:** The laptop can catch up after sleep through Task Scheduler, and a failed Telegram send is retained as pending instead of silently lost. The local log is the guaranteed delivery path; Telegram availability is optional and must be live-verified separately. The scheduler is Windows-specific, and the task must be registered manually with the script. Alert history is an audit trail, not a decision input. Outcome tracking, adaptive scheduling, escalation rules, and trade execution remain out of scope.

## ADR-026 - Adaptive session-aware monitoring
- **Date:** 2026-12-05
- **Status:** Accepted (implemented; tests passing; task re-registered at 15 minutes on 2026-12-06; task action later superseded by ADR-030)
- **Context:** A fixed 30-minute Task Scheduler run fetched a snapshot on every heartbeat, including weekends and the daily market break, and could not react to high-impact events. Each snapshot costs roughly three to four Twelve Data credits against an 800/day allowance, so idle fetches are expensive and noisy. The laptop sleeps, so a long-running in-process scheduler is less reliable than Windows Task Scheduler catch-up. The monitor must stay zero-cost, local, and outside the `gold_snapshot_v5` decision path.
- **Decision:** Keep the external Task Scheduler heartbeat but shorten it to 15 minutes, and add a deterministic due gate inside `jarvis monitor run` so most heartbeats do not fetch. Add a `[schedule]` config block and a separate `monitor_state.sqlite3` (schema `user_version=1`) under the OpenJarvis data directory, overridable with `JARVIS_MONITOR_STATE_DB` and guarded against repository-local paths. Evaluate the market session in `America/New_York` (with a DST-aware fallback if `tzdata`/`zoneinfo` is unavailable): Friday 17:00 ET through Sunday 18:00 ET and the daily 17:00-18:00 ET break are closed. The due order is: schedule disabled, first run, hot event window, market closed, daily credit budget, error backoff, forced run, stale data, then the base interval. A hot window is 120 minutes before and after a confirmed high-impact USD event taken from the latest saved snapshot payload. Defaults: base 30 minutes, hot 15 minutes, stale after 6 hours, error retry 15 minutes, 700 credits/day, 4 credits/run. Add `--check` (report without fetching), `--force` (override interval/session/hot/stale but still respect the budget and a recent error backoff), and `--ignore-budget`; `--dry-run` and `--check` never write state. Record success after a save, skips without fetching, and transient build errors with a 15-minute retry. Credits are accounted as the configured `credits_per_run` estimate. Show session, due reason, next due/event, runs, credits, and last attempt/success/error in `monitor status`. Use `America/New_York` through `zoneinfo`; if the IANA data is unavailable, use a deterministic US DST fallback rather than a fixed offset.
- **Consequences:** Idle heartbeats become cheap and weekends no longer fetch after the initialization run. The first run is always due even when the market is closed, so installation produces one baseline snapshot. Event windows are only as fresh as the latest saved snapshot (up to about 24 hours old), so a newly announced event may not trigger hot cadence until the next run; a dedicated calendar poll remains future work. Credit accounting uses the configured per-run estimate and the cap is approximate. The approved order places the first run, hot window, and closed-session check before the budget, so those gates can still run while the budget is exhausted; the budget gates the remaining open-market runs. The heartbeat still wakes every 15 minutes, which is acceptable because the gate is local. State and schedule metadata never feed `gold_snapshot_v5`; alert priority tiers and escalation remain a separate decision (ADR-027). The existing task was re-registered to the 15-minute heartbeat on 2026-12-06; ADR-030 later replaced the PowerShell action with the hidden `pythonw.exe` launcher while preserving this schedule.

## ADR-027 - Alert priority tiers and persistent escalation
- **Date:** 2026-12-06
- **Status:** Accepted (implemented; tests passing)
- **Context:** The alert policy treated every qualifying change as one high-severity notification, so a high change during an imminent event looked the same as an ordinary high change. The local JSONL log and Telegram also shared one cooldown, which made routing and escalation impossible. A persistent condition could be suppressed forever without ever becoming more visible. The feature must stay local, zero-cost, notification-only, and outside the `gold_snapshot_v5` decision path.
- **Decision:** Add `AlertPriority` with `info`, `normal`, `high`, and `critical`. Map low change severity to `info`, medium to `normal`, and high to `high`; a high-severity change with an active blackout or `imminent` event risk becomes `critical`. Keep `min_severity` as the gate for which changes produce alerts, defaulting to `high`; lower tiers are available by lowering `min_severity`. A first-run baseline stays `high` and is still suppressed unless `notify_on_first_run` is enabled. Route by tier: the local JSONL log accepts `info` and above, while Telegram accepts `high` and above by default. Use per-tier cooldowns of 60 minutes for `critical`, 360 for `high`, 720 for `normal`, and 1440 for `info`. Escalate a persistent fingerprint after three cooldown suppressions, one tier per escalation, no more often than every 120 minutes from the last send or escalation, capped at `critical`; do not emit recovery notices. Move alert policy keys into `[alerts]`; `[monitor]` keeps only symbol, interval, and outputsize. Add `alert_conditions` and per-priority `alert_deliveries` rows as schema v2, with a v1-to-v2 migration on the next write and read-only access to v1 for status. Keep the local log as the guaranteed path and never let alert state feed the decision rules.
- **Consequences:** Default behavior remains high-only, so existing installations do not suddenly log low/medium changes. Lowering `min_severity` enables the new tiers. Because cooldowns are tracked per priority, a `critical` alert can be delivered even when a `high` alert for the same fingerprint was sent recently. Escalation resends the same fingerprint at a higher priority and persists in `alert_conditions` until it is sent; after a successful send the next occurrence starts from its freshly evaluated tier. Delivery rows are keyed by priority, so a failed higher-priority attempt can retry without overwriting an earlier successful lower-priority row. There are no recovery notices yet. The JSONL log and SQLite state stay local; Telegram remains optional and unverified live. No trade is executed and no causal claim is made.

## ADR-028 - Gold specialist agent: deterministic prefetch, model explanation
- **Date:** 2026-12-07
- **Status:** Accepted (implemented; live verified; tests passing)
- **Context:** Gold Snapshot v5 is deterministic and already returns a grounded briefing. A general tool-using agent loop could call tools repeatedly, recompute indicators, or invent numbers, and the small local model is better used for explanation than decision-making. The user chose a deterministic prefetch followed by one model call, and chose not to change the default agent.
- **Decision:** Add `jarvis_ext/agents/gold.py` and register `GoldAgent` as `gold`, subclassing `ToolUsingAgent` but overriding `run` to execute exactly one `gold_snapshot` tool call (`action=snapshot`, `symbol=XAU/USD`, `interval=1day`, `outputsize=250`). Stop without model generation when the tool is missing, fails, or returns an unreadable payload. Otherwise send one system-prompted request containing the snapshot JSON, the user question, and prior non-system conversation, at temperature 0.2; strip think tags and use a deterministic fallback if the model fails or returns empty content. Include agent/tool/bias/confidence/error/fallback metadata. Keep `simple` as the default; `ask --agent gold` is explicit, and `_cmd_ask` supplies `gold_snapshot` by default when that agent is selected without `--tools`. Register only through the `jarvis_ext` entry point.
- **Consequences:** Gold explanations are grounded in one snapshot and fail honestly rather than guessing. There is no agent tool-loop and no extra model call. Prompt rules reduce but do not eliminate small-model drift; the agent remains analysis-only, never executes or recommends trades, and does not verify news, infer release causality, or change snapshot rules. The upstream `jarvis` CLI will not see this agent unless it imports `jarvis_ext`.

## ADR-029 - Snapshot outcome tracking: local, deterministic, review-only
- **Date:** 2026-12-07
- **Status:** Accepted (implemented; live verified; tests passing)
- **Context:** Snapshot history records what JARVIS believed at a point in time, but not whether a directional bias was followed by price. Review needs a deterministic way to measure saved calls without changing the snapshot, alerts, monitoring, or LLM behavior. The laptop is not always on, data is third-party, and the project must stay zero-cost and local.
- **Decision:** Add `jarvis_ext/review/` with `OutcomeParameters`, `OutcomeEngine`, summary/grouping helpers, and text/JSON renderers. Use daily bars from the existing `PriceProvider` and fetch one series per symbol with `outputsize=5000` per run. Baseline date is the saved payload's `technical.as_of`, falling back to `generated_at`; baseline close is the saved snapshot close. A horizon is the bar exactly N daily rows after the baseline, not a calendar-day return. Daily bars dated on or after the series `fetched_at` date are excluded as potentially partial or future. Statuses are `complete`, `pending`, and `unavailable`; pending means the target bar has not arrived yet, while unavailable covers a missing/older baseline or provider failure. Directional hit rate counts only `buy_bias` and `sell_bias`; `wait` and `no_clear_direction` are reported separately. Extend the local history database to schema `user_version=2` with a `snapshot_outcomes` table, upserts keyed by `(snapshot_id, horizon_days)`, and orphan pruning with snapshot retention. Add `review outcomes --limit --horizons --save --format`; saving is opt-in. Outcome review is read-only unless `--save` is passed.
- **Consequences:** Saved calls become measurable without new services, dependencies, or trade execution. Review stays offline except for the price-series fetch, costs one Twelve Data credit per symbol per run, and never feeds bias, confidence, WAIT, alerts, or monitoring. Because the source currently emits daily rows for weekends, horizons are bar counts rather than a strict exchange trading calendar; the output says `+1d`/`+5d` and does not claim exchange-session semantics. Incomplete or unavailable data remains visible instead of being silently dropped; the current daily bar is never scored. On 2026-12-09 live history held 188 rows across 47 snapshots (47 per horizon: 23 completed `+1d`, 24 pending `+1d`, and 47 pending each at `+5d`/`+10d`/`+20d`; nothing complete beyond `+1d`), so directional hit rates are not yet meaningful.

## ADR-030 - Hidden scheduled-task launcher and daily outcome refresh
- **Date:** 2026-12-08
- **Status:** Accepted (implemented; manual run and automatic catch-up live-verified; committed as `9723702`, review fixes `bdbf10f`)
- **Context:** The `JARVIS Gold Monitor` task was useful but ran `powershell.exe` every 15 minutes in the interactive session, so a console window popped up on every heartbeat even when the due gate skipped the fetch. Outcome review also relied on manual `review outcomes --save` runs, so completed outcomes accumulated only when someone remembered. Both tasks must stay local, zero-cost, and outside the `gold_snapshot_v5` decision path.
- **Decision:** Add one launcher, `scripts/run-jarvis-task.pyw`, executed by `pythonw.exe` so no console window is created. The launcher sets the repository and `openjarvis/src` on `sys.path`, redirects stdout/stderr to `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`, and calls `jarvis_ext.__main__.main` with the task arguments. Keep the monitor on its existing 15-minute heartbeat and due gate; change its action to `pythonw.exe "scripts\run-jarvis-task.pyw" monitor run`. Add a separate `JARVIS Gold Outcome Review` task that runs daily at 07:00 local time with `review outcomes --limit 500 --horizons 1,5 --save`, `StartWhenAvailable`, `IgnoreNew`, battery-friendly settings, and the same interactive limited principal. Keep the two tasks independent: review failures must not affect monitoring, alerts, or snapshot decisions.
- **Consequences:** Scheduled runs no longer open PowerShell windows, while task results and launcher output remain available through Task Scheduler and the local log. The monitor continues to use its schedule state and credit budget unchanged. Review costs roughly one Twelve Data credit per day outside the monitor's 700/day accounting. Task registration and changes still require an elevated shell. The outcome-review task is only as current as the local snapshot history; it never executes trades or feeds bias, confidence, WAIT, alerts, monitoring, or model prompts. A manual trigger returned `LastTaskResult=0`. On 2026-12-09 the 07:00 occurrence was missed while the laptop was unavailable (`NumberOfMissedRuns=1`), then `StartWhenAvailable` ran it at 13:33 local (`LastTaskResult=0`, `NumberOfMissedRuns=0`), so catch-up is verified. Because `WakeToRun` is false, exact 07:00 execution is not guaranteed while the laptop sleeps.

## ADR-031 - Read-only local dashboard: stdlib, loopback, no decision inputs
- **Date:** 2026-12-09
- **Status:** Accepted (implemented; 341 tests pass; visually smoke-checked; charting extended by ADR-032)
- **Context:** The project has durable local snapshot history, outcomes, alerts, monitor state, and launcher logs, but reading them required separate CLI commands. The user chose a local dashboard/UI as the next slice. The machine has no FastAPI/uvicorn/starlette installed, the project must stay zero-cost and local, and the dashboard must not become a second decision path, a write surface, or an external-data fetcher.
- **Decision:** Add `jarvis_ext/ui/` with a read-only `DashboardData` assembly layer, a stdlib `ThreadingHTTPServer`, server-rendered HTML, and one static CSS file. Bind only IPv4 loopback (`127.0.0.1` or `localhost`); reject other hosts and ports outside 0-65535. Add `jarvis dashboard [--host] [--port] [--refresh-seconds]`. Serve `/`, `/api/dashboard.json`, `/static/dashboard.css`, and `/healthz`. Use `load_dashboard()` to read snapshot history, stored outcomes, alert conditions, monitor state/decision, Windows task health, and launcher activity; use a short in-process data cache. Add `AlertStateStore.list_conditions()` plus `AlertCondition.severity`/`record_id` for newest-first display. Escape every untrusted snapshot/news/calendar/error string; send CSP (`default-src 'none'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`. Keep the UI data-dense with system fonts and no external assets. Do not add fetch, alert-send, monitor-run, or trade actions; do not add write endpoints.
- **Consequences:** The user can inspect current state from a browser without new dependencies, network calls, or UI assets. The dashboard remains outside `gold_snapshot_v5`: it only displays saved state and schedule/task health. Task health requires a hidden PowerShell probe (cached for 30s) and degrades to an error row if unavailable. The dashboard is IPv4-loopback-only and has no authentication or remote-access support; exposing it beyond loopback would require a new ADR. The UI is server-rendered with no JavaScript; chat, actions, and desktop notifications remain future work, while the price chart is covered by ADR-032. Visual verification used headless Edge at 1440 and 500 px; Edge's minimum layout width makes its 390 px capture unreliable for responsive testing.

## ADR-032 - Server-rendered price path with a bounded snapshot window
- **Date:** 2026-12-09
- **Status:** Accepted (implemented; 341 tests pass; visually verified at 1440 px and 500 px; committed as `a8b25ad`)
- **Context:** The dashboard exposed recent snapshots only as a table, so the saved price path was hard to scan. The UI must stay zero-cost, local, JavaScript-free, and read-only; adding a chart library, CDN, or a second data fetch would violate those constraints. The snapshot table also clipped at narrow widths without an explicit scroll affordance.
- **Decision:** Load up to 60 recent snapshot records and render a close-only inline SVG chart on the server from those saved records. Support `?window=12|24|48|all` with a default of 24; accept only those values and fall back to the default for invalid input. Keep chart labels in HTML below the plot (window change, low/high, time range, latest) so SVG text does not become unreadably small on mobile. Use no JavaScript, chart library, external assets, or extra data fetch. Cap the recent-snapshots table at 12 rows while the chart can use the full 60-record window. Make table scroll regions keyboard-focusable with ARIA labels, a sticky first column, and a mobile scroll hint; allow outcome verdicts to wrap.
- **Consequences:** The price path stays descriptive and reproducible from the local snapshot store; it is not intraday, not interactive, and does not alter the decision path. The filter is a plain link and survives the page's 60-second auto-refresh. Up to 60 records now flow through `/api/dashboard.json`, which is still local-only. Edge's minimum layout width keeps its 390 px capture unreliable; 500 px is the narrowest reliable headless check.

## ADR-033 - Deterministic outcome analytics over stored outcomes
- **Date:** 2026-12-09
- **Status:** Accepted (implemented; 354 tests pass; live-verified read-only; committed as `3e60956`)
- **Context:** Snapshot outcome review measures saved calls, but the stored rows were only summarized by horizon and single-field grouping. The user chose outcome analytics as the next slice. Analytics must stay zero-cost and local, and must not become a second decision path, a write surface, or an external-data fetcher. Completed directional samples are still very small, so any accuracy claim must be sample-size aware.
- **Decision:** Add `jarvis_ext/review/analytics.py` with `wilson_interval`, `confidence_calibration`, `pattern_summary`, and `analyze_outcomes` over existing `snapshot_outcomes` rows. Use a closed-form Wilson 95% interval (stdlib `math` only) and mark each group `sufficient` only at or above `min_samples` (default 10). Calibration counts only complete outcomes and scores directional hit rate only for `buy_bias`/`sell_bias`; patterns cross-tabulate context fields (default regime / bias) from complete outcomes and sort deterministically. Add `review analytics` as a read-only, offline command with no price fetch and no save; it filters by horizon/symbol and reports insufficient samples explicitly. Extend the dashboard outcomes panel and `/api/dashboard.json` with the same analytics. Expand the daily review task to `--horizons 1,5,10,20`.
- **Consequences:** Stored calls gain calibration and context-pattern views without new services, dependencies, or database migrations; `horizon_days` and context fields already exist in schema v2. Analytics never feed bias, confidence, WAIT, alerts, monitoring, or prompts, and no trade execution is added. Because daily rows include weekends and directional samples are currently zero, horizons remain bar counts and hit rates are labeled insufficient; the output is descriptive, not predictive or causal. The scheduled horizon change was applied by an elevated task re-registration on 2026-12-09.

## ADR-034 - Stored outcomes are monotonic and never downgraded by fetch failures
- **Date:** 2026-12-10
- **Status:** Accepted (implemented; 355 tests pass; regression test added)
- **Context:** A Twelve Data outage during a `review outcomes --save` run produced `unavailable` rows for every snapshot/horizon and the unconditional SQLite upsert overwrote 23 complete and 165 pending measurements. The outcomes are recomputable from saved snapshots, but a transient source failure must not erase measurements or silently reset analytics.
- **Decision:** Make `SnapshotStore.save_outcomes` monotonic per `(snapshot_id, horizon_days)`: an incoming `unavailable` never replaces a stored `complete`/`pending` row, and an incoming `pending` never replaces a stored `complete` row. Updates from `unavailable` to any status and from `pending` to `complete` remain allowed, as does recomputing a `complete` row. Return the actual changed-row count from SQLite rather than the submitted count. Keep the engine's `unavailable` reporting unchanged; the guard belongs at the persistence seam so every caller is protected.
- **Consequences:** A failed review run now reports `unavailable` and saves zero downgrades while preserving prior measurements; the next successful run can recompute and update them. First-ever rows for a snapshot may still be stored as `unavailable`, and become `complete`/`pending` on a later successful run. The already-lost rows from the 2026-12-10 outage are not recoverable from the database, but are recomputable from saved snapshots once Twelve Data returns. No schema migration is required; the change is a conflict-update predicate.

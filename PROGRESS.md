# PROGRESS — current state snapshot

Updated every feature.

---

## Snapshot (2026-12-09)
- **Phase:** Phase 1 close-out is committed; the Gold specialist agent is complete; snapshot outcome review is implemented, live-verified, committed as `9465024`, and review-hardened in `5af1914` and `b4ae613`; scheduled monitor/review tasks now run hidden through `pythonw.exe`, committed as `9723702`, with review fixes in `bdbf10f`.
- **Status:** OpenJarvis `LlamaCppEngine` wired to local llama.cpp (`lfm3`, `:8080`); provider-neutral `market_price` + `macro` (FRED primary yields, Yahoo fallback/DXY) + `economic_calendar` + `news` + `technical_analysis` + `gold_snapshot` tools; `GoldAgent` registered through `jarvis_ext`; local SQLite snapshot history with schema v2 outcome rows; `review outcomes` computes deterministic `+1d`/`+5d` bar outcomes, excludes daily
bars dated on or after `fetched_at`, marks complete/pending/unavailable, reports directional hit rate only for buy/sell bias, and optionally upserts outcomes; scheduled monitor, adaptive due gate, priority-tiered alerts, and optional Telegram remain as before, but the monitor and a new daily outcome-review task now run hidden through `pythonw.exe`; 331 pytest tests pass; stored outcomes are 78 rows across all 39 snapshots (23 complete `+1d`, 16 pending `+1d`, 39 pending `+5d`, 0 complete `+5d`), and directional hit rate is still not meaningful; live `monitor status` showed an open session, 39 history records, 4/700 credits today, last success `2026-12-09T07:56:31+00:00`, next due `2026-12-09T08:26:31+00:00`, 0 pending alerts, and a healthy monitor task; the review task missed its `2026-12-09 07:00` slot while the laptop was unavailable, then `StartWhenAvailable` caught up at 13:33 local (`LastTaskResult=0`, `NumberOfMissedRuns=0`) and reviewed all saved snapshots; next run `2026-12-10 07:00`; live `gold_snapshot_v5` and `surprises --with-reactions` previously verified.
- **Last committed feature:** `f92e0b0` docs verified catch-up; `9182ee5` docs pickup refresh; `bdbf10f` scheduled-task review fixes; `9723702` hidden scheduled tasks + daily outcome refresh; `b4ae613` outcome-review baseline fix; `5af1914` outcome-review fixes; `9465024` snapshot outcome review; `efd6ff1` Gold-agent review fixes; `ba3a138` Gold specialist agent; prior `29acb99` Phase 1 close-out; `9f54861` alert review fixes; `9e49d0e` alert priority tiers/escalation; `d9f681d` re-registration docs; `c7f00e9` review-fix docs; `db98c9b` adaptive-scheduling review fixes; `b30d136` adaptive session-aware scheduling; prior `7ed9120` scheduled-task verification + installer hardening; `80a8513` scheduled monitor + local-first alerts; local snapshot history `0944a90` with review fixes `dcebe30`; observed post-release moves `e2b9097`; release surprises `09a5f4b` with review fixes `4e2ba63`.
- **Next step:** ask the user whether to deepen outcome analytics or take the next approved slice; confirm the `2026-12-10 07:00` review result when it runs.

## Done
- Hardware/environment detected and recorded.
- Research complete: OpenJarvis, WorldMonitor, models, free data sources, The Free Chart, zero-cost matrix.
- Decisions locked: LFM3 model, llama.cpp, DXY proxy, WorldMonitor on-demand, Twelve Data free tier, Telegram deferred.
- 12 docs scaffolded (AGENTS, PROJECT_MASTER, ARCHITECTURE, ROADMAP, DECISIONS, RESEARCH, TASKS, CHANGELOG, OPEN_QUESTIONS, TODO, PROGRESS, HANDOFF).
- OpenJarvis cloned to `openjarvis/` (shallow, `2e3203b`); source verified: `llamacpp` engine, `TaskScheduler`, `MemoryService`, `OrchestratorAgent`, MCP, `Jarvis` SDK, first-class Telegram channel, `fx_macro` tool.
- Added ADR-009 (reuse OpenJarvis Telegram channel) and ADR-010 (`fx_macro` candidate macro source); added `.gitignore` (vendored clone excluded).

- LFM Open License v1.0 verified: personal/research free, commercial free <$10M, attribution required (RESEARCH §9).
- llama.cpp LFM3 support confirmed: requires >= v0.8.0/b11960; initial partial-offload plan (ADR-011) was superseded by full offload `-ngl 99` (ADR-012).
- Agent skill set committed (`.agents/` + `skills-lock.json`; `.claude/` gitignored).

- Installed llama.cpp **CUDA 12.4 b12900** (`C:\Users\rmjaw\tools\llama.cpp-cuda`); CUDA0 = MX450 detected.
- Verified LFM3 AD-Q4_K_M loads; benchmarked: CPU ~16 t/s, full offload `-ngl 99` ~50 t/s (partial offload is slower).
- Verified contexts 4K/8K/16K/32K at `-ngl 99` (32K = 1861/2048 MiB); default 16K.
- Verified OpenAI endpoint on `:8080` (`/health`, `/v1/models`, `/v1/chat/completions`); thinking-off reply works.
- Added `scripts/start-llama-server.ps1` + `scripts/stop-llama-server.ps1`; ADR-012.
- Twelve Data key stored as User env var `TWELVE_DATA_API_KEY`; verified `XAU/USD` time-series + quote (Basic: 8/min, 800/day).
- Added `jarvis_ext/` extension package: provider-neutral `PriceProvider` + `TwelveDataProvider` + `market_price` tool; `config/jarvis.toml`; `scripts/jarvis.ps1` launcher.
- Wired OpenJarvis `LlamaCppEngine` to `http://127.0.0.1:8080/v1` with model alias `lfm3`; `-rea off` disables thinking at server start.
- Verified `doctor` (engine healthy, key set, tool registered), `price XAU/USD` (quote + 3-bar time series), and `ask` end-to-end.
- Added 34 pytest tests (price adapter, credentials precedence, validation, Yahoo macro, config wiring, tool registration); installed minimal deps `psutil` + `pyyaml`.
- Code review fixes: `market_price` takes an injected `PriceProvider`; non-finite/non-positive prices and invalid OHLC bars are rejected; public OpenJarvis imports.
- Added keyless `macro` tool: DXY (`DX-Y.NYB`) and US yields (`^TNX`, `^TYX`, `^FVX`, `^IRX`) via the Yahoo chart endpoint; verified live. FRED/Treasury CSV were unreachable on 2026-12-02.
- Macro review fixes: 1-day change, normalized intervals, rejected invalid OHLC, `MacroSpec`, `source="yahoo_macro"`, honest User-Agent.
- Added `jarvis_ext/ta/` (pure Python stdlib): SMA/EMA, RSI, ATR, ADX/+DI/-DI, Bollinger, ROC, swings, support/resistance, structure, breakout/breakdown, volatility, momentum, basic anomalies, data-quality flags, and deterministic evidence/contradictions.
- Added `technical_analysis` tool + `ta` CLI; config enables `market_price,macro,technical_analysis`; verified live `ta XAU/USD` (250 bars, bearish trend, ADX 24.9, ATR 2.21%).
- Added ADR-016; FRED CSV verified reachable again (adapter next).
- TA review fixes: staleness uses `series.fetched_at`; deterministic duplicate collapse; midrank percentiles fix flat-market volatility; trend-first regime; configurable ROC/volume periods; CLI reuses the tool; added gap/high-vol/duplicate-order tests; 72 tests pass.
- Added `jarvis_ext/data/fred.py` (`FredMacroProvider`) as the primary yields source: `US2Y→DGS2`, `US5Y→DGS5`, `US10Y→DGS10`, `US30Y→DGS30`, `US13W→DTB3`; daily only; blank/malformed rows skipped; Yahoo fallback; DXY remains Yahoo.
- Added `FallbackMacroProvider` and macro-specific validation (`validate_macro_quote`/`validate_macro_series`) so finite negative yields/spreads are valid; `macro` tool/CLI report the actual source.
- `US2Y` falls back to Yahoo `2YY=F` (2-year T-note yield futures), labeled distinctly from the FRED constant-maturity series.
- FRED terms verified for personal, non-commercial use with attribution and no bulk extraction; the adapter fetches one series on demand.
- FRED review fixes: `US2Y` Yahoo `2YY=F` fallback label, series `as_of`, non-positive percent-change guard, CLI/composition tests.
- Verified live: `US10Y` 5.06%, `US2Y` 4.84%, `US30Y` 5.41%, `US13W` 4.22%, `DXY` 105.039; 86 tests pass.
- Added `jarvis_ext/snapshot/` (types, deterministic engine, text briefing) and `tools/gold_snapshot.py`; `snapshot` CLI supports text (default) and JSON; config enables `gold_snapshot`.
- Gold Snapshot v0: 250 daily Gold bars + DXY/US2Y/US10Y; conservative vetoes; strong-trend + 2 technical + >=1 macro confirmation required for BUY/SELL; same-direction Gold/DXY or Gold/yields is a contradiction; missing/stale/extreme-vol data -> WAIT; weak/neutral -> NO CLEAR DIRECTION.
- Added 24 Gold Snapshot engine/tool/CLI/config tests; 111 tests pass. Live `snapshot` returned `WAIT` with DXY 105.06 and US2Y/US10Y from FRED after the same-direction macro veto fix; no news/calendar claims.
- Added ADR-018; updated architecture, progress, todo/tasks, and handoff.
- Committed Gold Snapshot v0 as `da5e9d4`.
- Code-review fixes: same-direction Gold/DXY or Gold/US10Y is now neutral evidence plus a hard macro-conflict veto (never a confirmation); US2Y context flags same-direction moves without affecting the decision; tool errors are JSON; tool enforces XAU/USD, daily bars and >=250 bars; confidence requires 2-3 technical confirmations; DXY no longer emits meaningless bps; shared macro keys; unexpected errors include the exception type; alerts/history labeled unavailable.
- Added `jarvis_ext/data/calendar.py`: provider-neutral `CalendarProvider` + `CalendarEvent`, ShowMyTrades primary, FXMacroData USD fallback, UTC normalization, text sanitization, date-only/tentative handling, and fallback only on provider failure/malformed data.
- Added deterministic scheduled-event risk (`jarvis_ext/snapshot/events.py`) and integrated it into the Gold Snapshot: high-impact USD ±30 minutes → blackout/WAIT; within 24 hours → elevated and confidence capped at medium; missing calendar → WAIT; released events are context-only.
- Added `economic_calendar` tool, `calendar` CLI, calendar provider injection into `gold_snapshot`, doctor/config wiring, and `generated_at` for deterministic event windows.
- Added calendar/event-risk tests and updated snapshot/tool/config tests; 146 pytest tests pass.
- Live verified: `calendar --hours 24 --impact high,medium --lookback-hours 6` returned 18 events; `snapshot --format json` completed with event risk integrated (bias remained WAIT from the macro contradiction, not from event risk).
- Applied calendar code-review fixes: released events no longer trigger blackout, date-only events do not invent times, FX fallback parses optional forecast/previous/actual, snapshot fetches high-impact events only, and external text is sanitized.
- Updated `ROADMAP.md` to mark the calendar/event-risk slice done and the next MTF slice as the following step.
- Verified Twelve Data Basic 250-bar depth for `1week` and `4h` on `XAU/USD`; added `timezone=UTC` to `/time_series`.
- Added `TimeframeContext` and weekly/4H context to the Gold Snapshot (`gold_snapshot_v2`): weekly strong opposition veto, missing/incomplete-weekly confidence cap at medium, 4H trend/momentum conflict warnings only, context-specific 4H staleness (~80h).
- `gold_snapshot` fetches 250 daily + weekly + 4H bars; weekly/4H fetch/validation/quality failures degrade to warnings, only daily failure is fatal.
- Updated text/JSON rendering, tool metadata, config-free defaults, and tests; 158 pytest tests pass.
- Live `snapshot --format json` returned `gold_snapshot_v2` with 250-bar weekly/4H contexts and no warnings.
- Added ADR-020 and updated architecture, research, progress, todo/tasks, handoff, project status, roadmap, and changelog.
- Added `jarvis_ext/data/news.py` (RSS 2.0/RDF/Atom, BOM, date formats, HTML stripping, URL canonicalization/tracking removal, dedupe, recency, per-feed warnings, optional GDELT 429 handling) with six verified default feeds.
- Added deterministic `jarvis_ext/snapshot/news.py` relevance/category/ranking context and `NewsContext`/`NewsContextParameters`; bumped rules to `gold_snapshot_v3`.
- News is context only: unavailable news is a quality warning, never required `missing`, never forces WAIT, and never changes bias/confidence. Added `news` tool/CLI and doctor/config wiring; live news returned 5 headlines with no warnings after redirect support.
- Added news adapter/context/snapshot/tool/CLI/config tests; CLI JSON is ASCII-escaped for Windows-safe redirection; 177 pytest tests pass. Added ADR-021 and updated architecture, research, progress, todo/tasks, handoff, project status, roadmap, open questions, and changelog.
- Applied news code-review fixes: titles are HTML-sanitized, no-news snapshots no longer emit a spurious warning, text renders every selected headline, and title-key dedupe is shared.
- Added `jarvis_ext/data/releases.py`: provider-neutral `ReleaseProvider`/`ReleaseEvent`/`ReleaseResult` and keyless `BiquoteReleaseProvider` for high-impact USD releases with exact timestamps and numeric actuals.
- Added deterministic `jarvis_ext/snapshot/surprises.py`: actual-versus-forecast direction, difference, percent difference, previous change, revised-previous change, recency filtering, ranking and limits. Rules bumped to `gold_snapshot_v4`.
- Release surprises are context only: they never change bias/confidence, never enter required `missing`, and never force WAIT. Added `surprise_context`, `surprises_available`, `surprises` CLI, and `gold_snapshot` integration.
- Added release adapter/surprise/snapshot/tool/CLI tests; 192 pytest tests pass. Live `surprises --lookback-hours 72 --limit 8` returned 8 releases from biquote; live `snapshot --format json` returned `gold_snapshot_v4` with 8 surprises and no warnings.
- Added `jarvis_ext/snapshot/reactions.py` and `ReactionParameters`/`ReactionPoint`/`ReleaseReaction`: one 15-minute `XAU/USD` series, completed bars only, baseline before release, first completed bar at/after each 30m/2h endpoint, pending/unavailable/overlap states, and no lookahead.
- Post-release moves are context only and never change required `missing`, WAIT behavior, bias, or confidence. Rules bumped to `gold_snapshot_v5`; `GoldSnapshotTool` fetches the intraday series only when releases exist and degrades to a warning on failure.
- Added `surprises --with-reactions` (opt-in extra credit), text/JSON rendering, tool metadata, and 16 reaction tests; 208 pytest tests pass. Live `surprises --limit 2 --with-reactions` and `snapshot --format text` returned complete observed moves with overlap labels; no warnings.
- Added ADR-023 and updated architecture, research, roadmap, tasks, todo, project status, and handoff.
- Added local SQLite snapshot history (`jarvis_ext/history/`): summary records plus canonical JSON/hash, `snapshot --save`, `history` text/JSON, retention, deduplication, and deterministic change detection. The database defaults to the OpenJarvis data directory and never feeds the decision path.
- Added history store/change/record/CLI tests; 224 pytest tests pass. Live temp-DB `snapshot --save` plus `history`/`history --json` verified one `gold_snapshot_v5` record with no warnings. Review fixes reject repo-local DB paths and keep read-only history reads from creating a database. Added ADR-024 and updated architecture, roadmap, tasks, todo, project status, and handoff.
- Added `jarvis_ext/monitor/` (`MonitorConfig`, `MonitorParameters`, TOML parsing, `MonitorRunner`) and `jarvis_ext/snapshot/run.py` composition root; refactored `snapshot` to use it.
- Added `monitor run` (save + evaluate + deliver, with `--dry-run`/`--no-alert`/`--format`) and `monitor status` (config, history, pending deliveries, last send).
- Added `jarvis_ext/alerts/`: high-severity-only deterministic policy, SHA-256 fingerprints, 360-minute default cooldown, SQLite pending/sent state with retries, JSONL local log, and optional Telegram sink through OpenJarvis `TelegramChannel`.
- Added `scripts/install-monitor-task.ps1`: Windows Task Scheduler registration at logon plus 30-minute repetition, `StartWhenAvailable`, `IgnoreNew`, and limited interactive principal; supports `-WhatIf` and `-Uninstall`.
- Added monitor/alerts config defaults to `config/jarvis.toml`; alerts are notification-only and outside `gold_snapshot_v5`.
- Added alert/monitor tests; 246 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` pass. Live temp-DB `monitor run` saved two snapshots and `monitor status` read them; duplicate/no-change runs produced no alert; dry run wrote nothing. Telegram live send was not verified.
- Added ADR-025 and updated architecture, roadmap, tasks, todo, project status, and handoff.
- Committed the monitor/alerts slice as `80a8513`; handoff documentation as `c3bc0ea`.
- Preflight re-verified on 2026-12-05: 246 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` are clean.
- Manual live verification: `monitor run --dry-run` wrote nothing; `monitor run --no-alert` saved record #1 and `monitor run` saved #2 with 0 changes and no alert (low severity, first-run disabled). One first-attempt Twelve Data fetch failed transiently and succeeded on retry.
- Registered the `JARVIS Gold Monitor` Windows task from an elevated shell (at logon + 30-minute repetition); `State=Ready`, correct action/triggers. Triggered one scheduled execution: `LastTaskResult=0`, history advanced to 3 records, `monitor status` showed the new snapshot and 0 pending alerts.
- Fixed `scripts/install-monitor-task.ps1` to use `-ErrorAction Stop` and verify the task exists before printing success, so an `Access is denied` no longer reports a false registration.
- Added `jarvis_ext/monitor/{schedule,state,paths,errors}.py`: deterministic due gate (first run, hot event, market closed, budget, error backoff, force, stale, base interval), America/New_York session with a DST-aware fallback, SQLite monitor state (schema `user_version=1`), and a repository-path guard.
- Added `[schedule]` defaults and `MonitorConfig.schedule`; `MonitorRunner` records success/skip/error and returns decision/skipped/credits; `monitor run` gained `--check`/`--force`/`--ignore-budget`; `monitor status` reports session/due/next due/runs/credits/last attempt/success/error.
- Updated `scripts/install-monitor-task.ps1` to a 15-minute heartbeat default (`-HeartbeatMinutes`, alias `-IntervalMinutes`).
- Added `tests/test_schedule.py` and updated monitor/CLI tests; 284 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` are clean. A scheduled run saved record #4 with 4 credits; an immediate manual run and `monitor run --check` skipped with `market_closed`.
- Committed the adaptive monitoring slice as `b30d136`.
- Applied code-review fixes as `db98c9b`: due-gate order now matches the approved order (first run, hot, closed, budget, error, force, stale, base); `--force` respects the budget and a recent error backoff; removed the blackout-without-event hot trigger; credits use the configured `credits_per_run`; added a DST-aware America/New_York fallback and shared UTC helpers; added CLI `--check`/`--force` and runner skip tests.
- Added alert priority tiers/escalation: `info`/`normal`/`high`/`critical`, high+blackout/imminent→critical, log info+/Telegram high+ routing, per-tier cooldowns, persistent escalation after three suppressions with a 120-minute floor, `alert_conditions` schema v2 plus per-priority delivery rows, v1→v2 migration, `[alerts]` config, and status conditions. 294 pytest tests pass.
- Applied alert code-review fixes as `9f54861`: escalation resets to the freshly evaluated tier after a successful send; the floor uses the latest send or escalation; first-run baseline no longer requires a blackout; escalation settings cannot be disabled; delivery state is keyed per priority so per-tier cooldowns and failed higher-priority retries work; added reset/floor/migration tests. 295 pytest tests pass.
- Phase 1 close-out committed as `29acb99`: `pyproject.toml`, `scripts/check.ps1`, snapshot/monitor timeout coverage, and live monitor/task verification; 298 tests pass.
- Added the deterministic Gold specialist agent (`jarvis_ext/agents/gold.py`): registered as `gold`, executes one `gold_snapshot` call, stops on missing/failed/unreadable tool results, sends one strict system-prompted request with the snapshot JSON at temperature 0.2, strips think tags, and falls back deterministically on model failure/empty output. `doctor` reports `agent.gold`; `ask --agent gold` enables `gold_snapshot` by default when `--tools` is omitted. `simple` remains the default agent.
- Added 12 Gold-agent tests covering registration, one-shot prefetch, prompt/context, tool failure, missing tool, invalid payload, empty output, model failure, think-tag stripping, doctor `agent.gold`, CLI auto-tool selection, and explicit-tools preservation; 310 tests pass. Live `doctor` reported `agent.gold: registered` and `engine: llamacpp healthy`; live `ask --agent gold` returned a grounded WAIT briefing with no explicit contradictions, then the server (PID 2656) was stopped. ADR-028 added; committed as `ba3a138`.
- Applied Gold-agent code-review fixes as `efd6ff1`: force temperature through the constructor kwargs instead of clobbering it after `super()`, share the snapshot symbol/interval/outputsize constants, extract JSON decoding, rename ambiguous helpers, report `turns=0` on no-model paths, and add doctor/CLI coverage; 310 tests pass.
- Added snapshot outcome review (`jarvis_ext/review/`): deterministic baseline from `technical.as_of` (fallback `generated_at`), baseline close from the saved snapshot, target is exactly N daily bars later, statuses `complete`/`pending`/`unavailable`, directional hit rate for buy/sell bias only, `wait`/`no_clear_direction` reported separately, and summaries by horizon/bias/confidence/regime/event risk.
- Extended history to schema `user_version=2` with `snapshot_outcomes`, upserts by `(snapshot_id, horizon_days)`, v1-to-v2 migration on write, read-only v1 compatibility, and orphan pruning with snapshot retention.
- Added `review outcomes --limit 500 --horizons 1,5 [--save] [--format text|json] [--json]`; review is read-only unless `--save` is passed and never changes snapshot decisions, alerts, monitoring, or prompts.
- Added 20 outcome-review tests (engine windows, pending/unavailable states, provider failure, generated-at fallback, future/missing baseline, partial-current-bar exclusion, current-day baseline pending, non-daily/unsaved skips, summary/grouping, store upsert/migration/prune, read-only v1 listing, CLI JSON/format-json/save/no-data); 330 tests pass; `scripts/check.ps1` passes.
- Live verification: full saved history (27 snapshots) produced 54 outcomes; `--save` upserted all 54; 4 completed `+1d` outcomes came from `no_clear_direction` snapshots (no directional hit rate), 50 outcomes remain pending, and no `+5d` outcome completed. Daily bars dated on or after `fetched_at` are excluded. Live data currently includes weekend daily rows, so horizons are documented as bar counts, not exchange-session days. ADR-029 added.
- Code-review fixes committed as `5af1914`: shared outcome group-field labels, shared positive-int validation, current-day partial-bar exclusion, missing target now pending, split migration/prune tests, read-only v1 listing coverage, and `--format json` CLI coverage; live re-run produced 54 outcomes (4 complete, 50 pending, 0 unavailable) and upserted them.
- Second review pass committed as `b4ae613`: a current-day baseline with no completed bars now returns pending (not unavailable), and docs state that bars dated on or after `fetched_at` are excluded; 20 review tests, 330 total tests pass.
- Scheduled tasks run through `scripts/run-jarvis-task.pyw` and `pythonw.exe`, so the 15-minute monitor heartbeat no longer opens a PowerShell window; launcher output is appended to `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`.
- Registered `JARVIS Gold Outcome Review`, which runs `review outcomes --limit 500 --horizons 1,5 --save` daily at 07:00 local time with `StartWhenAvailable` and `IgnoreNew`; a manual trigger returned `LastTaskResult=0` and refreshed the stored outcomes.
- Code-review fixes committed as `bdbf10f`: shared `scripts/scheduled-task-common.ps1`, launcher py_compile/ruff coverage in `scripts/check.ps1`, and a launcher log smoke test; 331 tests pass; both installers parse and pass `-WhatIf`; registered tasks still report `LastTaskResult=0`.
- Verified Task Scheduler catch-up: the `JARVIS Gold Outcome Review` 07:00 slot was missed while the laptop was unavailable, then ran at 13:33 local via `StartWhenAvailable` (`LastTaskResult=0`, `NumberOfMissedRuns=0`), storing 78 outcomes across all 39 snapshots.

## Open work
- **Next decision:** deepen outcome analytics (longer horizons, more symbols, pattern summaries, calibration) or start the next approved slice. Do not start a different slice without user confirmation.
- Confirm the `2026-12-10 07:00` review result; the first automatic catch-up succeeded at 13:33 on 2026-12-09.
- Live Telegram send verification remains optional.
- News verification/corroboration and release revisions/causal attribution remain deferred.

## Blockers
- FXMacroData terms page returned HTTP 403; ToS/free-tier verification remains open (`OPEN_QUESTIONS` #14).
- ShowMyTrades calendar attribution/redistribution terms remain ambiguous (`OPEN_QUESTIONS` #13).
- GDELT returned HTTP 429 in a live check; it remains optional and is not in the default feed set.
- RSS/GDELT automated-access, attribution, and caching terms remain unverified (`OPEN_QUESTIONS` #15).
- Per-timeframe TA calibration remains unverified; weekly/4H currently reuse daily `TAParameters`.
- Project ruff/pytest config is committed in `pyproject.toml`; `scripts/check.ps1` runs `compileall`, `ruff`, and pytest. Mypy is not adopted. Root `pytest` now discovers `tests/` only; `python -m pytest tests` remains the documented form.
- The Gold agent needs a live llama-server for its model explanation, but its tool prefetch and error paths do not; live verification started the server, then stopped PID 2656 afterward.
- Registering a Windows scheduled task requires an elevated shell on this machine; non-elevated `Register-ScheduledTask` and `schtasks` both return access denied. Both tasks were re-registered on 2026-12-08 through the hidden `pythonw.exe` launcher. The 07:00 review can coincide with a monitor heartbeat; both write `snapshot_history.sqlite3` and the same log, mitigated only by WAL plus `busy_timeout=5000`, not by a cross-task lock.
- The `JARVIS Gold Outcome Review` 07:00 run is best-effort while the laptop is asleep or off. On 2026-12-09 the slot was missed and `StartWhenAvailable` caught up at 13:33 local; `WakeToRun` is false, so exact 07:00 execution is not guaranteed.

## Not implemented
- Most of `ARCHITECTURE.md` is still PLANNED; engine wiring, the price/macro/FRED/calendar/news/release adapters, deterministic TA, Gold Snapshot v5 with weekly/4H, headline and release-surprise context, observed post-release moves, scheduled-event risk, local snapshot history, snapshot outcome review, daily outcome refresh, scheduled monitor runs, hidden `pythonw.exe` task execution, local-first alert delivery with priority tiers/escalation, adaptive session-aware scheduling, and the Gold specialist agent are IMPLEMENTED.
- News verification/sentiment/corroboration, release revisions/causal attribution, DXY/yield intraday reactions, FedWatch, geopolitics, remaining specialist agents, master synthesis, desktop alert delivery, durable outcome-pattern analytics, and the dashboard remain PLANNED.

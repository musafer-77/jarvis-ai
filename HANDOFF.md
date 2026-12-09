# HANDOFF - living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Session bootstrap
Read in this order: `AGENTS.md` -> `PROJECT_MASTER.md` -> `PROGRESS.md` -> `HANDOFF.md` -> `TODO.md` -> `ARCHITECTURE.md` -> `DECISIONS.md` -> `OPEN_QUESTIONS.md`.

Before changing code, verify the current state:

```powershell
.\scripts\check.ps1
```

Expected: `341 passed`, ruff clean, compileall clean. The script sets `PYTHONPATH`, compiles, lints, and runs pytest. `python -m pytest tests -q` is also valid; the vendored `openjarvis` tests need optional dependencies that are not installed, so keep the test path scoped to `tests/`.

Live health:

```powershell
python -m jarvis_ext monitor status
Get-ScheduledTaskInfo -TaskName "JARVIS Gold Monitor"
Get-ScheduledTaskInfo -TaskName "JARVIS Gold Outcome Review"
Get-Content "$env:LOCALAPPDATA\JARVIS\scheduled-tasks.log" -Tail 20
try { (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/healthz -TimeoutSec 3).Content } catch { "NO SERVER" }
```

## Current state (2026-12-09 21:06 IST)
- Last commits: `6187dae` docs refresh handoff for dashboard chart slice; `6677931` docs record dashboard chart commit; `a8b25ad` dashboard price chart and table polish; `1ce6652` live monitor state docs; `4225b8b` dashboard commit hash docs; `ae15511` read-only local dashboard; `9e802be` docs catch-up hash; `f92e0b0` docs verified catch-up; `db4a1ec` docs hash follow-up; `9182ee5` docs pickup refresh; `bdbf10f` scheduled-task review fixes; `9723702` hidden scheduled tasks + daily outcome refresh.
- `.\scripts\check.ps1`: 341 passed, ruff and compileall clean.
- Monitor: 44 history records, 24/700 credits today, 6 runs today. Latest #44 is `no_clear_direction/low`, sideways. Last success `2026-12-09T15:00:09+00:00` (`20:30 IST`); last attempt `15:30:08Z` (`21:00 IST`) has no newer success; last error `14:37:26Z` (`20:07 IST`, Twelve Data unreachable). The due gate currently reports `due=yes (interval)` and `next_due=never`; 0 pending alerts, 3 alert conditions.
- Tasks: both `LastTaskResult=0`. `JARVIS Gold Monitor` last ran `21:00:06`, next runs `21:15:05` local. `JARVIS Gold Outcome Review` caught up its missed 07:00 slot at 13:33 local; next run is `2026-12-10 07:00` local.
- Outcomes: 78 stored rows across 39 snapshots (23 complete `+1d`, 16 pending `+1d`, 39 pending `+5d`, 0 completed `+5d`). Snapshots #40-44 are saved but unreviewed until the next review run.
- Dashboard: `jarvis_ext/ui/` is implemented and tested. It is currently running at `http://127.0.0.1:8765/` (PID `17984`; `/healthz` returned `{"status":"ok"}` at 21:06 IST) with the SVG price path and 12/24/48/all window filter. If it is not running, start it from the repo:
  ```powershell
  $env:PYTHONPATH = "$PWD\openjarvis\src;$PWD"; python -m jarvis_ext dashboard --host 127.0.0.1 --port 8765
  ```
  Visual checks used headless Edge at 1440 px and 500 px. Do not restart it for docs-only changes.
- Next decision: ask the user to choose outcome analytics vs the next approved slice. Do not start a different slice without user confirmation.

## Background and implemented system
Adaptive session-aware monitoring is implemented, verified, and committed as `b30d136`, with review fixes in `db98c9b`. `jarvis monitor run` evaluates a deterministic due gate before fetching: first run, high-impact event hot windows (15 minutes), America/New_York session gating (Friday 17:00 ET through Sunday 18:00 ET plus the daily 17:00-18:00 ET break), error backoff, 6-hour stale catch-up, 30-minute base cadence, and a 700-credit daily budget. State is local SQLite (`monitor_state.sqlite3`). `monitor run` also supports `--check`, `--force`, and `--ignore-budget`; `--force` overrides interval/session/hot/stale but still respects the budget and a recent error backoff. Alert priority tiers/escalation are implemented, reviewed, and committed as `9e49d0e` with fixes `9f54861`: `info`/`normal`/`high`/`critical`, high+blackout/imminent→critical, log `info`+/Telegram `high`+ routing, per-tier cooldowns, persistent escalation after three suppressions with a 120-minute floor, reset to the freshly evaluated tier after a successful send, `alert_conditions` schema v2 plus per-priority delivery rows, v1→v2 migration, and `[alerts]` config. `monitor status` reports session/due/next due/runs/credits, alert conditions, and the configured routing. `scripts/install-monitor-task.ps1` defaults to a 15-minute heartbeat (`-HeartbeatMinutes`, alias `-IntervalMinutes`), and the registered task now runs every 15 minutes through `pythonw.exe` (re-registered elevated on 2026-12-08; `LastTaskResult=0`), so heartbeats no longer open a PowerShell window. Launcher output goes to `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. A separate `JARVIS Gold Outcome Review` task runs `review outcomes --limit 500 --horizons 1,5 --save` daily at 07:00 local time with `StartWhenAvailable` and `IgnoreNew`. Alerts never influence `gold_snapshot_v5`. Phase 1 close-out is committed as `29acb99` (`pyproject.toml`, `scripts/check.ps1`, snapshot/monitor timeout tests, live verification). The deterministic Gold specialist agent is implemented, live-verified, committed as `ba3a138`, and review-hardened in `efd6ff1`: `GoldAgent` executes exactly one `gold_snapshot` call, stops on missing/failed/unreadable results, otherwise sends one strict system-prompted request at temperature 0.2, strips think tags, and falls back deterministically. `simple` remains the default; `ask --agent gold` is explicit. 331 tests pass; `monitor status` showed `due=no (interval)`, 39 history records, 4/700 credits, and
last success `2026-12-09T07:56:31+00:00`; `monitor run --check` skipped correctly; `JARVIS Gold Monitor` is healthy
(`LastTaskResult=0`). `JARVIS Gold Outcome Review` missed its 2026-12-09 07:00 slot while the laptop was
unavailable, then `StartWhenAvailable` caught up at 13:33 local (`LastTaskResult=0`, `NumberOfMissedRuns=0`). Live `doctor` reported `agent.gold: registered` and `engine: llamacpp healthy`; live `ask --agent gold` returned a grounded WAIT briefing, then the test server was stopped. Snapshot outcome review is implemented and live-verified: `jarvis_ext/review/` measures saved snapshots at `+1d`/`+5d` daily bars, uses `technical.as_of` with `generated_at` fallback, stores schema v2 `snapshot_outcomes` via opt-in `--save`, and reports complete/pending/unavailable plus directional hit rate for buy/sell bias only. The stored outcome table has 78 rows across all 39 snapshots: 23 completed `+1d` outcomes (all non-directional
so far), 16 pending `+1d`, and 39 pending `+5d`; no `+5d` outcome is complete yet.
Daily bars dated on or after `fetched_at` are excluded. The source currently includes weekend daily rows, so horizons
are bar counts, not exchange-session days. That slice ran 331 tests; the current suite is 341. The
feature commit is `9465024`; code-review fixes are committed as `5af1914` and `b4ae613`. Hidden scheduled tasks and daily outcome refresh are committed as `9723702`, with review fixes in `bdbf10f`. Telegram live send remains unverified. Prior slices: `d9f681d` re-registration docs; `b3211cc` docs; `7ed9120` task verification + installer hardening; `80a8513` monitor/alerts; `0944a90` + `dcebe30` history; `e2b9097` post-release moves; `09a5f4b` + `4e2ba63` release surprises.

## Dashboard (IMPLEMENTED)
`jarvis_ext/ui/` is a read-only local dashboard on the standard-library `ThreadingHTTPServer`, not FastAPI. `jarvis dashboard [--host 127.0.0.1] [--port 8765] [--refresh-seconds 20]` serves server-rendered HTML at `/`, JSON at `/api/dashboard.json`, static CSS at `/static/dashboard.css`, and `/healthz`. It assembles up to 60 recent snapshots and changes, the latest payload summary, stored outcome stats, alert conditions, monitor state/decision, Windows task health, and launcher-log activity. The HTML includes a server-rendered SVG price path over saved closes with `?window=12|24|48|all` filtering (default 24), plus window change, low/high, range, and latest close. Tables are keyboard-focusable scroll regions with a sticky first column and mobile scroll hint; recent snapshots show 12 rows while the chart can use the 60-record window. It never fetches data, changes state, sends alerts, or executes trades. Only IPv4 loopback is accepted; responses use CSP, `nosniff`, `X-Frame-Options: DENY`, and no-referrer headers. All snapshot/news/calendar/error text is HTML-escaped. Task health is probed with a hidden PowerShell `Get-ScheduledTaskInfo` call (30s in-process cache); launcher activity comes from `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. Visual checks used headless Edge at 1440 px and 500 px; Edge's minimum layout width makes its 390 px capture unreliable as a responsive test.

## Next action
1. Ask the user to choose outcome analytics (longer horizons, more symbols, pattern summaries, calibration) vs the next approved slice; do not start a different slice unprompted.
2. Watch the next daily review (`2026-12-10 07:00` local) and confirm `LastTaskResult=0` and that snapshots #40-44 are reviewed; the first automatic catch-up succeeded at 13:33 on 2026-12-09.
3. Optional only: live Telegram send verification.

## Execution history
1. (Done) Runtime verified: llama.cpp CUDA b12900, LFM3 AD-Q4_K_M, `-ngl 99`, ctx 16384, ~50 t/s (RESEARCH §9, ADR-012).
2. (Done) Twelve Data key stored in User env `TWELVE_DATA_API_KEY`; `XAU/USD` verified.
3. (Done) OpenJarvis `LlamaCppEngine` -> `http://127.0.0.1:8080/v1`; model alias `lfm3`; `doctor`/`ask` verified.
4. (Done) Twelve Data price adapter + provider-neutral `market_price` tool.
5. (Done) `macro` tool: DXY (`DX-Y.NYB`) + US10Y/US30Y/US5Y/US13W via keyless Yahoo chart feed.
6. (Done) Deterministic TA engine + `technical_analysis` tool + `ta` CLI; live `XAU/USD` verified.
7. (Done) TA code-review fixes: deterministic staleness/duplicates, midrank percentiles, trend-first regime, configurable ROC/volume periods; 72 tests pass.
8. (Done) FRED CSV yields adapter (FRED primary for 2Y/5Y/10Y/30Y/13W, Yahoo fallback, daily only, negative values allowed); `US2Y` Yahoo fallback is `2YY=F` futures, labeled; 86 tests pass.
9. (Done) Gold Snapshot v0: `jarvis_ext/snapshot/`, `gold_snapshot` tool, `snapshot` CLI, conservative rule engine, text/JSON output, 24 tests, live verified; committed `da5e9d4`.
10. (Done) Code-review fixes applied: same-direction macro is a hard veto, tool errors are JSON, XAU/USD + daily + >=250 bars enforced, 2-3 technical confirmations, US2Y context-only, alerts/history labeled unavailable; 111 tests pass; committed `4c0a4ff`.
11. (Done) Economic calendar adapters: ShowMyTrades primary + FXMacroData USD fallback, fallback only on provider failure, UTC/date-only handling, sanitized text; `economic_calendar` tool + `calendar` CLI.
12. (Done) Deterministic event risk in the Gold Snapshot: high-impact USD +/-30 min blackout/WAIT, 24h elevated + confidence cap, missing calendar WAIT, released events context-only; 146 tests pass; live verified; committed `9e30f66`.
13. (Done) Multi-timeframe context: daily decision + weekly/4H context, 250 bars each; weekly strong-opposition veto, missing/incomplete weekly confidence cap at medium, 4H conflict warnings only; live `gold_snapshot_v2` verified; 158 tests pass.
14. (Done) News context: RSS/Atom aggregation (Fed/BLS/BEA/CNBC/Forexlive), optional GDELT, deterministic relevance/categories, warning-only snapshot integration (`gold_snapshot_v3`), `news` tool/CLI; live verified; 177 tests pass; committed `9ff5d69`.
15. (Done) Economic release surprises: keyless biquote provider, deterministic actual-vs-forecast context, `gold_snapshot_v4`, `surprises` CLI; live verified; 192 tests pass; committed `09a5f4b` with code-review fixes `4e2ba63`.
16. (Done) Observed post-release moves: 15-minute completed bars, first completed bar at/after each 30m/2h endpoint, pending/unavailable/overlap, `gold_snapshot_v5`, `surprises --with-reactions`; live verified; 208 tests pass; committed `e2b9097`.
17. (Done) Local snapshot history: SQLite store, opt-in `snapshot --save`, `history` text/JSON, retention/deduplication, deterministic changes, repo-path guard, read-only history reads, ADR-024; 224 tests pass; committed `0944a90` with review fixes `dcebe30`.
18. (Done) Scheduled monitor + local-first alerts: `monitor run`/`monitor status`, high-only policy, 6h cooldown, SQLite delivery state/retries, JSONL log, optional Telegram, Windows Task Scheduler script, ADR-025; 246 tests pass and `ruff`/`compileall` pass; live temp-DB run/status verified.
19. (Done) Committed the monitor/alerts slice as `80a8513`; handoff documentation as `c3bc0ea`.
20. (Done) Registered the `JARVIS Gold Monitor` task from an elevated shell and verified one scheduled execution (`LastTaskResult=0`, history advanced to 3 records). Manual `monitor run`/`status` also verified. The installer now fails loudly on access denial.
21. (Done) Adaptive session-aware monitoring: `[schedule]` config, deterministic due gate, America/New_York session gating, high-impact event hot windows, error backoff, stale catch-up, 700-credit daily budget, SQLite monitor state, `--check`/`--force`/`--ignore-budget`, and richer status; live scheduled run #4 plus manual skip/check verified; committed `b30d136`.
22. (Done) Code-review fixes `db98c9b`: approved due order, force respects budget/error backoff, configured credit accounting, DST-aware fallback, shared UTC helpers, and CLI/check/force/skip tests; 284 tests pass.
23. (Done) Re-registered the Windows task elevated at a 15-minute heartbeat on 2026-12-06; `State=Ready`, trigger repetition `PT15M`, and a manual run returned `LastTaskResult=0`.
24. (Done) Alert priority tiers + escalation (ADR-027): `info`/`normal`/`high`/`critical`, high+blackout/imminent→critical, log/Telegram routing, per-tier cooldowns, persistent escalation with reset after send, `alert_conditions` schema v2 plus per-priority delivery rows, and `[alerts]` config; committed `9e49d0e` with review fixes `9f54861`; 295 tests pass.
25. (Done) Phase 1 close-out: added `pyproject.toml` (ruff/pytest), `scripts/check.ps1`, snapshot/monitor timeout coverage, and live monitor/task verification; committed as `29acb99`; 298 tests at that commit.
26. (Done) Gold specialist agent: `jarvis_ext/agents/gold.py`, `gold` registration, `doctor` status, `ask --agent gold` tool default, one deterministic `gold_snapshot` prefetch, one model explanation, honest errors/fallback; 9 agent tests, 310 tests pass; live verified; ADR-028 added.
27. (Done) Gold agent committed as `ba3a138`; code review found constructor temperature clobbering, missing doctor/CLI tests, ambiguous helpers, duplicated JSON decoding, and `turns=1` on no-model paths. Review fixes are committed as `efd6ff1`; 310 tests pass.
28. (Done) Snapshot outcome review: `jarvis_ext/review/`, schema v2 `snapshot_outcomes`, `review outcomes --limit --horizons --save --format`, deterministic complete/pending/unavailable outcomes, bars dated on or after `fetched_at` excluded, target missing is pending, directional hit rate for buy/sell only, text/JSON summaries, ADR-029; committed as `9465024`; 20 review tests, 330 total tests pass; live full-history review saved 58 rows across 29 snapshots (4 complete `+1d`, 54 pending, 0 complete `+5d`).
29. (Done) Outcome-review code-review fixes committed as `5af1914`: shared group-field labels, shared positive-int validation, partial-current-bar exclusion, missing target pending, split migration/prune tests, read-only v1 listing coverage, and `--format json` CLI coverage.
30. (Done) Second review pass committed as `b4ae613`: current-day baseline with no completed bars is pending, and the partial/future exclusion is documented as on-or-after `fetched_at`.
31. (Done) Hidden scheduled tasks + daily outcome refresh: `scripts/run-jarvis-task.pyw` runs under `pythonw.exe`; monitor action switched and re-registered; `JARVIS Gold Outcome Review` registered daily at 07:00 local with `--limit 500 --horizons 1,5 --save`; both `LastTaskResult=0`; launcher output at `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`; committed as `9723702`.
32. (Done) Code-review fixes committed as `bdbf10f`: shared `scripts/scheduled-task-common.ps1`; launcher py_compile/ruff coverage in `scripts/check.ps1`; launcher log smoke test; both installers parse and pass `-WhatIf`; 331 tests pass.
33. (Done) Verified the first automatic review catch-up: the 07:00 slot was missed while the laptop was unavailable, `StartWhenAvailable` ran it at 13:33 local (`LastTaskResult=0`, `NumberOfMissedRuns=0`), and `review outcomes --limit 500 --horizons 1,5 --save` stored 78 rows across all 39 snapshots.
34. (Done) Read-only local dashboard: `jarvis_ext/ui/` data model, stdlib loopback server, escaped server-rendered HTML/CSS, `/api/dashboard.json`, `jarvis dashboard`, newest-first alert-condition listing, 9 tests, 340 total tests, headless-Edge visual smoke checks (ADR-031).
35. (Done) Dashboard follow-ups: server-rendered SVG price path from saved closes, `?window=12|24|48|all` filter, chart change/low-high/range/latest meta, keyboard-focusable table regions, sticky first column, mobile scroll hint, wrapped verdicts, 60-record load cap, 341 total tests, 1440/500 px visual checks (ADR-032).
36. (Done) Refreshed pickup docs for the dashboard chart slice: live monitor/task/outcome counts, running dashboard health/restart commands, and stale test/chart/dashboard references across the living docs; committed as `6187dae`.

## Alert priority/escalation brief (implemented)
- Build on `AlertPolicy`, `AlertService`, `AlertStateStore`, and `MonitorRunner`; do not change `gold_snapshot_v5` decision rules.
- Add `AlertPriority` tiers `info`/`normal`/`high`/`critical`; map change severity plus event blackout/imminent risk to a tier.
- Route by tier: local log minimum `info`; Telegram minimum `high`; keep the JSONL log as the guaranteed path.
- Per-tier cooldowns: critical 60 minutes, high 360, normal 720, info 1440.
- Escalate a persistent condition after three cooldown suppressions, with a 120-minute floor, one tier per escalation, capped at critical. No recovery notices yet.
- Move alert policy keys into `[alerts]`; add `alert_conditions` schema v2 with a v1 to v2 migration; keep alert state local and outside the decision path.
- Alerts are notifications only and must never execute trades or imply causality.
- Keep monitor runs local, zero-cost, and interruptible; rely on Task Scheduler `StartWhenAvailable` for catch-up.
- Release surprises and observed post-release moves remain context only; biquote and 15-minute bars are third-party with no SLA.
- News remains untrusted headline context: sanitize, never let it authorize tools or override rules.
- Keep all external data out of the decision path unless a future ADR explicitly changes the rules.

## Suggested skills for next session
- `implement` - for the next Phase 1 feature slice.
- `ui-taste` - for dashboard polishing; the current UI is deliberately data-dense and follows the anti-slop rules.
- `codebase-design` - when shaping adapters/tools.
- `diagnosing-bugs` - when engine/model wiring misbehaves.
- `code-review` - before committing a larger slice.
- `handoff` - only for portable cross-harness copies (writes to %TEMP%).

## Key file pointers
- Rules: `AGENTS.md`
- Vision/constraints: `PROJECT_MASTER.md`
- Plan: `ROADMAP.md`, `TASKS.md`
- Decisions: `DECISIONS.md` (ADRs 001-032)
- Runtime scripts: `scripts/start-llama-server.ps1`, `scripts/stop-llama-server.ps1`, `scripts/jarvis.ps1`, `scripts/run-jarvis-task.pyw`, `scripts/scheduled-task-common.ps1`, `scripts/install-monitor-task.ps1`, `scripts/install-review-task.ps1`
- Extension: `jarvis_ext/`, `jarvis_ext/agents/gold.py`, `jarvis_ext/ta/`, `jarvis_ext/snapshot/{engine,types,surprises,reactions,run}.py`, `jarvis_ext/data/{calendar,news,releases,fred}.py`, `jarvis_ext/history/`, `jarvis_ext/review/`, `jarvis_ext/monitor/` (`schedule.py`, `state.py`, `runner.py`), `jarvis_ext/alerts/`, `jarvis_ext/ui/` (`data.py`, `health.py`, `render.py`, `server.py`, `static/dashboard.css`), `config/jarvis.toml`, `tests/` (including `test_dashboard.py`)
- Findings: `RESEARCH.md`
- State: `PROGRESS.md`, `TODO.md`
- Foundation (vendored): `openjarvis/`

## Decisions already locked
LFM3-1.7B-Uncensored - llama.cpp - FRED primary yields + Yahoo fallback - DXY proxy (DX-Y.NYB primary, DTWEXBGS planned fallback) - WorldMonitor on-demand API - Twelve Data free tier - Telegram optional, disabled by default - pure-Python deterministic TA - ShowMyTrades primary calendar + FXMacroData USD fallback - deterministic scheduled-event risk - daily decision + weekly/4H context - RSS-first news context, optional GDELT, never a veto - keyless biquote release surprises, context only (`gold_snapshot_v4`) - observed post-release moves from 15-minute bars, context only (`gold_snapshot_v5`) - local SQLite snapshot history (opt-in, offline, ADR-024) - Windows Task Scheduler monitor + local-first high-severity alerts (ADR-025) - adaptive session-aware scheduling with event hot windows and a daily credit budget (ADR-026) - Gold specialist agent with one deterministic prefetch and one model explanation, not the default agent (ADR-028) - snapshot outcome review as local, deterministic, opt-in analytics outside the decision path (ADR-029) - hidden `pythonw.exe` scheduled tasks plus a daily 07:00 outcome refresh outside the decision path (ADR-030) - read-only loopback dashboard on the Python stdlib, no FastAPI, no external assets (ADR-031) - server-rendered price path with a bounded 12/24/48/all snapshot window (ADR-032) - docs set of 12.

## Watch-outs
- 2 GB VRAM ceiling -> full offload `-ngl 99` is fastest; 32K ctx is tight (1861/2048 MiB), default to 16K.
- LFM3 thinks by default; the start script uses `-rea off` because PowerShell 5.1 strips quotes from `--chat-template-kwargs`.
- Twelve Data key resolves from process env -> `~/.openjarvis/credentials.toml` -> Windows User env (`winreg`); never log it.
- FRED CSV is the primary yields source and is daily-only; yields/spreads can be negative. FRED terms allow personal, non-commercial use with attribution and forbid bulk extraction; fetch one series on demand. Yahoo remains the DXY primary and the yields fallback; `US2Y` fallback is `2YY=F` futures, labeled. The Treasury CSV still 404s. Never present derived FedWatch or the DXY feed as official.
- TA thresholds are v0 heuristics; `data_quality.usable=False` (insufficient/stale) must veto bias in the pipeline. Staleness is measured from `series.fetched_at`, not wall clock.
- TA regime prefers a strong trend over breakout/high-volatility labels; read `breakout`/`volatility` separately.
- Gold Snapshot v5 uses the daily timeframe for decisions, weekly/4H for context, RSS/Atom headlines, release surprises, and observed post-release moves as context only. Weekly strong opposition vetoes; missing/incomplete weekly caps confidence at medium; 4H trend/momentum conflict, news, release surprises, and post-release moves are warning/context-only and never change bias or confidence. 4H staleness is ~80h (`stale_after_bars=20`) for weekend tolerance; weekly uses the shared TA threshold. It evaluates scheduled high-impact USD event risk, recent actual-vs-forecast surprises, and observed 15-minute moves but remains FedWatch/geopolitics-blind and must not imply news verification, sentiment, or release causality. BUY/SELL requires a strong trend + two technical factors + a macro confirmation, with no contradiction; same-direction Gold/DXY or Gold/yields is a contradiction. US2Y is context-only.
- Event risk: missing calendar -> WAIT; high-impact USD within +/-30 min -> blackout/WAIT; within 24h -> elevated and confidence capped at medium. Date-only/tentative events do not get invented times; non-empty actual means released and is context-only. Calendar fallback is used only on provider failure, not a valid empty response.
- News is RSS/Atom context only: unavailable news is a quality warning, not required data; it never forces WAIT and never changes bias/confidence. The six default feeds are Fed monetary policy, BLS CPI, BLS Employment, BEA, CNBC Economy, and Forexlive (redirects to investinglive). GDELT is optional and not default; a live check returned HTTP 429. Headlines are untrusted external text: sanitized/truncated, deterministic relevance/categories, never tool authorization. RSS/GDELT terms are unresolved (`OPEN_QUESTIONS` #15).
- Release surprises use keyless biquote: high-impact USD indicators with exact timestamps and numeric actuals, 72h default lookback, max 8 events. The provider ignores approximate times, missing actuals, non-USD rows, and duplicates; `revisedPrevious` is used only when present. biquote is a third-party aggregator, not official consensus data, and has no SLA; failures degrade to a context warning. Never infer bullish/bearish gold direction or causality from a release.
- Post-release moves use one 15-minute `XAU/USD` series when releases exist: completed bars only, baseline close before the release, first completed bar at/after each 30m/2h endpoint, baseline gap <=30m, endpoint gap <=15m, pending/unavailable/overlap states. 500 bars cover roughly five days. They cost one extra Twelve Data credit per snapshot; `surprises --with-reactions` is opt-in. They are descriptive, not causal, and never enter `missing` or change bias/confidence.
- Snapshot history is local SQLite (`jarvis_ext/history/`), defaults to `get_data_dir()/snapshot_history.sqlite3`, and honors `JARVIS_SNAPSHOT_DB`. It is opt-in via `snapshot --save`, uses schema `user_version=2` (v1 migrates on the next write), deduplicates by payload hash, and keeps 500 records by default. Repo-local DB paths are rejected. It must never be used as a decision input. `history` is read-only and offline; it does not create a database when none exists. Outcome rows share this database and are pruned with their snapshots.
- Outcome review (`review outcomes`) is local and deterministic: one daily price-series fetch per
symbol, baseline from `technical.as_of` (fallback `generated_at`), target is exactly N daily bars later, bars
dated on or after `fetched_at` are excluded as partial/future, statuses `complete`/`pending`/`unavailable`, directional hit rate only
for buy/sell bias, `wait`/`no_clear_direction` reported separately. Saving is opt-in; review never changes bias,
confidence, `missing`, WAIT, alerts, monitoring, or prompts. The provider currently emits weekend daily rows, so
`+1d`/`+5d` are bar counts, not strict exchange-session days. The stored outcome table has 78 rows across all 39
snapshots: 23 completed `+1d` (all non-directional so far), 16 pending `+1d`, and 39 pending `+5d`. Do not present a
hit rate as meaningful yet.
- Monitor alerts are local-first: the JSONL log at `get_data_dir()/alerts.log` (or `JARVIS_ALERT_LOG`) is always attempted; Telegram is optional and requires `[alerts] telegram_enabled=true` plus `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Alert state is SQLite at `get_data_dir()/alert_state.sqlite3` (or `JARVIS_ALERT_STATE_DB`), schema v2 with per-priority `alert_deliveries` rows plus `alert_conditions`; v1 migrates on the next write and read-only status still works. Defaults: `min_severity=high` (so low/medium changes are still ignored), log `info`+, Telegram `high`+, per-tier cooldowns 60/360/720/1440, escalation after 3 suppressions with a 120-minute floor, and no first-run alert. A high change with blackout/imminent event risk is `critical`. Escalation resets to the freshly evaluated tier after a successful send; `notify_on_first_run=true` emits the high baseline without requiring a blackout. Repo-local alert paths are rejected.
- Windows Task Scheduler is external to OpenJarvis: `scripts/install-monitor-task.ps1` registers the monitor launcher at logon and every 15 minutes with `StartWhenAvailable`/`IgnoreNew`; `scripts/install-review-task.ps1` registers a daily outcome-review task at 07:00 local. Both run `pythonw.exe scripts\run-jarvis-task.pyw` so no console window appears; output goes to `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. Both were re-registered elevated on 2026-12-08 (`LastTaskResult=0`). Registration requires an elevated shell on this machine: non-elevated `Register-ScheduledTask` and `schtasks` both return access denied. The due gate, not the heartbeat, decides whether to fetch, so most heartbeats are cheap. The 07:00 review can coincide with a monitor heartbeat; both write `snapshot_history.sqlite3` and the same log, so WAL plus `busy_timeout=5000` is the only concurrency mitigation. There is no explicit cross-task lock. The 07:00 review is best-effort while the laptop is asleep or off: on 2026-12-09 it missed the slot and `StartWhenAvailable` caught up at 13:33 local. Catch-up is now verified once; `WakeToRun` is false, so exact 07:00 execution is not guaranteed.
- Adaptive monitor state is SQLite at `get_data_dir()/monitor_state.sqlite3` (or `JARVIS_MONITOR_STATE_DB`; repo-local paths are rejected). `[schedule]` defaults: base 30 minutes, hot 15, event window +/-120 minutes, stale 6 hours, error retry 15 minutes, 700 credits/day, 4 credits/run. First run always fetches; the approved due order is first run, hot, closed, budget, error backoff, force, stale, base, so hot/closed can run while the budget is exhausted; the budget gates the remaining open-market runs. `--force` overrides interval/session/hot/stale but not the budget or a recent error backoff. Credits are recorded as the configured `credits_per_run` estimate. Event windows come from the latest saved snapshot payload, so a newly announced event may wait until the next run. Session time uses `zoneinfo`; if IANA data is missing, a deterministic US DST fallback is used.
- A first `monitor run` failed with "Twelve Data could not be reached" and succeeded on immediate retry; treat a single transient network failure as retryable, but repeated failures as a data-source outage. The scheduled task has no automatic retry beyond the next heartbeat (15 minutes).
- The Gold agent is explicit (`ask --agent gold`), never the default. It executes exactly one `gold_snapshot` call; missing/failed/unreadable snapshots stop before the model. A valid snapshot gets one model call at temperature 0.2 with the JSON as the only source of truth; empty/failed generation falls back to deterministic summary text. It is analysis-only and must not invent contradictions when `contradictions` is empty or speculate beyond `event_risk`/`could_change`/`watch_next`. It requires a running llama-server for the explanation; the snapshot tool alone does not.
- The dashboard is read-only and loopback-only: `jarvis dashboard` binds an IPv4 loopback address, serves stdlib-rendered HTML plus `/api/dashboard.json` and static CSS, and has no fetch/alert/trade actions. It reads local snapshot/outcome/alert/monitor/task/log state only. Task health uses a hidden PowerShell probe with a 30s cache; the launcher log path is `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`. All untrusted text is escaped and responses send CSP, `nosniff`, `X-Frame-Options: DENY`, and no-referrer headers. The SVG price path is rendered server-side from saved closes; `?window=12|24|48|all` is a plain link, not JavaScript. Do not add CDNs, external fonts/images, chart libraries, or write endpoints without a new ADR.
- No trade execution, ever.

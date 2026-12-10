# TODO — live actionable checklist

Granular, current work. Phase-level view in `TASKS.md`. Updated every feature.

## Now
- [x] Verified the missed review: the `2026-12-09 07:00` slot was missed while the laptop was unavailable, `StartWhenAvailable` caught up at 13:33 local (`LastTaskResult=0`), and 78 outcomes now cover snapshots #1-39.
- [x] Added the read-only local dashboard (`jarvis dashboard`): snapshots, changes, outcomes, alerts, monitor state, task health, launcher activity, JSON/API, loopback-only, escaped text, and 9 tests; 340 tests pass.
- [x] Added dashboard follow-ups: server-rendered SVG price path, `?window=12|24|48|all` filter, keyboard-focusable tables, sticky first column, mobile scroll hint, and wrapped verdicts; 341 tests pass.
- [x] Refreshed pickup docs for the dashboard chart slice, including current monitor/task/outcome counts, running dashboard health/restart commands, and stale test/chart references.
- [x] Added deterministic outcome analytics: `review analytics` with Wilson 95% calibration + regime/bias context patterns over stored outcomes (read-only, offline), dashboard calibration/pattern tables, and daily review horizons `1,5,10,20`; 354 tests pass (ADR-033).
- [x] Re-registered the `JARVIS Gold Outcome Review` task elevated; its action now uses `--horizons 1,5,10,20`. A manual trigger at `22:29` returned `LastTaskResult=0` and stored 188 rows (47 snapshots) across all four horizons.
- [x] Fixed outcome data loss on provider failures (ADR-034): `SnapshotStore.save_outcomes` is monotonic, so `unavailable` cannot overwrite `complete`/`pending` and `pending` cannot overwrite `complete`; it returns the actual changed-row count. Added a regression test; 355 tests pass.
- [x] Added the deterministic specialist panel + master synthesis (ADR-035): four views from one snapshot, non-averaging consensus, `MasterAgent` (`ask --agent master`), and offline `jarvis synthesize`; 384 tests pass; committed as `e016d25`.
- [x] Restored outcomes after the Twelve Data recovery: `review outcomes --limit 500 --horizons 1,5,10,20 --save` saved 244 rows across 61 snapshots (38 `+1d` complete, 23 pending, 0 unavailable). Newer snapshots from #62 onward await the next daily review.
- [x] Added the cached master explanation (ADR-036): `jarvis_ext/explanations/`, `jarvis explain --save`, shared saved-payload agent path, and read-only dashboard specialist panel + cached explanation with freshness by `payload_sha256`; 413 tests pass.
- [ ] Decide the next slice (per-timeframe TA calibration, release revisions/causal attribution, deeper Forex/Fed/Global specialists, or operational verification). Ask the user first.
- [x] Monitor recovered without a code change; last success `2026-12-10T13:45:08Z`, latest #66, 24/700 credits. Keep the hidden 15-minute heartbeat and do not reintroduce a visible console.

## Phase 0 — done
- [x] Scaffold 12 project docs
- [x] Clone OpenJarvis into `openjarvis/` (@ `2e3203b`)
- [x] Inspect source: Engine, Memory, Agent, Tool, Scheduler, MCP, config
- [x] Update `ARCHITECTURE.md` + `RESEARCH.md` with file-level evidence
- [x] Verify LFM Open License v1.0 personal-use terms → recorded in `RESEARCH.md` §9
- [x] Confirm llama.cpp LFM3 support (>= v0.8.0/b11960) + MX450 `-ngl` partial-offload flags
- [x] Commit Phase 0 docs as feature #1
- [x] Commit agent skill set (`.agents/` + `skills-lock.json`)

## Next — Phase 1
- [x] Get Twelve Data free key (stored as User env var `TWELVE_DATA_API_KEY`; XAU/USD verified)
- [x] Install llama.cpp CUDA (b12900), use downloaded LFM3 AD-Q4_K_M
- [x] Benchmark tok/s + VRAM on laptop (~50 t/s full offload)
- [x] Add start/stop server scripts
- [x] Wire OpenJarvis Engine → llama.cpp server (`lfm3`, `:8080`)
- [x] Add `jarvis_ext/` launcher + `market_price` registry wiring
- [x] Twelve Data price adapter (`market_price`) + validation + tests
- [x] Build yields + DXY adapters (`macro`, Yahoo keyless) + validation
- [x] Add FRED yields adapter (FRED primary for 2Y/5Y/10Y/30Y/13W; Yahoo fallback; daily only; negative values allowed)
- [x] Build deterministic TA engine + `technical_analysis` tool (pure Python stdlib)
- [x] Harden TA after review (deterministic staleness/duplicates, midrank volatility, trend-first regime, configurable periods)
- [x] Build Gold Snapshot v0 pipeline + `snapshot` CLI briefing (text + JSON)
- [x] Add economic-calendar adapters (ShowMyTrades primary, FXMacroData USD fallback) + validation/tests
- [x] Add deterministic event risk to Gold Snapshot (±30m blackout, 24h elevated/confidence cap, missing calendar WAIT)
- [x] Add `economic_calendar` tool + `calendar` CLI + config/doctor wiring
- [x] Tests for stale/insufficient/gap/duplicate/provider outage
- [x] Tests for conflicting signals and partial macro failure
- [x] Calendar/event-risk tests; 146 tests pass
- [x] Live/network timeout tests for Gold Snapshot and monitor error backoff
- [x] Add a lint/test command (`pyproject.toml` + `scripts/check.ps1`; mypy not adopted)
- [x] Multi-timeframe context (daily decision + weekly/4h, 250 bars each; weekly veto, missing-weekly cap, 4h warnings)
- [x] News context: RSS/Atom + optional GDELT, deterministic relevance/categories, context-only (`gold_snapshot_v3`), `news` tool/CLI
- [x] Economic release surprises: keyless biquote actual-vs-forecast context, `surprises` CLI, context-only in `gold_snapshot_v4`
- [x] Observed post-release moves: 15-minute completed bars, 30m/2h windows, overlap/pending/unavailable, `surprises --with-reactions`, context-only in `gold_snapshot_v5`
- [x] Local snapshot history: SQLite store, opt-in `snapshot --save`, `history` text/JSON, retention/deduplication, deterministic changes (ADR-024)
- [x] Scheduler-driven snapshot runs and alert evaluation (Task Scheduler script + `monitor run`/`status`)
- [x] Register the Windows scheduled task (elevated) and verify one scheduled run: `State=Ready`, `LastTaskResult=0`, history advanced to 3 records
- [x] Adaptive session-aware monitoring: 15-minute heartbeat + due gate, session gating, event hot windows, 700-credit daily budget, monitor state (ADR-026)
- [x] Re-register the Windows task at a 15-minute heartbeat (elevated; re-registered 2026-12-06; action later moved to hidden `pythonw.exe` on 2026-12-08, ADR-030)
- [x] Alert priority tiers + escalation (ADR-027): info/normal/high/critical, routing, per-tier cooldowns, escalate after 3 suppressions, `alert_conditions` schema v2
- [x] Gold specialist agent: deterministic one-shot `gold_snapshot` prefetch + one model explanation, honest errors/fallback, `ask --agent gold` (ADR-028)
- [x] Snapshot outcome tracking/review: deterministic `+1d`/`+5d` measurement, complete/pending/unavailable, directional hit rate for buy/sell only, schema v2 `snapshot_outcomes`, opt-in `review outcomes --save` (ADR-029)
- [x] Hidden scheduled tasks: `pythonw.exe` launcher, monitor action switched, daily `JARVIS Gold Outcome Review` task at 07:00 with `review outcomes --save` (ADR-030)
- [x] Read-only local dashboard: stdlib loopback HTTP server, server-rendered HTML/CSS, `/api/dashboard.json`, snapshot/outcome/alert/monitor/task-health/activity views, escaped text, CSP, 9 tests (ADR-031)
- [ ] Live Telegram send verification (optional; sink contract tested with a fake channel)
- [ ] Release revisions and causal reaction attribution (deferred)
- [ ] Resolve ShowMyTrades attribution and FXMacroData ToS questions (`OPEN_QUESTIONS` #13/#14)
- [ ] Resolve RSS/GDELT terms, automated access, and attribution (`OPEN_QUESTIONS` #15)

## Backlog (captured, not now)
- [x] Outcome analytics: Wilson calibration + regime/bias context patterns, `review analytics` CLI, dashboard panels, and daily horizons 1,5,10,20 (ADR-033); additional symbols blocked by the gold-only snapshot pipeline
- [ ] Per-asset/timeframe TA threshold calibration (weekly/4H currently reuse daily `TAParameters`)
- [ ] News verification, sentiment, corroboration, and investigation
- [ ] Release revisions and causal reaction attribution (actual-vs-forecast and observed moves are implemented)
- [ ] Remaining specialist agents (Forex/USD/News/Econ/Fed/Risk/Regime/Global) + master synthesis
- [ ] Dashboard chat/actions, desktop alerts, and richer visualizations (read-only local dashboard is implemented)
- [ ] Companion mode
- [ ] WorldMonitor integration
- [ ] Voice / computer-use / ICT-SMC research

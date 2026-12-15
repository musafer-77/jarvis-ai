# TODO — live actionable checklist

Granular, current work. Phase-level view in `TASKS.md`. Updated every feature.

## Now
- [x] Hardened SQLite write contention (ADR-055): `jarvis_ext/db.py` centralizes local connections with a 10-second `busy_timeout`, WAL, `BEGIN IMMEDIATE`, and up to three whole-write retries with jittered backoff; `SnapshotStore.save`/`save_outcomes` and `MonitorStateStore.record_*` use it with unchanged signatures, error types, and `:memory:` behavior. Replay is safe (unique payload hash, monotonic outcome upsert, absolute monitor-state values), exhaustion raises one clean `locked` error with no partial rows, and no lockfile, CLI retry loop, or dependency was added. Added `tests/test_db_concurrency.py` (7 tests); live read-only smoke returned #100/#99 and healthy monitor state at 100 records; 584 tests pass.
- [x] Added OpenJarvis path fallback (`3414b1e`): `scripts/check.ps1`, `scripts/jarvis.ps1`, and `scripts/run-jarvis-task.pyw` prefer `openjarvis/src` and fall back to `ref/openjarvis/src`; missing paths fail clearly, with scheduled-task errors logged. Verified 2026-12-15: 577 tests pass, CLI and task-launcher `--help` exit 0.
- [x] Added news source provenance + exact-duplicate corroboration (ADR-052): `NewsItem.sources` retains exact-URL/title duplicate source names; `merge_news_items()` merges exact duplicates; `NewsContext.category_coverage` reports selected-item headline counts, sorted sources, `multi_source`, and an official-source flag for the fixed Fed/BLS CPI/BLS Employment/BEA set. `gold_snapshot_v6`, text/dashboard/evidence/tool metadata, and a summary caveat expose it. No paraphrase clustering, source-independence proof, truth verification, sentiment, new feeds, scraping, article bodies, decision change, or new quality warning. Live 2026-12-14: 8 relevant headlines, 8 sources, 6 categories, 3 multi-source, 0 warnings, no official source; 9 CLI headlines; 577 tests pass. Code-review fixes applied.
- [x] Added monitor health/staleness alerting (ADR-049): `jarvis_ext/monitor/health.py`, monitor state schema v2 (`consecutive_errors`, `health_breach_since`), synthetic outage/recovery alerts through `AlertService.send_system_alert()`, `[health]` config, `monitor status`/`run` output, and a read-only dashboard badge. Open-market stale is 6h and erroring is 3 consecutive fetch errors; market-closed suppresses alerts; one `info` recovery notice per breach (log-only by default). 546 tests pass.
- [x] Added one-pass citation repair (ADR-050): valid prose with fewer than `min(2, sources)` known citations or unknown IDs gets one bounded repair; accept only valid prose with no unknown IDs and a strictly better known-citation count; expose `citation_*` metadata/benchmark/JSON; never force a hard fallback or invent sources. Live #90 returned 23 cited IDs, target 2, and an accepted repair; 558 tests pass after review fix `01799c3`.
- [x] Added read-only `review sensitivity` (ADR-051): near-miss blocker classes (post-TA parameter, technical threshold, operational), failed gates, and gold/DXY/US10Y threshold headroom over saved snapshots; no provider, fetch, save, replay, config, or decision change. A 96-snapshot run reported 0 directional calls, 86 near-miss candidates, 19 post-TA candidates, 67 technical candidates, and 10 operational blockers; technical direction failed 96/96. 566 tests pass.
- [x] Ran the 2026-12-15 freshness pass (docs-only): outcomes refreshed to 396 rows across 99 snapshots (`+1d` 86 complete/13 pending, `+5d` 58 complete/41 pending, `+10d`/`+20d` pending, 0 unavailable); explanation regenerated for #99 (`fresh=True`, `fallback=False`, 15 citations across 9 source IDs, `citation_compliance=repaired`, 0 unknown); COT re-cached (2026-12-08, lag 7d); diagnostics/analytics 0/99 directional; dashboard verified (`/healthz`, 99 records, fresh explanation, 9 cited sources, 0 warnings) and stopped. The monitor saved #99 mid-pass, so outcomes and the explanation were refreshed twice. 577 tests pass.
- [ ] No active coding slice. Last completed code work: SQLite write-contention hardening (ADR-055); before it, OpenJarvis path fallback (`3414b1e`) and news source provenance + exact-duplicate corroboration (ADR-052); 584 tests pass after code-review fixes (applied). The monitor has saved through #100; the explanation cache is #99 and outcomes cover 99 snapshots. Citation compliance is settled: the one bounded repair is the accepted path and `ok`/`repaired` both count as success (ADR-054); a first pass can miss the target, which is expected, not a defect. News verification/sentiment, paraphrase clustering, source-independence proof, and RSS/GDELT terms (`OPEN_QUESTIONS.md` #15) remain deferred. Exact counterfactual replay remains deferred until technical-direction candidates exist and raw OHLC is available. Await user direction; source terms were re-verified on 2026-12-15 (`RESEARCH.md` §18) and the Yahoo endpoint-coverage decision is open. Do not start candlesticks or another slice without approval.
- [x] Ran the 2026-12-14 freshness pass: `monitor run` saved #87 (`no_clear_direction/low`, 3 changes) after the transient 00:45Z Twelve Data timeout cleared; `review outcomes --limit 500 --horizons 1,5,10,20 --save` stored 348 rows across 87 snapshots; `jarvis cot --save` re-cached the unchanged 2026-12-08 report; `jarvis explain --save` regenerated #87 (`fresh=True`, `fallback=False`, 0 unknown citations, 0 `[S#]` citations); diagnostics/analytics cover 87 snapshots with 0 directional calls; dashboard and llama-server verified then stopped. No code changes.
- [x] Verified the missed review: the `2026-12-09 07:00` slot was missed while the laptop was unavailable, `StartWhenAvailable` caught up at 13:33 local (`LastTaskResult=0`), and 78 outcomes now cover snapshots #1-39.
- [x] Added the read-only local dashboard (`jarvis dashboard`): snapshots, changes, outcomes, alerts, monitor state, task health, launcher activity, JSON/API, loopback-only, escaped text, and 9 tests; 340 tests pass.
- [x] Added dashboard follow-ups: server-rendered SVG price path, `?window=12|24|48|all` filter, keyboard-focusable tables, sticky first column, mobile scroll hint, and wrapped verdicts; 341 tests pass.
- [x] Refreshed pickup docs for the dashboard chart slice, including current monitor/task/outcome counts, running dashboard health/restart commands, and stale test/chart references.
- [x] Added deterministic outcome analytics: `review analytics` with Wilson 95% calibration + regime/bias context patterns over stored outcomes (read-only, offline), dashboard calibration/pattern tables, and daily review horizons `1,5,10,20`; 354 tests pass (ADR-033).
- [x] Re-registered the `JARVIS Gold Outcome Review` task elevated; its action now uses `--horizons 1,5,10,20`. A manual trigger at `22:29` returned `LastTaskResult=0` and stored 188 rows (47 snapshots) across all four horizons.
- [x] Fixed outcome data loss on provider failures (ADR-034): `SnapshotStore.save_outcomes` is monotonic, so `unavailable` cannot overwrite `complete`/`pending` and `pending` cannot overwrite `complete`; it returns the actual changed-row count. Added a regression test; 355 tests pass.
- [x] Added the deterministic specialist panel + master synthesis (ADR-035): four views from one snapshot, non-averaging consensus, `MasterAgent` (`ask --agent master`), and offline `jarvis synthesize`; 384 tests pass; committed as `e016d25`.
- [x] Restored outcomes after the Twelve Data recovery: `review outcomes --limit 500 --horizons 1,5,10,20 --save` saved 244 rows across 61 snapshots (38 `+1d` complete, 23 pending, 0 unavailable).
- [x] Outcome state advanced to 308 rows across 77 snapshots (58 complete `+1d`, 19 pending; 4 complete `+5d`, 73 pending; all `+10d`/`+20d` pending).
- [x] Added the cached master explanation (ADR-036): `jarvis_ext/explanations/`, `jarvis explain --save`, shared saved-payload agent path, and read-only dashboard specialist panel + cached explanation with freshness by `payload_sha256`; 413 tests pass.
- [x] Recorded the five-source research triage (ADR-037): FXStreet editorial-only; Myfxbook not adopted; Wickline and TradingAgents concept references with MIT/Apache attribution if code is reused; n8n not adopted. Findings are in `RESEARCH.md` §15, with unresolved terms in `OPEN_QUESTIONS.md` #18-#20.
- [x] Added evidence-grounded master explanations + historical analogs (ADR-038): deterministic `[S#]` manifest/citation audit, completed `+1d` analog matching with deterministic broadening, prompt injection, cache schema v2 with v1 compatibility, CLI JSON sources/analogs, dashboard Evidence sources/Historical analogs panels + citation badges. 429 tests passed at that slice.
- [x] Added official CFTC COT positioning context (ADR-039): keyless Legacy Futures Only adapter (`6dca-aqww`, gold `088691`), deterministic net/OI/weekly-change metrics with report lag, `jarvis cot --save` atomic cache, and a read-only dashboard panel. Live 2026-12-01 report: non-commercial net +151,238 (+43.24% OI), weekly net -6,111; 440 tests pass.
- [x] Implemented the interactive saved-close chart (ADR-040): local canvas with wheel zoom, pointer/touch pan, hover crosshair/tooltip, keyboard controls, zoom buttons, and double-click reset; server SVG remains the accessible/no-JS fallback; auto-refresh pauses during interaction. No new data source or third-party library. Headless Edge verified; 440 tests pass. The evidence/analog, COT, and chart slices are committed as `2f5fa07`.
- [x] Split the specialist panel into seven views with family-based consensus (ADR-041): `trend_momentum`, `structure_levels`, `volatility_regime`, `usd`, `rates`, `events_context`, `data_quality`; technical = trend+structure, macro = USD+rates, context views never vote; added level, ATR%/ADX, and 10Y-2Y spread details from existing snapshot fields; 448 tests pass.
- [x] Added deterministic routing + focused specialist agents (ADR-042): ordered case-insensitive phrase rules with word boundaries, longest match wins, cross-agent ties fall back to `master` with rivals, empty/unmatched use `master`; `technical`/`usd_rates`/`events`/`risk` agents inject only their selected views; `jarvis route`, `ask --agent auto`, explicit-agent precedence, and `doctor` coverage; 472 tests pass.
- [x] Added optional model profiles + Bonsai evaluation (ADR-043/ADR-044): `JARVIS_CONFIG_PATH` override, `config/jarvis.bonsai.toml`, 32K Bonsai launcher, process-scoped Bonsai CLI wrapper, and read-only `scripts/bench_explanations.py`; 481 tests pass. Bonsai matched bias/confidence and passed hard factual gates at 32K but was not promoted because its technical explanations were too thin.
- [x] Added the explanation output guard (ADR-045): after think-tag stripping, reject leading JSON objects/arrays, fenced blocks, snapshot/synthesis tags, and residual think markers; use the deterministic fallback with `invalid_output=True`; require plain prose in Gold/Master/focused prompts; report the flag in `scripts/bench_explanations.py`. 489 tests pass; benchmark #80/#76 both fallback/invalid-output with no think leakage; committed as `71f0563`.
- [x] Ran the 2026-12-12 freshness pass: `review outcomes --limit 500 --horizons 1,5,10,20 --save` stored 344 rows across 86 snapshots (76 complete `+1d`, 10 pending; 4 complete `+5d`, 82 pending; all `+10d`/`+20d` pending; 0 unavailable); `jarvis cot --save` stored the 2026-12-08 report (lag 4d, non-commercial net +160,260); `jarvis explain --save` regenerated snapshot #86 (`fresh=True`, `fallback=False`, 0 unknown citations); `/healthz` and the dashboard panels were verified, then the dashboard was stopped. No code changes.
- [x] Added explicit interval TA profiles + calibration evidence (ADR-046, `cca3f0b`): `jarvis_ext/ta/profiles.py` resolves `1day`/`1week`/`4h`, daily behavior is unchanged, 4H staleness stays 20 bars, explicit `TAParameters` wins, and `scripts/calibrate_ta.py` reports saved daily/weekly/4H and optional 250-bar distributions without writes or auto-tuning. The TA tool resolves from `series.interval`; a default-context snapshot test covers weekly/4H profiles. Evidence found no supported directional threshold change; saved daily ADX p50 was 16.68 over 86 snapshots, saved history had 0 daily directional calls and 0 weekly vetoes. 497 tests pass.
- [x] Added read-only decision diagnostics (ADR-047): `review diagnostics [--limit] [--format text|json] [--json]` classifies saved snapshot blockers, reports decision-gate pass rates, and prints recent rows without constructing a provider, fetching, saving, or writing state. Live 86-snapshot output: 57 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, 2 missing-macro; technical direction confirmed 0/86. 520 tests pass. Code-review follow-up added a calendar-unavailable reason fallback, corrected the technical-direction gate for macro/weekly-blocked strong setups, returned valid empty JSON, and added 3 tests; 523 tests pass.
- [x] Added the read-only dashboard diagnostics panel (ADR-048): up to 500 saved snapshots for diagnostics while other panels keep the 60-record window, count/blocker/per-bias/gate/recent/warning views, escaped text, and safe empty/malformed/unknown handling. Presentation-only; no provider, fetch, save, write, decision, or trade change. 528 tests pass.
- [ ] Optional follow-up: re-test Bonsai at its recommended sampling (`0.7/0.8/1.5`) or with thinking enabled, only if the technical-quality gap is worth another run.
- [x] Optional follow-up: investigate LFM3 `master` raw-JSON outputs observed in 4/5 bake-off runs. Resolved by the explanation output guard (ADR-045), verified on saved snapshots #80/#76.
- [ ] Candlesticks remain PLANNED only: require a new OHLC source/cache decision, validation, staleness handling, and license review. Do not start without approval.
- [x] Monitor state checked `2026-12-12`: 86 history records, latest #86 `no_clear_direction/low`, 0/700 credits today; the 2026-12-12 attempt skipped with `market_closed`, and the last success was `2026-12-11T19:15:10Z`. Keep the hidden 15-minute heartbeat and do not reintroduce a visible console.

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
- [ ] FXMacroData ToS remains unresolved (HTTP 403 again on 2026-12-15); ShowMyTrades calendar terms are resolved (`OPEN_QUESTIONS` #13/#14)
- [ ] Remaining RSS terms: BLS (403), CNBC, and ForexLive unresolved; GDELT, Federal Reserve, and BEA resolved (`OPEN_QUESTIONS` #15)

## Backlog (captured, not now)
- [x] Outcome analytics: Wilson calibration + regime/bias context patterns, `review analytics` CLI, dashboard panels, and daily horizons 1,5,10,20 (ADR-033); additional symbols blocked by the gold-only snapshot pipeline
- [ ] Per-asset/outcome-validated TA calibration remains deferred; interval profiles and read-only calibration evidence are implemented (ADR-046). Exact counterfactual decision replay (2B) is deferred until a technical-direction candidate exists and raw OHLC is available; the sensitivity gate report (ADR-051) is implemented.
- [ ] News verification, sentiment, source-independence proof, paraphrase clustering, and investigation (exact-source provenance/corroboration is implemented in ADR-052)
- [ ] Release revisions and causal reaction attribution (actual-vs-forecast and observed moves are implemented)
- [ ] Remaining specialist agents (Forex/USD/News/Econ/Fed/Risk/Regime/Global) + master synthesis
- [ ] Dashboard chat/actions, desktop alerts, and richer visualizations (read-only local dashboard is implemented)
- [ ] Companion mode
- [ ] WorldMonitor integration
- [ ] Voice / computer-use / ICT-SMC research

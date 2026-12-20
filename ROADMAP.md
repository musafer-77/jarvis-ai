# ROADMAP — JARVIS AI

Provisional. Refined against real dependencies. Phase 1 is current; Phase 0 is complete.

---

## Critical path

hardware/model loop → OpenJarvis config → data adapters → deterministic tools → one pipeline → scheduler → alerts → specialist agents → dashboard → companion → voice/computer-use.

## Phases

| Phase | Focus | Status |
|---|---|---|
| 0 | Research, architecture, docs, OpenJarvis clone + verification | **DONE** |
| 1 | v0 "Gold Snapshot": model runs + one honest end-to-end pipeline | **IN PROGRESS** |
| 2 | Model integration hardening (quant choice, offload, latency, context) | **DONE** |
| 3 | Deterministic tool foundation (TA, validation, surprise, anomaly) | **IN PROGRESS** |
| 4 | Market data adapters (schemas, health, fallbacks, rate limits, history) | **IN PROGRESS** |
| 5 | Gold intelligence (drivers, USD, yields, fundamentals, regime, bias) | **IN PROGRESS** (deterministic snapshot + Gold explanation agent; broader drivers/fundamentals PLANNED) |
| 6 | Forex intelligence (approved pairs, relative strength, cross-market) | PLANNED |
| 7 | News intelligence (discovery, verification, dedup, classification) | **IN PROGRESS** (headline context + dedupe/categories; verification/sentiment PLANNED) |
| 8 | Economic intelligence (calendar, releases, surprise, revisions, reaction) | **IN PROGRESS** (calendar + event-risk + actual-vs-forecast surprise + observed post-release moves; revisions/causal attribution PLANNED) |
| 9 | Fed intelligence (events, speeches, FedWatch snapshots, repricing) | PLANNED |
| 10 | Global intelligence (WorldMonitor integration, timelines, corroboration) | PLANNED |
| 11 | Master orchestrator (agent selection, synthesis, confidence, alerts) | **IN PROGRESS** (seven-view deterministic specialist panel with family-based consensus, non-averaging master synthesis, cached saved-snapshot explanations with evidence citations + historical analogs, a model-agnostic explanation output guard, and deterministic query routing with focused technical/USD-rates/events/risk agents IMPLEMENTED; remaining agents PLANNED) |
| 12 | Alerting (Telegram, priorities, dedup, cooldowns, escalation, history) | **IN PROGRESS** (local JSONL log + optional Telegram, priority tiers/routing, per-tier cooldowns, persistent escalation, dedup/retry, adaptive session-aware scheduling; desktop delivery/history PLANNED) |
| 13 | Dashboard (market, news, events, FedWatch, alerts, chat, health) | **IN PROGRESS** (read-only local dashboard with snapshots/outcomes/alerts/monitor/task health, interactive saved-close chart with SVG fallback, 12/24/48/all filter, specialist panel, cached master explanation, evidence/analog panels, and CFTC COT panel IMPLEMENTED; chat/actions/FedWatch/desktop alerts PLANNED) |
| 14 | Companion mode (personality, tools, research, planning, memory) | PLANNED |
| 15 | Memory & intelligence review (history, outcomes, pattern eval) | **IN PROGRESS** (local snapshot history + deterministic outcome review + calibration/pattern analytics + read-only decision diagnostics and dashboard panel + a read-only sensitivity gate report; broader real-money calibration and counterfactual replay PLANNED) |
| 16 | Advanced (voice, wake word, computer use, ICT/SMC, backtesting, replay) | PLANNED |

## Current execution queue

1. (Done) Economic calendar adapter + deterministic event risk in the Gold Snapshot.
2. (Done) Multi-timeframe context: daily decision plus weekly/4h context, 250 bars each; weekly veto, missing-weekly confidence cap, 4h conflict warnings only.
3. (Done) News context: RSS-first, optional GDELT, deterministic relevance/categories, never a hard veto; `gold_snapshot_v3`.
4. (Done) Economic release surprises: keyless biquote actual-vs-forecast context, never a hard veto; `gold_snapshot_v4`.
5. (Done) Observed post-release moves: 15-minute completed bars, 30m/2h windows, overlap detection, context-only; `gold_snapshot_v5`.
6. (Done) Local snapshot history: SQLite store, opt-in `snapshot --save`, `history` text/JSON, deterministic changes.
7. (Done) Scheduled monitor + local-first alerts: Windows Task Scheduler script, `monitor run`/`status`, high-only policy, cooldown/dedupe, SQLite delivery state/retries, JSONL log, optional Telegram (ADR-025).
8. (Done) Adaptive session-aware monitoring: due gate, America/New_York session gating, high-impact event hot windows, daily credit budget, local monitor state, `--check`/`--force`/`--ignore-budget` (ADR-026). The installer and the registered task use a 15-minute heartbeat (re-registered elevated on 2026-12-06; action later moved to hidden `pythonw.exe` on 2026-12-08, ADR-030).
9. (Done) Alert priority tiers + escalation: `info`/`normal`/`high`/`critical`, log/Telegram routing, per-tier cooldowns, persistent escalation after three suppressions with a 120-minute floor, `alert_conditions` schema v2, and `[alerts]` config (ADR-027).
10. (Done) Phase 1 close-out: `pyproject.toml` ruff/pytest config, `scripts/check.ps1`, snapshot/monitor timeout tests, and live monitor/task verification.
11. (Done) Gold specialist agent: one deterministic `gold_snapshot` prefetch, one model explanation, honest errors/fallback, explicit `ask --agent gold` (ADR-028).
12. (Done) Snapshot outcome review: deterministic `+1d`/`+5d` bar outcomes, complete/pending/unavailable, directional hit rate for buy/sell only, schema v2 `snapshot_outcomes`, opt-in `review outcomes --save` (ADR-029).
13. (Done) Hidden scheduled tasks + daily outcome refresh: `pythonw.exe` launcher, console-free 15-minute monitor, and a separate 07:00 daily review task using `review outcomes --save` (ADR-030).
14. (Done) Verified the missed `JARVIS Gold Outcome Review` run: `StartWhenAvailable` caught up at 13:33 local on 2026-12-09 (`LastTaskResult=0`, `NumberOfMissedRuns=0`), and 78 outcomes now cover snapshots #1-39.
15. (Done) Read-only local dashboard: stdlib loopback server, escaped server-rendered HTML/CSS, `/api/dashboard.json`, snapshots/outcomes/alerts/monitor/task-health/activity views, 9 tests (ADR-031); then server-rendered SVG price path, 12/24/48/all filter, keyboard-scrollable tables, and mobile polish (ADR-032).
16. (Done) Pickup docs refreshed for the dashboard chart slice: 44 records, 24/700 credits, `#40-44` unreviewed, dashboard running and healthy.
17. (Done) Deterministic outcome analytics: `review analytics` (Wilson calibration + context patterns over stored outcomes, no fetch/save), dashboard calibration/pattern panels, and daily review horizons `1,5,10,20` (ADR-033).
18. (Done) Re-registered `JARVIS Gold Outcome Review` elevated so its action uses `--horizons 1,5,10,20`; a manual trigger at `22:29` on 2026-12-09 returned `LastTaskResult=0` and stored 188 rows across 47 snapshots.
19. (Done) Monotonic outcome persistence (ADR-034): `SnapshotStore.save_outcomes` no longer lets `unavailable` replace `complete`/`pending` or `pending` replace `complete`; regression test added; 355 tests pass.
20. (Done) Deterministic specialist panel + master synthesis (ADR-035): four snapshot-derived views, non-averaging consensus/strongest/weakest/conflicts/uncertainties, `MasterAgent` (`ask --agent master`), offline `jarvis synthesize`; 384 tests pass; live `synthesize` on #60 reported `non_directional`; committed as `e016d25`.
21. (Done) After Twelve Data recovered, ran `review outcomes --limit 500 --horizons 1,5,10,20 --save`; it saved 244 rows across 61 snapshots (38 `+1d` complete, 23 pending, 0 unavailable). The monitor recovered without a code change (last success `2026-12-10T13:45:08Z`, latest #66, 24/700 credits).
22. (Done) Cached master explanation + dashboard panel (ADR-036): strict atomic `master_explanation.json`, `MasterAgent.explain_payload()`, `jarvis explain --save` with no fetch, deterministic specialist panel plus cached model text in the dashboard with exact-payload freshness and stale labels; 413 tests pass; committed as `c207874`.
23. (Done) Let the daily review cover newer snapshots (or run the review manually); at that slice, stored outcomes covered 308 rows across 77 snapshots, with 80 snapshots saved and latest #80 `no_clear_direction/low`.
24. (Done) Evidence-grounded master explanations + historical analogs (ADR-038): deterministic `[S#]` manifest/citation audit, completed `+1d` matching with deterministic broadening, cache schema v2 with v1 compatibility, and dashboard panels; 429 tests at that slice.
25. (Done) Official CFTC COT positioning context (ADR-039): keyless Legacy Futures Only adapter, deterministic net/OI/weekly-change metrics with lag, atomic `jarvis cot --save` cache, and a read-only dashboard panel; COT never enters the decision path; 440 tests at that slice.
26. (Done) Interactive saved-close chart (ADR-040): local canvas with wheel zoom, pointer/touch pan, hover crosshair/tooltip, keyboard controls, zoom buttons, and double-click reset; SVG fallback remains; no OHLC source or third-party library. The evidence/analog, COT, and chart slices are committed as `2f5fa07`.
27. (Done) Seven-view specialist panel + family-based consensus (ADR-041): split into trend/momentum, structure/levels, volatility/regime, USD, rates, events context, and data quality; technical and macro families; internal conflict and missing-family states; level/ATR/ADX/spread details from existing snapshot fields; 448 tests pass.
28. (Done) Deterministic query router + focused specialist agents (ADR-042): ordered phrase routing with word boundaries, cross-agent ambiguity fallback to master, `jarvis route`, `ask --agent auto`, and technical/USD-rates/events/risk agents over the seven-view synthesis; 472 tests pass.
29. (Done) Optional model profiles + Bonsai bake-off (ADR-043/ADR-044): `JARVIS_CONFIG_PATH`, 32K Bonsai launcher, process-scoped CLI wrapper, and read-only benchmark harness. Bonsai passed hard factual gates at 32K but failed the technical quality gate; LFM3 remains the default. 481 tests pass.
30. (Done) Explanation output guard (ADR-045): reject raw/fenced JSON, snapshot/synthesis echoes, and residual think markers after think-tag stripping; require plain prose; fall back deterministically with `invalid_output=True`; report the flag in the benchmark. Saved snapshots #80/#76 both fell back without think leakage; 489 tests pass; committed as `71f0563`.
31. (Done) Interval TA profiles + calibration evidence (ADR-046, `cca3f0b`): explicit `1day`/`1week`/`4h`
resolver, daily behavior unchanged, 4H staleness fixed at 20 bars, tool resolution from `series.interval`,
snapshot wiring, read-only `scripts/calibrate_ta.py` with saved daily/weekly/4H distributions, and a default-context
test. Evidence found no supported directional threshold change; saved daily ADX p50 was 16.68 over 86 snapshots,
saved history had 0 daily directional calls and 0 weekly vetoes. 497 tests pass.
32. (Done) Freshness pass 2026-12-12: refreshed 344 outcome rows across 86 snapshots, COT to the 2026-12-08 report (lag 4d), and the master explanation cache to snapshot #86 (`fresh=True`, `fallback=False`); dashboard verified and stopped. No code changes.
34. (Done) Read-only decision diagnostics (ADR-047): `review diagnostics` classifies saved snapshot blockers and decision-gate pass rates with no provider/fetch/save/write/decision change. Live 86-snapshot output: 57 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, 2 missing-macro; 0/86 technical-directional. 23 new tests, 520 total. Code-review follow-up added a calendar-unavailable reason fallback, corrected the technical-direction gate for macro/weekly-blocked strong setups, returned valid empty JSON, and added 3 tests; 523 total.
35. (Done) Read-only dashboard diagnostics panel (ADR-048): loads up to 500 saved snapshots for diagnostics while other panels keep the 60-record window; shows counts, primary blockers, blockers by bias, ordered gate pass rates, recent rows, and warnings; presentation-only, escaped, and safe for empty/malformed/unknown payloads. 5 new tests; 528 total.
36. (Done) Monitor health/staleness alerting (ADR-049): open-market stale snapshots (6h) and 3 consecutive fetch errors produce synthetic operational alerts with one recovery notice per breach; monitor state schema v2, `[health]` config, `monitor status`, and a read-only dashboard badge. No decision-path or trade change; 546 tests pass.
37. (Done) One-pass citation repair (ADR-050): valid prose gets one bounded repair when known citations are below `min(2, sources)` or unknown IDs are present; accept only valid prose with no unknown IDs and a better known-citation count; expose `citation_*` metadata/benchmark/JSON and never fabricate sources or force a fallback for missing citations alone. Live #90 returned 23 cited IDs, target 2, accepted repair; 558 tests after review fix `01799c3`.
38. (Done) Read-only sensitivity gate report (ADR-051): `review sensitivity` classifies saved non-directional blockers as post-TA parameter, technical threshold, or operational candidates; reports near-miss counts, failed gates, and gold/DXY/US10Y threshold headroom; no provider, fetch, save, replay, config, or decision change. A 96-snapshot run reported 0 directional calls, 86 near-miss candidates, 19 post-TA candidates, 67 technical candidates, and 10 operational blockers; technical direction failed 96/96. 566 tests pass.
39. (Done) News source provenance + exact-duplicate corroboration (ADR-052): `NewsItem.sources`, `merge_news_items()`, selected-item category coverage with `multi_source` and fixed official-source flags (Fed/BLS CPI/BLS Employment/BEA), `gold_snapshot_v6`, text/dashboard/evidence/tool metadata, and a summary caveat; no paraphrase clustering, source-independence proof, truth verification, sentiment, new feeds, scraping, article bodies, decision change, or new quality warning. Live 2026-12-14: 8 relevant headlines, 8 snapshot sources, 6 categories (3 multi-source), 0 warnings, no official source; 9 CLI headlines; 577 tests pass after code-review fixes.
40. (Done) OpenJarvis path fallback (`3414b1e`): `scripts/check.ps1`, `scripts/jarvis.ps1`, and `scripts/run-jarvis-task.pyw` prefer `openjarvis/src` and fall back to `ref/openjarvis/src`; missing paths fail clearly, with scheduled-task errors logged. `check.ps1` passed 577 tests; CLI and task-launcher smoke tests exited 0 on 2026-12-15.
41. (Done) End LFM3 thinking with a zero reasoning budget (ADR-059): `scripts/start-llama-server.ps1` passes `--reasoning-budget 0` when thinking is disabled (`-1` when `-EnableThinking`); per-request `chat_template_kwargs` was ignored by llama.cpp b12900 and `reasoning_effort: none` was unreliable. A launcher contract test guards the flag; live `explain --save` on #105 returned `fallback=False` with 24 cited ids. 588 tests pass.
42. (Next, needs approval) No active coding slice. Exact counterfactual replay remains deferred until a technical-direction candidate exists and raw OHLC is available. Candlesticks require a new OHLC source/cache and license review. Optional Bonsai re-test at recommended sampling or thinking mode.
43. (Next, operational; no coding slice) After gold opens Sunday 18:00 ET (about Monday 04:30 local), verify the first post-FRED live snapshot and the Monday 07:00 local daily review (monitor status/log/drivers/outcomes); record results.

## First milestone (v0) — why

Prove the three riskiest unknowns before scaling: (1) does LFM3 run acceptably on this laptop, (2) do free data + validation hold up, (3) can one honest end-to-end pipeline produce a defensible bias. Everything else is deferred until v0 is verified.

## Risky components

- WorldMonitor footprint on 16 GB.
- FedWatch zero-cost derivation (fragile, short history).
- ShowMyTrades calendar coverage/attribution and FXMacroData ToS review (HTTP 403 on terms page).
- RSS feed health/encoding/redirects and per-feed terms; GDELT rate limits (live 429, optional only).
- biquote release coverage/field stability/uptime and third-party consensus caveat (no SLA).
- Post-release moves depend on third-party 15-minute bars, can overlap other events, and are descriptive only; 500 bars cover roughly five days.
- Outcome review treats daily provider rows as bars; the live source currently includes weekend rows, so `+1d`/`+5d` are not strict exchange-session days and hit rates need enough completed directional samples before they mean anything.
- Per-asset/outcome-validated TA calibration remains deferred; explicit interval profiles and
read-only evidence are implemented, but the available 250-bar distributions do not validate threshold changes (Twelve
Data 1week/4h 250-bar depth is verified). The 86 saved daily snapshots are weak (ADX p50 16.68), so lowering daily
thresholds without outcome validation would be unjustified.
- Forex Factory excluded: terms prohibit copying/redistribution and it lacks actuals.
- Adaptive event windows read the latest saved snapshot payload, so a newly announced event may not trigger hot cadence until the next run; a dedicated calendar poll is future work.
- The daily credit budget uses an estimated 3-4 credits per snapshot; the cap is approximate.
- The 15-minute heartbeat and daily 07:00 review task were re-registered through `pythonw.exe` on 2026-12-08; the review task was re-registered elevated again to `daily-review` on 2026-12-18 and verified (`LastTaskResult=0`; 568 outcomes across 142 snapshots; caches refreshed). Future changes to either task still require an elevated Task Scheduler registration. The review task consumes about one Twelve Data credit per day outside the monitor's 700/day accounting. The 07:00 review can overlap a monitor heartbeat; both write the same history SQLite database and launcher log, so WAL plus `busy_timeout=5000` is the only concurrency mitigation.
- The 07:00 review is best-effort while the laptop is asleep or off. Its first automatic slot was missed on 2026-12-09, then `StartWhenAvailable` caught up at 13:33 local and stored all pending outcomes. `WakeToRun` is false, so exact 07:00 execution is not guaranteed.
- Small-model reasoning quality (mitigate with deterministic tools).

# TASKS — Phase-level backlog

Phase-level view. Day-to-day actions live in `TODO.md`. Status: TODO / IN PROGRESS / DONE / BLOCKED.

---

## Phase 0 — Research & architecture (DONE)
- [x] Detect and record hardware/environment facts
- [x] Research OpenJarvis architecture, license, primitives
- [x] Research WorldMonitor capabilities, license, footprint
- [x] Evaluate LFM3 vs Qwen MoE model options
- [x] Research free data sources (prices, yields, DXY, calendar, news, FedWatch)
- [x] Research The Free Chart (verdict: manual only)
- [x] Lock decisions (model, DXY proxy, WorldMonitor, Telegram, Twelve Data)
- [x] Scaffold 12 project docs
- [x] Clone OpenJarvis and verify at source level (engines, scheduler, MCP, memory)
- [x] Verify LFM Open License v1.0 personal-use terms
- [x] Confirm llama.cpp LFM3 support + MX450 offload settings
- [x] Deep-dive `ref/OpenUltron-main` and `ref/worldmonitor-main`; write `FEATURES.md`, `REFERENCE_ANALYSIS.md`, `DESIGN.md`, and ADR-060 (PROPOSAL only, no code reuse)

## Phase 1 — v0 "Gold Snapshot" (IN PROGRESS)
**Current stop point (2026-12-18):** read-only dashboard companion status panel (ADR-070) and single-turn voice converse (ADR-071) are implemented and verified at 794 tests. ADR-070 adds `memory_database_present`/gated `memory_count`, a counts-only read-only dashboard Companion panel, and redacted degradation; ADR-071 adds `jarvis companion converse` (`--agent` auto default, explicit override, `--tools`, `--max-tokens` 256, `--format text|json`/`--json`) sharing `_ask_local` with `ask`, listening once behind `enabled + stt`, printing transcript/route to stderr and answer to stdout, returning `{transcript, agent, route, answer}` in JSON, with redacted error exit 1 and no TTS/persistence/executor. Live-mic `converse` smoke remains manual. Prior: offline Windows SAPI speech-to-text + config-gated companion-memory prompt context (ADR-069) at 784 tests; re-registered `JARVIS Gold Outcome Review` (`LastTaskResult=0`); P3 explicit local companion memory (ADR-068) at 769 tests; P3 companion approvals/policy + offline local TTS (ADR-067) at 760 tests; P2 forecast journal + convergence (ADR-065/ADR-066); P1b cross-currency gold and drivers (ADR-063); P1a central-bank reserves (ADR-062); P0 security hardening (ADR-061). P1c ETF flows is BLOCKED pending written SPDR authorization; P1d physical premium is UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT (ADR-064). Details and current state are in `PROGRESS.md` and `HANDOFF.md`.
- [x] P0 security hardening (ADR-061): `jarvis_ext/security/redaction.py` and `hostguard.py`; monitor and tool error text use the shared redactor; dashboard rejects foreign `Host`/`Origin` with `403` before routing (`HEAD` covered); dashboard problem responses are redacted; existing CSP/frame/referrer headers remain; `tests/test_security.py` and dashboard integration coverage added; no token auth, CORS, LAN bind, POST route, dependency, data source, decision path, alert, or trade change; 637 tests pass.
- [x] P2 forecast journal and context-only convergence (ADR-065/ADR-066): fixed `gold_direction_5d`/`v1` rule with author-set probabilities and deterministic IDs, append-only SQLite journal, YES/NO/VOID resolution with retained evidence, minimum-sample Brier/Wilson scorecard with VOID excluded, bounded deterministic convergence with missing-not-neutral/regime-anchored alignment/pairwise conflicts/stable key, explicit `jarvis signals --alert` through the existing alert service, read-only dashboard panels/JSON, both config profiles updated, forecast tests + signals tests added; 742 tests pass; no decision-path, `gold_snapshot_v6`, existing alert policy, monitor-credit, dependency, POST-route, or trade change.
- [x] P3 companion approvals/policy + offline local TTS (ADR-067): default-off config, four approval tiers with high-always-asks and low/medium permission memory, SQLite schema v1 approvals/permissions/audit with lazy 24h expiry for pending/approved actions, `CompanionService.claim` revalidation before the internal atomic single-use store claim, recursive redaction and bounds, repo-path and `:memory:` guards, read-only-safe loads, and local Windows SAPI TTS via fixed PowerShell script with hidden window, validated env overrides, and timeout; `jarvis companion` CLI and 17 tests; 760 tests passed at that slice. No executor, STT, online/Telegram voice, PC/browser/file mutation, cloud router, dependency, decision-path, monitor, alert-policy, dashboard, or trade change.
- [x] Explicit local companion memory (ADR-068): default-off separate SQLite schema v1 DB/namespace `companion`, explicit `fact`/`preference` entries via `CompanionMemoryService`, redacted content <=1,000 chars, max 8 tags x 32 chars, 500-entry cap, per-kind duplicate rejection, deterministic newest-first token-substring search (list 50/max 100, search 10/max 50, query <=200 chars/<=8 terms), metadata-only append-only audit, `enabled + memory` gate, absent-DB no-create behavior, repo-path/`:memory:`/approvals-DB collision/schema guards, `jarvis companion memory add|list|search|delete|clear` CLI with JSON and `clear --yes`; 9 new tests; 769 tests pass. No automatic extraction, network, dashboard action, trading data, executor, dependency, decision-path, monitor, alert-policy, or approvals-DB change; SQLite file is unencrypted.
- [x] Read-only dashboard companion status panel (ADR-070): `CompanionStatus` adds `memory_database_present`/gated `memory_count`, read-only count methods (absent DB returns 0, never creates files), CLI status presence/counts, `DashboardData.companion` + injectable `companion_loader`, redacted degradation, and a counts-only Companion panel with no memory content/approval summaries/forms/actions/DB creation; `tests/test_companion_memory.py` + `tests/test_companion_dashboard.py` added/extended.
- [x] Single-turn companion voice converse (ADR-071): shared `_ask_local`; `jarvis companion converse` with auto routing default, explicit `--agent` override, `--tools`, `--max-tokens`, `--format text|json`/`--json`, `enabled + stt` microphone gate, transcript/route stderr + answer stdout, `{transcript, agent, route, answer}` JSON, redacted errors, no TTS/persistence/executor; `tests/test_companion_converse.py` (4); 794 tests pass; live-mic smoke manual.
- [x] Offline SAPI STT + companion-memory prompt context (ADR-069): `jarvis_ext/companion/stt.py` (`LocalSpeechToText`) behind `enabled + stt` (fixed PowerShell `System.Speech` script, local `.wav`/mic, <=20 MB WAV, EOF loop, 30s default/max 120s timeout, redacted 4,000-char transcript, no persistence), `jarvis companion transcribe|listen`; `jarvis_ext/companion/context.py` behind `enabled + memory + memory_context` (normalized <=8 tokens, newest-first OR `search_any`, redacted bounded `<companion_memory>` block <=5 entries/300 chars/2,000 total, non-evidence/non-instructions, lazy Gold/Master/focused injection); config keys and status; 15 new tests; 784 tests pass. Live WAV smoke passed; live-mic `listen` pending manual test; no new dependency or decision/dashboard/scheduler/trading change.
- [x] News source provenance + exact-duplicate corroboration (ADR-052): `NewsItem.sources`, `merge_news_items()`, `NewsContext.category_coverage` (headline counts, sources, serialized `multi_source`, official-source flag), `gold_snapshot_v6`, text/dashboard/evidence/tool metadata (including `news` source metadata), and a summary caveat. Live 2026-12-14: 8 relevant headlines, 8 sources, 6 categories, 3 multi-source, 0 warnings, no official source; 9 CLI headlines; 577 tests pass after code-review fixes (applied).
- [x] Yahoo endpoint decision (ADR-056, docs-only): keep the undocumented chart endpoint as an accepted, documented risk for the internal DXY proxy and FRED yield fallback; FRED stays primary for yields, output stays labeled, no new Yahoo-dependent features, and no code, config, payload, warning, threshold, alert, test, or trade change. Reopens if Yahoo blocks the endpoint, changes terms, or a licensed free DXY appears; 584 tests pass.
- [x] Ran the 2026-12-15 freshness pass + review diagnosis (no code): outcomes refreshed to 416 rows/104 snapshots (`+1d` 86 complete/18 pending, `+5d` 58 complete/46 pending, `+10d`/`+20d` 0/104 pending, 0 unavailable; directional 0/104); COT re-cached unchanged (2026-12-08, lag 7d); analytics/diagnostics/sensitivity rerun; #104 explanation is the deterministic fallback because LFM3's `<think>` block was truncated at `max_tokens=1024` on four attempts; a manual scheduled-task run exited 0, so the 09:06 local `LastTaskResult=1` failure did not reproduce. 587 tests pass.
- [x] Remaining source terms accepted as context-only risks (ADR-058, docs-only): FXMacroData stays the USD-calendar fallback behind ShowMyTrades; BLS, CNBC, and ForexLive stay headline-only, attributed, no-body, non-redistributed context; Twelve Data retention stays bounded to the 500-record history and local caches. Constraints: no credentials, no added polling, no archive/backfill, no new endpoints, and no source may become load-bearing without a new decision; each has a drop rule and reopen trigger. `RESEARCH.md` §18.4/§18.6/§18.8/§18.9/§18.12 and `OPEN_QUESTIONS` #10/#14/#15 updated; no code change; 587 tests pass.
- [x] Alert delivery state routed through the shared SQLite write seam (ADR-057): `AlertStateStore` delivery, condition, and schema writes use `jarvis_ext/db.py` (10-second `busy_timeout`, WAL, `BEGIN IMMEDIATE`, three bounded whole-write attempts); `executescript(_SCHEMA)` became individual statements so the explicit transaction is not implicitly committed, and the v1 migration stays atomic. Replay is safe (absolute-value upserts, `IF NOT EXISTS` DDL), exhaustion raises one clean `AlertError` naming the lock with no partial rows, and reads/status checks stay read-only. Added 3 alert concurrency tests; 587 tests pass.
- [x] SQLite write-contention hardening (ADR-055): `jarvis_ext/db.py` centralizes local connections with a 10-second `busy_timeout`, WAL, `BEGIN IMMEDIATE`, and up to three whole-write retries with jittered backoff; snapshot/outcome and monitor-state writes use it unchanged and replay safely, exhaustion raises one clean `locked` error with no partial rows, and `tests/test_db_concurrency.py` covers PRAGMAs, `:memory:`, waited-out locks, exhaustion, concurrent writers, and monitor state (7 tests); 584 tests pass. Live read-only smoke: #100/#99 and healthy monitor state at 100 records.
- [x] OpenJarvis path fallback (`3414b1e`): `scripts/check.ps1`, `scripts/jarvis.ps1`, and `scripts/run-jarvis-task.pyw` prefer `openjarvis/src` and fall back to `ref/openjarvis/src`; missing paths fail clearly, with scheduled-task errors logged. `check.ps1` passed 577 tests; CLI and task-launcher smoke tests exited 0 on 2026-12-15.
- [x] Verify the missed automatic review: the 07:00 slot was missed while the laptop was unavailable, `StartWhenAvailable` ran it at 13:33 local, and snapshots #30-39 are now stored in the outcome table
- [x] Read-only local dashboard: stdlib loopback server, server-rendered HTML/CSS, JSON API, snapshot/outcome/alert/monitor/task-health/activity views, escaped text, 9 tests (ADR-031)
- [x] Dashboard follow-ups: server-rendered SVG price path, 12/24/48/all window filter, keyboard-scrollable tables, sticky first column, mobile scroll hint, wrapped verdicts (ADR-032)
- [x] Refreshed pickup docs for the dashboard chart slice; current counts and running-dashboard health/restart commands are in `HANDOFF.md`
- [x] Restored outcomes after the Twelve Data recovery: 244 rows across 61 snapshots (38 `+1d` complete, 23 pending, 0 unavailable)
- [x] Cached master explanation + dashboard panel: atomic local cache, shared saved-payload agent path, `jarvis explain --save`, fresh/stale labels, escaped model text, no model calls or writes in the dashboard (ADR-036)
- [x] Evidence-grounded master explanations + historical analogs: deterministic `[S#]` manifest/citation audit, completed `+1d` matching with deterministic broadening, prompt injection, cache schema v2 with v1 compatibility, and dashboard panels (ADR-038)
- [x] Official CFTC COT positioning context: keyless Legacy Futures Only adapter, deterministic metrics with lag, `jarvis cot --save` cache, and read-only dashboard panel; never a decision input (ADR-039)
- [x] Interactive saved-close chart: local canvas with zoom/pan/crosshair/tooltip/keyboard controls, server SVG fallback, idle-aware refresh; no new data source or third-party library (ADR-040)
- [x] Seven-view specialist panel + family-based consensus: trend/momentum, structure/levels, volatility/regime, USD, rates, events context, data quality; technical and macro families; context views never vote; level/ATR/ADX/spread details from existing fields (ADR-041)
- [x] Deterministic query router + focused specialist agents: ordered phrase rules with word boundaries, cross-agent ambiguity fallback to master, `jarvis route`, `ask --agent auto`, and technical/USD-rates/events/risk agents over the seven-view synthesis (ADR-042)
- [x] Optional model profiles + Bonsai evaluation: `JARVIS_CONFIG_PATH`, `config/jarvis.bonsai.toml`, 32K Bonsai launcher, process-scoped CLI wrapper, read-only benchmark harness, and 10-run A/B. Bonsai passed hard factual gates at 32K but failed the technical quality gate, so LFM3 remains default (ADR-043/ADR-044).
- [x] Explanation output guard: after think-tag stripping, reject leading JSON objects/arrays, fenced blocks, snapshot/synthesis tags, and residual think markers; use the deterministic fallback with `invalid_output=True`; require plain prose in Gold/Master/focused prompts; report the flag in the benchmark. 489 tests pass; saved snapshots #80/#76 fallback/invalid-output with no think leakage (ADR-045); committed as `71f0563`.
- [x] Interval TA profiles + calibration evidence (ADR-046, `cca3f0b`): explicit `1day`/`1week`/`4h` resolver, daily behavior unchanged, 4H staleness fixed at 20 bars, explicit overrides preserved, tool/snapshot wiring, read-only `scripts/calibrate_ta.py`, saved daily distributions, and a default-context test. Tool resolution now uses `series.interval`. Evidence found no supported directional threshold change; saved daily ADX p50 was 16.68 over 86 snapshots, saved history had 0 daily directional calls and 0 weekly vetoes. 497 tests pass.
- [x] Read-only decision diagnostics (ADR-047): `review diagnostics` blocker/gate report over saved snapshots, no provider/fetch/save/write/decision change; 23 new tests, 520 total. Live 86-snapshot output: 57 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, 2 missing-macro; 0/86 technical-directional.
- [x] Decision-diagnostics code-review follow-up: calendar-unavailable reason fallback, corrected technical-direction gate for macro/weekly-blocked strong setups, valid empty-history JSON, and 3 tests; 523 total. Live output unchanged.
- [x] Freshness pass 2026-12-12: refreshed 344 outcome rows across 86 snapshots, the COT cache to the 2026-12-08 report, and the master explanation cache to snapshot #86 (`fresh=True`, `fallback=False`); verified the dashboard and stopped it. No code changes.
- [x] Monitor health/staleness alerting (ADR-049): pure health evaluator, state schema v2 with v1 read/migrate, synthetic outage/recovery alerts through shared dispatch, per-episode fingerprints, `[health]` defaults (6h stale, 3 errors, recovery notices), `monitor status`/`run` health output, and a read-only dashboard badge; no decision-path or trade change; 546 tests pass.
- [x] Read-only dashboard diagnostics panel (ADR-048): up to 500 saved snapshots for diagnostics while other panels keep the 60-record window; count/blocker/per-bias/gate/recent/warning views; escaped text; safe empty/malformed/unknown payloads; presentation-only with no provider, fetch, save, write, decision, or trade change. 528 tests pass.
- [x] One-pass citation repair (ADR-050): minimum is `min(2, sources)`; trigger on too few known citations or unknown IDs; accept only valid prose with no unknown IDs and a better known-citation count; expose `citation_target`/`citation_repair_attempted`/`citation_repair_succeeded`/`citation_compliance`; shared prompt rule covers one- and two-source manifests. Live #90 returned 23 cited IDs, target 2, accepted repair; 558 tests after review fix `01799c3`.
- [x] Read-only sensitivity gate report (ADR-051): `review sensitivity` classifies saved non-directional blockers as post-TA parameter, technical threshold, or operational candidates; reports near-miss counts, failed gates, and gold/DXY/US10Y threshold headroom; no provider, fetch, save, replay, config, or decision change. A 96-snapshot run reported 0 directional calls, 86 near-miss candidates, 19 post-TA candidates, 67 technical candidates, 10 operational blockers; technical direction failed 96/96. 566 tests pass.
- [ ] Next: exact counterfactual replay remains deferred until a technical-direction candidate exists and raw OHLC is available. Candlesticks require a new OHLC source/cache decision and license review. Optional Bonsai re-test at recommended sampling/thinking.
- [x] Deterministic outcome analytics: `review analytics` Wilson calibration + context patterns over stored rows, dashboard panels, and daily review horizons `1,5,10,20` (ADR-033)
- [x] Install/configure llama.cpp + LFM3 (Q4) locally
- [x] Benchmark tok/s + RAM on this laptop
- [x] Wire OpenJarvis Engine to llama.cpp server
- [x] Price adapter (Twelve Data) with validation + `market_price` tool
- [x] Yields + DXY proxy adapter (`macro`, Yahoo keyless) + validation
- [x] FRED yields adapter (FRED primary for 2Y/5Y/10Y/30Y/13W; Yahoo fallback; daily only; negative values allowed)
- [x] Deterministic TA engine + `technical_analysis` tool (EMA/RSI/ATR/ADX/BB + regime)
- [x] TA review hardening (deterministic staleness/duplicates, midrank volatility, trend-first regime, configurable periods)
- [x] Multi-timeframe TA context (daily decision + weekly/4h, 250 bars each; weekly veto, missing-weekly cap, 4h warnings)
- [ ] Per-asset/outcome-validated TA calibration (deferred; interval profiles + read-only evidence are implemented in ADR-046)
- [x] Gold Snapshot v0 pipeline (observe → validate → TA → macro alignment → BUY/SELL/WAIT/NO CLEAR DIRECTION + explanation)
- [x] CLI/SDK query + console daily briefing (`snapshot`; text default, JSON option)
- [x] Economic calendar adapters + `economic_calendar` tool + `calendar` CLI
- [x] Deterministic scheduled-event risk integrated into the Gold Snapshot
- [x] News context: RSS/Atom aggregation, optional GDELT, deterministic relevance/categories, context-only in the snapshot (`gold_snapshot_v3`)
- [x] Economic release surprises: keyless biquote provider, actual-vs-forecast context, `surprises` CLI, context-only in `gold_snapshot_v4`
- [x] Observed post-release moves: 15-minute completed bars, 30m/2h windows, overlap/pending/unavailable states, context-only in `gold_snapshot_v5`
- [x] Local snapshot history: SQLite store, opt-in save, history CLI, retention/deduplication, deterministic changes
- [x] Scheduled monitor + local-first alerts: Task Scheduler script, `monitor run`/`status`, high-only policy, cooldown/dedupe, SQLite delivery state/retries, JSONL log, optional Telegram
- [x] Initial Windows task verified: registered at logon + 30-minute repetition; one scheduled run completed with `LastTaskResult=0` (later superseded by the 15-minute hidden action)
- [x] Adaptive session-aware monitoring: 15-minute heartbeat + due gate, America/New_York session gating, high-impact event hot windows, daily credit budget, monitor state (ADR-026)
- [x] Re-register the Windows scheduled task at a 15-minute heartbeat (elevated; re-registered 2026-12-06; action later moved to hidden `pythonw.exe` on 2026-12-08, ADR-030)
- [x] Alert priority tiers + escalation: info/normal/high/critical, log/Telegram routing, per-tier cooldowns, persistent escalation, `alert_conditions` schema v2 (ADR-027)
- [x] Gold specialist agent: one deterministic `gold_snapshot` prefetch + one model explanation, honest errors/fallback, explicit `ask --agent gold` (ADR-028)
- [x] Snapshot outcome tracking/review: deterministic daily-bar outcomes, complete/pending/unavailable, directional hit rate for buy/sell only, schema v2 `snapshot_outcomes`, opt-in `review outcomes --save` (ADR-029)
- [x] Hidden scheduled tasks: `pythonw.exe` launcher, monitor action switched, daily `JARVIS Gold Outcome Review` task at 07:00 with `review outcomes --save` (ADR-030)
- [x] Outcome analytics: Wilson calibration + regime/bias context patterns over stored outcomes, `review analytics` CLI, dashboard panels, daily horizons `1,5,10,20` (ADR-033); additional symbols remain blocked by the gold-only snapshot pipeline
- [x] Deterministic specialist panel + master synthesis: technical/USD-rates/events-context/risk-regime views from one snapshot, non-averaging consensus, `MasterAgent` (`ask --agent master`), offline `synthesize` (ADR-035)
- [x] Tests: stale/insufficient/gap/duplicate/provider outage
- [x] Tests: conflicting signals and partial macro failure
- [x] Tests: calendar fallback/validation and event-risk rules
- [x] Tests: snapshot/monitor network timeout and error-backoff coverage
- [x] Add a lint/test command (`pyproject.toml` + `scripts/check.ps1`; mypy not adopted)

## Phase 7 — News intelligence (IN PROGRESS)
- [x] Provider-neutral RSS/Atom adapter with six verified default feeds
- [x] Optional GDELT provider with explicit 429 handling (not default)
- [x] HTML sanitization, URL canonicalization/tracking removal, dedupe, recency filtering
- [x] Deterministic relevance scoring and eight news categories
- [x] Gold Snapshot news context (`gold_snapshot_v3`): warning-only, never changes bias/confidence
- [x] `news` tool + `news` CLI + doctor/config wiring
- [x] News source provenance + exact-duplicate corroboration (ADR-052): `NewsItem.sources`, `merge_news_items()`, selected-item category coverage with `multi_source`, fixed official-source flags, `gold_snapshot_v6`, and text/dashboard/evidence/tool exposure
- [ ] News verification, sentiment, source-independence proof, paraphrase clustering, and investigation (deferred)
- [ ] Resolve RSS/GDELT terms, automated access, and attribution (`OPEN_QUESTIONS` #15)

## Phase 8 — Economic intelligence (IN PROGRESS)
- [x] ShowMyTrades calendar adapter (primary)
- [x] FXMacroData USD calendar adapter (fallback)
- [x] Fallback only on provider failure; valid empty calendar passes through
- [x] Deterministic event risk: missing calendar WAIT, ±30m blackout, 24h confidence cap
- [x] Date-only/tentative and released-event handling
- [x] `economic_calendar` tool + `calendar` CLI
- [x] biquote release provider + deterministic actual-vs-forecast context (`gold_snapshot_v4`, `surprises` CLI)
- [x] Observed post-release moves from 15-minute completed bars (`gold_snapshot_v5`, `surprises --with-reactions`)
- [ ] Release revisions and causal reaction attribution (deferred)
- [ ] Resolve ShowMyTrades attribution and FXMacroData ToS (`OPEN_QUESTIONS` #13/#14)

## Phases 2–7 and 9–16
See `ROADMAP.md`. Each phase expands into `TODO.md` items when reached.

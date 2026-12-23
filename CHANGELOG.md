# CHANGELOG

Append-only. Newest under "Unreleased".

## Unreleased

### 2026-12-23 - Refresh cached master explanation to snapshot #193 (operational)
- Refreshed `%USERPROFILE%\.openjarvis\master_explanation.json` to latest snapshot `#193` (`generated_at 2026-12-23T03:30:10+00:00`, `recorded_at 2026-12-23T03:47:57+00:00`) via `.\scripts\jarvis.ps1 explain --save --format json` using local LFM3 `lfm3` (reasoning off) started hidden from `scripts\start-llama-server.ps1` (`/health` 200) and stopped via `.\scripts\stop-llama-server.ps1` (no `llama-server` process or port `8080` listener left).
- Cache `version=2`, `model=lfm3`, `snapshot_id=193`, `payload_sha256` `5dd994837610fde8f605c4b593a6837092872ec950150ac1177ddf29467e681a` matching `#193`, `fallback=false`, `error=false`, no reasoning block, bias `wait`/`low`, `consensus=non_directional`, 26 sources, 22 cited/4 uncited (`S8`, `S14`, `S16`, `S18`), 0 unknown, `citation_count=41`, 2,457 chars, cache SHA-256 `9C110EDCC70B98087242B761FDE12F48F34A2452E09D5D22E0077D10A26675EE`; replaced stale `#192`.
- Post-check: latest snapshot still `#193`; history DB SHA-256 unchanged `9D50F2E034A9E942D55C040EE6EBBF3A044C29C5CC6BEEC29AF2DA701D750F1A`, `integrity_check=ok`, `foreign_key_check=[]`, 193 snapshots and 768 outcome rows/192 snapshots (computed `2026-12-23T03:00:09+00:00`); monitor health `ok` (session open, 2 runs/8 credits today, 692 remaining, consecutive errors 0, last attempt 09:15 local skipped for `interval`, next due 09:30 local); both scheduled tasks `State=Ready`, `LastTaskResult=0`, MissedRuns=0 (monitor last run 09:15:06 local/next 09:30:05 local; review last 08:30 local/next 2026-12-24 07:00 local).
- No code/config/data-source/scheduler/FRED/trading change; suite baseline remains **955 tests** (not rerun, docs-only change).

### 2026-12-23 - Complete read-only verification pass (operational, no code/config change)
- Ran read-only `review diagnostics --limit 500`, `review sensitivity --limit 500`, and `review analytics --limit 5000` over the 193 saved snapshots; no provider fetch, save, decision, or cache generation. History DB SHA-256 stayed `9D50F2E034A9E942D55C040EE6EBBF3A044C29C5CC6BEEC29AF2DA701D750F1A`; `PRAGMA integrity_check=ok`, `foreign_key_check=[]`; 193 snapshots (max `#193`), 768 outcome rows across 192 snapshots, 0 invalid/duplicate/orphan rows. The scheduled monitor saved `#193` during the pass (`generated_at 2026-12-23T03:30:10+00:00`, `recorded_at 2026-12-23T03:30:20+00:00`, payload `5dd99483...`, `wait`/`low`, `bearish_trend`, 0 missing, 1 warning, elevated event risk); outcomes remain `+1d` 175 complete/17 pending, `+5d` 140/52, `+10d` 86/106, `+20d` 0/192 pending (0 unavailable, computed `2026-12-23T03:00:09+00:00`).
- Diagnostics: biases `wait` 47 / `no_clear_direction` 146, all low confidence; blockers technical-neutral 146, macro-inverse conflict 22, macro-unconfirmed 12, event blackout 11, missing macro 2; `directional_call` 0/193 and `technical_directional` 12/193. Sensitivity: 0 directional / 193 non-directional; 180 near-miss candidates, 34 replayable (`technical_threshold` 146, `post_ta_parameter` 34, `operational` 13); blocking gates technical direction 181, macro inverse 22, event blackout 11, required macro 2. Analytics: 0 directional samples, hit rates null, warning `No completed directional (buy/sell) outcomes yet; hit rates are not meaningful.`; average/median returns `+1d` -0.34%/-0.51%, `+5d` -1.89%/-1.85%, `+10d` -3.49%/-3.31%, `+20d` null.
- Both scheduled tasks `State=Ready`, `LastTaskResult=0`, MissedRuns=0 (monitor last 09:00:06 local / next 09:15:05 local; review last 08:30:00 local / next 2026-12-24 07:00 local); monitor health `ok`, latest `#193`, 2 runs/8 credits today, consecutive errors 0, prior Twelve Data error stale from `2026-12-21T04:04:33+00:00`; no `llama-server` process and ports 8080/8775 closed. Cached intel reads only: gold state `ok` (CB reserves 30,877.45 t/2026-11/78 holders with IMF warnings, 6 cross-currency pairs `ok`, drivers DXY `yahoo_macro` ok 2026-12-23 and OIL `eia_macro` ok 2026-12-15, US10Y `fed_h15_macro` `insufficient_history` with 26 paired observations vs 31 required); fed state `ok` (observation 2026-12-21/prior 2026-12-18, target `400bps - 425bps`, EFFR `4.14%`, 4 windows, no warnings).
- Temporary dashboard smoke on loopback `127.0.0.1:8775` (process stopped): `/healthz` 200, `/` 200 (67,190 bytes, title `JARVIS Gold desk`), `/api/dashboard.json` 200 (590,244 bytes), `warnings=[]`, history count 193/latest `#193`, companion default-off, `fed_market_path`/`cb_reserves` present, 6 cross-currency/3 drivers, monitor health `ok`, 2 tasks; cached explanation `#192` now stale vs `#193` (`fresh=false`, `fallback=false`, `error=false`) and renders the `cached snapshot #192` warning badge; foreign `Host`/`Origin`, wrong-port `Origin`, and missing-header/foreign-Origin `POST /api/qa` returned 403, `GET /api/qa` 405. DB/cache/intel files unchanged by the pass; no explanation/cache write; suite baseline remains **955 tests** (not rerun, docs-only change).

### 2026-12-23 - Refresh cached master explanation (operational)
- Refreshed `%USERPROFILE%\.openjarvis\master_explanation.json` to latest snapshot `#192` (`generated_at 2026-12-23T02:51:33+00:00`, `recorded_at 2026-12-23T02:51:48+00:00`) via `.\scripts\jarvis.ps1 explain --save --format json` with local LFM3 `lfm3` (reasoning off) started hidden from `scripts\start-llama-server.ps1` and stopped via `.\scripts\stop-llama-server.ps1` (no `llama-server` process or port `8080` listener left).
- Cache `version=2`, `model=lfm3`, `snapshot_id=192`, `recorded_at=2026-12-23T03:22:43+00:00`, `payload_sha256` `e8ea6305...` matching `#192`, `fallback=false`, `error=false`, no ` thinking`, bias `wait`/`low`, `consensus=non_directional`, 26 sources, 5 cited (`S1`, `S2`, `S7`, `S11`, `S12`)/21 uncited, 0 unknown, `citation_count=5`, 1,699 chars; replaced stale `#182`.
- Post-check: monitor health `ok` (latest `#192`, 0 missing, 1 warning, 4/700 credits today, consecutive errors 0), both scheduled tasks `Ready`/`LastTaskResult=0`/MissedRuns=0, outcomes 768 rows across all 192 snapshots (`+1d` 175 complete/17 pending; `+5d` 140/52; `+10d` 86/106; `+20d` 0/192 pending; 0 unavailable; computed `2026-12-23T03:00:09+00:00`).
- No provider/data-source/config/dependency/scheduler/FRED/trading change; suite baseline remains **955 tests**.

### 2026-12-22 - Add cached context-only Fed market-path intelligence (ADR-080)
- Added `jarvis_ext/intel/fed/` (`types.py`, `mpt.py`, `effr.py`, `cache.py`, `service.py`, `format.py`) with validated types/provenance/states/constants, a keyless Atlanta Fed Market Probability Tracker streaming XLSX parser/provider (sheet `DATA`, bounded response), and a keyless NY Fed EFFR CSV parser/provider requiring `Effective Date`, `Rate Type`, `Rate (%)`, `Target Rate From (%)`, and `Target Rate To (%)` headers.
- Added `FedMarketService` and atomic cache `%LOCALAPPDATA%\JARVIS\intel\fed_market_path.json` (respects `JARVIS_INTEL_CACHE_DIR`/`[intel.fed] cache_dir`; repo paths rejected; excludes `missing`/`error`). Reports four nearest forward quarterly 3-month SOFR-implied windows (`p_cut`, `p_in_range`, `p_hike`), mean implied SOFR, quartiles/mode, and repricing deltas vs prior MPT observation; validates finite probabilities `0..100`, outcome sums within `0.25`, common target range, and four matching windows; states `ok`/`stale`/`missing`/`error` with staleness (>5 days default or EFFR/target mismatch) recomputed on read and no numeric values on missing/error.
- Added `IntelFedConfig` and synchronized `[intel.fed]` defaults to both config profiles (`enabled=true`, `timeout_seconds=30`, `max_response_bytes=20000000`, `stale_after_days=5`, optional `cache_dir`); added `jarvis intel fed [--refresh] [--save] [--format text|json]` (cache read default; `--save` requires `--refresh`) and read-only dashboard `fed_market_path` panel/loader/rendering with no fetch or write.
- MPT terms permit attributed personal/educational noncommercial use with no redistribution (uses CME data with permission); NY Fed attribution/disclaimer preserved; CME terms prohibit direct automated scraping/caching/AI, so no direct CME call, `cme-fedwatch`, single-meeting odds, FRED, Kalshi, or paid APIs. No agent/Q&A/llama integration, scheduler/alert change, decision-path change, dependency, dashboard fetch/write, or trading/execution change.
- Added `tests/test_intel_fed.py` (13 tests); `.\scripts\check.ps1` passes **955 tests** with ruff/compileall clean. Live `.\scripts\jarvis.ps1 intel fed --refresh --save` smoke on 2026-12-22 saved as-of `2026-12-22T15:01:27+00:00`, observation `2026-12-18`/prior `2026-12-17`, target `400bps - 425bps`, first forward window `2027-03-17` `p_cut=3.01`/`p_in_range=3.52`/`p_hike=93.47`, mean `460.95 bps`, quartiles `451.09`/`477.32`, mode `468.18`, with repricing deltas.
- Code-review hardening (commit `0bc5ef8`; feature `c8d0bcc`): EFFR requests now end at the latest MPT observation date (passed by `FedMarketService`), repricing is computed per matching prior window while unmatched windows remain null, `[intel.fed] enabled=false` suppresses dashboard cache loading, the cache state guard is simplified, and type-suppression comments are removed. Added partial-repricing coverage (13 tests total) and re-ran `.\scripts\check.ps1` (**955 passed**). Live smoke on 2026-12-23T02:59:31+00:00 saved state `ok`, observation `2026-12-21`/prior `2026-12-18`, target `400bps - 425bps`, EFFR `4.14%` (2026-12-21), first window `2027-03-17` `p_cut=2.45`/`p_in_range=3.35`/`p_hike=94.20`, mean `462.46 bps`, quartiles `453.42`/`477.89`, mode `469.93`, with repricing deltas. No boundary expansion.

### 2026-12-22 - Refresh cached master explanation (operational; no code/config change)
- After the 19:15 monitor cycle, started local LFM3 `lfm3` (reasoning off) via `scripts\start-llama-server.ps1`, waited for `/health` 200, and stopped it afterward; no `llama-server` process or port `8080` listener remained.
- `.\scripts\jarvis.ps1 explain --save --format json` exited 0 and saved `%USERPROFILE%\.openjarvis\master_explanation.json` for latest snapshot `#182` (`generated_at 2026-12-22T13:38:53+00:00`, `recorded_at 2026-12-22T13:50:03+00:00`), replacing stale `#169`.
- Verified cache `version=2`, `model=lfm3`, `payload_sha256` `aa6e053f...` matching `#182`, `fallback=false`, `error=false`, no ` thinking`, bias `wait`/`low`, 25 sources, 15 cited/10 uncited, 0 unknown citations, 34 citation markers, 2,916 chars, and `citation_compliance=ok` (no repair attempted). No provider/data source, config/scheduler/FRED, dependency, or trading change; suite baseline remains **942 tests**.

### 2026-12-22 - Live-smoke loopback snapshot Q&A (ADR-079 verification; no code/config change)
- Started local LFM3 `lfm3` via `scripts\start-llama-server.ps1` (reasoning off; `/health` 200, `/v1/models` exposed `lfm3`) and the dashboard on temporary loopback `127.0.0.1:8775`; both were stopped afterward and ports `8080`/`8775` plus the test Edge profile were verified closed.
- API smoke passed: `POST /api/qa` for "What is the current gold bias and why?" returned 200 from snapshot `#181` with `route=master`, `model=lfm3`, 24 sources, 4 cited/20 uncited, 0 unknown citations, `fallback=false`, `error=false`, `latency_ms=49968`, and a 1,772-char answer. `GET /api/qa` returned 405 with `Allow: POST`; missing/foreign `Origin`, foreign `Host`, and missing `X-JARVIS-Request` returned 403; wrong content type 415; malformed/extra-key/empty/long questions 400; oversized body 413; unknown POST path 404; every response carried no-store/security headers, CSP `connect-src 'self'`, and no CORS. After stopping llama-server, a valid question returned 503 (`The local explanation engine is unavailable. Start llama.cpp and retry.`) while dashboard JSON still returned 200.
- Headless Edge UI smoke (Node built-in WebSocket/CDP, temp profile, no dependency) passed: the Ask panel enabled, showed the 38/500 count and busy state, rendered the real answer for snapshot `#181` with badges (`route master`, `model lfm3`, `cited 14/24`, `sources 24`, `latency 18422 ms`, `uncited 10`), re-enabled controls, stayed unchanged for 65s (auto-refresh paused; load count stayed 1), and produced no console errors. A temp screenshot visually confirmed the rendered answer and badges.
- No question or answer text was found in `%USERPROFILE%\.openjarvis`, `master_explanation.json` was unchanged, and no files were added/removed. The scheduled `JARVIS Gold Monitor` ran at 12:15 local during the pass and saved snapshot `#181`; only its expected `snapshot_history.sqlite3`, `monitor_state.sqlite3`, and `twelve_data_rate_limit.sqlite3` files changed. No provider fetch, tool, companion memory, state write by Q&A, decision-path, config/scheduler, or trade change; suite baseline remains **942 tests**.

### 2026-12-22 - Add loopback-only local snapshot Q&A panel (ADR-079)
- Added `jarvis_ext/ui/qa.py` (`SnapshotQaService`, `QaAnswer`, typed errors, `QaService`): validates/redacts a <=500-char question, loads the latest saved snapshot from local history, builds the evidence manifest and best-effort analogs locally, routes deterministically to Master/Technical/UsdRates/Events/Risk agents, and calls loopback-only `LlamaCppEngine` (2s health, 120s generation, both closed in `finally`) with `tools=[]`, `include_memory=False`, and `max_tokens=512`. Answers are redacted, capped at 4,000 chars, citation-audited, and returned with snapshot/route/source/citation/fallback/latency metadata; a non-blocking single-flight lock returns busy and nothing is persisted.
- Added `include_memory` to `GoldAgent`/`MasterAgent` (default true) so Q&A can exclude companion memory without changing existing agent behavior.
- Added one guarded same-origin `POST /api/qa` (loopback Host, required same-origin Origin, exact `X-JARVIS-Request: qa`, strict JSON, no transfer/content encoding, single `Content-Length` <=4,096, only `question`; 400/403/413/415/429/503 mapping, GET 405, other POST 404, small unread-body drain on early errors, `connect-src 'self'`, no CORS/OPTIONS, redacted plain-text errors, generic POST exception log, no-store JSON). Added the Ask panel (textarea, Ctrl/Cmd+Enter, 300s abort timeout, DOM/textContent rendering, metadata/citation badges, auto-refresh paused while busy/draft/answer) and corrected dashboard copy.
- Added `tests/test_dashboard_qa.py` (70 tests) and a newline-preserving redaction test. `.\scripts\check.ps1` passes **942 tests** with ruff/compileall clean. No provider/data fetch, tools, companion memory, answer/question persistence, state/decision change, config/scheduler/FRED change, or trade; live model/API and headless-Edge browser smoke completed 2026-12-22 (see entry above).
- Code-review follow-up (`ad88918` feature commit plus `2faef79` hardening): construct the loopback-only llama.cpp engine through `EngineRegistry`, keep `QaAnswer.route`/`sources` typed and serialize in `to_dict()`, preserve single newlines in redacted answers, drain small bodies on POST 404 responses, share the agent memory-part helper, and add regression tests for POST 404 draining and newline-preserving redaction.

### 2026-12-21 - Refresh cached master explanation (operational, no code/config change)
- Started `scripts\start-llama-server.ps1` (LFM3 `lfm3`, `ctx=16384`, `ngl=99`, reasoning off) until `/health` returned 200, ran `.\scripts\jarvis.ps1 explain --save --format json`, and stopped llama-server (verified no `llama-server` process or health endpoint remained).
- Saved the explanation for latest snapshot `#169` (`2026-12-21T16:00:11+00:00`, recorded `2026-12-21T16:41:10+00:00`) to `C:\Users\rmjaw\.openjarvis\master_explanation.json`: `fallback=false`, `error=false`, no `<think>`, bias `no_clear_direction`/`low`, 24 sources, 14 cited, 0 unknown, 10 uncited, 23 citations, 1,786 chars, and `payload_sha256` matching `#169`. Replaced the stale `#150` cache; no provider fetch, code, config, model, scheduler, or trading change; `.\scripts\check.ps1` not rerun (baseline 871 tests).

### 2026-12-21 - Record ADR-078 closeout and refresh pickup docs (docs-only)
- Committed the shared Twelve Data rolling limiter (`0a4c6a4`), code-review hardening (`5071bcc`), and approved local reference-checkout ignore (`493efd1`); recorded the hashes in `HANDOFF.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, and ADR-078.
- Refreshed `ROADMAP.md` (Phase 4 status and queue item #51) for ADR-078 and the no-active-slice pickup state. No code/config/runtime-data change; `.\scripts\check.ps1` remains **871 passed** with ruff/compileall clean.

### 2026-12-21 - Add shared Twelve Data rolling rate limiter (ADR-078)
- Added `jarvis_ext/data/rate_limit.py` (`RateLimiter`, `SqliteRollingRateLimiter`, `RateLimitError`, `default_twelve_data_limiter()`): one cross-process SQLite rolling-window limiter at `%USERPROFILE%\.openjarvis\twelve_data_rate_limit.sqlite3` (`JARVIS_TWELVE_DATA_RATE_LIMIT_DB` override; repo-local/`:memory:` rejected), schema v1 table `rate_limit_events`, limit 8 credits per 60.5 seconds, atomic cost reservation through `jarvis_ext.db.run_write`, expired-event pruning, and waiting for capacity instead of failing fast.
- Wired `TwelveDataProvider` to reserve its credit cost before every HTTP request (including `health`), using a lazy shared default limiter; limiter failures fail closed as credential-safe `PriceError`, existing HTTP/429 behavior is unchanged, and there is no automatic 429 retry/cooldown. One API key only; no key pooling/rotation.
- Reused only the rolling-window pacing concept from Wickline's `public/js/twelvedata.js`; rejected `opentick-main` (simulated data) and Wickline's Node/Yahoo `GC=F` relay (not spot `XAU/USD`; Yahoo restricted by ADR-056). No reference code, dependency, process, calendar, or Yahoo feed added.
- Added `tests/test_rate_limit.py`, extended `tests/test_twelve_data.py`, and isolated the limiter DB in `tests/conftest.py`. Code-review follow-up moved repo-path validation into the limiter constructor, rejected `:memory:` overrides from both path helpers, rejected pre-existing unrelated SQLite files instead of adopting them, and wrapped any default-limiter construction/acquire failure as a credential-safe `PriceError`; added 4 tests. `.\scripts\check.ps1` passes **871 tests** with ruff/compileall clean. No live Twelve Data fetch, config change, scheduler change, FRED change, or trading/execution change.

### 2026-12-21 - Complete read-only verification pass (operational, no code/config change)
- `review diagnostics --limit 500` and `review sensitivity --limit 500` completed read-only over 167 snapshots; history DB SHA-256 was unchanged before/after. Diagnostics: `wait` 35, `no_clear_direction` 132, low confidence 167; blockers technical-neutral 132, macro-inverse conflict 22, event blackout 11, missing macro 2; technical direction confirmed 0/167 and directional calls 0/167. Sensitivity: 0 directional, 167 non-directional, 154 near-miss candidates (132 technical threshold, 22 post-TA parameter, 13 operational; 22 replayable from saved payload); failed gates technical direction 167, macro inverse 22, event blackout 11, required macro 2. No provider fetch, save, or decision change.
- Scheduled tasks both enabled: `JARVIS Gold Monitor` `State=Ready`, `LastTaskResult=0`, MissedRuns=0, last run 20:15 local, next 20:30; `JARVIS Gold Outcome Review` `State=Ready`, `LastTaskResult=0`, MissedRuns=0, next `2026-12-22 07:00` local; no leftover `pythonw`. Monitor health `ok`, session open, latest snapshot `#167` (`2026-12-21T14:45:14Z`, `no_clear_direction/low`, 0 missing/warnings), 17 runs/68 of 700 credits today, consecutive errors 0, next due `15:15:11Z`; the earlier 04:04Z Twelve Data error remains historical and recovered. Outcomes remain 628 rows across 157 snapshots until the next daily review covers `#158-167`.
- Gold intel cache check: CB reserves `ok` (2026-11, 30,867.19 t, 78 holders), all 6 cross-currency pairs `ok`, drivers `ok` (DXY `yahoo_macro` 2026-12-21, US10Y `treasury_macro` 2026-12-18, OIL `eia_macro` 2026-12-15); no FRED/SPX tokens in dashboard HTML/JSON.
- Dashboard smoke on temporary loopback port 8775 (spawned process stopped): `/healthz` 200 `{"status":"ok"}`, `/` 200 (63,315 bytes), `/api/dashboard.json` 200 (510,679 bytes); expected panels present and `warnings=[]`; companion default-off with no DBs; forecast scorecard empty because no directional calls; convergence context valid (2 upward/3 downward/8 neutral, 6 conflicts, 0 missing); COT 2026-12-14 lag 4d; foreign `Host` and `Origin` returned 403. Cached master explanation is snapshot `#150` (`fresh=false`, `fallback=false`, 25 sources) and renders with the stale warning badge versus latest `#167`; no explanation generation or cache write was performed.
- No code, config, DB, cache, alert, or scheduled-task change. Optional next work remains a new approved slice or Telegram live delivery (credentials required); cached explanation refresh remains a separate write/model step.

### 2026-12-21 - Refresh ROADMAP through ADR-077 (docs-only)
- Updated `ROADMAP.md`: Phase 14 and Phase 16 are now `IN PROGRESS` with implemented vs PLANNED companion/voice detail; refreshed Phase 4/5/13/15 status; replaced stale queue #42–#43; appended completed entries #44–#49 for ADR-060–077 and post-FRED verification, and current stop point #50. No code/config/dependency change.

### 2026-12-21 - Add default-off local companion transcript persistence (ADR-077)
- Added `jarvis_ext/companion/transcripts.py` (`TranscriptEntry`, `CompanionTranscriptService`) with SQLite schema v1 (`transcripts`, `transcript_events`) at `%LOCALAPPDATA%\JARVIS\companion-transcripts.sqlite3` (`JARVIS_COMPANION_TRANSCRIPT_DB` / `[companion] transcript_db_path`), repo-path/`:memory:`/approvals-DB/memory-DB collision guards, and `enabled + transcripts` gating. Reads and no-op delete/clear never create the database.
- Added `[companion] transcripts = false` and `transcript_db_path = ""` to both config profiles. Redacted storage caps user text at 4,000 chars, assistant text at 8,000, agent at 64, and route at 240; rolling retention keeps the newest 500 transcripts. Metadata-only audit events never store transcript content, route, or queries.
- Wired `jarvis companion converse` to persist only completed, non-empty turns after an answer is produced; service preflight runs before microphone capture and post-answer save failures warn to stderr with redaction while preserving the answer. Existing converse output is unchanged, and `listen`/`transcribe` still persist nothing.
- Added `jarvis companion transcript list|search|delete|clear` with text/JSON output and `clear --yes`; extended `CompanionStatus` and the read-only dashboard Companion panel with `transcripts`, transcript DB presence, and gated `transcript_count` (counts only, no content/actions).
- Added `tests/test_companion_transcripts.py` and extended converse/dashboard coverage (including code-review hardening tests), and isolated the transcript DB in `tests/conftest.py`. Code-review follow-up hardened schema validation so existing empty/unrelated databases are not adopted and no-op delete/clear never mutates them, added pre-listen `validate()`, made `transcript_database_present` reflect an existing DB even when transcripts are disabled, and enforced raw/normalized query length limits; removed unused constructor seam/exports. `.\scripts\check.ps1` passes **850 tests** with ruff/compileall clean. No new dependency, network call, executor, scheduler, decision-path, alert-policy, FRED, or trading change; no live microphone smoke rerun for this slice.

### 2026-12-21 - Verify post-FRED live snapshot, drivers, and refreshed outcomes (operational)
- Verified `JARVIS Gold Monitor` healthy (`State=Ready`, `LastTaskResult=0`, MissedRuns=0) with live snapshots through `#157` (`2026-12-21T08:15Z`; 0 missing/warnings); macro payloads show DXY `yahoo_macro` and yields `fed_h15_macro`/`treasury_macro`, with no FRED/SPX tokens.
- Manually triggered `JARVIS Gold Outcome Review` at 14:21 local (08:51Z, `LastTaskResult=0`): outcomes refreshed to **628 rows across 157 snapshots** (`+1d` 150 complete/7 pending, `+5d` 105/52, `+10d` 76/81, `+20d` 0/157 pending, 0 unavailable); `drivers.json` refreshed `2026-12-21T08:51:23+00:00` (DXY `yahoo_macro` 2026-12-21, US10Y `treasury_macro` 2026-12-18, OIL `eia_macro` 2026-12-15, all `ok`); both tasks remain `State=Ready`, MissedRuns=0, no leftover `pythonw`. No code/config change.

### 2026-12-21 - Gemma-4-E2B IQ3 trial rejected; retain LFM3 default (ADR-076)
- Ran read-only `scripts/bench_explanations.py` on saved snapshots `#156`, `#151`, and `#150` for `master` + `technical` (6 runs each), comparing default LFM3 with Gemma-4-E2B IQ3 (`ctx=16384`, alias `lfm3`). Gemma loaded in 10.7 s and used 1710 MiB of 2048 MiB VRAM, but fell back on 3/6 runs from context overflow (`16,663`, `18,895`, and `18,433` tokens) and failed one citation repair at 16,438 tokens; its 3 successful runs averaged 41.9 s and 2/3 were citation-compliant. LFM3 completed 6/6 non-fallback (avg 79.4 s, citations compliant 5/6).
- Decision: keep LFM3 as the default explanation model and stop the Gemma-4-E2B track; no `config/*.toml`, code, or dependency changes. Evidence: `%TEMP%\opencode\gemma_trial_lfm3.json` and `%TEMP%\opencode\gemma_trial_gemma_e2b_iq3_ctx16384.json`; 831 tests remain passing.

### 2026-12-21 - Add opt-in local Kokoro TTS behind LocalVoice (ADR-075)
- Extended `LocalVoice.speak()` with an internal TTS-engine seam: `[companion] tts_engine = "sapi"` remains the default, and `"kokoro"` opts into local Kokoro-82M synthesis with `tts_model_path`; both config profiles stay default-disabled and SAPI behavior is unchanged.
- Added lazy/strict local-only Kokoro loading and validation (`config.json`, `kokoro-v1_0.pth`, `voices/<voice>.pt`), cached CPU `KPipeline` reuse, chunk concatenation to mono 24 kHz PCM16 WAV in memory, `winsound` playback, redacted `VoiceError` failures, and env overrides `JARVIS_COMPANION_TTS_ENGINE`/`JARVIS_COMPANION_TTS_MODEL_PATH` (existing voice override applies; `tts_rate` remains SAPI-only). No new repository dependency; no online/Edge/Telegram TTS, downloads, executor, scheduler, decision-path, or trading change.
- Added `tests/test_companion_voice_kokoro.py` (7 tests) and updated CLI help; `.\scripts\check.ps1` passes **831 tests** with ruff/compileall clean. Live temp-config smoke passed for Kokoro and SAPI env override; temp config removed. The separate Gemma-4-E2B trial was run and rejected the same day (ADR-076).

### 2026-12-20 - Refresh living docs for new-session pickup (docs-only)
- Reworked `HANDOFF.md`, `PROGRESS.md`, `TODO.md`, and `TASKS.md` so the current post-FRED state and the next operational verification checklist are at the top; dated history is retained with superseded markers.
- Updated `AGENTS.md` (EIA User-Agent requirement, CLI wrapper/`PYTHONPATH` note), `OPEN_QUESTIONS.md` #7 (removed FRED reference), `RESEARCH.md` §24 and `DECISIONS.md` ADR-074 (historical/current labels), and `ROADMAP.md` (operational next item). No code/runtime changes; `.\scripts\check.ps1` passes 824 tests.

### 2026-12-20 - EIA live OIL smoke passed, drivers rebuilt, scheduled tasks re-enabled (operational; `6fee01f`)
- Root-caused the EIA edge 403: Akamai rejected browser/bare User-Agents (`JARVIS/0.1 (local research)` and a browser UA returned HTTP 403 HTML `Access Denied`), while a descriptive UA with a project contact URL (`JARVIS/0.1 (+https://github.com/musafer-77/jarvis-ai)`) returned 200 JSON. Updated `jarvis_ext/data/eia.py`, added a regression test in `tests/test_eia.py`, and fixed a time-sensitive `tests/test_intel_p1b.py` CLI test by injecting a fixed clock; committed as `6fee01f`.
- Live `OIL` smoke passed: `eia_macro`, price 77.73, as of 2026-12-15 (`PET.RWTC.D`), EIA attribution. Rebuilt `%LOCALAPPDATA%\JARVIS\intel\drivers.json` via `.\scripts\jarvis.ps1 intel gold --refresh --save` (`saved_at 2026-12-20T10:16:38+00:00`): DXY `yahoo_macro` ok 2026-12-18, US10Y `treasury_macro` ok 2026-12-18, OIL `eia_macro` ok 2026-12-15; no FRED/SPX tokens and no key leak.
- Enabled both scheduled tasks elevated and triggered them manually: `LastTaskResult=0`, `State=Ready`, MissedRuns=0, no leftover `pythonw`. Monitor ran `market_closed` (Sunday) with no new snapshot and healthy closed age; daily-review refreshed intel caches. Next runs: monitor 16:00 local 2026-12-20; review 07:00 local 2026-12-21. Snapshots remain 150 / outcomes 600; runtime key/FRED-token scans clean.
- `.\scripts\check.ps1` passes **824 tests** (ruff/compileall clean). Living docs updated (HANDOFF, PROGRESS, TODO, TASKS, AGENTS, OPEN_QUESTIONS #28, RESEARCH §24, DECISIONS ADR-074).

### 2026-12-20 - EIA live OIL smoke blocked by EIA edge 403 (operational attempt; docs-only; superseded)
- Prerequisites verified: `EIA_API_KEY` set in Process and User environments (non-empty, 40 alphanumeric chars; value never printed) and shell elevated.
- `EiaMacroProvider().quote("OIL")` failed with HTTP 403 Akamai HTML `Access Denied`; direct probes with the configured key (route, `/v2/`, browser UA, query param, and `X-Api-Key` header) also returned 403 HTML, while no-key/fake-key probes returned JSON `API_KEY_MISSING`/`API_KEY_INVALID`. This points to the configured key being rejected/blocked at EIA's edge.
- No runtime change; `drivers.json` remains absent; both tasks remain `Disabled`; 823-test baseline unchanged. Next: user verifies/regenerates the EIA Open Data API key, updates User env, restarts opencode; then re-run the smoke and continue the `HANDOFF.md` next-session plan.

### 2026-12-19 - Plan next-session EIA smoke, driver rebuild, and task enable (docs-only)
- Recorded the next-session plan in `HANDOFF.md` and aligned `PROGRESS.md`, `TODO.md`, `TASKS.md`, `AGENTS.md`, `OPEN_QUESTIONS.md` #28, `RESEARCH.md` §24, and `DECISIONS.md` ADR-074.
- State at session end: `EIA_API_KEY` absent from Process/User/Machine environments; shell non-elevated; `drivers.json` absent; both tasks `Disabled`. Re-enable was approved 2026-12-19 but remains gated on live `OIL` smoke, `intel gold --refresh --save`, and an elevated `Enable-ScheduledTask`.
- No code/runtime change; baseline 823 tests pass with ruff/compileall clean.

### 2026-12-19 - Purge FRED-derived artifacts in place with approval (ADR-074 follow-up)
- Added `scripts/purge_fred.py` (dry-run default, `--apply`, optional `--history`/`--log`; single SQLite transaction with hash-collision guards and atomic log replacement) and `tests/test_purge_fred.py` (8 tests); `scripts/check.ps1` now compiles and lints the script.
- Applied with explicit approval: all 150 snapshot payloads scrubbed (300 FRED macro entries, 150 sources, 300 evidence entries, 618 strings removed), payload SHA-256 recomputed and 600 outcome hashes updated in `snapshot_history.sqlite3`, followed by `VACUUM` and WAL truncate; `scheduled-tasks.log` scrubbed (729 FRED/derived lines dropped, 120 tokens removed); deleted old `intel/drivers.json` and `master_explanation.json`; regenerated the #150 explanation with llama-server (`fallback=False`, 25 sources, 0 unknown citations, 33 citations) and stopped it. Byte/SQL scans of `%USERPROFILE%\.openjarvis` and `%LOCALAPPDATA%\JARVIS` found no FRED/US2Y/US10Y tokens. Historical probe values scrubbed from living docs; no git-history rewrite.
- `.\scripts\check.ps1` passes 823 tests (ruff/compileall clean). Remaining: set `EIA_API_KEY`, live `OIL` smoke, regenerate `drivers.json` via `jarvis intel gold --refresh --save`; both scheduled tasks stay disabled pending explicit re-enable approval.

### 2026-12-19 - Replace FRED with official Fed H.15, Treasury, and EIA providers (ADR-074)
- Implementation commit: `6b8b9b9` (`feat(data): replace FRED with official H.15, Treasury, and EIA providers`). Verification: 815 tests pass, ruff/compileall clean; EIA live smoke, artifact cleanup, and task re-enable remain pending.
- Added `FedH15MacroProvider` (keyless public-domain H.15 XML zip, all five yields, T+1 in-memory runtime cache), `TreasuryMacroProvider` (keyless public-domain daily CSV fallback, T+0 par yields and 13-week bank-discount bill rate), `EiaMacroProvider` (official API v2 `PET.RWTC.D`, environment-only `EIA_API_KEY`, credential-safe errors), and updated `get_macro_provider()` composition: DXY to Yahoo `DX-Y.NYB`, yields to H.15→Treasury fallback, OIL to EIA, SPX dropped as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`.
- Deleted `jarvis_ext/data/fred.py` and `tests/test_fred.py`; removed stale FRED constants/mappings, added source-specific license notes, updated driver source URLs/attribution and macro tool descriptions. No new dependencies and no secrets in config/logs.
- Updated provider/routing/driver tests, including DXY-only Yahoo handling and source-URL metadata preference. Fixed a time-sensitive dashboard companion expiry failure by forwarding dashboard `now` into `CompanionService`. `.\scripts\check.ps1` passes 815 tests with ruff/compileall clean.
- Read-only live smoke verified H.15 `US10Y`/`US13W` (7 bars, 2026-12-17), Treasury `US10Y`/`US13W` (8 bars, 2026-12-18), Yahoo `DXY` (5 bars), and the safe missing-key EIA error. No raw values persisted.
- Remaining: set `EIA_API_KEY` for live `OIL` smoke; exact-path/impact confirmation before cleanup of FRED-derived artifacts (150 snapshots/600 outcomes, 4 drivers with 3 FRED + SPX, 4 FRED-derived explanation sources among 29, 360 log matches, docs historical values); no history rewrite; both scheduled tasks remain disabled pending explicit re-enable approval. Docs: ADR-074, `RESEARCH.md` §24, `OPEN_QUESTIONS.md` #28, `ARCHITECTURE.md`, `PROGRESS.md`, `HANDOFF.md`, `TODO.md`, `TASKS.md`.

### 2026-12-19 - Pause FRED-producing tasks and research replacement sources (docs-only)
- Disabled `JARVIS Gold Monitor` and `JARVIS Gold Outcome Review` elevated on 2026-12-19 and verified both `Disabled`; the monitor last ran at 12:15 local before the disable and no active `pythonw` process remained. Tasks stay disabled pending a compliant replacement; no FRED refresh, provider switch, cache cleanup, or account registration was done.
- Completed source research (`RESEARCH.md` §24, `OPEN_QUESTIONS.md` #28, ADR-073): Fed H.15 release XML zip is keyless, public domain, and carries all five yield series (T+1, overwritten each release); Treasury daily CSV is keyless/public-domain T+0 fallback; EIA API v2 `PET.RWTC.D` is official WTI but needs a free user-registered key (keyless bulk downloads returned 403 here); no genuinely free terms-compliant S&P 500 source supports the driver's caching/derived/LLM pattern, so `SPX` should be dropped as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`. No raw rate/oil observations added; `.\scripts\check.ps1` passes 795 tests. Docs: `DECISIONS.md` ADR-073, `RESEARCH.md` §24, `OPEN_QUESTIONS.md` #28, `PROGRESS.md`, `HANDOFF.md`, `TODO.md`, `TASKS.md`.

### 2026-12-19 - FRED terms compliance and persistence audit (docs-only)
- Completed the `OPEN_QUESTIONS.md` #28 review. `RESEARCH FINDING` (not legal advice; direct page retrieval timed out, verified via indexed official-page results): current official FRED Terms of Use prohibit storing/caching/archiving FRED content and using FRED Services/Content for AI/ML development or training; `SP500` also has an express S&P Dow Jones Indices copyright/reproduction restriction. Audit found FRED-derived persistence in 150/150 snapshots (300 FRED macro records), `intel/drivers.json` (3 drivers), `master_explanation.json` (sources/content and local LLM use), `scheduled-tasks.log`, repo docs, `tests/test_intel_p1b.py`, and git history; alert state/log, monitor state, and the absent forecast DB had no current FRED values.
- Recommended replacing FRED yields with official Treasury/Federal Reserve Board H.15 sources, WTI with EIA, and dropping `SP500` or adopting a genuinely free source if terms permit (otherwise `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`), then cleaning persisted artifacts/fixtures per user decision. No provider, cache, scheduler, runtime, test, or config change and no new FRED observations added to docs; next daily review remains `2026-12-20 07:00` local. `.\scripts\check.ps1` passed 795 tests. Docs: `RESEARCH.md` §23, `OPEN_QUESTIONS.md` #28, `PROGRESS.md`, `HANDOFF.md`, `TODO.md`, `TASKS.md`.

### 2026-12-19 - FRED 403 investigation (docs-only)
- Investigated the FRED `fredgraph.csv` HTTP 403: initial probes returned 403 from `AkamaiGHost` (no `Retry-After`) for `DGS10`, `DCOILWTICO`, `SP500`, `DGS2`, and `DTWEXBGS`; minutes later the same requests returned 200 from `Apache` and `FredMacroProvider` returned `US10Y`, `OIL`, and `SPX` (no cache or code changes). Classified as a transient Akamai edge block; `OPEN_QUESTIONS.md` #27 resolved.
- Re-verified FRED's official Terms of Use: they prohibit storing/caching/archiving FRED content and using FRED Services/Content in connection with ML/AI development or training. Added `OPEN_QUESTIONS.md` #28 and a TODO review item; existing `drivers.json`/FRED-derived persistence must be reviewed before any further FRED caching or refresh.

### 2026-12-19 - Freshness pass (outcomes, COT, explanation, dashboard, tasks)
- Refreshed outcomes with `review outcomes --limit 500 --horizons 1,5,10,20 --save`: 600 rows across 150 snapshots (`+1d` 140 complete/10 pending; `+5d` 86/64; `+10d` 38/112; `+20d` 0/150 pending; 0 unavailable; 0 directional). The scheduled daily review ran at 09:01 local and also saved 600 rows (`LastTaskResult=0`).
- Refreshed COT to the 2026-12-14 report (lag 4d, fetched `2026-12-18T16:30:58Z`): OI 364,820, non-commercial net +167,713 (+45.97% OI), weekly net +7,453.
- Started llama-server (`/health` 200), saved the master explanation for #150 (`fallback=False`, 21 cited IDs, 0 unknown; recorded `2026-12-19T03:30:39Z`, payload hash matches), then stopped it.
- Verified scheduled tasks (`JARVIS Gold Monitor` and `JARVIS Gold Outcome Review` both `LastTaskResult=0`; monitor next 09:15, review next `2026-12-20 07:00` local, missed runs 0) and the dashboard (`/healthz` 200, `/api/dashboard.json` 200 with 150 snapshots, root 200 with Companion/Diagnostics/Evidence/Calibration/Convergence/Forecast panels), then stopped it.
- Freshness caveat: FRED CSV returned HTTP 403 for `DCOILWTICO`, `SP500`, and `DGS10`; `US10Y` fell back to Yahoo, but OIL/SPX have no Yahoo proxy, so `drivers.json` kept its last valid 2026-12-18 cache and `intel gold --refresh --save` declined to overwrite it. Diagnostics over 150 snapshots: 118 technical-neutral, 19 macro-inverse-conflict, 11 event-blackout, 2 missing-macro; 0 directional. No runtime code/config changes.
- Test fix: pinned the two monitor CLI run/status tests in `tests/test_monitor.py` to a fixed open-market moment (`2026-12-04T12:00:00Z`) so they no longer fail on weekends or closed sessions; `.\scripts\check.ps1` passes 795 tests with ruff and compileall clean.

### 2026-12-18 - Fix Unicode console output and verify live-microphone companion smoke (ADR-072)
- Added `_configure_console()` at CLI startup to reconfigure stdout/stderr to UTF-8 with replacement errors; prevents `UnicodeEncodeError` when model answers or transcripts contain characters outside legacy Windows code pages. Added a regression test; full suite passes at 795. Manual live-microphone smoke verified `companion listen` text/JSON, `companion converse` default/auto and `--agent gold --json`, redacted no-speech failure, and default-off disabled gate exit 1; recognition accuracy varied with microphone/recognizer quality and nothing was persisted. Docs updated: ADR-072, `RESEARCH.md` §22, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.

### 2026-12-18 - Code-review follow-up for companion dashboard and converse
- Restored `jarvis ask` auto-route stderr output before client construction by having `_ask_local` emit the route immediately unless `converse` suppresses it for JSON. Guarded `CompanionService.status()` memory DB presence behind `enabled + memory`, broadened dashboard companion loader degradation to any exception with a redacted warning, and rendered DB presence as present/absent warning badges in the Companion panel. Extended `tests/test_companion_dashboard.py` for DB badges and unexpected loader errors; full suite still passes.

### 2026-12-18 - Add single-turn companion voice converse (ADR-071)
- Extracted shared `_ask_local` ask/routing helper and added `jarvis companion converse` (`--agent`, `--tools`, `--max-tokens`, `--format text|json`, `--json`): listens once through the existing `enabled + stt` gate, auto-routes by default (explicit agent wins), reuses snapshot-agent `gold_snapshot` defaults, prints `transcript:`/`route:` to stderr and the answer to stdout, emits `{transcript, agent, route, answer}` in JSON, redacts errors and exits 1, and sends no TTS or persists nothing. Tests added in `tests/test_companion_converse.py` (4); full suite passes. Live-mic `converse` smoke remains manual. No TTS, wake word, transcript persistence, memory write, executor, scheduler, decision-path, trading, or dependency change. Docs: ADR-071, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.

### 2026-12-18 - Add read-only companion status panel to dashboard (ADR-070)
- Extended `CompanionStatus` with `memory_database_present` and `memory_count` (null when memory is disabled), added read-only `count` operations with no DB creation, and updated `jarvis companion status` text/JSON. Added a read-only Dashboard `Companion` panel and `companion` JSON field showing flags, database presence, approval counts, remembered-permission/allowlist counts, and memory count only; no memory contents, approval summaries, forms, links, or actions. Loader errors are redacted into warnings and degrade the panel without failing the dashboard; default-disabled dashboard loading creates no databases. Tests added in `tests/test_companion_memory.py` and `tests/test_companion_dashboard.py`; full suite passes. No dashboard route/mutation, companion content rendering, scheduler, decision-path, trading, or dependency change. Docs: ADR-070, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.

### 2026-12-18 - Add offline SAPI speech-to-text and companion-memory prompt context (ADR-069)
- Added `jarvis_ext/companion/stt.py` (`LocalSpeechToText`, `SpeechToTextError`): default-off `enabled + stt` offline Windows SAPI speech-to-text through a fixed PowerShell `System.Speech` script (hidden, no profile, env WAV/mode/language, installed-culture validation, `.wav` existence/type/size <=20 MB checks, dictation loop through EOF, 30s default/max 120s timeout, redacted 4,000-char transcript cap). No audio or transcript is persisted and no new dependency or online service is used. Added `jarvis companion transcribe <wav>` and `jarvis companion listen` with text/JSON output.
- Added `jarvis_ext/companion/context.py` (`memory_context_for`): config-gated (`enabled + memory + memory_context`) bounded `<companion_memory>` prompt block (max 5 entries, 300 chars each, 2,000 total), normalized query <=8 tokens, explicit-memory OR search via new newest-first `search_any`, redacted and labeled context-only/non-evidence/non-instructions/not citable. Injected lazily through `_memory_block()` in `GoldAgent`/`MasterAgent` (focused agents inherit) and never enters evidence, citations, decision path, snapshots, alerts, or monitor state. Config adds `stt`, `stt_language`, `stt_timeout_seconds`, `memory_context` to both profiles and status.
- Added `tests/test_companion_stt.py` (7) and `tests/test_companion_context.py` (8) and extended `tests/test_companion_memory.py`; live `companion transcribe` smoke returned `Hello Jarvis what is the gold bias`. Live-mic `listen` remains unverified headlessly. 784 tests pass with ruff/compileall/`scripts\check.ps1` clean. Docs: ADR-069, `RESEARCH.md` §22, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.

### 2026-12-18 - Re-register daily review scheduled task
- Re-registered `JARVIS Gold Outcome Review` from an elevated PowerShell with `scripts\install-review-task.ps1`. The installed action now runs `pythonw.exe "...\scripts\run-jarvis-task.pyw" daily-review` daily at 07:00 local, hidden, with `StartWhenAvailable`, `IgnoreNew`, battery-allowed, and Interactive/Limited principal; no code, config, monitor-credit, alert-policy, decision-path, or trade change.
- Immediate verification run exited `0`: log header `2026-12-18T14:38:45.606065+00:00 daily-review`; `review outcomes --limit 500 --horizons 1,5,10,20 --save` saved 568 outcome rows across 142 snapshots; `intel gold --refresh --save` refreshed central-bank, cross-currency, and driver caches. `NextRunTime` is 2026-12-19 07:00 local and missed runs = 0. No production code or config change.
- Stabilized the time-dependent companion CLI test (`90098a2`): pinned the CLI default companion clock to the test `FakeClock` so pending approvals do not expire against wall-clock time; full `scripts\check.ps1` passes 769 tests with ruff/compileall clean.

### 2026-12-17 - Add default-off local companion memory for explicit facts and preferences (ADR-068)
- Added `jarvis_ext/companion/memory.py` (`CompanionMemoryService`, `MemoryEntry`): separate SQLite schema v1 (`memories`, `memory_events`) for explicit `fact`/`preference` entries in fixed namespace `companion`, gated by `enabled + memory`, with absent-DB reads/no-op deletes/clear never creating files. Content is redacted before storage and bounded to 1,000 chars, 8 tags x 32 chars, 500 entries, and case-insensitive per-kind duplicates rejected.
- Added deterministic newest-first whitespace-token AND substring search over folded content and tags (query <=200 chars, <=8 distinct terms; list default 50/max 100; search default 10/max 50), metadata-only append-only audit (`memory_added` kind/tag_count, `memory_deleted`, `memory_cleared` count; never content/tags/queries), schema-version checks, repo-path/`:memory:` rejection, same-path approvals-DB collision refusal, and default `%LOCALAPPDATA%\JARVIS\companion-memory.sqlite3` with `JARVIS_COMPANION_MEMORY_DB`/`[companion] memory_db_path` override.
- Added `jarvis companion memory add|list|search|delete|clear` with text/JSON output, `--kind`, `--tag`, limits, `--json`/`--format`, redacted errors, and `clear --yes`; added status `memory`, shared `companion/errors.py`/`paths.py`, and default-off `memory=false`/`memory_db_path=""` in both config profiles.
- Added `tests/test_companion_memory.py` (9 tests) and `JARVIS_COMPANION_MEMORY_DB` isolation in `tests/conftest.py`; 769 tests pass with ruff/compileall/`scripts\check.ps1` clean. No automatic extraction, agent/`ask` injection, model prompt, dashboard action/route, network, scheduler, trading/history data, executor, dependency, `gold_snapshot_v6`, decision-path, monitor, alert-policy, or approvals-DB change. The local SQLite file is not encrypted; access relies on OS file permissions. Docs: ADR-068, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.
- Code-review follow-up: refused a memory DB path resolving to the approvals DB before any store access, preserved arbitrary tag characters/case (folding only for search and case-insensitive tag dedupe), stored redacted content without additional NFKC rewriting, and added regression assertions for collision/tag/content behavior. 769 tests pass with ruff/compileall/`scripts\check.ps1` clean.

### 2026-12-17 - Add default-off companion approvals and local Windows TTS (ADR-067)
- Added `jarvis_ext/companion/`: `CompanionPolicy` with four tiers (`trivial`/`low`/`medium`/`high`), enabled+allowlist gating, remembered allow/deny permissions, high-always-asks, and no executor; `ApprovalStore` SQLite schema v1 with action/permission/event tables, `pending`/`approved`/`denied`/`expired`/`executed` statuses, lazy 24h expiry for pending/approved actions, `CompanionService.claim` revalidation before the internal atomic single-use store claim, recursive redaction, bounded payload/summary/event sizes, repo-path and `:memory:` rejection, read-only-safe loads, and default `%LOCALAPPDATA%\JARVIS\companion.sqlite3` plus `JARVIS_COMPANION_DB`/`[companion] db_path` override. No action can be executed by this module.
- Added `LocalVoice`: opt-in Windows SAPI TTS through a fixed PowerShell `System.Speech` script with hidden window, UTF-8 stdin, validated voice/rate env overrides (`JARVIS_COMPANION_TTS_VOICE`/`JARVIS_COMPANION_TTS_RATE`), 2,000-character redacted cap, and 30s timeout; requires both `enabled` and `voice`, adds no dependency, and never uses online TTS.
- Added `jarvis companion status|pending|approve|deny|permissions|revoke|speak` with text/JSON output and redacted errors; default-disabled `[companion]`/`[companion.allowlist]` keys in `config/jarvis.toml` and `config/jarvis.bonsai.toml` (`tts_rate` bounded `-10..10`).
- Added `tests/test_companion.py` (17 tests) and companion-DB test isolation in `tests/conftest.py`; 760 tests pass with ruff/compileall/`scripts\check.ps1` clean. No change to `gold_snapshot_v6`, decision path, monitor, alert policy, monitor credits, dashboard routes, scheduled tasks, dependencies, STT, online/Telegram voice, PC/browser/file mutation, or trading. Docs: ADR-067, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, `HANDOFF.md`.
- Code-review follow-up: enforced repository-path and `:memory:` rejection in `ApprovalStore` itself, rejected remembered permissions whose tier differs from the stored action or whose tier is high, made denied requests skip payload sanitization so disabled/non-allowlisted inputs return `deny`, added validated `JARVIS_COMPANION_TTS_VOICE`/`JARVIS_COMPANION_TTS_RATE` overrides, and made the raw claim primitive internal so `CompanionService.claim` revalidation cannot be bypassed. Added regression tests; 760 tests pass.

### 2026-12-17 - Add fixed-rule forecast journal and context-only convergence (ADR-065/ADR-066)
- Added `jarvis_ext/forecast/` (`types`, `config`, `rules`, `store`, `resolve`, `scorecard`, `service`, `format`): the fixed `gold_direction_5d` / `v1` rule issues only for saved `1day` snapshots with `buy_bias` or `sell_bias`, uses author-set priors (`0.55`/`0.45`), emits nothing for `wait`/`no_clear_direction`, and derives deterministic IDs from `rule_id|rule_version|symbol|baseline_date|horizon` (first issuance idempotent). The append-only SQLite journal uses the shared write seam, bounded JSON evidence, repo-path rejection, and `JARVIS_FORECAST_DB`/`[forecast] db_path` override. Resolution returns YES/NO/VOID with retained evidence and leaves provider errors/future bars pending; the scorecard excludes VOID from Brier/Wilson (reporting it separately) and requires >=30 resolved families with >=5 YES and >=5 NO. Added `jarvis forecast issue|list|resolve|scorecard`.
- Added `jarvis_ext/signals/` (`types`, `convergence`, `format`, `alerts`): deterministic context-only report over existing snapshot/context inputs with missing-not-neutral handling, inverse DXY/yield mapping, weekly/4H alignment anchored to the daily directional regime, COT sign, neutral presence-only context, pairwise conflicts surfaced-not-averaged, bounded output (`16` observations / `8` conflicts / `16` missing), and stable `conv_` dedupe key over keys/directions only. Reports avoid BUY/SELL/probability/confidence wording and carry an explicit context-only notice. `jarvis signals [--alert] [--format text|json] [--json]` optionally sends one bounded medium/normal alert (first 3 conflicts) through the existing alert service; no monitor integration.
- Added read-only convergence and forecast-scorecard dashboard panels and JSON fields; dashboard loading degrades to a warning on forecast-loader failure and never creates or writes the journal. Added `[forecast]` defaults to `config/jarvis.toml` and `config/jarvis.bonsai.toml`, `tests/test_forecast.py` (14 tests), `tests/test_signals.py` (9 tests), and forecast-DB isolation in `tests/conftest.py`.
- No change to `gold_snapshot_v6`, bias/confidence, monitor decisions, existing alert policy, monitor credits, dependencies, POST routes, or execution. 742 tests pass; ruff/compileall/`scripts\check.ps1` clean. No live network in tests. Documentation: ADR-065/ADR-066, `DESIGN.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, and `HANDOFF.md`.
- Code-review follow-up: added `domain` to `Forecast`, storage, row mapping, and an additive SQLite migration (schema v2); enforced one resolution per `(forecast_id, forecast_revision)` with idempotent `save_resolution`; recursively redacted forecast/resolution evidence and redacted new forecast/signals CLI errors and resolver warnings; fixed the resolver to compare target bars against stored baseline closes when the baseline bar has aged out of the fetched window (returning YES/NO instead of a spurious VOID); added convergence complete/missing and scorecard missing badges; added regression tests. 743 tests pass, ruff/compileall clean.

### 2026-12-17 - Gate P1c/P1d gold-intel sources on terms (ADR-064, docs-only)
- Verified SPDR Gold Shares Terms and Conditions: save/display/print only for personal non-commercial use; copying, transmission, display, derivative works, and non-navigational access/monitoring require prior written WGTS authorization. The XLSX historical-archive endpoint is not a documented public API.
- Verified SGE market-data licensing: historical and delayed market data are licensed products and may not be disseminated, operated, or used without permission from SGE or its information company.
- Recorded P1c ETF flows as BLOCKED pending written SPDR authorization and P1d physical premium as UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT. No adapter, scraper, mirror, dependency, config, or network fetch was added. Updated `RESEARCH.md` §21, `OPEN_QUESTIONS.md` #23/#24/#26, `DESIGN.md`, `FEATURES.md`, `REFERENCE_ANALYSIS.md`, `PROGRESS.md`, `TODO.md`, and `HANDOFF.md`. P1b commit `4293c6c` remains verified at 719 tests; scheduled review-task re-registration is still required.

### 2026-12-17 - Add context-only cross-currency gold and deterministic drivers (ADR-063)
- Added `jarvis_ext/intel/gold/cross_currency.py`: keyless ECB EXR daily reference rates (`USD+GBP+JPY+CNY+INR+CHF` per EUR) joined to the latest common gold/FX date, positive/finite validation, `XAU/C = XAU/USD * (R_C / R_USD)` conversion for EUR/GBP/JPY/CNY/INR/CHF, 3-calendar-day FX staleness recomputed on read, and ECB attribution with values labeled JARVIS calculations. Mismatched gold/FX dates are never paired.
- Added `jarvis_ext/intel/gold/drivers.py`: deterministic Pearson correlations over 30 paired daily percent-change returns (31 common closes) for DXY proxy, US10Y, WTI, S&P 500 proxy, and optional silver; fewer than 30 pairs is `insufficient_history` with numbers omitted, and zero-variance series report an `error` instead of a fabricated zero.
- Extended the intel types/config/cache/service/CLI/dashboard: opt-in `include_cross_currency`/`include_drivers`, versioned per-section caches that exclude `error` sections and survive a CB failure, redacted provider errors, `jarvis intel gold --refresh --save` support, and read-only dashboard panels with `Section state: missing` badges. `[intel.gold]` config defaults remain backward-compatible; CB-dominant provenance is preserved when CB is included.
- Added `scripts/run-jarvis-task.pyw` `daily-review` mode running `review outcomes --limit 500 --horizons 1,5,10,20 --save` then `intel gold --refresh --save` as separate child processes, and updated `scripts/install-review-task.ps1` to target it. The installed `JARVIS Gold Outcome Review` task still requires elevated re-registration before the daily gold refresh is active. Monitor credits and the decision path are unchanged.
- Added `tests/test_intel_p1b.py` and launcher coverage for daily-review wiring/determinism; 719 tests pass, ruff/compileall clean, no live network in tests. Documentation: ADR-063, `RESEARCH.md` §20, DESIGN P1b implemented, and `ARCHITECTURE.md`/`FEATURES.md`/`PROGRESS.md`/`TODO.md`/`HANDOFF.md` updated.

### 2026-12-17 - Add context-only central-bank gold reserves from IMF IRFCL (ADR-062)
- Added `jarvis_ext/intel/`: validated frozen types/provenance (`Provenance`, `SourceRef`, `CbReserves`, `CbHolder`, `CbMover`, `DataState`), `IntelError`/`IntelProviderError`/`IntelCacheError`, `[intel.gold]` config loading, cache path resolution with repo-path rejection, and an atomic versioned cache (`cb_reserves.json`, refuses `error` records).
- Added the keyless IMF SDMX 3.0 provider `ImfIrfclProvider` for `IMF.STA/IRFCL` monthly sector `S1XS1311`: `IRFCLDT1_IRFCL56V_FTO` fine troy ounces plus `IRFCLDT1_IRFCL56_USD`/`IRFCLDT1_IRFCL65_USD` for an approximate percent-of-reserves. The parser keeps ISO3 holders only (excludes `EZB`, `G163`, `WBG`), drops per-holder observations above 10,000 t with a warning naming the excluded codes (live AGO/BRA outliers), converts at 32,150.7466 oz/t, ranks top holders and 12-month buyers/sellers with a 2-month baseline lag tolerance, and omits numbers for non-numeric states. States are `ok`, `stale` (default 45 days past month end, recomputed on read), `missing`, `insufficient_history` (<12 months), and `error`; zero is never substituted.
- Added `GoldContextService`, text rendering, and `jarvis intel gold [--refresh] [--save] [--format text|json]`. Default reads the cache; `--save` requires `--refresh`; errors exit 1 and are not saved. The cache defaults to `%LOCALAPPDATA%\JARVIS\intel\cb_reserves.json` with `JARVIS_INTEL_CACHE_DIR` or `[intel.gold] cache_dir` override.
- Added a read-only dashboard central-bank reserves panel loaded from the local cache with staleness recomputed at read time, escaped text, source attribution, warnings, and a missing/unavailable state; the dashboard never fetches or writes. Added `[intel.gold]` defaults to `config/jarvis.toml` and `config/jarvis.bonsai.toml`; dashboard tests now isolate `JARVIS_INTEL_CACHE_DIR`.
- Live keyless verification on 2026-12-17 returned `ok`, 2026-11, 30,870.30 t across 78 holders (USA 8,133.53 t), 60 lagging holders, AGO/BRA exclusion warning, and saved the cache; default text read succeeded. Added 61 tests in `tests/test_intel.py`; 698 tests pass, ruff/compileall clean. No `gold_snapshot_v6`, decision-path, alert, monitor-credit, dependency, POST-route, or trade change.
- Documentation: added ADR-062, `RESEARCH.md` §19, resolved `OPEN_QUESTIONS.md` #25, marked DESIGN P1a implemented with corrected indicator/endpoint/plausibility notes, and updated `ARCHITECTURE.md`, `PROGRESS.md`, `TODO.md`, `HANDOFF.md`, and `FEATURES.md`.

### 2026-12-16 - Harden dashboard with shared redaction and Host/Origin checks (ADR-061)
- Added `jarvis_ext/security/redaction.py`: a shared, clean-room redactor for labelled secrets (including quoted and prefixed labels), bearer tokens, private keys, common token prefixes, JWTs, Telegram bot tokens, secret-named environment values of at least 8 characters, and Luhn-valid cards. It keeps the existing whitespace collapse and 240-character cap.
- Added `jarvis_ext/security/hostguard.py`: loopback `Host` validation with the configured port and exact same-port loopback `Origin` validation. `jarvis_ext/ui/server.py` now returns `403` before routing or reading dashboard data for foreign headers; `HEAD` inherits the check.
- Moved monitor redaction to the shared seam and removed `jarvis_ext/monitor/_redact.py`; dashboard problem responses and Twelve Data tool error text use the shared redactor. Existing CSP, `nosniff`, frame, and referrer headers remain.
- Added `tests/test_security.py` plus dashboard Host/Origin integration coverage and shared-redaction coverage in `tests/test_twelve_data.py`. No token auth, CORS, LAN bind, POST route, dependency, data source, decision path, alert, or trade behavior was added. 637 tests pass.

### 2026-12-16 - Add reference feature analysis and integration design (ADR-060)
- Added `FEATURES.md`: a feature inventory for `ref/OpenUltron-main` and `ref/worldmonitor-main`, an adoption matrix, a gold-capability gap table, a P0-P3 shortlist, and explicit do-not-port items. Every recommendation is a `PROPOSAL`.
- Added `REFERENCE_ANALYSIS.md`: licensing and reuse boundaries, per-repo architecture and security analysis, WorldMonitor methodologies, source universe, strengths/weaknesses, and risks. OpenUltron is Apache-2.0 and reusable with notices; WorldMonitor is AGPL-3.0-only and clean-room only.
- Added `DESIGN.md`: proposed optional `jarvis_ext/security`, `jarvis_ext/intel/gold`, `jarvis_ext/forecast`, `jarvis_ext/signals`, and `jarvis_ext/companion` seams, with data contracts, config, licensing rules, tests, and a phased roadmap. No WorldMonitor code, prose, schema, or generated payload is to be copied.
- Recorded ADR-060: new gold/signal/forecast outputs are context-only until separately approved; P0 is dashboard hardening, followed by gold intel, a forecast journal, and convergence. No code, dependency, data source, decision path, alert, or trade behavior changed; 588 tests pass.

### 2026-12-16 - Timestamp launcher failures before import; close review-task failure
- `scripts/run-jarvis-task.pyw` now prints its `--- <timestamp> <args> ---` run marker immediately after redirecting stdout/stderr, before resolving `openjarvis/src`/`ref/openjarvis/src` and importing `jarvis_ext.__main__`, so pre-import failures are timestamped instead of bare tracebacks.
- Root-caused the 2026-12-15 09:06 local `JARVIS Gold Outcome Review` failure (`LastTaskResult=1`): the pre-`3414b1e` launcher imported `openjarvis` from the then-missing `openjarvis/src` (`ModuleNotFoundError` tracebacks at log lines 8494–8793, no run header because it printed after import). `3414b1e` added the `ref/openjarvis/src` fallback; a same-day manual run and the 2026-12-16 14:00 local `StartWhenAvailable` catch-up review succeeded (`LastTaskResult=0`, 424 outcome rows across 106 snapshots). No task registration, trigger, decision, alert, or trade change; 588 tests pass.

### 2026-12-15 - End LFM3 thinking with a zero reasoning budget (ADR-059)
- Fixed the explanation fallback: `scripts/start-llama-server.ps1` now passes `--reasoning-budget 0` when thinking is disabled (`-1` when `-EnableThinking`), so LFM3 reaches prose instead of exhausting `max_tokens=1024` inside an unterminated `<think>` block.
- Ruled out per-request control on llama.cpp b12900: `chat_template_kwargs` (object and JSON string) is ignored and `reasoning_effort: none` fell back into `<think>` at 1024 tokens; the server budget was deterministic (2/2 prose).
- Added a launcher contract test in `tests/test_task_launcher.py` asserting the flag and the off/0 mapping. Live verification via the launcher: `explain --save` on snapshot #105 returned `fallback=False`, no `<think>`, 24 cited ids, `citation_compliance=repaired`.
- No agent, prompt, `max_tokens`, output-guard, decision, alert, data-source, or trade change. `OPEN_QUESTIONS` #22 resolved; 588 tests pass.
- Code-review follow-up `1048a2c`: the launcher test now matches the budget mapping and launch flag whitespace-tolerantly, and stale `587`/`#104`-fallback notes in `HANDOFF.md`, `PROGRESS.md`, `TASKS.md`, and `RESEARCH.md` §9 were reconciled.

### 2026-12-15 - Refresh outcomes, COT, and explanation; diagnose review failure
- `review outcomes --limit 500 --horizons 1,5,10,20 --save` now stores 416 rows across 104 snapshots: `+1d` 86 complete/18 pending, `+5d` 58 complete/46 pending, `+10d`/`+20d` 0/104 pending, 0 unavailable, directional 0/104. The monotonic upsert prevented downgrades.
- Re-cached the unchanged 2026-12-08 CFTC COT report (lag 7d) and reran analytics/diagnostics/sensitivity (technical-neutral 75, macro-inverse 19, event-blackout 8).
- The #104 explanation is the deterministic fallback: raw generation shows LFM3 continues reasoning despite `-rea off`, emits an unterminated `<think>` block, and hits `max_tokens=1024` before prose on four attempts, so the output guard correctly rejects it. Follow-up decision tracked in TODO; no prompt/config change in this pass.
- The 09:06 local review run returned `LastTaskResult=1` with no launcher log header; a manual `Start-ScheduledTask` run exited 0 and logged the saved rows, so the failure was not reproducible. No code changes; 587 tests pass.

### 2026-12-15 - Accept remaining unverified source terms as context-only risks (ADR-058)
- Recorded the decision to keep FXMacroData (USD-calendar fallback), BLS (CPI/Employment headlines), CNBC (RSS headlines), and ForexLive (headlines) while their terms remain unverifiable, because each is context-only or a fallback, nothing is displayed externally or redistributed, and no paid legal review is available.
- Constraints: headline/calendar-only, attributed where applicable, no article bodies or archive/backfill, no credentials, no added polling, no new endpoints, and no source may become load-bearing without a new decision. Drop rules cover each source; removing FXMacroData falls back to ShowMyTrades with a visible coverage caveat.
- Twelve Data's unlocated local-retention window (2.3(g)) is accepted with the existing bounded 500-record history and local caches, pruned if a shorter documented window appears.
- Documentation only. No adapter, config, payload, citation, alert, decision rule, test, or trade behavior changed; `RESEARCH.md` §18.4/§18.6/§18.8/§18.9/§18.12 and `OPEN_QUESTIONS` #10/#14/#15 record the acceptance. 587 tests pass.

### 2026-12-15 - Route alert delivery state through shared SQLite write retries (ADR-057)
- `AlertStateStore` now uses `jarvis_ext/db.py` for delivery, condition, and schema writes: a 10-second `busy_timeout`, WAL, explicit `BEGIN IMMEDIATE`, and up to three whole-write retries. The remaining per-store five-second connection is gone.
- Replay stays safe because delivery and condition rows are absolute-value upserts (`last_attempt_at` overwritten; `sent_at`/`last_escalated_at` preserved with `COALESCE`) and schema setup is `IF NOT EXISTS`. Exhaustion raises one clean `AlertError` naming the lock with no partial rows; reads and status checks stay read-only.
- Replaced `executescript(_SCHEMA)` with individual statements because `executescript` implicitly commits and would break the explicit transaction; the v1 migration still runs atomically. Schema, fingerprints, cooldowns, routing, escalation, and Telegram behavior are unchanged.
- Added 3 alert concurrency tests (delivery waits out a short lock, condition exhaustion leaves no rows, schema waits); 587 tests pass.

### 2026-12-15 - Accept Yahoo chart endpoint as a documented risk (ADR-056)
- Recorded the decision to keep the undocumented `query1.finance.yahoo.com/v8/finance/chart` endpoint for the internal DXY proxy and the FRED yield fallback. DXY is a required macro input, no free licensed DXY exists (FRED offers only the broad `DTWEXBGS`), and removing Yahoo would put every snapshot on the `missing-macro` blocker path.
- Constraints: FRED stays primary for yields; no new Yahoo-dependent features, no higher polling, no external display or redistribution; output stays labeled as a proxy (`source=yahoo_macro` in text/JSON, "DXY proxy" in evidence). Reopen if Yahoo blocks the endpoint, changes its terms, or a licensed free DXY appears.
- Documentation only. No adapter, config, snapshot payload, warning, threshold, alert, decision rule, test, or trade behavior changed; `OPEN_QUESTIONS` #12 is resolved-as-accepted and `RESEARCH.md` §18.2/§18.12 record it. 584 tests pass.

### 2026-12-15 - Retry contended SQLite writes (ADR-055)
- Added `jarvis_ext/db.py`: shared connections with a 10-second `busy_timeout`, WAL on writes, explicit `BEGIN IMMEDIATE`, and `run_write()` with up to three whole-write retries and jittered backoff, replacing the five-second single-attempt transactions in `SnapshotStore` and `MonitorStateStore`.
- Replay safety is unchanged: the snapshot insert dedupes on `payload_sha256`, outcomes use the monotonic upsert, and monitor state writes absolute values computed before the write; a failed batch rolls back with no partial rows.
- A lock that outlasts the retry window now raises one clean `HistoryError`/`MonitorError` that names the lock instead of a generic save failure. Reads keep the longer timeout but never take a write lock; no lockfile, CLI retry loop, or dependency was added.
- Added `tests/test_db_concurrency.py` covering PRAGMAs, `:memory:` behavior, a short lock waited out, lock exhaustion with no partial rows, concurrent snapshot writers, and monitor-state contention. Documentation only otherwise: 584 tests pass.

### 2026-12-15 - Re-verify source terms and automated-access questions
- Re-fetched primary terms/policy pages for the data sources in `RESEARCH.md` §18 and rewrote `OPEN_QUESTIONS` #10/#12/#13/#14/#15/#16.
- Resolved: Twelve Data (internal/non-commercial use, 8 credits/min and 800/day on Basic), ShowMyTrades calendar (public API documented access; Developer API/MCP credit does not apply to the calendar API), GDELT (free with citation + link), biquote (caching/derivatives allowed, 15,000 req/min/IP), Federal Reserve and BEA feeds (publicly offered, US-government public domain, citation expected).
- Still unresolved: FXMacroData (HTTP 403 again), BLS policies (403), CNBC RSS reuse license not stated, ForexLive redirects to investinglive.com with no feed terms. Yahoo is a new open risk: the undocumented chart endpoint is outside the Developer API terms.
- Documentation only. No adapter, credential, feed, retention, decision-path, alert, or trade behavior changed; 577 tests pass.

### 2026-12-15 - Accept repair-only citation compliance (ADR-054)
- Recorded the decision to treat `citation_compliance=ok` and `citation_compliance=repaired` as compliant. The one bounded repair from ADR-050 is the accepted compliance path; no extra repair rounds, lower minimum, post-processing, or fallback gating will be added.
- Evidence: the 2026-12-15 freshness pass generated #99, whose first pass was valid prose with no unknown IDs but below the `min(2, sources)` target; the repair reached 15 citations across 9 source IDs and was accepted. Live #90 and #98 also needed the repair, so first-pass reliability is not assumed.
- Documentation only. No code, configuration, prompt, dependency, decision-path, alert, or trade behavior changed; `.\scripts\check.ps1` passes with 577 tests.

### 2026-12-15 - Freshness pass (caches + read-only verification)
- Refreshed stored outcomes with `review outcomes --limit 500 --horizons 1,5,10,20 --save`: 396 rows across 99 snapshots (86 complete `+1d`, 13 pending; 58 complete `+5d`, 41 pending; all `+10d`/`+20d` pending; 0 unavailable). The monotonic guard preserved existing rows, so `+5d` completes rose 38 → 58 with no downgrades.
- Regenerated the master explanation with `jarvis explain --save`: snapshot #99, `fresh=True` on the dashboard, `fallback=False`, 15 citations across 9 source IDs against a target of 2, no unknown citations, one repair attempted and accepted (`citation_compliance=repaired`). This closes the earlier "#87 cited no `[S#]` sources" follow-up: compliance now depends on the repair pass rather than a single generation.
- Re-fetched the CFTC COT cache with `jarvis cot --save`; the latest published report is still 2026-12-08 (lag 7 days, open interest 352,525, non-commercial net +160,260, weekly net +9,022).
- Captured read-only analytics/diagnostics over 99 snapshots: 70 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, 2 missing-macro; technical direction confirmed 0/99 and directional calls 0/99. Analytics remain `insufficient (n<10)` for direction.
- Verified `/healthz`, the dashboard HTML markers (fresh cached explanation for #99, 9 cited sources, diagnostics, COT, evidence/analogs, chart), and `/api/dashboard.json` (99 history records, 0 warnings), then stopped the dashboard and llama-server. Note: the 15-minute monitor saved #99 at `2026-12-15T04:30:27Z` during the pass, so outcomes and the explanation were refreshed a second time against #99.
- No code changes; `.\scripts\check.ps1` passes with 577 tests. Docs-only commit.

### 2026-12-15 - OpenJarvis source path fallback
- `scripts/check.ps1` and `scripts/jarvis.ps1` now prefer `openjarvis/src` and fall back to `ref/openjarvis/src`, failing clearly if neither exists.
- `scripts/run-jarvis-task.pyw` applies the same fallback after log redirection, so scheduled-task runs record a clear error when the source tree is missing.
- Verified `check.ps1` with 577 passing tests; CLI and scheduled-task launcher `--help` exited 0. Committed as `3414b1e`.

### 2026-12-14 - News source provenance and exact-duplicate corroboration
- Added `NewsItem.sources` and replaced source-dropping dedupe with `merge_news_items()`, which merges exact canonical-URL or normalized-title duplicates and preserves every source name sorted casefold. Old payloads remain readable through `source_names` fallback; JSON/news output gains `sources`.
- Added `NewsCategoryCoverage` and `NewsContext.category_coverage`: selected-item headline counts, sorted sources, a serialized `multi_source` flag, and an official-source flag for the fixed Federal Reserve, BLS CPI, BLS Employment, and BEA set. Coverage is derived from selected/visible items only.
- Bumped `gold_snapshot_v5` to `gold_snapshot_v6`; text briefings show a `Coverage:` line, dashboard news rows show all sources plus coverage, and the evidence manifest adds `News coverage` plus multi-source headline details.
- Added `news_multi_source_categories` and `news_official_source` metadata to `gold_snapshot`; the `news` tool now exposes source names, source count, multi-source item count, and official-source metadata. No decision, confidence, alert, monitor, or trade behavior changes; the corroboration caveat lives in the summary, not `quality.warnings`.
- Live 2026-12-14: `news --hours 24 --limit 50` returned 9 headlines with no warnings; `snapshot --format json` returned `gold_snapshot_v6`, `no_clear_direction/low`, 8 relevant headlines, 8 snapshot sources, 6 categories (3 from 2+ sources), 0 warnings, and no official source present. 577 tests pass; ruff and compileall clean. Feature commit `a52016c`; code-review follow-up `6ba6664` serialized `multi_source`, added `news` tool provenance metadata, kept the caveat in zero-headline summaries, and normalized source validation. ADR-052.

### 2026-12-14 - Citation repair and sensitivity gate report
- Added one bounded citation repair attempt after a valid explanation misses the minimum source count or contains unknown `[S#]` IDs. The target is `min(2, manifest sources)`; a repair is accepted only when it is valid prose, has no unknown IDs, and improves the known-citation count. Missing citations never trigger a hard fallback, fabricate sources, or alter bias/confidence.
- Added `citation_target`, `citation_repair_attempted`, `citation_repair_succeeded`, and `citation_compliance` metadata to agents, `explain --format json`, and `scripts/bench_explanations.py`. Shared the minimum-citation prompt rule between master and focused agents; one-source prompts now require one citation.
- Live verified on snapshot #90: 23 cited IDs, target 2, no unknown IDs, one repair attempted and accepted. Feature commit `f87712e`; review fix `01799c3` corrected the acceptance count to known citations, emitted `repaired`, and added empty-repair, invalid-initial, mixed-unknown, and one-source tests. 558 tests passed.
- Added read-only `review sensitivity [--limit] [--format text|json] [--json]`, which classifies saved non-directional blockers as post-TA parameter candidates, technical threshold candidates, or operational blockers; reports near-miss counts, failed gates, and gold/DXY/US10Y threshold headroom; and never fetches, replays, writes state, or changes decisions. Live output over 96 snapshots: 0 directional, 86 near-miss candidates, 19 post-TA candidates, 67 technical candidates, 10 operational blockers; technical direction failed 96/96. 566 tests pass. ADR-050/ADR-051.

### 2026-12-14 - Monitor health and staleness alerts
- Added `jarvis_ext/monitor/health.py`: deterministic `ok`/`stale`/`erroring`/`closed`/`unknown`/`disabled` status, six-hour stale detection, three-consecutive-error trigger, and synthetic operational alerts with breach-episode fingerprints.
- Extended monitor state to schema v2 with `consecutive_errors` and `health_breach_since`. A v1 database remains readable and migrates on the next write. Successful fetches reset the error streak and clear the breach; skips preserve both.
- Added `AlertService.send_system_alert()` and extracted shared dispatch, so health alerts reuse priority routing, per-tier cooldowns, escalation, pending retries, and delivery state without changing snapshot alert policy.
- Added `[health]` config (`enabled`, `stale_after_hours=6`, `after_consecutive_errors=3`, `recovery_notice`) to both runtime profiles, health output in `monitor status`/`monitor run` JSON and text, and a read-only dashboard health badge with age, error streak, and last-error text.
- Market-closed periods suppress health alerts; budget/interval skips still evaluate health so a blind open-market monitor is reported. Fetch failures alert before re-raising, and alerting failures on that path do not mask the original error. Health alerts never touch `gold_snapshot_v5`, bias, confidence, WAIT behavior, or trade execution.
- Added evaluator, episode/fingerprint, redaction, runner outage/recovery/skip, v1 migration, config, CLI, and dashboard tests; 546 tests pass; ruff and compileall clean. ADR-049.
- Review hardening: sanitize provider error text for secrets at state load/write and in health JSON/HTML/alert bodies; include the triggering fetch error in the erroring alert; preserve the original fetch exception when the state write fails; send recovery after a forced successful fetch in a closed session; print health on successful text runs; 546 tests pass. ADR-049.

### 2026-12-14 - Freshness pass + pipeline verification
- Produced snapshot #87 via `monitor run`: XAU/USD `no_clear_direction/low`, 3 changes vs #86, generated `2026-12-14T01:01:51+00:00`. Monitor recovered from the transient Twelve Data timeout at `00:45:44Z`; last success is now `2026-12-14T01:01:50Z`, 1 run and 4/700 credits today, back to the interval cadence.
- Refreshed outcomes with `review outcomes --limit 500 --horizons 1,5,10,20 --save`: 348 rows across 87 snapshots (86 complete `+1d`, 1 pending; 38 complete `+5d`, 49 pending; all `+10d`/`+20d` pending; 0 unavailable).
- Re-fetched the CFTC COT cache with `jarvis cot --save`; the latest published report is still 2026-12-08 (lag 6 days, open interest 352,525, non-commercial net +160,260, weekly net +9,022).
- Regenerated the master explanation with `jarvis explain --save`: snapshot #87, `fresh=True`, `fallback=False`, 0 unknown citations. Two generations both emitted no `[S#]` citations (17 sources uncited, 0 unknown), so citation compliance is recorded as an open follow-up rather than a pass.
- Captured read-only analytics/diagnostics over 87 snapshots: 58 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, 2 missing-macro; technical direction confirmed 0/87 and directional calls 0/87. Analytics remain `insufficient (n<10)` for direction.
- Verified `/healthz`, the dashboard HTML markers (diagnostics, fresh cached explanation, COT, evidence/analogs, chart), and `/api/dashboard.json` (`fresh=True` for #87, 87 history records, 0 warnings), then stopped the dashboard and llama-server. No code changes; 528 tests still pass.

### 2026-12-14 - Session pickup refresh
- Added explicit "Start here" and "Pickup" blocks to `HANDOFF.md` and `PROGRESS.md`, plus no-active-slice notes in `TODO.md`, `TASKS.md`, and `ROADMAP.md`, so a new session can verify the clean state, current test count, recent commits, and approval boundary before acting.

### 2026-12-13 - Read-only decision diagnostics
- Added `review diagnostics [--limit] [--format text|json] [--json]`, a read-only command that explains why saved snapshots produced `WAIT`/`NO CLEAR DIRECTION`. It reads history only, never constructs a provider, fetches, saves, or changes decisions.
- Added deterministic blocker classification and decision-gate pass rates over saved payloads: data quality, calendar, blackout, required macro, macro inverse conflict, volatility/regime, technical direction, weekly opposition, and the final directional call.
- Live history (86 snapshots) reports 57 technical-neutral, 19 macro-inverse-conflict, 8 event-blackout, and 2 missing-macro blockers; technical direction confirmed is 0/86, matching the saved evidence instead of forcing a signal.
- Added 23 tests (read-only CLI, classifier categories, gates, malformed/unknown payloads, text/JSON renders); 520 tests pass; `scripts/check.ps1` is clean. ADR-047.
- Code-review follow-up: added a calendar-unavailable reason fallback, made the technical-direction gate pass for macro/weekly-blocked strong setups without counting them as directional calls, returned valid JSON for empty history, and added 3 tests; 523 tests pass.
- Added a read-only dashboard diagnostics panel (ADR-048): diagnostics load up to 500 saved snapshots while the existing panels keep their 60-record window, and the panel shows counts, primary blockers, blockers grouped by bias, ordered gate pass rates, recent rows, and warnings. Per-bias grouping is presentation-only from the report snapshots; reason and warning text is escaped, and empty/malformed/unknown payloads render safely. No provider, fetch, save, write, threshold, decision-path, or trade behavior is added. Added 5 tests; 528 tests pass.
- Code-review follow-up: an unavailable diagnostics report now renders "Diagnostics unavailable; see warnings." instead of looking like an empty history, and tests look up gates by name instead of positional index; 528 tests pass; committed as `5ec98bf`.

### 2026-12-13 - Interval TA code-review follow-up
- Added saved daily `technical` indicator distributions to `scripts/calibrate_ta.py`, alongside the existing weekly/4H context distributions; the 86 saved snapshots show daily ADX p50 16.68 and RSI p50 52.06, evidence that the daily history is weak rather than a reason to lower thresholds.
- `TechnicalAnalysisTool` now resolves `TAParameters` from the validated `series.interval` instead of the requested interval string, so profile selection cannot diverge from the analyzed series.
- Removed the redundant `_WEEKLY` copy in `jarvis_ext/ta/profiles.py`, removed a defensive type check that contradicted the declared `str` interface, and added a shared numeric filter plus `PriceSeries` typing in the calibration script.
- Added `test_contexts_without_explicit_params_use_interval_profiles` to cover the default weekly/4H snapshot path; documented that the 4H context keeps its operational 20-bar staleness override even with an explicit `TAParameters`.
- `.\scripts\check.ps1` passes with 497 tests; `ruff` and `compileall` clean. The feature commit is `cca3f0b`; this follow-up is in the docs sync.

### 2026-12-12 - Interval TA profiles + calibration evidence
- Added `jarvis_ext/ta/profiles.py` with `resolve_ta_parameters()` and explicit `1day`/`1week`/`4h` profiles. Daily behavior is unchanged; the 4H profile keeps the 20-bar weekend staleness; an explicit `TAParameters` override still wins.
- Wired interval resolution into `TechnicalAnalysisTool` and `build_gold_snapshot`; default weekly/4H context analyses now resolve their own profiles instead of implicitly reusing daily parameters. `LIMITATIONS` records the result honestly.
- Added read-only `scripts/calibrate_ta.py`: saved-snapshot indicator distributions, current alignment/veto counts, optional 250-bar fetched distributions, and ADX/RSI candidate sensitivity. It never applies a change, fetches only with `--fetch`, and writes no state.
- Evidence found no supported directional threshold change: current ADX 25/20 and RSI 55/45 remain near the observed 250-bar centers, and saved history has 0 daily directional calls, so weekly veto impact was 0. Per-asset and outcome-validated calibration remain deferred.
- Extended the 4H tool/snapshot tests and profile tests; `.\scripts\check.ps1` passes with 496 tests.

### 2026-12-12 - Docs sync + freshness refresh
- Recorded the explanation output guard commit (`71f0563`) across the living docs and removed stale uncommitted markers; committed as `b49fee4`.
- Refreshed stored outcomes with `review outcomes --limit 500 --horizons 1,5,10,20 --save`: 344 rows across 86 snapshots (76 complete `+1d`, 10 pending; 4 complete `+5d`, 82 pending; all `+10d`/`+20d` pending; 0 unavailable).
- Refreshed the CFTC COT cache with `jarvis cot --save`: 2026-12-08 report, lag 4 days, open interest 352,525, non-commercial net +160,260 (+45.46% OI), weekly net +9,022.
- Regenerated the master explanation cache with `jarvis explain --save`: snapshot #86, `fresh=True`, `fallback=False`, 0 unknown citations.
- Verified the read-only dashboard (`/healthz` ok; refreshed explanation, COT, and outcome panels) and stopped it. No code changes and no default model change.

### 2026-12-12 - Explanation output guard
- Added `_is_invalid_explanation` in `jarvis_ext/agents/gold.py`: after think-tag stripping, reject leading JSON objects/arrays, fenced blocks, `<gold_snapshot>`/`<specialist_synthesis>` tags, and any residual `<think`/`</think` marker case-insensitively. Invalid output uses the existing deterministic fallback with `fallback=True` and `invalid_output=True`.
- Hardened the Gold, Master, and focused-agent system prompts to require plain prose only, with no JSON, tables, code blocks, or markdown headings. `MasterAgent` and focused agents inherit the guard through `GoldAgent`.
- Added `invalid_output` to `scripts/bench_explanations.py` output. No repair/parsing of model JSON, no new dependency, and no change to snapshot decisions or the decision path.
- Added tests for raw JSON, fenced JSON, snapshot JSON, prose acceptance, snapshot-shaped rejection, think-tag rejection, and unclosed `<think>` fallback in both gold and master agents. `.\scripts\check.ps1` passes with 489 tests. Re-ran master benchmark on saved snapshots `#80` and `#76`: both fell back with `invalid_output=True`, no `<think>` leakage, and preserved bias/confidence. Added ADR-045. Committed as `71f0563`.

### 2026-12-12 - Optional model profiles + Bonsai bake-off
- Added `JARVIS_CONFIG_PATH` support through `_config_path()` in `jarvis_ext/__main__.py`; `doctor`, `monitor`, `ask`, and `explain` now honor the selected profile.
- Added `config/jarvis.bonsai.toml` (model and sampling overrides), `scripts/start-bonsai-server.ps1` (alias `bonsai`, 32K context, `-ngl 99`, reasoning off, optional `-ModelPath`), and `scripts/jarvis-bonsai.ps1` (process-scoped config path with parent-environment restoration).
- Added `scripts/bench_explanations.py`: a read-only saved-snapshot A/B harness with fixed prompts, bias/confidence checks, citation audit, context-aware numeric audit, trade-advice flags, latency, and JSON output. No fetch, cache write, or state write.
- Added tests for profile selection/parity, env override/fallback, and benchmark numeric/trade-advice/agent validation; `scripts/check.ps1` now compiles and lints the benchmark script. 481 tests pass.
- Ran the approved 10-prompt bake-off on snapshots `80,79,78,77,76`. Bonsai at 16K failed 4/10 runs on context overflow; at 32K it passed all 10, used 1123/2048 MiB VRAM, and ran ~54-70 s/run. It matched bias/confidence and had no unknown citations or numeric-audit flags, but its technical explanations were too thin (4/5 citation-only or 53-103 words), so it was not promoted. LFM3 remains the default.
- Added ADR-043 (optional profiles) and ADR-044 (Bonsai not promoted), plus `RESEARCH.md` §17 with the method and results.
- Committed as `ef820f0`.

### 2026-12-11 - Phase 22: deterministic routing + focused specialist agents
- Added `jarvis_ext/routing/`: ordered case-insensitive phrase rules with word boundaries; longest phrase wins, cross-agent ties fall back to `master` with rivals recorded, same-agent ties use rule order, and empty/unmatched queries use `master`. No model, fuzzy match, or stemming.
- Added focused agents `technical` (`trend_momentum`, `structure_levels`, `volatility_regime`), `usd_rates` (`usd`, `rates`), `events` (`events_context`), and `risk` (`data_quality`, `volatility_regime`). Each subclasses `MasterAgent`, reuses the single `gold_snapshot` prefetch and fallback seam, and injects only its views plus filtered strongest/weakest entries; the evidence manifest, citation audit, conflicts, uncertainties, and analog context remain shared.
- Added `jarvis route <query> [--format text|json]`; `ask --agent auto` routes deterministically and prints the reason to stderr; explicit `--agent` remains authoritative; `doctor` lists all six agents; snapshot agents enable `gold_snapshot` by default.
- Added routing/focused-agent tests (routing cases, CLI text/JSON, `auto` and explicit-agent behavior, view filtering, fallback). 472 tests pass; `ruff check` and `scripts/check.ps1` pass. Added ADR-042. Committed as `40e9bfe`.

### 2026-12-11 - Phase 21: seven specialist views + family-based consensus
- Split the deterministic panel from four views into seven: `trend_momentum`, `structure_levels`, `volatility_regime`, `usd`, `rates`, `events_context`, and `data_quality`. Trend and momentum no longer share a vote with structure and breakout, and DXY no longer shares a vote with yields.
- Added `structure_levels` support/resistance/Bollinger details, `volatility_regime` ATR%/ADX/anomaly details, and a `rates` 10Y-2Y spread from existing snapshot macro readings. All values come from the saved payload; no fetch or adapter was added.
- Consensus is now family-based: technical (`trend_momentum` + `structure_levels`) and macro (`usd` + `rates`). Internal family conflict is non-directional, fewer than two directional families is `insufficient`, and context views never vote. Strongest/weakest and conflicts use at most one view per family. `CONSENSUS_LABELS` and explanation cache v2 are unchanged.
- Updated tests for the seven-view shape, family conflict/insufficiency, levels, spread, volatility strength, and family deduplication; 448 tests pass; `compileall`, `ruff check`, and `scripts/check.ps1` pass. Added ADR-041.

### 2026-12-11 - Phase 20: interactive saved-close chart
- Added a locally written interactive canvas chart in `jarvis_ext/ui/static/dashboard.js`, served at `/static/dashboard.js` with `script-src 'self'`: wheel zoom, pointer/touch pan, hover crosshair and tooltip, keyboard pan/zoom/reset, zoom buttons, and double-click reset.
- Embedded the selected snapshot closes as escaped JSON on the chart frame. The server-rendered SVG remains the accessible description and no-JS fallback; the canvas has an accessible label and keyboard support.
- Auto-refresh now pauses while the user interacts and resumes when idle; `noscript` retains the 60-second refresh. It never fetches external data, calls a model, writes state, or changes decisions.
- Added `jarvis_ext/ui/static/dashboard.js`, dashboard script serving/CSP, chart CSS, and tests for the chart payload, script route, and CSP. Headless Edge verified initialization, canvas sizing, controls, and a synthetic hover tooltip; 1440 px and 500 px visual checks passed. Extended dashboard tests for the chart payload, script route, and CSP; 440 tests pass; `compileall`, `ruff check jarvis_ext tests`, `node --check`, and `scripts/check.ps1` pass. Added ADR-040. Committed with the consolidated evidence/analog/COT/chart slice as `2f5fa07`.

### 2026-12-11 - Phase 19: official CFTC COT positioning context
- Added `jarvis_ext/data/cot.py`: keyless official CFTC Legacy Futures Only adapter (`6dca-aqww`) for gold contract `088691`, with response validation, dedupe, malformed-row warnings, and a provider composition root.
- Added `jarvis_ext/cot/`: schema-v1 validated `CotContext`/`CotWeek`, deterministic latest/prior metrics (non-commercial/commercial/non-reportable net, open interest, weekly changes, long/short ratio, report lag), text rendering, and an atomic local cache at `<OpenJarvis data dir>/cot_context.json` (`JARVIS_COT_CACHE_PATH` override; repo-local paths rejected).
- Added `jarvis cot [--weeks N] [--save] [--cache-only] [--format text|json]`. It fetches the official dataset, computes context, prints it, and optionally caches it. The dashboard never fetches CFTC data.
- Dashboard adds a full-width CFTC positioning panel with report lag, open interest, net positions, weekly changes, recent weekly series, warnings, and source attribution; missing cache shows `jarvis cot --save`, and malformed cache becomes a warning.
- COT is context only: it does not enter `gold_snapshot`, alerts, monitoring, model prompts, bias, or confidence.
- Live verified: `jarvis cot --weeks 8 --save` fetched the 2026-12-01 report (lag 10d, open interest 349,733, non-commercial net +151,238, +43.24% OI, weekly net change -6,111) and the dashboard rendered it without warnings. Added 11 tests; 440 tests pass; `compileall`, `ruff check jarvis_ext tests`, and `scripts/check.ps1` pass. Added ADR-039. Committed with the consolidated evidence/analog/COT/chart slice as `2f5fa07`.

### 2026-12-11 - Phase 17/18: evidence-grounded master explanations + historical analogs
- Added `jarvis_ext/evidence/`: deterministic `EvidenceManifest` assembly from the saved snapshot with stable `[S#]` ids, JSON paths, and `audit_citations()` for `[S1]`/`[S1, S2]` references. Limits: 40 sources, 320 detail chars. No network access or model input.
- Added `jarvis_ext/analogs/`: completed `+1d` outcome matching on bias, confidence, regime, and event risk; deterministic broadening drops event risk then confidence when fewer than three exact matches exist. Reports sample size, directional hit rate, average/median return, relaxed fields, and warnings. Descriptive context only.
- `MasterAgent` now injects `<evidence_sources>` and `<historical_analogs>` and requires inline citations; `_explain_messages()` records `sources` and `citation_audit` metadata without editing model text. `explain_payload()` accepts the analog report.
- Explanation cache upgraded to schema v2 with `SUPPORTED_CACHE_VERSIONS=(1, 2)`; v1 files still load with empty source/citation defaults.
- `jarvis explain` builds the evidence manifest and analog report from stored outcomes, passes both to the agent, saves v2 sources/citations, and includes `analogs`/`sources` in JSON.
- Dashboard adds Evidence sources and Historical analogs panels, citation badges, and cached-source display; it still performs no model call, write, or additional fetch.
- Live state at verification: 77 saved snapshots (latest #77 `wait/low`), 308 stored outcome rows (58 complete `+1d`, 19 pending; 4 complete `+5d`, 73 pending; all `+10d`/`+20d` pending), cache #65 stale versus #77, 31 evidence sources, and 0 analog matches for `wait` + `consolidation`.
- Added 16 tests (evidence manifest/citations, analog matching/broadening, v1/v2 cache, prompt injection, dashboard panels); 429 tests pass; `compileall`, `ruff check jarvis_ext tests`, and `scripts/check.ps1` pass. Added ADR-038. Committed with the consolidated evidence/analog/COT/chart slice as `2f5fa07`.

### 2026-12-10 - Docs: five-source research triage
- Added `RESEARCH.md` §15 with the reviewed findings for FXStreet, Myfxbook, Wickline, TradingAgents, and n8n, including access/license, useful concepts, risks, and disposition. None was adopted as a runtime dependency or data source.
- Added `RESEARCH.md` §16 for the follow-up CFTC COT and Lightweight Charts verification, including the gold contract code, weekly lag, public-domain attribution, local-vendoring requirement, and the OHLC data gap.
- Added ADR-037 recording the triage: FXStreet editorial-only, Myfxbook not adopted, Wickline/TradingAgents concept references with MIT/Apache attribution if code is reused, n8n not adopted.
- Added `OPEN_QUESTIONS.md` #18-#20 for FXStreet ingestion terms, Myfxbook API/redistribution terms, and n8n license scope. Updated `TODO.md`, `PROGRESS.md`, and `HANDOFF.md` to the current live state: 71 snapshots, latest #71 `no_clear_direction/low`, 244 stored outcome rows, cache #65 stale, 44/700 credits, dashboard healthy.
- Documentation-only change; no code, dependency, test, or decision-path behavior changed.

### 2026-12-10 - Phase 13/16: cached master explanation + dashboard panel
- Added `jarvis_ext/explanations/`: a strict versioned `ExplanationRecord`, default `<OpenJarvis data dir>/master_explanation.json` (override `JARVIS_MASTER_EXPLANATION_PATH`), repo-local path rejection, and atomic `fsync` + `os.replace` writes.
- Added `jarvis explain [symbol] [--interval] [--question] [--save] [--format text|json]`; it loads the latest saved snapshot, never fetches Twelve Data, and saves only when `--save` is passed.
- Added `MasterAgent.explain_payload()` and a shared `GoldAgent._explain_messages()` seam, so saved-payload explanations use the same prompt, synthesis injection, generation, and deterministic fallback as `ask --agent master`.
- Dashboard now computes the deterministic specialist synthesis and loads the cached explanation; freshness is exact `payload_sha256` equality. Stale caches are labeled with their source snapshot; missing caches show the manual command; model text is HTML-escaped; the dashboard still never calls the model or writes state.
- Restored stored outcomes after the Twelve Data recovery: `review outcomes --limit 500 --horizons 1,5,10,20 --save` saved 244 rows across 61 snapshots (38 `+1d` complete, 23 pending, 0 unavailable).
- Added 29 tests (cache validation/atomic round-trip/repo guard, saved-payload agent path, CLI save/JSON/error states, dashboard fresh/stale/missing/escaped states); 413 tests pass; `scripts/check.ps1` passes. Live `explain --save` generated snapshot #65 and the dashboard showed `fresh=True`; a later monitor snapshot correctly showed the cache as stale. Visually checked at 1440 px and 500 px. Added ADR-036.

### 2026-12-10 - Phase 16: deterministic specialist panel + master synthesis
- Added `jarvis_ext/specialists/`: four deterministic views derived from one saved `gold_snapshot` payload (`technical`, `usd_rates`, `events_context`, `risk_regime`), each with availability, stance, 0-3 strength, evidence, and caveats. Events/news/releases are always context-only; risk is a modifier, not a directional call.
- Added `MasterSynthesis`: copies the snapshot bias/confidence, reports `aligned`/`mixed`/`opposed`/`non_directional`/`insufficient` consensus, strongest/weakest evidence, conflicts, uncertainties, and what-would-change. It never averages stances or re-decides; non-directional snapshots stay non-directional.
- Added `MasterAgent` (`ask --agent master`), subclassing `GoldAgent` for the same single `gold_snapshot` prefetch and one explanation call, with the synthesis JSON injected alongside the snapshot. Invalid synthesis degrades to snapshot-only explanation; metadata includes `consensus`.
- Added offline `jarvis synthesize [symbol] [--interval] [--format text|json]` over the latest saved snapshot; it never fetches. `doctor` now reports `agent.master`; `_cmd_ask` enables `gold_snapshot` for `master` by default.
- Added 29 tests (specialist analysis/render, master agent, CLI synthesize/doctor/ask); 384 tests pass; `scripts/check.ps1` passes. Live `synthesize` on saved snapshot #60 reported `non_directional` and did not invent a directional call. Added ADR-035. Committed as `e016d25`.

### 2026-12-10 - Fix: outcome saves no longer downgrade on source failures
- `SnapshotStore.save_outcomes` now applies a monotonic conflict update: an incoming `unavailable` cannot replace a stored `complete`/`pending` row, and `pending` cannot replace `complete`; updates still flow upward and complete rows can be recomputed. It returns the actual changed-row count.
- Root cause: a Twelve Data outage made a review run produce 240 `unavailable` rows that overwrote 23 complete and 165 pending measurements. The lost rows are recomputable from saved snapshots once the source returns.
- Added `test_store_does_not_downgrade_outcomes_to_unavailable`; 355 tests pass; ADR-034.

### 2026-12-10 - Ops: outcome-review task re-registered at 1,5,10,20
- Re-registered `JARVIS Gold Outcome Review` from an elevated shell; its action now runs `review outcomes --limit 500 --horizons 1,5,10,20 --save`. A manual trigger at `22:29` on 2026-12-09 returned `LastTaskResult=0` and stored 188 rows across 47 snapshots (47 per horizon).
- The `2026-12-10 07:00` review slot was missed (`NumberOfMissedRuns=1`, next `2026-12-11 07:00`), so snapshots #48-60 have no outcome rows yet.
- Live monitor check at `~10:54 IST` showed 60 history records and Twelve Data failures in error backoff (`LastTaskResult=1`); no code change was made for the transient source failure.
- Restarted the read-only dashboard to confirm the analytics panels (PID `5292`, `/healthz` OK).

### 2026-12-09 - Phase 15: deterministic outcome analytics
- Added `jarvis_ext/review/analytics.py`: Wilson 95% intervals, confidence calibration, cross-field pattern summaries, and per-horizon analytics over stored `snapshot_outcomes`. Everything is read-only, stdlib-only, and offline; it never fetches price data or writes state.
- Added `review analytics [--horizons] [--min-samples] [--symbol] [--format text|json] [--json]`; it reads the local outcome table and never saves or fetches. Below the directional-sample threshold it explicitly reports `insufficient (n<...)` instead of a meaningful hit rate.
- The dashboard outcomes panel now shows calibration and context-pattern tables (horizon, confidence/pattern, complete, hits, hit rate, 95% CI, sample adequacy) and serializes them under `outcomes.analytics` in `/api/dashboard.json`.
- The daily `JARVIS Gold Outcome Review` task now computes `--horizons 1,5,10,20`; re-registration is elevated and documented in `HANDOFF.md`.
- Added 13 tests (analytics unit + CLI read-only + dashboard rendering); 354 tests pass; `scripts/check.ps1` passes. Live analytics read 78 stored rows across +1d/+5d with no directional calls yet. Added ADR-033. Committed as `3e60956`.

### 2026-12-09 - Docs: pickup refresh for dashboard chart slice
- Refreshed `HANDOFF.md`, `PROGRESS.md`, `TODO.md`, `TASKS.md`, and `ROADMAP.md` to the live state observed at `2026-12-09 21:06 IST`: 44 history records, latest `#44 no_clear_direction/low`, 24/700 credits, last success `20:30`, last attempt `21:00`, last error `20:07`, 78 outcomes across 39 snapshots, and `#40-44` unreviewed.
- Recorded the running dashboard at `http://127.0.0.1:8765/` (PID `17984`, `/healthz` OK) plus the manual start command and the docs-only no-restart rule; both scheduled tasks remain `LastTaskResult=0`.
- Added dashboard context to `AGENTS.md` and `PROJECT_MASTER.md`; removed stale chart/test-count references from `ARCHITECTURE.md` and `DECISIONS.md`. Committed as `6187dae`.

### 2026-12-09 - Phase 1: dashboard price chart and table polish
- Added a server-rendered SVG price path from saved snapshot closes, with `?window=12|24|48|all` filtering (default 24) and a 60-record load cap. The chart shows window change, low/high, time range, and latest close; it uses no JavaScript, chart library, fetch, or external asset.
- Polished tables with keyboard-focusable scroll regions, ARIA labels, a sticky first column, a mobile scroll hint, wrapped outcome verdicts, and a 12-row cap on the recent-snapshots table while the chart can use up to 60 loaded snapshots.
- Added chart/filter/server-query tests; 341 pytest tests pass; `scripts/check.ps1` passes. Visually verified at 1440 px and 500 px. Committed as `a8b25ad`.

### 2026-12-09 - Phase 1: read-only local dashboard
- Added `jarvis_ext/ui/`: `DashboardData` assembly, server-rendered HTML, CSS, and a stdlib `ThreadingHTTPServer` bound to IPv4 loopback. No FastAPI/uvicorn dependency and no external assets, fonts, or CDNs.
- Added `jarvis dashboard [--host 127.0.0.1] [--port 8765] [--refresh-seconds 20]` with `/`, `/api/dashboard.json`, `/static/dashboard.css`, and `/healthz`.
- The dashboard reads local snapshot history, stored outcomes, alert conditions, monitor state, Windows task health, and launcher activity. It is read-only: it never fetches data, changes bias/confidence/WAIT, sends alerts, or executes trades.
- Rendered snapshot, news, calendar, evidence, change, and error text is HTML-escaped; responses send CSP, `nosniff`, `X-Frame-Options: DENY`, and no-referrer headers.
- Added `AlertCondition.severity`/`record_id` to the public state view and `AlertStateStore.list_conditions()` for newest-first dashboard reads.
- Added 9 dashboard tests; 340 pytest tests pass; `scripts/check.ps1` passes. Visual smoke-checked with headless Edge at 1440 px and 500 px; the 390 px Edge capture is limited by Edge's minimum layout width, not the dashboard. Committed as `ae15511`.

### 2026-12-09 - Phase 1: automatic review catch-up verified
- `JARVIS Gold Outcome Review` missed its 07:00 slot while the laptop was unavailable; `StartWhenAvailable` caught up at 13:33 local (`LastTaskResult=0`, `NumberOfMissedRuns=0`).
- The catch-up stored 78 outcome rows across all 39 snapshots: 23 complete `+1d`, 16 pending `+1d`, and 39 pending `+5d`; no snapshot is unreviewed.
- Recorded that 07:00 is best-effort while asleep because `WakeToRun` is false; no task or code change was needed. Committed as `f92e0b0`.

### 2026-12-09 - Docs: pickup-state refresh
- Refreshed `HANDOFF.md`, `PROGRESS.md`, `TODO.md`, and `TASKS.md` to the live state observed at `2026-12-09 13:33 IST`: 39 history records, 4/700 monitor credits today, 331 tests, and 58 stored outcome rows across 29 snapshots before the catch-up entry above.
- Recorded the review-task miss: `JARVIS Gold Outcome Review` had not run at `2026-12-09 07:00` despite `StartWhenAvailable` (`NumberOfMissedRuns=1`); this was superseded minutes later by the automatic catch-up entry above.
- Clarified current task actions and dates: both tasks run hidden through `pythonw.exe`; the 2026-12-06 heartbeat registration is historical; ADR-030 supersedes the PowerShell action, not the schedule.
- Added the shared-history concurrency caveat: the 07:00 review can overlap a monitor heartbeat, and WAL plus `busy_timeout=5000` is the only mitigation.
- Added the next action: ask the user to choose outcome analytics vs the next approved slice. Committed as `9182ee5`.

### 2026-12-07 - Phase 1: snapshot outcome review
- Added `jarvis_ext/review/`: `OutcomeParameters`, `OutcomeEngine`, text/JSON rendering, horizon parsing, summary by horizon, and grouping by bias/confidence/regime/event risk.
- Baseline date comes from the saved payload's `technical.as_of`, falling back to `generated_at`; baseline close is the saved snapshot close. A horizon is the daily bar exactly N rows after the baseline. Daily bars dated on or after `fetched_at` are excluded as potentially partial or future. Statuses are `complete`, `pending`, and `unavailable`; a missing future target is pending until enough bars arrive.
- Directional hit rate counts only `buy_bias` and `sell_bias`; `wait` and `no_clear_direction` are reported separately. Review never changes bias, confidence, `missing`, WAIT, alerts, monitoring, or prompts.
- Extended local history to schema `user_version=2` with `snapshot_outcomes`, upserts by `(snapshot_id, horizon_days)`, v1-to-v2 migration on the next write, read-only v1 compatibility, and orphan pruning with snapshot retention.
- Added `review outcomes --limit 500 --horizons 1,5 [--save] [--format text|json] [--json]`. Saving is opt-in; one daily price series is fetched per symbol (`outputsize=5000`).
- Added 20 engine/store/CLI tests; 330 pytest tests pass; `scripts/check.ps1` passes.
- Live verification: full saved history (27 snapshots) produced 54 outcomes; `--save` upserted all 54. Four `+1d` outcomes completed (all non-directional), 50 outcomes remain pending, and no `+5d` outcome completed. The source currently includes weekend daily rows, so horizons are bar counts, not strict exchange-session days; daily bars dated on or after `fetched_at` are excluded. ADR-029 records this caveat.

### 2026-12-08 - Phase 1: outcome-review hardening
- Code-review fixes committed as `5af1914`: shared outcome group-field labels, shared positive-int validation, current-day partial-bar exclusion, missing target now pending, split migration/prune tests, read-only v1 listing coverage, and `--format json` CLI coverage.
- Re-ran the live review after the fixes across full history: 54 outcomes across 27 snapshots, 4 completed `+1d`, 50 pending, 0 completed `+5d`, 0 unavailable; `--save` upserted all 54.
- Second review pass committed as `b4ae613`: a current-day baseline with no completed bars now returns `pending` instead of `unavailable`, and docs clarify that the exclusion covers bars dated on or after `fetched_at`.

### 2026-12-08 - Phase 1: hidden scheduled tasks + daily outcome refresh
- Added `scripts/run-jarvis-task.pyw` and switched `JARVIS Gold Monitor` from `powershell.exe` to `pythonw.exe`, so scheduled runs no longer open a console window. Launcher output is appended to `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log`.
- Added `scripts/install-review-task.ps1` and registered `JARVIS Gold Outcome Review`, which runs `review outcomes --limit 500 --horizons 1,5 --save` daily at 07:00 local time with `StartWhenAvailable` and `IgnoreNew`.
- Re-registered both tasks elevated. Monitor heartbeat remains 15 minutes and `LastTaskResult=0`; the review task was manually triggered, returned `LastTaskResult=0`, and refreshed outcomes.
- Live state after the change: 29 snapshots, 58 stored outcomes, 4 completed `+1d`, 54 pending, 0 completed `+5d`. Committed as `9723702`.
- Code-review fixes committed as `bdbf10f`: shared `scripts/scheduled-task-common.ps1` for `pythonw.exe`/launcher resolution, uninstall, and principal setup; `scripts/check.ps1` now py-compiles and lints the launcher; added a launcher smoke test that runs `--help` and checks the log. 331 tests pass; both installers parse and pass `-WhatIf`; registered tasks unchanged and still `LastTaskResult=0`.

### 2026-12-07 - Phase 1: deterministic Gold specialist agent
- Added `jarvis_ext/agents/gold.py` and registered `GoldAgent` as `gold`; it subclasses `ToolUsingAgent` but executes exactly one `gold_snapshot` call (`action=snapshot`, `symbol=XAU/USD`, `interval=1day`, `outputsize=250`).
- Missing tool, tool failure, or unreadable payload stops before model generation and returns an honest error. A valid snapshot gets one strict system-prompted model call at temperature 0.2, with prior non-system conversation and the snapshot JSON as the only source of truth; think tags are stripped and empty/failed output uses a deterministic fallback.
- Added `agent.gold` to `doctor`; `ask --agent gold` now enables `gold_snapshot` by default when `--tools` is omitted. `simple` remains the default agent.
- Added 9 agent tests covering registration, one-shot prefetch, prompt/context, tool failure, missing tool, invalid payload, empty output, model failure, and think-tag stripping; 310 pytest tests pass; `scripts/check.ps1` passes.
- Live verification: `doctor` reported `agent.gold: registered` and `engine: llamacpp healthy`; `ask --agent gold` returned a grounded WAIT briefing and stated there were no explicit contradictions; the test llama-server (PID 2656) was stopped afterward. ADR-028 added; committed as `ba3a138`.
- Review fixes (`efd6ff1`): force temperature through constructor kwargs instead of clobbering it after `super()`, share snapshot constants, extract JSON decoding, rename ambiguous helpers, report `turns=0` on no-model paths, and add doctor/CLI tests; 310 tests pass.

### 2026-12-07 - Phase 1 close-out: tooling, timeout coverage, live verification
- Added `pyproject.toml` with ruff (`py311`, line length 88) and pytest (`tests/` only, `openjarvis/src` + repo root on `pythonpath`) configuration.
- Added `scripts/check.ps1`: sets `PYTHONPATH`, runs `compileall`, `ruff`, and pytest, and propagates failures.
- Added snapshot-level timeout coverage: primary price timeout surfaces a tool error; macro quote timeout degrades to `WAIT` with missing/warnings; monitor snapshot timeout records `last_error`, spends no credits, and backs off with `error_backoff`.
- Live verification: `monitor status` showed an open session, `due=no (interval)`, 8 history records, 16/700 credits, and last success `2026-12-07T10:23:34+00:00`; `monitor run --check` skipped correctly; `JARVIS Gold Monitor` is healthy (`LastTaskResult=0`); `doctor` reported tools registered but llama-server was not running.
- 298 pytest tests pass; `scripts/check.ps1` passes.

### 2026-12-06 - Phase 1: alert priority tiers and escalation
- Added `AlertPriority` (`info`/`normal`/`high`/`critical`), priority mapping, and `Alert.priority`/`AlertReport.suppressed_priority`.
- Added routing: JSONL log minimum `info`, Telegram minimum `high`; the local log remains the guaranteed delivery path.
- Added per-tier cooldowns (critical 60, high 360, normal 720, info 1440 minutes) and persistent escalation after three cooldown suppressions, one tier per escalation, a 120-minute floor, capped at critical; no recovery notices yet.
- Added `alert_conditions` and a `priority` column on `alert_deliveries` (schema v2) with a v1→v2 migration on the next write; `AlertStateStore.ensure_schema()` runs before priority-aware reads. A failed higher-priority delivery does not mark the condition sent.
- Moved alert policy keys from `[monitor]` to `[alerts]` (`min_severity`, `notify_on_first_run`, `log_min_priority`, `telegram_min_priority`, per-tier cooldowns, escalation settings); unknown keys are rejected. `monitor status` now reports priorities, cooldowns, escalation, and conditions.
- Added ADR-027 and updated architecture, roadmap, tasks, todo, project status, and handoff; 294 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` are clean.
- Review fixes (`9f54861`): escalation resets to the freshly evaluated tier after a successful send; the escalation floor uses the latest send or escalation; `notify_on_first_run` no longer requires a blackout; escalation settings cannot be disabled; delivery state is keyed per priority so per-tier cooldowns and failed higher-priority retries work; added reset/floor/migration tests; 295 tests pass.

### 2026-12-05 - Phase 1: adaptive session-aware monitoring
- Added `jarvis_ext/monitor/schedule.py`: deterministic due policy (first run, high-impact event hot window, market closed, daily credit budget, error backoff, stale catch-up, base interval), America/New_York session gating with a DST-aware fallback, and `--check`/`--force`/`--ignore-budget` behavior.
- Added `jarvis_ext/monitor/state.py`, `paths.py`, and `errors.py`: local SQLite monitor state (schema `user_version=1`) for runs/credits/last attempt/success/error, `JARVIS_MONITOR_STATE_DB`, and a repository-path guard.
- Added `[schedule]` defaults and `MonitorConfig.schedule`; `MonitorRunner` now records success/skip/error and returns the schedule decision, skipped flag, and configured per-run credits.
- `monitor run` gained `--check`, `--force`, and `--ignore-budget`; `monitor status` reports session, due reason, next due/event, runs, credits, and last attempt/success/error.
- Updated `scripts/install-monitor-task.ps1` to a 15-minute heartbeat default (`-HeartbeatMinutes`, alias `-IntervalMinutes`). The registered task was still at 30 minutes at the time because the elevated re-registration was canceled at UAC; it was re-registered on 2026-12-06.
- Added `tests/test_schedule.py` and updated monitor/CLI tests; 284 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` are clean.
- Live verification: a scheduled run saved history record #4 and monitor state with 4 credits; an immediate manual `monitor run` and `monitor run --check` skipped with `market_closed`.
- Review fixes (`db98c9b`): due-gate order now matches the approved order (first run, hot, closed, budget, error, force, stale, base); `--force` respects the budget and a recent error backoff; removed the blackout-without-event hot trigger; credits use the configured `credits_per_run`; added a DST-aware fallback and shared UTC helpers; added CLI `--check`/`--force` and runner skip tests.
- Added ADR-026 and updated architecture, roadmap, tasks, todo, project status, and handoff. Committed as `b30d136`; review fixes `db98c9b`.

### 2026-12-06 - Re-registered monitor task at 15-minute heartbeat
- Re-ran `scripts/install-monitor-task.ps1` elevated; `JARVIS Gold Monitor` is `State=Ready`, the time trigger repeats every `PT15M`, and a manual run returned `LastTaskResult=0`.
- `monitor status` confirmed the scheduled run used the new code: `last_reason=market_closed`, `last_skip_at=2026-12-06T04:10:05+00:00`, history still at 4 records, 0 credits spent.
- Updated handoff/progress/tasks/todo/architecture/roadmap/ADR-026 status to reflect the active 15-minute heartbeat.

### 2026-12-05 - Verification: scheduled monitor task and live run
- Registered the Windows Task Scheduler job `JARVIS Gold Monitor` (at logon plus 30-minute repetition, `StartWhenAvailable`, `IgnoreNew`) after an elevated run; confirmed `State=Ready` and the expected action/triggers.
- Triggered one scheduled execution: `LastTaskResult=0`, history advanced from 2 to 3 records, and `monitor status` reported the new snapshot with 0 pending alerts (low severity; first-run alerts disabled).
- Manual live runs saved history: `monitor run --dry-run` wrote nothing, and `monitor run --no-alert`/`monitor run` saved snapshots. One first-attempt Twelve Data fetch failed transiently and succeeded on retry.
- Fixed `scripts/install-monitor-task.ps1` to fail loudly (`-ErrorAction Stop` plus a post-registration lookup) instead of printing "Registered" after an `Access is denied` error.
- Task registration requires an elevated shell on this machine (non-elevated `Register-ScheduledTask` and `schtasks` both return access denied). Telegram live delivery remains unverified (disabled/not configured).

### 2026-12-05 - Phase 1: scheduled monitoring and local-first alerts
- Added `jarvis_ext/monitor/`: TOML-backed `MonitorConfig`/`MonitorParameters`, validation, and `MonitorRunner` for one-shot build/save/change/alert orchestration.
- Added `jarvis_ext/snapshot/run.py::build_snapshot()` as the shared composition root; `snapshot` now uses it.
- Added `jarvis_ext/alerts/`: high-severity-only `AlertPolicy`, SHA-256 change fingerprints, per-fingerprint cooldown, SQLite pending/sent delivery state with retries, JSONL `LogAlertSink`, optional `TelegramAlertSink`, and default path guards.
- Added `jarvis monitor run` (`--dry-run`, `--no-alert`, `--format`) and `jarvis monitor status` (`--format`), plus `[monitor]`/`[alerts]` config defaults.
- Added `scripts/install-monitor-task.ps1` for Windows Task Scheduler: at-logon plus 30-minute repetition, `StartWhenAvailable`, `IgnoreNew`, limited interactive principal, `-WhatIf`, and `-Uninstall`.
- Alerts are notification-only and outside `gold_snapshot_v5`; defaults are high severity only, 360-minute cooldown, no first-run alert, local log always attempted, Telegram opt-in and disabled by default.
- Added policy/state/sink/service/config/runner/CLI tests; 246 pytest tests pass; `ruff check jarvis_ext tests` and `compileall` pass. Live temp-DB `monitor run` saved history and `monitor status` read it back; dry run wrote nothing; duplicate/no-change runs produced no alert. Telegram live send and actual task registration were not verified.
- Added ADR-025 and updated architecture, roadmap, tasks, todo, project status, and handoff. Committed as `80a8513`; handoff documentation as `c3bc0ea`.

### 2026-12-04 - Phase 1: local snapshot history (opt-in, offline)
- Added `jarvis_ext/history/`: SQLite-backed `SnapshotStore`, `SnapshotHistoryRecord`, `SnapshotChange`, path resolution, record conversion, and deterministic change detection.
- `snapshot --save` is opt-in; `history` lists recent records and latest changes in text or JSON (`--json` alias included). Normal snapshots remain read-only.
- The database defaults to `get_data_dir()/snapshot_history.sqlite3`, honors `JARVIS_SNAPSHOT_DB`, uses schema `user_version=1`/WAL, deduplicates by payload hash, and keeps 500 records by default. Repo-local paths are rejected, and read-only history reads do not create a database. It never feeds the decision path.
- Added store, record, change, path, and CLI tests; 224 pytest tests pass.
- Live temp-DB verification: `snapshot --save` saved one `gold_snapshot_v5` record and `history`/`history --json` read it back with no warnings.
- Added ADR-024 and updated architecture, roadmap, tasks, todo, project status, and handoff. Committed as `0944a90`; review fixes `dcebe30`.

### 2026-12-04 - Phase 1: observed post-release moves (context-only)
- Added `jarvis_ext/snapshot/reactions.py`: deterministic 15-minute `XAU/USD` post-release moves, completed bars only, baseline before the release, first completed bar at or after each 30m/2h endpoint, configurable windows, stale/pending/unavailable states, and overlap detection.
- Added `ReactionParameters`/`ReactionPoint`/`ReleaseReaction`; `ReleaseSurprise.reaction` is optional. Rules are now `gold_snapshot_v5`.
- Post-release moves are context only: they never enter required `missing`, never force WAIT, and never change bias or confidence. Intraday failure adds a quality warning only.
- `gold_snapshot` fetches one 15-minute series only when releases exist (one extra Twelve Data credit) and degrades cleanly on failure. Added `surprises --with-reactions` as an opt-in CLI path.
- Added text/JSON rendering and tool metadata (`reaction_events`, `reactions_available`).
- Added reaction evaluator, snapshot, tool, and CLI tests; 208 pytest tests pass. Live `surprises --limit 2 --with-reactions` and `snapshot --format text` returned complete observed moves with overlap labels and no warnings.
- Added ADR-023 and updated architecture, research, roadmap, tasks, todo, project status, handoff, and open questions. Committed as `e2b9097`.

### 2026-12-04 — Phase 1: economic release surprises (context-only)
- Added `jarvis_ext/data/releases.py`: provider-neutral `ReleaseProvider`/`ReleaseEvent`/`ReleaseResult` and keyless `BiquoteReleaseProvider` for high-impact USD releases. The provider validates currency/impact/lookback, requests exact-time indicator rows, normalizes UTC timestamps, requires numeric actuals, dedupes by event ID, and reports skipped approximate/malformed rows as warnings.
- biquote is free and keyless with a reported 15,000 requests/minute per IP and roughly 90 days of history; it is a third-party aggregator with no SLA, not official consensus data. Responses use `eventId`/`id`, `time`, `name`, `importance`, `actual`, `forecast`, `previous`, `revisedPrevious`, `unit`, `multiplier`, `digits`, `timeMode`, and source fields. `revisedPrevious` is used only when present; the observed `revision` counter is ignored.
- Added deterministic `jarvis_ext/snapshot/surprises.py` and `SurpriseContext`/`ReleaseSurprise`/`SurpriseParameters`: actual-versus-forecast direction (`above`/`below`/`in_line`/`unknown`), rounded difference and percent difference, previous change, revised-previous change, recency filtering, recency/absolute-surprise ranking, and a configurable max event count (default 8).
- Gold Snapshot rules are now `gold_snapshot_v4`: recent high-impact USD release surprises are context only. They never enter required `missing`, never force WAIT, and never change bias or confidence. Provider failures add a quality warning only; a valid empty result remains available.
- Added `surprise_context` to JSON/text output, `surprises_available` to quality, release sources to the snapshot source list, and `GoldSnapshotTool` release-provider injection/lifecycle. Added the `surprises` CLI (`--lookback-hours`, `--limit`).
- Added release adapter, surprise evaluator, snapshot, tool, and CLI tests; 192 pytest tests pass. Live `surprises --lookback-hours 72 --limit 8` returned 8 releases from biquote; live `snapshot --format json` returned `gold_snapshot_v4` with 8 surprises and no warnings.
- Added ADR-022 and updated architecture, research, progress, todo/tasks, handoff, roadmap, and open questions.
- Applied release-surprise code-review fixes: date-only row times and date-only event timestamps are rejected, missing/unknown importance is ignored instead of warned as malformed, surprise direction uses the unrounded difference, events sort by parsed instants, and text output includes the third-party source caveat and revised-previous change.

### 2026-12-04 — Phase 1: news context (RSS-first, context-only)
- Added `jarvis_ext/data/news.py`: provider-neutral `NewsProvider` with `RSSNewsProvider` (RSS 2.0, RSS 1.0/RDF, Atom, BOM, RFC-822/ISO-8601 dates, HTML-to-text, URL canonicalization/tracking removal, dedupe, recency filtering, per-feed warnings) and optional `GDELTNewsProvider` with HTTP 429 handling.
- Default RSS set is zero-cost and verified live: Federal Reserve monetary-policy releases, BLS CPI, BLS Employment Situation, BEA, CNBC Economy, and Forexlive (redirects to investinglive). GDELT remains optional and is not in the default composition.
- Added `jarvis_ext/snapshot/news.py`: deterministic relevance scoring, eight keyword categories, dedupe, ranking, recency filtering, and an available-empty/unavailable distinction.
- Gold Snapshot rules are now `gold_snapshot_v3`: news is headline context only. News warnings are quality warnings; unavailable news never enters required `missing`, never forces WAIT, and never changes bias or confidence.
- Added `news_context` to JSON/text output, `news_available` to quality, and news sources to the snapshot source list. Added the `news` tool (`headlines`) and `news` CLI (`--hours`, `--limit`); doctor/config wiring updated.
- CLI JSON output is ASCII-escaped so redirected output remains valid JSON on Windows despite curly quotes and other feed Unicode.
- Added provider/context/snapshot/tool/CLI/config tests; 177 pytest tests pass. Live `news --hours 24 --limit 5` returned 5 headlines with no feed warnings; live `snapshot --format json` returned `gold_snapshot_v3` with news context and no warnings.
- Code-review fixes: titles are HTML-sanitized like summaries; a snapshot built without news no longer emits a spurious warning; text output renders every selected headline (up to the context limit); title-key dedupe is shared between the adapter and snapshot context.
- Added ADR-021 and updated architecture, research, progress, todo/tasks, handoff, project status, roadmap, and open questions.

### 2026-12-04 — Phase 1: multi-timeframe context
- Added `TimeframeContext` and weekly/4H context to the Gold Snapshot; bumped rules to `gold_snapshot_v2`. Daily remains the decision timeframe.
- Weekly context: a usable, complete strong opposing trend vetoes to WAIT; missing/incomplete weekly caps confidence at medium without forcing WAIT; weak/neutral weekly has no effect.
- 4H context: opposing trend or momentum adds a contradiction/warning only; it never changes bias or confidence. 4H uses a ~80-hour staleness threshold for weekend/holiday tolerance.
- `gold_snapshot` now fetches 250 daily, weekly, and 4H `XAU/USD` bars; weekly/4H always use a fixed 250-bar context request. Weekly/4H fetch, validation, interval, symbol, or quality failures degrade to warnings; only daily failure is fatal.
- Twelve Data `/time_series` now sends `timezone=UTC`; Basic-plan 250-bar depth for `1week` and `4h` was verified live.
- Text and JSON output include weekly/4H context; tool metadata exposes both alignments.
- Added multi-timeframe tests (weekly veto, missing/incomplete weekly cap, 4H warning-only, staleness override, validation, rendering) plus tool/adapter coverage; 158 pytest tests pass.
- Live `snapshot --format json` returned `gold_snapshot_v2` with 250-bar weekly/4H contexts and no warnings.
- Added ADR-020 and updated architecture, research, progress, todo/tasks, handoff, project status, and roadmap.

### 2026-12-03 — Phase 8: economic calendar + event risk
- Added `jarvis_ext/data/calendar.py`: provider-neutral `CalendarProvider`/`CalendarEvent`, ShowMyTrades primary, FXMacroData USD fallback, UTC normalization, text sanitization, date-only/tentative handling, and fallback only on provider failure/malformed data.
- Added `jarvis_ext/snapshot/events.py` and integrated deterministic event risk into the Gold Snapshot: missing calendar → WAIT; high-impact USD within ±30 minutes → blackout/WAIT; within 24 hours → elevated and confidence capped at medium; released events are context-only.
- Added the `economic_calendar` tool, `calendar` CLI, calendar provider injection into `gold_snapshot`, doctor/config wiring, and `generated_at` support for deterministic event windows.
- Calendar rules avoid invented times for date-only/tentative events and treat a non-empty `actual` as released even when the provider still says scheduled.
- Snapshot fetches high-impact events only; the `economic_calendar` tool defaults to high/medium. External calendar text is normalized and truncated.
- Added calendar/event-risk tests and updated snapshot/tool/config tests; 146 pytest tests pass.
- Live verified: `calendar --hours 24 --impact high,medium --lookback-hours 6` returned 18 events; `snapshot --format json` completed with event risk integrated.
- Added ADR-019 and updated architecture, research, open questions, progress, todo/tasks, handoff, project status, and roadmap. FXMacroData ToS and ShowMyTrades attribution remain open.
- Committed as `9e30f66`.

### 2026-12-03 — Gold Snapshot v0 review fixes
- Same-direction Gold/DXY or Gold/US10Y now produces neutral evidence plus a hard macro-conflict veto; it can never confirm a BUY/SELL bias. Added a regression test for a strong bullish trend with a down bar and same-direction macro.
- `gold_snapshot` always returns JSON, including failures; unexpected errors include only the exception type.
- Tool enforces XAU/USD, `1day`, and at least 250 requested bars; `min_technical_confirmations` is constrained to 2-3.
- US2Y is context-only: same-direction moves are surfaced in evidence/contradictions without changing the decision.
- DXY no longer reports meaningless change_bps; macro keys are shared between the engine/tool; alerts/history are labeled unavailable; architecture status headings distinguish IMPLEMENTED subsets from PLANNED work.
- Added regression tests for non-gold symbols, sub-250 requests, and JSON tool errors; 111 tests pass. Committed as `4c0a4ff`.

### 2026-12-03 — Phase 1: Gold Snapshot v0
- Added `jarvis_ext/snapshot/` (`types`, deterministic `engine`, text `format`) and the `gold_snapshot` tool; added `snapshot` CLI (text default, `--format json`) and enabled `gold_snapshot` in config.
- Gold Snapshot v0 consumes 250 daily `XAU/USD` bars plus DXY (Yahoo proxy) and US2Y/US10Y (FRED primary, Yahoo fallback); it returns `BUY BIAS` / `SELL BIAS` / `WAIT` / `NO CLEAR DIRECTION` with confidence, evidence, contradictions, missing inputs, limitations, and sources.
- Conservative `gold_snapshot_v1` rules: BUY/SELL requires a strong trend + at least two of momentum/structure/breakout + at least one confirming DXY move (>=0.20%) or US10Y move (>=4.0 bps), with no contradiction. Missing required macro, stale/insufficient Gold data, extreme volatility, or high volatility without a strong trend veto to WAIT; US2Y is context-only; same-direction Gold/DXY or Gold/yields is a contradiction.
- Added 22 engine/tool/CLI/config tests; 108 pytest tests pass. Live `snapshot` verified as `NO CLEAR DIRECTION`, with DXY 105.01 and FRED US2Y/US10Y; no news/calendar claims.
- Added ADR-018; updated architecture, progress, todo/tasks, and handoff.

### 2026-12-02 — Phase 1: FRED yields adapter
- Added `jarvis_ext/data/fred.py` (`FredMacroProvider`) using the public FRED `fredgraph.csv` endpoint; no key or new dependency.
- FRED is now the primary yields source: `US2Y→DGS2`, `US5Y→DGS5`, `US10Y→DGS10`, `US30Y→DGS30`, `US13W→DTB3` (3-month T-bill, discount basis, labeled); Yahoo is the fallback and remains the DXY primary.
- Added `FallbackMacroProvider`; FRED is daily-only, skips blank/malformed rows, and accepts finite negative yields/spreads via `validate_macro_quote`/`validate_macro_series`.
- `US2Y` falls back to Yahoo `2YY=F` (2-year T-note yield futures), labeled distinctly from FRED `DGS2`; FRED terms verified for personal, non-commercial use with attribution and no bulk extraction.
- Review fixes: series `as_of`, percent-change suppression for non-positive bases, CLI/composition tests, and shared macro validation/metadata helpers.
- Verified live `US10Y` 5.06%, `US2Y` 4.84%, `US30Y` 5.41%, `US13W` 4.22%, `DXY` 105.039; 86 pytest tests pass.
- Added ADR-017; updated architecture, research, open questions, task state, and handoff.

### 2026-12-02 — Documentation refresh
- Updated `PROJECT_MASTER`, `ROADMAP`, `PROGRESS`, `TODO`, `TASKS`, `RESEARCH`, and `HANDOFF` to reflect Phase 1 status, full offload, 72 tests, and the current FRED/Gold Snapshot next steps.

### 2026-12-02 — TA review fixes
- Staleness is now measured from `PriceSeries.fetched_at`, so the same series is reproducible; duplicate bars collapse in a deterministic `(timestamp, OHLC)` order.
- Percentile rank uses a midrank, so flat/equal series map to ~50 instead of 100; flat markets no longer read as extreme volatility.
- Regime precedence now favors a strong trend over breakout/high-volatility labels; breakout and volatility remain separate fields.
- Exposed `roc_fast`, `roc_slow`, and `volume_sma_period` in `TAParameters`; typed state helpers with the Literal aliases.
- `ta` CLI now reuses `TechnicalAnalysisTool` instead of duplicating validation; added tests for large gaps, high-volatility/flat regimes, duplicate-order determinism, and configurable periods; 72 tests pass.

### 2026-12-02 — Phase 1: deterministic TA engine + tool
- Added `jarvis_ext/ta/` (pure Python stdlib): `TAParameters`, `IndicatorSet`, `DataQuality`, `TechnicalAnalysis`, SMA/EMA/RSI/ATR/ADX/Bollinger/ROC, swings, support/resistance, structure, breakout/breakdown, volatility, momentum, basic anomalies, and deterministic evidence/contradictions.
- Added `technical_analysis` tool (injected `PriceProvider`) and `ta` CLI; config enables `market_price,macro,technical_analysis`.
- `analyze()` accepts descending provider bars, sorts them ascending for calculation, collapses duplicate timestamps deterministically, validates OHLC, and flags insufficient/stale/gapped data; TA never emits BUY/SELL.
- Verified live `ta XAU/USD --outputsize 250` (250 bars, bearish trend, ADX 24.9, ATR 2.21%); 67 pytest tests pass.
- FRED `fredgraph.csv` verified reachable again for `DGS2/DGS10/DGS30/DFII10/T10Y2Y/DTWEXBGS`; adapter is the next slice. Treasury CSV still 404.
- Added ADR-016 (pure-Python deterministic TA; v0 thresholds are heuristics).

### 2026-12-02 — Macro review fixes: 1-day change + interval contract
- `YahooChartProvider.quote` now requests `range=1d`, so `change`/`previous_close` are 1-day, matching `regularMarketChangePercent`.
- Yahoo intervals are normalized to the shared `1day`/`1week`/`1month` domain; invalid intervals are rejected.
- Invalid OHLC bars are rejected by `validate_series` instead of being silently rewritten.
- `YahooMacroProvider` uses `dataclasses.replace` and reports `source="yahoo_macro"`; `MacroSpec` replaces the tuple.
- Macro spec labels DXY as an unofficial/delayed proxy; honest `JARVIS/0.1 (local research)` User-Agent; 34 tests pass.

### 2026-12-02 — Phase 1: keyless DXY and Treasury yield adapters
- Added `jarvis_ext/data/yahoo.py` (`YahooChartProvider`) and `jarvis_ext/data/macro.py` (`MacroProvider` + DXY/US10Y/US30Y/US5Y/US13W mapping).
- Added `macro` tool (`quote|series`) registered on `ToolRegistry`; config enables `market_price,macro`.
- Verified live: DXY ~104.72, US10Y ~5.05%, 5-day yield series; 30 pytest tests pass.
- FRED CSV timed out and the Treasury 2026 CSV returned 404 on 2026-12-02; FRED remains the planned fallback (OPEN_QUESTIONS #11).

### 2026-12-02 — Code review fixes: provider-neutral tool + value validation
- `market_price` now depends on `PriceProvider`; `get_price_provider()` is the composition root, so adapters are injectable.
- Reject non-finite/non-positive prices and invalid OHLC bars; `to_float` rejects `NaN`/`inf`.
- Use public OpenJarvis imports (`openjarvis.tools`, `openjarvis.engine`).
- Added env-vs-credentials-file precedence tests and full config-wiring assertions; 21 tests pass.
- Recorded Twelve Data ToS/automated-access verification as `OPEN_QUESTIONS.md` #10.

### 2026-12-02 — Phase 1: engine wired + Twelve Data price adapter
- Added `jarvis_ext/` (provider-neutral `PriceProvider` + `TwelveDataProvider` + `market_price` tool), `config/jarvis.toml`, and `scripts/jarvis.ps1`.
- Wired OpenJarvis `LlamaCppEngine` to local llama.cpp (`lfm3` alias, `http://127.0.0.1:8080/v1`); `-rea off` disables thinking.
- Verified `doctor`, `price XAU/USD` (quote + 3-bar time series), and `ask` end-to-end; 15 pytest tests pass.
- Installed minimal deps `psutil` + `pyyaml` for memory context injection; key resolves from process env, `credentials.toml`, or Windows User env.

### 2026-12-02 — Twelve Data key configured
- Stored key as User env var `TWELVE_DATA_API_KEY` (not in repo).
- Verified `XAU/USD` daily time-series and quote; Basic plan (8/min, 800/day).

### 2026-12-02 — Phase 1: local model runtime verified
- Installed official llama.cpp **CUDA 12.4 build b12900** at `C:\Users\rmjaw\tools\llama.cpp-cuda` (CUDA0 = MX450 detected).
- Ran `AtomicChat/LFM3-1.7B-Uncensored-GGUF` AD-Q4_K_M: CPU ~16 t/s; full offload `-ngl 99` ~50 t/s (partial offload slower).
- Verified contexts 4K–32K at `-ngl 99` (32K = 1861/2048 MiB); default 16K.
- Verified OpenAI endpoint on `:8080` (`/health`, `/v1/models`, `/v1/chat/completions`); thinking-off reply works.
- Added `scripts/start-llama-server.ps1` and `scripts/stop-llama-server.ps1`; ADR-012.

### 2026-12-01 — Phase 0 verification complete
- Committed agent skill set: `.agents/` (14 skills) + `skills-lock.json`; gitignored machine-local `.claude/` symlink mirror (`b6555d0`).
- Verified **LFM Open License v1.0**: Apache-2.0-based; personal/research free, commercial free under $10M, attribution required (RESEARCH §9).
- Verified **llama.cpp LFM3** support requires >= v0.8.0/b11960; documented MX450 partial-offload approach (ADR-011).
- Resolved OPEN_QUESTIONS #1 (license) and #9 (skills tracking).

### 2026-12-01 — OpenJarvis cloned and verified
- Cloned OpenJarvis (shallow, `2e3203b`) to `openjarvis/`; excluded from git via `.gitignore`.
- Source-verified: `llamacpp` engine, `TaskScheduler`, `MemoryService`, `OrchestratorAgent`, MCP layer, `Jarvis` SDK, first-class Telegram channel, `fx_macro` tool.
- Recorded file-level evidence in `RESEARCH.md` §8 and `ARCHITECTURE.md`; added ADR-009 and ADR-010.

### 2026-12-01 — Project scaffold
- Added 12 project documents: `AGENTS.md`, `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `DECISIONS.md`, `RESEARCH.md`, `TASKS.md`, `CHANGELOG.md`, `OPEN_QUESTIONS.md`, `TODO.md`, `PROGRESS.md`, `HANDOFF.md`.
- Recorded verified environment facts, research findings, and ADRs 001–008.
- Planned (not implemented): OpenJarvis extension architecture, data adapters, deterministic engine, pipeline, v0 milestone.

## Initial
- Repository initialized with `JARVIS PROJECT BASE .txt` (master project prompt) and local skill set (`.agents/`, `.claude/`, `skills-lock.json`).

# HANDOFF - living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Current focus
The economic release-surprise slice is implemented end-to-end. `gold_snapshot` now also fetches recent high-impact USD releases from keyless biquote and attaches a deterministic actual-versus-forecast `surprise_context`; rules are `gold_snapshot_v4`. Release surprises are context only: they never enter required `missing`, never force WAIT, and never change bias/confidence. `surprises` CLI returns the context as JSON. 192 tests pass; live `surprises` and `gold_snapshot_v4` runs were verified with no warnings. The feature is committed as `09a5f4b`; code-review fixes are applied in the following commit.

## Next action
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
15. (Done) Economic release surprises: keyless biquote provider, deterministic actual-vs-forecast context, `gold_snapshot_v4`, `surprises` CLI; live verified; 192 tests pass; committed `09a5f4b` with code-review fixes applied.
16. Next: choose news verification/corroboration vs. release revisions/reaction.

## Next slice brief (not started)
- Release surprises are context only; do not infer gold direction, market reaction, or causality from a release.
- biquote is a third-party aggregator with no SLA; it is not official BLS/BEA consensus data. Surface that caveat and degrade gracefully.
- News remains untrusted headline context: sanitize, never let it authorize tools or override rules.
- Keep all external data out of the decision path unless a future ADR explicitly changes the rules.

## Suggested skills for next session
- `implement` - for the next Phase 1 feature slice.
- `codebase-design` - when shaping adapters/tools.
- `diagnosing-bugs` - when engine/model wiring misbehaves.
- `code-review` - before committing a larger slice.
- `handoff` - only for portable cross-harness copies (writes to %TEMP%).

## Key file pointers
- Rules: `AGENTS.md`
- Vision/constraints: `PROJECT_MASTER.md`
- Plan: `ROADMAP.md`, `TASKS.md`
- Decisions: `DECISIONS.md` (ADRs 001-022)
- Runtime scripts: `scripts/start-llama-server.ps1`, `scripts/stop-llama-server.ps1`, `scripts/jarvis.ps1`
- Extension: `jarvis_ext/`, `jarvis_ext/ta/`, `jarvis_ext/snapshot/`, `jarvis_ext/data/{calendar,news,releases,fred}.py`, `config/jarvis.toml`, `tests/`
- Findings: `RESEARCH.md`
- State: `PROGRESS.md`, `TODO.md`
- Foundation (vendored): `openjarvis/`

## Decisions already locked
LFM3-1.7B-Uncensored - llama.cpp - FRED primary yields + Yahoo fallback - DXY proxy (DX-Y.NYB primary, DTWEXBGS planned fallback) - WorldMonitor on-demand API - Twelve Data free tier - Telegram deferred - pure-Python deterministic TA - ShowMyTrades primary calendar + FXMacroData USD fallback - deterministic scheduled-event risk - daily decision + weekly/4H context - RSS-first news context, optional GDELT, never a veto - keyless biquote release surprises, context only (`gold_snapshot_v4`) - docs set of 12.

## Watch-outs
- 2 GB VRAM ceiling -> full offload `-ngl 99` is fastest; 32K ctx is tight (1861/2048 MiB), default to 16K.
- LFM3 thinks by default; the start script uses `-rea off` because PowerShell 5.1 strips quotes from `--chat-template-kwargs`.
- Twelve Data key resolves from process env -> `~/.openjarvis/credentials.toml` -> Windows User env (`winreg`); never log it.
- FRED CSV is the primary yields source and is daily-only; yields/spreads can be negative. FRED terms allow personal, non-commercial use with attribution and forbid bulk extraction; fetch one series on demand. Yahoo remains the DXY primary and the yields fallback; `US2Y` fallback is `2YY=F` futures, labeled. The Treasury CSV still 404s. Never present derived FedWatch or the DXY feed as official.
- TA thresholds are v0 heuristics; `data_quality.usable=False` (insufficient/stale) must veto bias in the pipeline. Staleness is measured from `series.fetched_at`, not wall clock.
- TA regime prefers a strong trend over breakout/high-volatility labels; read `breakout`/`volatility` separately.
- Gold Snapshot v4 uses the daily timeframe for decisions, weekly/4H for context, RSS/Atom headlines, and release surprises as context only. Weekly strong opposition vetoes; missing/incomplete weekly caps confidence at medium; 4H trend/momentum conflict, news, and release surprises are warning/context-only and never change bias or confidence. 4H staleness is ~80h (`stale_after_bars=20`) for weekend tolerance; weekly uses the shared TA threshold. It evaluates scheduled high-impact USD event risk and recent actual-vs-forecast surprises but remains FedWatch/geopolitics-blind and must not imply news verification or sentiment. BUY/SELL requires a strong trend + two technical factors + a macro confirmation, with no contradiction; same-direction Gold/DXY or Gold/yields is a contradiction. US2Y is context-only.
- Event risk: missing calendar -> WAIT; high-impact USD within +/-30 min -> blackout/WAIT; within 24h -> elevated and confidence capped at medium. Date-only/tentative events do not get invented times; non-empty actual means released and is context-only. Calendar fallback is used only on provider failure, not a valid empty response.
- News is RSS/Atom context only: unavailable news is a quality warning, not required data; it never forces WAIT and never changes bias/confidence. The six default feeds are Fed monetary policy, BLS CPI, BLS Employment, BEA, CNBC Economy, and Forexlive (redirects to investinglive). GDELT is optional and not default; a live check returned HTTP 429. Headlines are untrusted external text: sanitized/truncated, deterministic relevance/categories, never tool authorization. RSS/GDELT terms are unresolved (`OPEN_QUESTIONS` #15).
- Release surprises use keyless biquote: high-impact USD indicators with exact timestamps and numeric actuals, 72h default lookback, max 8 events. The provider ignores approximate times, missing actuals, non-USD rows, and duplicates; `revisedPrevious` is used only when present. biquote is a third-party aggregator, not official consensus data, and has no SLA; failures degrade to a context warning. Never infer bullish/bearish gold direction or causality from a release.
- No trade execution, ever.

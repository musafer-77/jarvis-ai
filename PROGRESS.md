# PROGRESS — current state snapshot

Updated every feature.

---

## Snapshot (2026-12-03)
- **Phase:** 1 — Gold Snapshot v0 implemented end-to-end
- **Status:** OpenJarvis `LlamaCppEngine` wired to local llama.cpp (`lfm3`, `:8080`); provider-neutral `market_price` + `macro` (FRED primary yields, Yahoo fallback/DXY) + `technical_analysis` + `gold_snapshot` tools; 111 pytest tests pass; live `snapshot` briefing verified as `WAIT` after the same-direction macro veto fix; `doctor`/`price`/`macro`/`ta`/`snapshot`/`ask` available.
- **Last feature commit:** `da5e9d4 feat(snapshot): add deterministic gold snapshot v0`; review fixes `4c0a4ff fix(snapshot): harden gold snapshot after review`
- **Next step:** news/economic-calendar and multi-timeframe remain planned.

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

## In progress
- Phase 1: Gold Snapshot v0 is implemented, live-verified, reviewed, and committed (`4c0a4ff`).

## Blockers
- None for now.

## Not implemented
- Most of `ARCHITECTURE.md` is still PLANNED; engine wiring, the price/macro/FRED adapters, deterministic TA, and Gold Snapshot v0 are IMPLEMENTED.

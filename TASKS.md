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

## Phase 1 — v0 "Gold Snapshot" (IN PROGRESS)
- [x] Install/configure llama.cpp + LFM3 (Q4) locally
- [x] Benchmark tok/s + RAM on this laptop
- [x] Wire OpenJarvis Engine to llama.cpp server
- [x] Price adapter (Twelve Data) with validation + `market_price` tool
- [x] Yields + DXY proxy adapter (`macro`, Yahoo keyless) + validation
- [x] FRED yields adapter (FRED primary for 2Y/5Y/10Y/30Y/13W; Yahoo fallback; daily only; negative values allowed)
- [x] Deterministic TA engine + `technical_analysis` tool (EMA/RSI/ATR/ADX/BB + regime)
- [x] TA review hardening (deterministic staleness/duplicates, midrank volatility, trend-first regime, configurable periods)
- [ ] Multi-timeframe TA context (HTF/LTF; deferred)
- [ ] Per-asset/timeframe TA threshold calibration (deferred)
- [x] Gold Snapshot v0 pipeline (observe → validate → TA → macro alignment → BUY/SELL/WAIT/NO CLEAR DIRECTION + explanation)
- [x] CLI/SDK query + console daily briefing (`snapshot`; text default, JSON option)
- [x] Tests: stale/insufficient/gap/duplicate/provider outage
- [x] Tests: conflicting signals and partial macro failure
- [ ] Tests: end-to-end network timeouts (adapter-level HTTP error tests exist)
- [ ] Add a lint/typecheck command (none configured yet)

## Phases 2–16
See `ROADMAP.md`. Each phase expands into `TODO.md` items when reached.

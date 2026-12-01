# HANDOFF — living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Current focus
Phase 1: engine wired; provider-neutral `market_price` (Twelve Data) and `macro` (keyless Yahoo DXY/yields) tools work and validate values; next are deterministic TA and the Gold Snapshot pipeline.

## Next action
1. (Done) Twelve Data key stored in User env `TWELVE_DATA_API_KEY`; `XAU/USD` verified.
2. (Done) OpenJarvis `LlamaCppEngine` → `http://127.0.0.1:8080/v1`; model alias `lfm3`; `doctor`/`ask` verified.
3. (Done) Twelve Data price adapter + provider-neutral `market_price` tool + 30 tests.
4. (Done) `macro` tool: DXY (`DX-Y.NYB`) + US10Y/US30Y/US5Y/US13W via keyless Yahoo chart feed.
5. Add FRED yields fallback when reachable; then deterministic TA and the Gold Snapshot pipeline.
6. Runtime verified: llama.cpp CUDA b12900, LFM3 AD-Q4_K_M, `-ngl 99`, ctx 16384, ~50 t/s (RESEARCH §9, ADR-012).

## Suggested skills for next session
- `implement` — for the next Phase 1 feature slice.
- `codebase-design` — when shaping adapters/tools.
- `diagnosing-bugs` — when engine/model wiring misbehaves.
- `code-review` — before committing a larger slice.
- `handoff` — only for portable cross-harness copies (writes to %TEMP%).

## Key file pointers
- Rules: `AGENTS.md`
- Vision/constraints: `PROJECT_MASTER.md`
- Plan: `ROADMAP.md`, `TASKS.md`
- Decisions: `DECISIONS.md` (ADRs 001–014)
- Runtime scripts: `scripts/start-llama-server.ps1`, `scripts/stop-llama-server.ps1`, `scripts/jarvis.ps1`
- Extension: `jarvis_ext/`, `config/jarvis.toml`, `tests/`
- Findings: `RESEARCH.md`
- State: `PROGRESS.md`, `TODO.md`
- Foundation (vendored): `openjarvis/`

## Decisions already locked
LFM3-1.7B-Uncensored · llama.cpp · DXY proxy (DX-Y.NYB + DTWEXBGS) · WorldMonitor on-demand API · Twelve Data free tier · Telegram deferred · docs set of 12.

## Watch-outs
- 2 GB VRAM ceiling → full offload `-ngl 99` is fastest; 32K ctx is tight (1861/2048 MiB), default to 16K.
- LFM3 thinks by default; the start script uses `-rea off` because PowerShell 5.1 strips quotes from `--chat-template-kwargs`.
- Twelve Data key resolves from process env → `~/.openjarvis/credentials.toml` → Windows User env (`winreg`); never log it.
- The Yahoo chart endpoint is unofficial/delayed; FRED/Treasury CSV were unreachable on 2026-12-02. Never present derived FedWatch or the DXY feed as official.
- No trade execution, ever.

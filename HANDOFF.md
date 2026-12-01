# HANDOFF — living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Current focus
Phase 1: local model runtime is working; next are the first data adapters and engine wiring.

## Next action
1. (Done) Twelve Data key stored in User env `TWELVE_DATA_API_KEY`; `XAU/USD` verified.
2. Wire OpenJarvis `LlamaCppEngine` → `http://127.0.0.1:8080/v1` (start via `scripts/start-llama-server.ps1`).
3. Build price/yields/DXY adapters with validation + fallback.
4. Runtime verified: llama.cpp CUDA b12900, LFM3 AD-Q4_K_M, `-ngl 99`, ctx 16384, ~50 t/s (RESEARCH §9, ADR-012).

## Suggested skills for next session
- `implement` — when starting Phase 1 build work.
- `codebase-design` — when shaping `jarvis_ext/` modules.
- `diagnosing-bugs` — when engine/model wiring misbehaves.
- `handoff` — only for portable cross-harness copies (writes to %TEMP%).

## Key file pointers
- Rules: `AGENTS.md`
- Vision/constraints: `PROJECT_MASTER.md`
- Plan: `ROADMAP.md`, `TASKS.md`
- Decisions: `DECISIONS.md` (ADRs 001–012)
- Runtime scripts: `scripts/start-llama-server.ps1`, `scripts/stop-llama-server.ps1`
- Findings: `RESEARCH.md`
- State: `PROGRESS.md`, `TODO.md`
- Foundation (to clone): `openjarvis/`

## Decisions already locked
LFM3-1.7B-Uncensored · llama.cpp · DXY proxy (DX-Y.NYB + DTWEXBGS) · WorldMonitor on-demand API · Twelve Data free tier · Telegram deferred · docs set of 12.

## Watch-outs
- 2 GB VRAM ceiling → full offload `-ngl 99` is fastest; 32K ctx is tight (1861/2048 MiB), default to 16K.
- LFM3 thinks by default; send `chat_template_kwargs {"enable_thinking": false}` for direct output/tool calls.
- Never present derived FedWatch or DXY proxy as official.
- No trade execution, ever.

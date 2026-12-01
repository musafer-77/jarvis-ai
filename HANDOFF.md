# HANDOFF — living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Current focus
Phase 0 is complete. Next is Phase 1: local model bring-up and first data adapters.

## Next action
1. Obtain Twelve Data free key (user).
2. Install llama.cpp >= v0.8.0/b11960 (Windows CUDA cu12 build) and download `AtomicChat/LFM3-1.7B-Uncensored-GGUF` AD-Q4_K_M.
3. Benchmark MX450 partial offload (`-ngl N`, `-c 4096–8192`, `--flash-attn`); record tok/s + RAM.
4. Wire OpenJarvis `LlamaCppEngine` → llama.cpp server; build price/yields/DXY adapters.
5. Phase 0 done: docs committed, skills committed (`b6555d0`), OpenJarvis cloned @ `2e3203b`, LFM license + llama.cpp LFM3 verified (RESEARCH §9, ADR-011).

## Suggested skills for next session
- `implement` — when starting Phase 1 build work.
- `codebase-design` — when shaping `jarvis_ext/` modules.
- `diagnosing-bugs` — when engine/model wiring misbehaves.
- `handoff` — only for portable cross-harness copies (writes to %TEMP%).

## Key file pointers
- Rules: `AGENTS.md`
- Vision/constraints: `PROJECT_MASTER.md`
- Plan: `ROADMAP.md`, `TASKS.md`
- Decisions: `DECISIONS.md` (ADRs 001–008)
- Findings: `RESEARCH.md`
- State: `PROGRESS.md`, `TODO.md`
- Foundation (to clone): `openjarvis/`

## Decisions already locked
LFM3-1.7B-Uncensored · llama.cpp · DXY proxy (DX-Y.NYB + DTWEXBGS) · WorldMonitor on-demand API · Twelve Data free tier · Telegram deferred · docs set of 12.

## Watch-outs
- 2 GB VRAM ceiling → partial offload, benchmark before fixing quant.
- Never present derived FedWatch or DXY proxy as official.
- No trade execution, ever.

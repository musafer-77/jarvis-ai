# HANDOFF — living session handoff

Kept in repo root. Updated every session/feature. (The `handoff` skill's temp copies are separate.)

---

## Current focus
Phase 0 remainder: LFM license verification + llama.cpp LFM3/MX450 flags, then kick off Phase 1.

## Next action
1. Verify LFM Open License v1.0 personal-use terms → record in `RESEARCH.md`.
2. Confirm llama.cpp LFM3 arch support + MX450 partial-offload flags (`-ngl`, `--n-gpu-layers`).
3. Begin Phase 1: obtain Twelve Data free key; install llama.cpp; download LFM3 Q4; benchmark.
4. (Docs already committed as feature #1; OpenJarvis cloned @ `2e3203b`.)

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

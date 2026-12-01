# PROGRESS — current state snapshot

Updated every feature.

---

## Snapshot (2026-12-01)
- **Phase:** 0 — Research & Architecture
- **Status:** Docs complete; OpenJarvis cloned @ `2e3203b` and source-verified. Feature #1 committed.
- **Last commit:** `d89009a` docs: scaffold project documentation and agent rules (Phase 0)
- **Next step:** verify LFM Open License v1.0 + llama.cpp LFM3/MX450 flags, then begin Phase 1.

## Done
- Hardware/environment detected and recorded.
- Research complete: OpenJarvis, WorldMonitor, models, free data sources, The Free Chart, zero-cost matrix.
- Decisions locked: LFM3 model, llama.cpp, DXY proxy, WorldMonitor on-demand, Twelve Data free tier, Telegram deferred.
- 12 docs scaffolded (AGENTS, PROJECT_MASTER, ARCHITECTURE, ROADMAP, DECISIONS, RESEARCH, TASKS, CHANGELOG, OPEN_QUESTIONS, TODO, PROGRESS, HANDOFF).
- OpenJarvis cloned to `openjarvis/` (shallow, `2e3203b`); source verified: `llamacpp` engine, `TaskScheduler`, `MemoryService`, `OrchestratorAgent`, MCP, `Jarvis` SDK, first-class Telegram channel, `fx_macro` tool.
- Added ADR-009 (reuse OpenJarvis Telegram channel) and ADR-010 (`fx_macro` candidate macro source); added `.gitignore` (vendored clone excluded).

## In progress
- Phase 0 remainder: LFM Open License v1.0 verification; llama.cpp LFM3 support + MX450 partial-offload flags.

## Blockers
- LFM Open License v1.0 personal-use terms unverified (blocks Phase 1).
- Twelve Data free key needed at Phase 1 start.

## Not implemented
- Everything in `ARCHITECTURE.md` is PLANNED. No product code exists yet.

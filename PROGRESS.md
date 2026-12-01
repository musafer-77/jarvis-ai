# PROGRESS — current state snapshot

Updated every feature.

---

## Snapshot (2026-12-01)
- **Phase:** 0 — Research & Architecture
- **Status:** Phase 0 complete. Docs, skills, OpenJarvis clone, LFM license, and llama.cpp LFM3 requirements all verified and committed.
- **Last commit:** `chore(skills): add local agent skill set and lockfile` (plus Phase 0 verification commit)
- **Next step:** begin Phase 1 — Twelve Data key, install llama.cpp >= v0.8.0, download LFM3 AD-Q4_K_M, benchmark MX450 `-ngl`.

## Done
- Hardware/environment detected and recorded.
- Research complete: OpenJarvis, WorldMonitor, models, free data sources, The Free Chart, zero-cost matrix.
- Decisions locked: LFM3 model, llama.cpp, DXY proxy, WorldMonitor on-demand, Twelve Data free tier, Telegram deferred.
- 12 docs scaffolded (AGENTS, PROJECT_MASTER, ARCHITECTURE, ROADMAP, DECISIONS, RESEARCH, TASKS, CHANGELOG, OPEN_QUESTIONS, TODO, PROGRESS, HANDOFF).
- OpenJarvis cloned to `openjarvis/` (shallow, `2e3203b`); source verified: `llamacpp` engine, `TaskScheduler`, `MemoryService`, `OrchestratorAgent`, MCP, `Jarvis` SDK, first-class Telegram channel, `fx_macro` tool.
- Added ADR-009 (reuse OpenJarvis Telegram channel) and ADR-010 (`fx_macro` candidate macro source); added `.gitignore` (vendored clone excluded).

- LFM Open License v1.0 verified: personal/research free, commercial free <$10M, attribution required (RESEARCH §9).
- llama.cpp LFM3 support confirmed: requires >= v0.8.0/b11960; MX450 partial offload via `-ngl N` + `-c 4096–8192` + `--flash-attn` (ADR-011).
- Agent skill set committed (`.agents/` + `skills-lock.json`; `.claude/` gitignored).

## In progress
- Phase 1 kickoff pending (no code yet).

## Blockers
- Twelve Data free key needed at Phase 1 start (user).
- MX450 `-ngl`/context/quant tuning requires a benchmark (Phase 1).

## Not implemented
- Everything in `ARCHITECTURE.md` is PLANNED. No product code exists yet.

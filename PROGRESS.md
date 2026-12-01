# PROGRESS — current state snapshot

Updated every feature.

---

## Snapshot (2026-12-02)
- **Phase:** 1 — Local model bring-up
- **Status:** Local runtime verified: llama.cpp CUDA b12900 + LFM3 AD-Q4_K_M running on MX450 (~50 t/s); OpenAI endpoint on `:8080` tested; start/stop scripts added.
- **Last commit:** `chore(skills): add local agent skill set and lockfile` (plus Phase 1 bring-up commit pending)
- **Next step:** wire OpenJarvis `LlamaCppEngine`; build price/yields/DXY adapters with validation.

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

- Installed llama.cpp **CUDA 12.4 b12900** (`C:\Users\rmjaw\tools\llama.cpp-cuda`); CUDA0 = MX450 detected.
- Verified LFM3 AD-Q4_K_M loads; benchmarked: CPU ~16 t/s, full offload `-ngl 99` ~50 t/s (partial offload is slower).
- Verified contexts 4K/8K/16K/32K at `-ngl 99` (32K = 1861/2048 MiB); default 16K.
- Verified OpenAI endpoint on `:8080` (`/health`, `/v1/models`, `/v1/chat/completions`); thinking-off reply works.
- Added `scripts/start-llama-server.ps1` + `scripts/stop-llama-server.ps1`; ADR-012.
- Twelve Data key stored as User env var `TWELVE_DATA_API_KEY`; verified `XAU/USD` time-series + quote (Basic: 8/min, 800/day).

## In progress
- Phase 1: data adapters + OpenJarvis engine wiring (no extension code yet).

## Blockers
- None for now.

## Not implemented
- Everything in `ARCHITECTURE.md` is PLANNED. No product code exists yet.

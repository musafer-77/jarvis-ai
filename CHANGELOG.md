# CHANGELOG

Append-only. Newest under "Unreleased".

## Unreleased

### 2026-12-01 — OpenJarvis cloned and verified
- Cloned OpenJarvis (shallow, `2e3203b`) to `openjarvis/`; excluded from git via `.gitignore`.
- Source-verified: `llamacpp` engine, `TaskScheduler`, `MemoryService`, `OrchestratorAgent`, MCP layer, `Jarvis` SDK, first-class Telegram channel, `fx_macro` tool.
- Recorded file-level evidence in `RESEARCH.md` §8 and `ARCHITECTURE.md`; added ADR-009 and ADR-010.

### 2026-12-01 — Project scaffold
- Added 12 project documents: `AGENTS.md`, `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `DECISIONS.md`, `RESEARCH.md`, `TASKS.md`, `CHANGELOG.md`, `OPEN_QUESTIONS.md`, `TODO.md`, `PROGRESS.md`, `HANDOFF.md`.
- Recorded verified environment facts, research findings, and ADRs 001–008.
- Planned (not implemented): OpenJarvis extension architecture, data adapters, deterministic engine, pipeline, v0 milestone.

## Initial
- Repository initialized with `JARVIS PROJECT BASE .txt` (master project prompt) and local skill set (`.agents/`, `.claude/`, `skills-lock.json`).

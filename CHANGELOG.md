# CHANGELOG

Append-only. Newest under "Unreleased".

## Unreleased

### 2026-12-01 — Phase 0 verification complete
- Committed agent skill set: `.agents/` (14 skills) + `skills-lock.json`; gitignored machine-local `.claude/` symlink mirror (`b6555d0`).
- Verified **LFM Open License v1.0**: Apache-2.0-based; personal/research free, commercial free under $10M, attribution required (RESEARCH §9).
- Verified **llama.cpp LFM3** support requires >= v0.8.0/b11960; documented MX450 partial-offload approach (ADR-011).
- Resolved OPEN_QUESTIONS #1 (license) and #9 (skills tracking).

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

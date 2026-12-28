# PROJECT_MASTER — JARVIS AI

Personal Intelligence System — dual-mode local-first assistant.

Status: **Phase 1 — Gold Snapshot v6 with multi-timeframe, headline source provenance, release-surprise, post-release-move, local-history, outcome-review, adaptive priority-tiered scheduled-alert context, a deterministic Gold specialist agent, a nine-view deterministic specialist panel with non-averaging master synthesis, focused specialist explainers including news and regime, a guarded local snapshot Q&A panel, and opt-in guarded companion memory/transcript/approval/permission dashboard actions** (engine, price/official macro/calendar/news/release adapters, deterministic TA, the daily Gold Snapshot pipeline with weekly/4H, context-only headlines with exact-source provenance and category coverage, actual-vs-forecast releases, observed 15-minute post-release moves, opt-in SQLite snapshot history with deterministic outcome review, a daily outcome-refresh task, local-first scheduled monitoring/alerts with priority tiers and escalation, adaptive session-aware scheduling with a daily credit budget, console-free `pythonw.exe` scheduled tasks, an explicit `ask --agent gold` explanation agent, `ask --agent master` plus offline `synthesize`, a manually cached master explanation, and a local loopback dashboard with read-only GET panels plus guarded same-origin `POST /api/qa` and opt-in companion memory/transcript/approval/permission actions implemented (initial HTML/JSON remain content-free and the companion feature is default-off); news verification/sentiment, release revisions/causal attribution, deeper outcome analytics/calibration, desktop alerts and candlestick/OHLC visualizations, and remaining deeper Forex/Econ/Fed/Global specialist agents pending (Fed market-path context excluded from agents per ADR-080)).

---

## 1. Identity

- **Name:** JARVIS AI — Personal Intelligence System
- **Inspiration:** the intelligence, personality and interaction style of JARVIS from Iron Man.
- **Shape:** a local-first, modular personal AI with two operating modes sharing one spine.

## 2. Core purpose

Build a single intelligent assistant — not two unrelated apps — that:
- monitors and analyses markets proactively (Trading Mode), and
- helps with everyday life conversationally and with personality (Companion Mode).

## 3. Two operating modes

### Mode A — Trading Intelligence
An autonomous market-intelligence analyst. Monitors markets while running, detects significant moves/news/economic releases/monetary-policy shifts/geopolitics, investigates *why*, connects cross-market relationships, and produces a directional bias **only when evidence supports it** — with uncertainty and risk surfaced. Never passive, never reckless.

### Mode B — Personal Companion
A general-purpose assistant with a JARVIS personality: intelligent, calm, sophisticated, conversational, witty, occasionally sarcastic, observant, proactive, honest about limits. Humour is suppressed during serious/financial-risk situations.

### Mode switching
Switching changes active agents, tool permissions, reasoning priorities, monitoring behaviour, response style, output format, alert rules and workflow — **not just a personality prompt**. Shared: core identity, general memory infrastructure, model runtime, tool infrastructure, orchestrator, interface, notifications, utilities. Trading memory and companion memory stay appropriately separated.

## 4. Hard constraints

- **Zero monetary cost** (no paid APIs/hosting/data/SaaS without explicit approval).
- Runs on the user's laptop, which is **not** on 24/7.
- Resource-conscious local inference; no assumed powerful GPU.
- Local-first; graceful start/stop; persistent state; catch-up after downtime.
- Analysis-only: **never** executes trades.

## 5. Environment (verified)

Windows 11, i7-1165G7 (4C/8T, AVX-512), 16 GB RAM, NVIDIA MX450 **2 GB VRAM** + Iris Xe, ~682 GB free, Python 3.11.9.

## 6. Foundation & model

- **Foundation:** extend **OpenJarvis** (Apache-2.0) — reuse its Engine/Memory/Agent/Tool/Scheduler/MCP primitives; keep the core minimally modified.
- **Model:** **LFM3-1.7B-Uncensored** (GGUF) via llama.cpp, full MX450 offload (`-ngl 99`) with CPU fallback; see `RESEARCH.md` §9 and ADR-012.
- **Global intelligence:** **WorldMonitor** consumed as an optional, on-demand self-hosted API — never a core dependency.

## 7. Market priorities

- **Primary:** Gold (XAUUSD).
- **Forex watchlist:** EURUSD, GBPUSD, USDJPY, USDCHF, AUDUSD (USDCAD, NZDUSD excluded).
- **Supporting (context only):** DXY, US Treasury yields, oil, major US indices, Bitcoin.

## 8. Trading intelligence specialists

Gold, Forex, USD/DXY, News, Economic, Fed/Monetary-policy, Risk, Market Regime, Global Intelligence, and a Master Synthesis orchestrator.

## 9. Core principles

- Deterministic technical analysis and validation in code; the LLM orchestrates and explains.
- Provider-independent data adapters with health checks and fallbacks.
- Transparent, reproducible bias framework; confidence reflects evidence quality — never a profit probability.
- Honest about offline gaps, stale/delayed data, and unverifiable events.
- Third-party calendar, news, release, and post-release price data is context, not official consensus, verified fact, or proof of causality.
- No forced signals; WAIT / NO CLEAR DIRECTION are valid outputs.

## 10. Explicit non-goals

- Not an autonomous trading bot.
- No implied guaranteed profitability; BUY/SELL BIAS is never presented as certainty.
- No fabricated live data or invented market causes.

## 11. Documentation contract

See `AGENTS.md` for rules. State lives in `PROGRESS.md`, `TODO.md`, `HANDOFF.md`. Decisions in `DECISIONS.md`; research in `RESEARCH.md`; plan in `ROADMAP.md`/`TASKS.md`.

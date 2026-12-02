# ROADMAP — JARVIS AI

Provisional. Refined against real dependencies. Phase 1 is current; Phase 0 is complete.

---

## Critical path

hardware/model loop → OpenJarvis config → data adapters → deterministic tools → one pipeline → scheduler → alerts → specialist agents → dashboard → companion → voice/computer-use.

## Phases

| Phase | Focus | Status |
|---|---|---|
| 0 | Research, architecture, docs, OpenJarvis clone + verification | **DONE** |
| 1 | v0 "Gold Snapshot": model runs + one honest end-to-end pipeline | **IN PROGRESS** |
| 2 | Model integration hardening (quant choice, offload, latency, context) | **DONE** |
| 3 | Deterministic tool foundation (TA, validation, surprise, anomaly) | **IN PROGRESS** |
| 4 | Market data adapters (schemas, health, fallbacks, rate limits, history) | **IN PROGRESS** |
| 5 | Gold intelligence (drivers, USD, yields, fundamentals, regime, bias) | PLANNED |
| 6 | Forex intelligence (approved pairs, relative strength, cross-market) | PLANNED |
| 7 | News intelligence (discovery, verification, dedup, classification) | PLANNED |
| 8 | Economic intelligence (calendar, releases, surprise, revisions, reaction) | PLANNED |
| 9 | Fed intelligence (events, speeches, FedWatch snapshots, repricing) | PLANNED |
| 10 | Global intelligence (WorldMonitor integration, timelines, corroboration) | PLANNED |
| 11 | Master orchestrator (agent selection, synthesis, confidence, alerts) | PLANNED |
| 12 | Alerting (Telegram, priorities, dedup, cooldowns, escalation, history) | PLANNED |
| 13 | Dashboard (market, news, events, FedWatch, alerts, chat, health) | PLANNED |
| 14 | Companion mode (personality, tools, research, planning, memory) | PLANNED |
| 15 | Memory & intelligence review (history, outcomes, pattern eval) | PLANNED |
| 16 | Advanced (voice, wake word, computer use, ICT/SMC, backtesting, replay) | PLANNED |

## First milestone (v0) — why

Prove the three riskiest unknowns before scaling: (1) does LFM3 run acceptably on this laptop, (2) do free data + validation hold up, (3) can one honest end-to-end pipeline produce a defensible bias. Everything else is deferred until v0 is verified.

## Risky components

- WorldMonitor footprint on 16 GB.
- FedWatch zero-cost derivation (fragile, short history).
- Forex Factory scraping/ToS.
- Free economic actuals/revisions reliability.
- Small-model reasoning quality (mitigate with deterministic tools).

# FEATURES - Reference Inventory and JARVIS Adoption Matrix

Status: **research deliverable (PROPOSAL)**. No item here is implemented in JARVIS
unless it is explicitly marked `IMPLEMENTED` and backed by this repository's code.
Snapshots reviewed: local `ref/OpenUltron-main` and `ref/worldmonitor-main`
(World Monitor `package.json` v2.11.11), date 2026-12-16.

Companion documents:

- `REFERENCE_ANALYSIS.md` - architecture, licensing, security and deep per-repo analysis.
- `DESIGN.md` - proposed integration design, module interfaces and phased roadmap.

---

## 1. How to read this document

Claims use the project labels: `VERIFIED FACT`, `RESEARCH FINDING`, `ASSUMPTION`,
`PROPOSAL`, `UNRESOLVED QUESTION`.

Verdicts:

| Verdict | Meaning |
|---|---|
| `ADOPT` | Fits JARVIS constraints and should be scheduled. |
| `ADAPT` | Useful idea, but must be reimplemented to fit Python/local/zero-cost. |
| `REFERENCE` | Keep as a methodology or UX reference; do not port code. |
| `DEFER` | Interesting, but blocked by cost, hardware, terms or scope. |
| `REJECT` | Conflicts with JARVIS constraints or is unsafe/irrelevant. |

Path convention:

- `ref/...` paths are relative to the JARVIS repository root.
- OpenUltron paths beginning `src/ultron/` are repo-root-relative. Bare module
  paths such as `server/app.py`, `tools/approval_store.py`, `security/*.py`,
  `voice_id.py` and `ultron_desktop.py` resolve under
  `ref/OpenUltron-main/src/ultron/`; `README.md`, `pyproject.toml` and `NOTICE`
  resolve under `ref/OpenUltron-main/`.
- WorldMonitor paths resolve under `ref/worldmonitor-main/`.
- JARVIS paths are repo-root-relative.

Reference repositories are untracked (`ref/` is gitignored); they are local
snapshots, not vendored code.

---

## 2. Source snapshots and licenses

| Source | License | Stack | Snapshot facts | JARVIS boundary |
|---|---|---|---|---|
| `ref/OpenUltron-main` | Apache-2.0 (`LICENSE`); `NOTICE` requires retention of OpenJarvis and third-party notices | Python 3.11-3.13, FastAPI/uvicorn, React/Tauri/Rust desktop, optional audio/ML extras | OpenJarvis derivative; custom voice/desktop/safety layer | Code reuse allowed with Apache notices on copied files and a NOTICE update. Do not inherit cloud keys, heavy UI or telemetry. |
| `ref/worldmonitor-main` | **AGPL-3.0-only** for platform source; client SDKs MIT; hosted service under separate EULA | TypeScript/Vite, Vercel Edge, Railway workers, Redis/Upstash, Convex, Tauri 2 | 49 runtime deps, 38 dev deps; 40 server domains; large docs/panel catalog | **Clean-room only.** Do not copy source, prose or generated data into JARVIS. Use public methodologies, facts, primary data sources and independent code. |
| JARVIS | No root `LICENSE` file yet | Python 3.11, stdlib-first, llama.cpp, SQLite | Analysis-only, zero-cost, local-first, 2 GB VRAM | Does not trade, does not make WorldMonitor a core dependency. |

`VERIFIED FACT`: OpenUltron declares Apache-2.0 in `pyproject.toml` and carries
`NOTICE`. `VERIFIED FACT`: WorldMonitor declares `AGPL-3.0-only` in
`package.json`, `LICENSE` and `docs/license.mdx`. The MIT exception covers only
the thin CLI/SDK clients, not the platform or server.

---

## 3. Feature inventory

### 3.1 Gold and macro intelligence

| Feature | What it does | Evidence | JARVIS value |
|---|---|---|---|
| Gold/metal quote panel | Gold, silver, platinum, palladium quotes; gold/silver ratio; gold/platinum premium | `ref/worldmonitor-main/server/worldmonitor/market/v1/get-gold-intelligence.ts:214-233` | `REFERENCE`; JARVIS already has a gold snapshot. Add only ratios if useful. |
| Cross-currency gold | Converts XAU into EUR, GBP, JPY, CNY, INR, CHF using FX quotes | same file `:113-120`, `:235-244` | `ADAPT`; IMPLEMENTED (ADR-063, context-only). |
| COT positioning | Managed-money and producer/swap categories, net %, OI share, week-over-week delta, report date, next release | same file `:37-59`, `:160-199` | JARVIS COT is `IMPLEMENTED` for official CFTC legacy data; adopt only these presentation fields that are not already covered. |
| Gold ETF flows | Tonnes, AUM, NAV, 1w/1m/1y changes, 90-day sparkline | same file `:98-111`, `:286-300`; seeder `ref/worldmonitor-main/scripts/seed-gold-etf-flows.mjs:22-24` uses the SPDR XLSX API | `BLOCKED` (ADR-064); SPDR terms prohibit automated access and derivative use without written authorization. |
| Central-bank gold reserves | IMF IRFCL monthly holdings, top holders, 12-month buyers/sellers, percent of reserves | same file `:85-96`, `:262-284`; seeder `scripts/seed-gold-cb-reserves.mjs:20-41` | `ADAPT`; keyless IMF SDMX 3.0 IRFCL is a strong zero-cost candidate. |
| Physical premium / divergence | SGE physical gold and silver premium over COMEX; robust normalization; regimes; composite; transition signals | methodology `ref/worldmonitor-main/docs/methodology/physical-divergence-index.mdx:20-69`, `:82-165`; seeder `scripts/seed-physical-premiums.mjs:112-116` | `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT` (ADR-064); SGE historical/delayed data requires a license. |
| Drivers and correlations | 30-day correlations to named drivers with change percent | gold file `:70-76`, `:254-260` | `ADAPT`; IMPLEMENTED (ADR-063, context-only), deterministic 30-return correlations. |
| Session, returns, 52-week range | Day high/low/prev close, 1w/1m/YTD/1y returns, 52-week position | gold file `:61-68`, `:248-253` | `REFERENCE`; low implementation cost, mostly presentation. |
| Forecast journal and scorecard | Rule-set probabilities, YES/NO/VOID resolution, evidence retention, Brier/Wilson scorecard, family minimums | `ref/worldmonitor-main/docs/panels/forecast.mdx:10-30`; methodology in the same document | `ADOPT` the discipline; JARVIS already has outcome review and calibration, so extend rather than duplicate. |
| Capital flows, FSI, consumer prices, market implications | Additional macro/finance panels and methodologies | `ref/worldmonitor-main/docs/methodology/capital-flows.mdx`, `docs/panels/fsi.mdx`, `docs/panels/consumer-prices.mdx`, `docs/panels/market-implications.mdx` | `DEFER`; broad macro scope, not required for the gold-first milestone. |
| Daily market brief | Stanced thematic brief with source chips, freshness and cached/live state | `ref/worldmonitor-main/docs/panels/daily-market-brief.mdx:10-35` | `REFERENCE`; JARVIS has explanations and evidence manifests already. |

### 3.2 Geopolitics, supply chain and global risk

| Feature | What it does | Evidence | JARVIS value |
|---|---|---|---|
| Country Instability Index (CII) | 0-100 triage score; unrest 25%, conflict 30%, security 20%, information 25%; baseline 40% + events 60%; situational boosts | `ref/worldmonitor-main/docs/methodology/cii-risk-scores.mdx:20-70` | `REFERENCE`; methodology is editorial, not empirical. A later "global intelligence" specialist could consume a small curated subset. |
| Country resilience | Opposite question to CII: capacity to absorb a shock | CII doc `:73-80`; `docs/methodology/country-resilience-index.mdx` | `REFERENCE`; high data burden. |
| Commodity supply vulnerability | Source concentration 0.45C + transit 0.25T + interaction 0.20(C*T) + buffer 0.10B; missing data neutral; explicit states | `ref/worldmonitor-main/docs/methodology/supply-vulnerability.mdx:10-90` | `ADAPT` later; useful for oil/energy context around gold. Requires HS/trade data. |
| Chokepoints and route explorer | Chokepoint registry, live status, route impact | `docs/methodology/chokepoints.mdx`, `docs/route-explorer.mdx` | `DEFER`; data-heavy and map-heavy. |
| Scenario engine | Pre-built disruption scenarios over a supply-chain graph, async job queue | `ref/worldmonitor-main/docs/scenario-engine.mdx:10-60` | `REJECT` for now; PRO-gated, Redis workers, not local. Keep as conceptual reference. |
| Cross-stream signal convergence | 14 signal types, confidence, TTL dedupe, market-alert ledger and scorecard | `ref/worldmonitor-main/docs/signal-intelligence.mdx:15-95` | `ADAPT` a small deterministic subset; do not copy thresholds or 30-minute stream logic. |
| Physical verification | Sensor-observability verdicts, fail-closed states, provenance | `ref/worldmonitor-main/docs/methodology/physical-verification.mdx` | `REFERENCE`; reinforces JARVIS's "missing is not zero" discipline. |
| Maritime, aviation, conflict, displacement, sanctions, cyber, disasters | Large data-domain panels | `ref/worldmonitor-main/server/worldmonitor/*`, `docs/panels/*` | `DEFER`; outside the gold-first milestone. |

### 3.3 News, OSINT and research

| Feature | What it does | Evidence | JARVIS value |
|---|---|---|---|
| Curated feeds and briefs | Global/regional feeds, AI-synthesized briefs, source tiers | `ref/worldmonitor-main/README.md` "What It Does"; `docs/data-sources.mdx` | `REFERENCE`; JARVIS already has RSS/GDELT context-only news. |
| Source credibility and tiering | Tiered sources, attribution, propaganda-risk indicators | `docs/data-sources.mdx`; `docs/signal-intelligence/sources-context-and-aggregation.mdx` | `ADAPT` attribution/cluster ideas; no new feeds without terms review. |
| News credibility methodology | Grounding, bias controls, digest methodology | `docs/methodology/news-credibility.mdx`, `docs/methodology/news-digest-and-briefing.mdx` | `REFERENCE`; do not add LLM-generated news as decision input. |
| MCP / REST / SDK access | MCP server, OpenAPI REST, MIT client SDKs | `ref/worldmonitor-main/README.md` "Programmatic Access"; `docs/license.mdx` | `REJECT` as a runtime dependency; optional manual reference only. Hosted API is under the EULA and not zero-cost. |

### 3.4 Companion, voice and proactive assistance (OpenUltron)

| Feature | What it does | Evidence | JARVIS value |
|---|---|---|---|
| Owner voice ID | Learns a local speaker embedding and rejects other voices | `ref/OpenUltron-main/src/ultron/voice_id.py:4-8`, `:25`, `:70`; WeSpeaker ResNet34, CC BY 4.0 | `DEFER`; attractive but adds model/runtime weight. Note attribution if adopted. |
| Wake word + STT + TTS | Offline wake word, faster-whisper STT, Edge TTS or local TTS | `README.md` "Features"; `pyproject.toml:120-125`, `:179-206` | `ADAPT` local Windows SAPI TTS default, opt-in local Kokoro TTS (ADR-075; globally installed package, no repo dependency), and offline WAV/mic STT (ADR-069) IMPLEMENTED (default-off); wake word and online/Edge TTS remain `DEFER`. |
| Instant local command path | ~0.1 s deterministic replies for time, volume, media, brightness, lock, app launch; no model call | `README.md` "Features"; `src/ultron/server/ultron_brain.py:828-840` | `ADOPT` the pattern for safe local commands; do not copy the OS-control actions wholesale. |
| Approval gates and permission memory | Four tiers (trivial/low/medium/high), pending actions, always-approve/deny, expiry, audit | `src/ultron/tools/approval_store.py:28-42`, `:147`, `:188`; `tools/proactive_tools.py:132-135` | `ADOPT` IMPLEMENTED (ADR-067): default-off policy/store/permission memory with 24h expiry, atomic claim, audit, and redaction. JARVIS remains analysis-only; no action executor exists. |
| Secret redaction and action log | Regex + environment-value redaction before model/log; SQLite action log with 5,000-row cap | `src/ultron/server/ultron_safety.py:25-54`, `:86-100`, `:127-140` | `ADOPT`; directly useful for news/tool text and future companion logs. |
| Host/Origin guard | Rejects foreign Origin and non-local Host on every route; DNS-rebinding/CSRF defense | `src/ultron/server/ultron_brain.py:1138-1166` | `ADOPT` IMPLEMENTED (ADR-061): loopback bind plus Host/Origin guard (`jarvis_ext/security/hostguard.py`) returns 403 before routing; no CORS/OPTIONS. |
| Constant-time API auth | Bearer key validation with `secrets.compare_digest`; loopback bind safety | `src/ultron/server/auth_middleware.py:20-27`, `:30`, `:104` | `ADAPT` only if the dashboard ever leaves loopback; keep read-only and loopback by default. |
| Telegram voice and text | Locked to the owner chat; text/voice in, voice out | `README.md` "Features"; `src/ultron/channels/telegram.py` (589 lines) | `DEFER`; JARVIS already has Telegram alerts. Voice is optional and adds dependencies. |
| Floating orb / HUD / WebGL | Always-on-top orb, full-screen HUD, live transcript | `README.md` "Features"; `src/ultron/ultron_desktop.py` (1,132 lines) | `REJECT` for now; heavy Tauri/WebGL/desktop surface. |
| PC/browser control | App control, browser automation, screen reading | `src/ultron/server/pc_control.py` (432 lines), `browser_control.py` (512 lines), `desktop_control.py` | `REJECT`; conflicts with analysis-only and least-privilege posture. |
| Cloud model router | Routes to OpenAI/Anthropic/Google/OpenRouter/Ollama with fallbacks | `src/ultron/server/cloud_router.py:76-101`, `:374-399` | `REJECT` for JARVIS runtime; violates local-first/zero-cost unless explicitly approved. |
| Memory, reminders, digests, sentinel mode | Personal memory, proactive digest, proactive monitoring | `src/ultron/server/digest_routes.py`, `sentinel_mode.py`, `tools/memory_manage.py` | `ADAPT` explicit-only local fact/preference memory IMPLEMENTED (ADR-068, default-off, separate SQLite, CLI/API) with config-gated bounded prompt context (ADR-069, `enabled + memory + memory_context`, non-evidence/non-instructions), default-off transcript persistence (ADR-077), and opt-in guarded dashboard memory/transcript/approval/permission actions (ADR-085–089); automatic extraction, reminders, digests, and sentinel remain `REFERENCE`/deferred. |

### 3.5 Platform, security and operations

| Feature | What it does | Evidence | JARVIS value |
|---|---|---|---|
| Credential stripping | Regex redaction of common API keys/bearer tokens | `ref/OpenUltron-main/src/ultron/security/credential_stripper.py` | `ADOPT` ideas into a shared redactor; JARVIS now shares redaction across monitor, dashboard, and tool error text. |
| Prompt-injection scanner | Pattern-based detection with threat levels and bounded matches | `src/ultron/security/injection_scanner.py` | `ADAPT`; treat news as untrusted, but avoid pretending a regex scanner is a security boundary. |
| PII/secret scanners and boundary guard | Scans content at device exit; redact/warn/block modes | `security/scanner.py`, `security/boundary.py` | `ADAPT`; useful if any text leaves the device. JARVIS is local-only. |
| Taint tracking | Labels PII/secret flows through tool chains | `security/taint.py` | `REFERENCE`; a full taint system is disproportionate for the current app. |
| Audit log with hash chain | SQLite audit events with Merkle-style chaining | `security/audit.py` | `REFERENCE`; JARVIS has action/alert logs, but not a tamper-evident chain. |
| RBAC capabilities | Glob-based capabilities for tool dispatch | `security/capabilities.py` | `ADAPT` a minimal allowlist if tools expand; do not build a policy engine now. |
| SSRF guard | Blocks private IPs and cloud metadata endpoints | `security/ssrf.py` | `ADOPT` if JARVIS ever accepts user-supplied URLs; current feeds are fixed. |
| Rate limiter | Token bucket per agent/tool | `security/rate_limiter.py` | `ADAPT`; shared cross-process Twelve Data rolling limiter IMPLEMENTED (ADR-078, 8 credits/60.5s); no dashboard endpoint limiter. |
| Manifest signing | Ed25519 signatures for agent/skill manifests | `security/signing.py` | `REJECT` for now; no manifest distribution model. |
| Sandboxed code/shell | WASM/Docker/subprocess sandbox | `security/subprocess_sandbox.py`, `pyproject.toml:194-195` | `REJECT`; JARVIS does not execute arbitrary code from users. |
| Proactive approval UX | "yes/no/always" replies, pending list, expiry | `tools/proactive_tools.py:556-605` | `REFERENCE`; only relevant if companion side effects are ever enabled. |

---

## 4. JARVIS gold capability gap

`VERIFIED FACT` from `ARCHITECTURE.md` and `jarvis_ext/`: the current JARVIS
pipeline already implements price, macro, calendar, news context, release
surprises, post-release moves, deterministic TA, Gold Snapshot v6, specialist
panel, master synthesis, explanations, evidence/citation audit, analogs, COT,
history, outcome review, alerts, monitor scheduling, and a loopback dashboard with read-only GET panels plus guarded snapshot Q&A (ADR-079) and opt-in companion memory/transcript/approval/permission actions (ADR-085–089).

| Capability | JARVIS today | Reference source | Gap | Verdict |
|---|---|---|---|---|
| Gold OHLC / quote | Twelve Data primary; daily/weekly/4H verified | WorldMonitor quote panel | Ratios and cross-metal context only | `REFERENCE` |
| COT positioning | Official CFTC legacy data, context-only | WorldMonitor managed-money/producer-swap presentation | OI share, WoW delta, next-release display | `ADAPT` small |
| Cross-currency gold | IMPLEMENTED (ADR-063, context-only) | ECB EXR daily rates (`get-gold-intelligence.ts:113-120`) | EUR/GBP/JPY/CNY/INR/CHF crosses on common date, 3d staleness, dashboard panel | `ADAPT` done |
| ETF flows | Not implemented; BLOCKED (ADR-064) | SPDR XLSX archive via WM seeder | SPDR written authorization required; no scraping/mirroring | `GATED` |
| Central-bank reserves | IMPLEMENTED (ADR-062, context-only) | IMF IRFCL SDMX 3.0 | Monthly series, holder/mover ranking, lag/staleness | `ADAPT` high value |
| Physical premium / divergence | Not implemented; UNAVAILABLE (ADR-064) | SGE benchmark vs COMEX methodology | SGE historical/delayed data requires a license | `UNAVAILABLE` |
| Drivers / correlations | IMPLEMENTED (ADR-063, context-only) | Deterministic 30-return Pearson (`drivers` array) | DXY/US10Y/WTI/S&P + optional silver, explicit insufficient history | `ADAPT` done |
| Forecast journal | Implemented fixed-rule journal and scorecard (`jarvis_ext/forecast/`, ADR-065) | WM forecast panel/methodology | Fixed rules, YES/NO/VOID, evidence retention, scorecard | `ADOPT` (P2 done) |
| Signal convergence | Implemented deterministic context-only report (`jarvis_ext/signals/`, ADR-066) | WM signal intelligence | A small deterministic subset; no streaming/Redis | `ADAPT` (P2 done) |
| Global risk (CII/supply) | Not implemented | WM CII and supply vulnerability | Data volume and editorial weights | `REFERENCE` / `DEFER` |
| Dashboard host guard | Loopback bind + Host/Origin guard (`jarvis_ext/security/hostguard.py`) | Ultron `_check` (`ultron_brain.py:1148`) | Foreign Host/Origin returns 403 before routing | `ADOPT` (P0 done) |
| Shared redaction | Shared `jarvis_ext/security/redaction.py` (monitor + dashboard + tool errors) | Ultron `redact()` | Unified redactor for logs/tool/news text | `ADOPT` (P0 done) |

---

## 5. Adoption shortlist

### P0 - security hardening (IMPLEMENTED, ADR-061; untrusted helper ADR-082; prompt wiring ADR-083)

- Shared redactor used by monitor, dashboard, and tool error text.
- Loopback Host/Origin guard rejects foreign requests with 403 before routing.
- No token auth, CORS, LAN bind, or new dependency.
- Bounded, labeled untrusted-text helper with shared redaction and escaped advisory boundaries (IMPLEMENTED, ADR-082/ADR-083; field-level prompt wrapping in Gold, Master, focused-specialist, and inherited Q&A paths preserves original payloads and citation metadata).

### P1 - gold context (zero-cost first)

- Central-bank reserves via IMF SDMX IRFCL (keyless; optional key).
- Cross-currency gold and drivers from existing FX/macro providers (IMPLEMENTED, ADR-063).
- ETF flows only after SPDR terms review and a bounded parser (BLOCKED: written authorization not obtained, ADR-064).
- Physical premium only after SGE terms review; do not ship a scraper by default (UNAVAILABLE under current zero-cost constraint, ADR-064).

### P2 - discipline and synthesis (IMPLEMENTED, ADR-065/ADR-066)

- [x] Fixed-rule forecast journal and scorecard (YES/NO/VOID, no LLM probabilities, minimum samples, VOID excluded).
- [x] Deterministic context-only convergence report over existing context; never changes the decision path; explicit bounded/deduplicated `signals --alert`; read-only dashboard panels.

### P3 - companion approvals/policy + local SAPI/Kokoro TTS + STT + explicit local memory + memory context + transcript persistence + dashboard status/actions + voice converse (IMPLEMENTED, ADR-067–072/ADR-075/ADR-077/ADR-085–090; executors/online or Telegram voice/wake word/automatic extraction/desktop controls deferred)

- [x] Default-off approval store, four-tier policy, allowlist, permission memory, lazy expiry for pending/approved actions, `CompanionService.claim` revalidation before the internal atomic store claim, append-only audit, recursive redaction, and repo-path/`:memory:` guards (`jarvis_ext/companion/`).
- [x] Offline local Windows SAPI TTS behind `enabled + voice` is the default, with opt-in local Kokoro TTS behind the same `LocalVoice` seam (ADR-075; lazy global `kokoro` import, local model/voice validation, cached CPU pipeline, in-memory WAV + `winsound`, redacted `VoiceError`, no repo dependency/downloads/silent fallback); offline WAV/mic STT behind `enabled + stt`, no new dependency; `jarvis companion` CLI (`speak`, `transcribe <wav>`, `listen`).
- [x] Default-off explicit-only local companion memory (ADR-068): separate SQLite DB and fixed `companion` namespace, `fact`/`preference` entries, deterministic newest-first token substring search, redaction/bounds/entry cap, duplicate rejection, metadata-only audit, `enabled + memory` gate, absent-DB no-create behavior, and `jarvis companion memory add|list|search|delete|clear`; no automatic extraction.
- [x] Config-gated bounded prompt context (ADR-069): `enabled + memory + memory_context` injects a redacted `<companion_memory>` block (max 5 entries/300 chars/2,000 total) into Gold/Master/focused prompts; explicitly non-evidence/non-instructions; never enters evidence, citations, decisions, snapshots, alerts, or monitor. Live-mic `listen` verified 2026-12-18.
- [x] Read-only dashboard Companion status panel (ADR-070): shows flags, approval/memory DB presence, approval/status counts, remembered-permission/allowlist counts, and memory count (`n/a` when disabled) in initial HTML/JSON only; initial default HTML/JSON remains free of memory/transcript/approval/permission content, creates no DBs, has no forms, and degrades with a redacted warning on load failure. Optional on-demand action panels and guarded POST routes were added later (ADR-085–089). `CompanionStatus` adds `memory_database_present`/`memory_count`; CLI status mirrors them.
- [x] Single-turn voice converse (ADR-071): `jarvis companion converse` listens once behind `enabled + stt`, routes through the shared ask path with `auto` default and explicit `--agent` override, reuses `gold_snapshot` defaults for snapshot agents, prints transcript/route to stderr and the answer to stdout (JSON `{transcript, agent, route, answer}`), redacts errors, and sends no TTS or persists anything. Live-mic text and `--agent gold --json` smoke passed 2026-12-18; `_configure_console()` handles Unicode output safely (ADR-072).
- [x] Default-off local companion transcript persistence (ADR-077) and loopback-only dashboard surfaces: guarded local snapshot Q&A (`POST /api/qa`, ADR-079, Ask panel) plus opt-in guarded companion memory/transcript/approval/permission actions and panels (ADR-085–089; memory add/list/delete, transcript list/search/delete, approval list/approve/deny with optional low/medium remember, permission list/revoke; content loaded only on demand behind same-origin bounded JSON POST guards, no arbitrary permission grant, allowlist/config editing, clear-all UI, or execution).
- [x] Nine-view deterministic specialist panel with focused `news`/`regime` agents (ADR-090; 1282 tests after review follow-up): `news_context` and `timeframe_context` views are neutral/context-only/non-voting; existing snapshot fields only.
- [ ] Online/Edge TTS, Telegram voice, wake word, automatic memory extraction, any executor, PC/browser control, cloud router, or orb/HUD remain deferred/out of scope.

---

## 6. Do not port

| Item | Reason |
|---|---|
| WorldMonitor source, prose or generated payloads | AGPL-3.0-only; clean-room boundary. |
| WorldMonitor Redis/Convex/Railway stack | Heavy, hosted, not zero-cost. |
| Tauri/Rust/React orb, HUD or desktop app | 2 GB VRAM laptop, scope, maintenance. |
| OpenUltron cloud model router and cloud keys | Local-first and zero-cost constraints. |
| PC/browser/desktop control | Analysis-only, least privilege. |
| OpenWakeWord/faster-whisper/Edge TTS by default | Dependency and runtime weight; optional later. Kokoro is opt-in/local with no repository dependency (ADR-075). |
| Any trading or brokerage surface | Hard safety constraint. |

---

## 7. Unresolved questions

1. SGE automated-access and redistribution terms for physical premiums (BLOCKED: license required, ADR-064).
2. SPDR Gold Shares XLSX endpoint terms and automated-access posture (BLOCKED: written authorization required, ADR-064).
3. IMF SDMX IRFCL rate limits, attribution and redistribution terms.
4. Whether the EIA free key is acceptable remains settled for the implemented WTI adapter (environment-only, zero-cost); FRED is removed under ADR-074.
5. Whether online/Edge TTS or Telegram voice should be added; offline local SAPI/Kokoro TTS, STT, and single-turn converse are implemented (ADR-069/ADR-071/ADR-075).
6. Whether any OpenUltron Apache code will be copied (requires notice retention
   and a NOTICE update) or only reimplemented as patterns.

---

## 8. Evidence index

- OpenUltron: `README.md`, `pyproject.toml`, `NOTICE`, `src/ultron/tools/approval_store.py`,
  `tools/proactive_tools.py`, `server/ultron_safety.py`, `server/ultron_brain.py`,
  `server/auth_middleware.py`, `server/cloud_router.py`, `voice_id.py`,
  `security/*.py`, `channels/telegram.py`.
- WorldMonitor: `README.md`, `package.json`, `LICENSE`, `docs/license.mdx`,
  `docs/data-sources.mdx`, `docs/methodology/physical-divergence-index.mdx`,
  `docs/methodology/cii-risk-scores.mdx`, `docs/methodology/supply-vulnerability.mdx`,
  `docs/signal-intelligence.mdx`, `docs/scenario-engine.mdx`,
  `docs/panels/forecast.mdx`, `server/worldmonitor/market/v1/get-gold-intelligence.ts`,
  `scripts/seed-gold-etf-flows.mjs`, `scripts/seed-gold-cb-reserves.mjs`,
  `scripts/seed-physical-premiums.mjs`.
- JARVIS: `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `RESEARCH.md`, `AGENTS.md`,
  `jarvis_ext/ui/server.py`, `jarvis_ext/security/`,
  `jarvis_ext/data/*`, `jarvis_ext/snapshot/*`, `jarvis_ext/review/*`,
  `jarvis_ext/cot/*`.

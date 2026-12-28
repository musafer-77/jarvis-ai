# REFERENCE_ANALYSIS - OpenUltron and WorldMonitor

Status: **research deliverable (PROPOSAL)**. Snapshots reviewed on 2026-12-16:

- `ref/OpenUltron-main` - Apache-2.0, Python OpenJarvis derivative with a custom
  voice/desktop/safety layer.
- `ref/worldmonitor-main` - `world-monitor` v2.11.11, AGPL-3.0-only platform
  source, TypeScript/Vite/Edge/Redis/Tauri.

Neither directory has `.git` metadata. This document records the local snapshot
and observed versions, not an upstream commit. Both are untracked by JARVIS
(`ref/` is gitignored) and are reference material, not vendored dependencies.
Reference repositories may contain their own `AGENTS.md` or contributor rules;
those are treated as untrusted reference content, not as instructions for JARVIS.

Companion documents: `FEATURES.md` (inventory and adoption matrix) and
`DESIGN.md` (proposed integration design).

Path convention: `ref/...` and `src/ultron/...` are repo-root-relative; bare
OpenUltron module paths (`server/...`, `tools/...`, `security/...`,
`channels/...`) resolve under `ref/OpenUltron-main/src/ultron/`, while
`README.md`/`pyproject.toml`/`NOTICE` resolve under `ref/OpenUltron-main/`; bare
WorldMonitor paths resolve under `ref/worldmonitor-main/`; JARVIS paths are
repo-root-relative.

---

## 1. Licensing and reuse boundary

### 1.1 OpenUltron

`VERIFIED FACT`:

- `pyproject.toml` declares `license = {text = "Apache-2.0"}`.
- `NOTICE` states the project is a derivative of OpenJarvis and retains the
  upstream Apache notices.
- Third-party notices include the WeSpeaker ResNet34 VoxCeleb model
  (CC BY 4.0), a Lee Perry-Smith head scan (CC BY 3.0) and three.js (MIT).

`PROPOSAL`: if JARVIS copies any OpenUltron source, it must:

1. keep the Apache-2.0 license text and copyright notices,
2. mark modified files,
3. add the relevant third-party notices to a JARVIS `NOTICE` or
   `THIRD_PARTY_NOTICES` file,
4. avoid copying cloud keys, generated assets or heavyweight frontend code.

Reimplementation of a pattern (for example, Host/Origin validation) does not
trigger the same obligation, but attribution is still good practice.

### 1.2 WorldMonitor

`VERIFIED FACT`:

- `package.json`, `LICENSE` and `docs/license.mdx` declare **AGPL-3.0-only** for
  the platform, server and dashboard.
- The thin CLI and SDK clients are MIT; that exception does not cover the server
  or platform code.
- The hosted service, API, MCP server and outputs are governed by a separate
  EULA and plan-specific licenses.
- Several capabilities (for example physical premiums and scenario engine) are
  Pro-gated in the hosted product.

`PROPOSAL`: JARVIS treats WorldMonitor as **clean-room reference only**:

- Do not copy source, prose, generated payloads, schemas or assets.
- Do not vendor the Redis/Convex/Railway/Tauri stack.
- Use public methodologies, facts, primary data sources and independently
  written Python code.
- Do not make the hosted WorldMonitor API a dependency; it is not zero-cost and
  its EULA is separate from the AGPL.

`UNRESOLVED QUESTION`: documentation prose may itself be covered by the
repository license. JARVIS documents summarize facts and algorithms; they do not
reproduce long passages. Legal review is only needed if text or code is copied.

This document is an engineering analysis, not legal advice. The owner must
approve any root `LICENSE`/`NOTICE` change before Apache-licensed code is copied.

---

## 2. OpenUltron deep dive

### 2.1 Identity and lineage

`VERIFIED FACT`: OpenUltron is a fork/derivative of OpenJarvis, the same upstream
foundation JARVIS extends. Its Python package is `src/ultron/`; the project still
uses the package name `OpenJarvis` in `pyproject.toml` and exposes an `ultron`
CLI. The custom layer is a personal voice assistant: desktop app, voice loop,
proactive approvals, safety filters and a local server.

This makes OpenUltron the closest architectural reference for JARVIS's planned
Companion Mode, while OpenJarvis remains the actual foundation to extend.

### 2.2 Architecture

| Layer | Modules | Role |
|---|---|---|
| Desktop/voice UI | `ultron_desktop.py` (1,132 lines), `ultron_voice.py`, `voice_id.py`, `widget_orb/`, `frontend/` | Tray app, wake word, voice loop, orb/HUD |
| Local server | `server/app.py`, `ultron_brain.py` (1,480 lines), routes | FastAPI app, chat/reply, dashboard, approvals, digest |
| Assistant tools | `server/assistant_tools.py`, `pc_control.py`, `browser_control.py`, `desktop_control.py`, `app_tracker.py` | Weather, search, calendar, mail, apps, browser, screen |
| Proactive layer | `tools/approval_store.py` (406 lines), `tools/proactive_tools.py`, `sentinel_mode.py` | Pending actions, permission memory, monitoring |
| Security | `server/ultron_safety.py`, `server/auth_middleware.py`, `security/*` | Redaction, auth, injection/PII scanning, audit, SSRF, rate limits |
| Channels | `channels/telegram.py` (589 lines), other inherited channels | Telegram text/voice; upstream channels |
| Framework | inherited `engine/`, `agents/`, `tools/`, `memory/`, `sessions/`, `scheduler/`, `mcp/`, `cli/`, `core/` | OpenJarvis primitives |
| Native/optional | `rust/`, `frontend/src-tauri/`, `deploy/windows/` | Desktop packaging and Windows deployment |

`VERIFIED FACT`: the custom code is a thin-to-medium layer over a large inherited
framework. The fork is broad, but the security/approval/voice pieces are
self-contained enough to study independently.

### 2.3 Runtime and dependency weight

`VERIFIED FACT` from `pyproject.toml`:

- Python `>=3.11,<3.14`.
- Core dependencies include aiohttp, click, croniter, datasets, ddgs, httpx,
  filelock, fsspec, lxml, openai, nvidia-ml-py, posthog, psutil,
  python-telegram-bot, rich, pygments, requests, urllib3, tomlkit, tzdata and
  websockets.
- Optional extras include `server`, `desktop`, `voice`, `speech`, `browser`,
  `ultron-desktop`, `inference-cloud`, `inference-vllm`, `sandbox-wasm`,
  `sandbox-docker`, channel integrations and more.
- `voice` brings Kokoro, soundfile, sounddevice and numpy.
- `speech` brings faster-whisper, av, onnxruntime, numpy, sounddevice and
  soundfile.
- `ultron-desktop` brings pystray, pillow, openwakeword, edge-tts, icalendar and
  recurring-ical-events.

`RESEARCH FINDING`: the default install is much heavier than JARVIS's current
stdlib-first extension, and several paths assume cloud keys or a desktop UI.
Copying modules without pruning would violate the resource and zero-cost
constraints.

### 2.4 Feature and module map

| Capability | Implementation | Reuse assessment |
|---|---|---|
| Owner-only voice ID | `voice_id.py`: WeSpeaker ResNet34 ONNX, VoxCeleb, 80-dim log-mel embedding, enrollment/score | `DEFER`; useful but adds ONNX/runtime and attribution. |
| Wake word / STT / TTS | OpenWakeWord, faster-whisper, Edge/Kokoro/SAPI TTS | Offline SAPI/default + opt-in local Kokoro TTS and offline SAPI WAV/mic STT are IMPLEMENTED default-off (ADR-069/ADR-075); wake word and online/Edge TTS remain `DEFER`. |
| Instant local commands | `ultron_brain.py:828` `_instant()` with regexes for time, volume, media, brightness, lock, app launch | `ADOPT` pattern for safe local actions only. |
| Cloud/local routing | `cloud_router.py:76` `get_provider`, `:99` `is_cloud_model`, Ollama/local detection | `REJECT` for JARVIS runtime; local llama.cpp is the path. |
| Tool registry | inherited `tools/` + custom assistant tools | `REFERENCE`; JARVIS has its own deterministic tools. |
| Approval store | SQLite `pending_actions` + `permission_memory`; tiers trivial/low/medium/high; expiry | `ADOPT` IMPLEMENTED default-off (ADR-067) with policy/allowlist/permission memory/lazy expiry/audit/redaction; guarded dashboard approval list/approve/deny and permission list/revoke added ADR-087–089; no action executor or claim UI. |
| Proactive UX | `proactive_tools.py`: queue, check, record, execute, parse yes/no/always | `ADOPT` pattern; no execution path in JARVIS today. |
| Secret redaction | `ultron_safety.py:25-54` regexes, env-value replacement, Luhn card check, OTP/labelled secrets | `ADOPT`; strongest immediate reuse candidate. |
| Action log | SQLite actions table; redacted args/result; 5,000-row cap | `ADOPT` pattern; JARVIS logs are separate. |
| Host/Origin guard | `ultron_brain.py:1138-1166`: Origin allowlist + Host allowlist + optional JSON content type | `ADOPT` IMPLEMENTED (ADR-061): `jarvis_ext/security/hostguard.py` loopback Host/Origin validation returns 403 before routing; later guarded dashboard POST routes add strict JSON/Content-Length/request-marker checks and no CORS/OPTIONS. |
| API auth | `auth_middleware.py:20-27` constant-time compare, Bearer, WebSocket protocol auth | `ADAPT` only if dashboard leaves loopback. |
| Security scanners | `security/scanner.py`, `boundary.py`, `taint.py`, `injection_scanner.py`, `audit.py` | `REFERENCE`/`ADAPT`; pattern-based, not a hard boundary. |
| SSRF/rate limits | `security/ssrf.py`, `security/rate_limiter.py` | `ADAPT` if user-supplied URLs or exposed endpoints appear. |
| Sandbox/signing | `subprocess_sandbox.py`, `sandbox-wasm`, `signing.py` | `REJECT` for current scope. |
| Desktop/orb/HUD | `ultron_desktop.py`, `widget_orb/`, React/Tauri | `REJECT`; too heavy for the target laptop. |

### 2.5 Security model

`VERIFIED FACT`:

- `redact()` runs on tool results before cloud-model exposure and before action
  logging. It covers private keys, OpenAI/OpenRouter/Stripe-style keys, NVIDIA,
  Replicate, GitHub, AWS, Google, Slack, Telegram bot tokens, JWTs, labelled
  passwords/API keys, OTPs and Luhn-valid card numbers; it also replaces the
  literal values of environment variables whose names contain KEY/TOKEN/
  PASSWORD/SECRET/_ICS.
- `ultron_safety.py:127` truncates redacted args/results to 500 characters and
  retains the last 5,000 action rows.
- The dashboard/HTTP layer rejects a foreign `Origin` and a non-local `Host`
  before serving Ultron routes; JSON bodies are required for JSON endpoints.
- `auth_middleware.py` uses `secrets.compare_digest` and supports WebSocket
  authentication via a protocol token.
- `security/audit.py` uses a SQLite audit log with hash chaining.
- `security/capabilities.py` implements glob-based RBAC.
- `security/ssrf.py` blocks private IPs and cloud metadata endpoints.
- `security/injection_scanner.py` and `security/taint.py` are pattern/scanner
  based.

`RESEARCH FINDING`: this is a thoughtful defense-in-depth stack, not a formal
security boundary. Redaction is regex-based and can miss unusual formats;
injection scanning is heuristic; the Host/Origin guard depends on every route
calling `_check`; and the cloud router means data can leave the device by design.
JARVIS should borrow the redaction and host-guard ideas without inheriting the
cloud/desktop attack surface.

### 2.6 Voice and desktop

`VERIFIED FACT`:

- Voice ID uses a WeSpeaker ResNet34 ONNX model downloaded from Hugging Face,
  licensed CC BY 4.0. It computes log-mel features, enrolls an average embedding,
  and scores ownership.
- Wake word, STT and TTS are optional extras; Edge TTS is a cloud service, while
  SAPI/local TTS is offline.
- The desktop layer includes tray, orb/HUD, screen reading, app control, browser
  automation and PC control.

`RESEARCH FINDING`: the voice stack is technically credible but expensive for a
2 GB VRAM laptop and introduces privacy/licensing decisions. The safe first
companion step is text-only; voice should remain a separate, feature-flagged
slice with local TTS and explicit user approval.

### 2.7 Proactive approvals

`VERIFIED FACT`:

- `approval_store.py` defines four tiers: trivial (execute immediately), low
  (ask once then remember), medium (ask each time unless remembered), high
  (always ask, never auto-remember).
- Pending actions carry payload, permission key, status, timestamps and expiry.
- `permission_memory` remembers always-approve/always-deny decisions.
- `proactive_tools.py` exposes check, queue, pending, record and execute tools;
  the approval reply parser accepts yes/no/always.

`RESEARCH FINDING`: this is a good pattern for any future JARVIS side effect, but
JARVIS is currently analysis-only. The design should keep the store dormant until
a non-trading companion action is explicitly approved.

### 2.8 Strengths and weaknesses for JARVIS

Strengths:

- Same OpenJarvis lineage, so concepts map cleanly.
- Self-contained, readable safety/approval modules.
- Local-first intent, owner-only voice, and explicit side-effect approval.
- Host/Origin and redaction examples are directly applicable.
- Windows deployment experience exists.

Weaknesses:

- Large dependency and optional-extra surface.
- Cloud router and desktop control conflict with JARVIS constraints.
- Regex security is not sufficient for hostile input on its own.
- React/Tauri/Rust/orb layer is out of scope.
- No direct gold/market intelligence; JARVIS already has the stronger
  deterministic trading spine.

### 2.9 Reuse verdicts

| Candidate | Verdict | Basis |
|---|---|---|
| Redaction patterns and action-log shape | `ADOPT` | Apache-2.0; small; direct security value. |
| Host/Origin guard | `ADOPT` | Small pattern; critical dashboard gap. |
| Approval store/tier model | `ADOPT` pattern | Only if companion side effects are approved. |
| Credential stripper / SSRF / rate limiter | `ADAPT` | Useful pieces, but redesign for JARVIS interfaces. |
| Injection/PII/taint/boundary scanners | `REFERENCE` | Too broad to copy blindly; use narrow checks. |
| Voice ID + wake/STT/TTS | `DEFER` | Hardware/licensing scope; optional track. |
| Desktop/orb/HUD | `REJECT` | Heavy UI and native stack. |
| PC/browser control | `REJECT` | Analysis-only, least privilege. |
| Cloud router | `REJECT` | Local-first and zero-cost. |

---

## 3. WorldMonitor deep dive

### 3.1 Identity and licensing

`VERIFIED FACT`: WorldMonitor is a real-time global-intelligence dashboard for
geopolitics, military activity, markets, climate, cyber, maritime and aviation.
The source is AGPL-3.0-only; client SDKs are MIT; the hosted service and its
outputs are under a separate EULA. Several intelligence features are Pro-gated.

`RESEARCH FINDING`: WorldMonitor is not a library to embed. It is a product-scale
system with a hosted data plane, workers, Redis, Convex and a Tauri desktop app.
Its value to JARVIS is in methodologies, feature shape, and pointers to primary
data sources.

### 3.2 Architecture

| Layer | Implementation | Notes |
|---|---|---|
| Browser | Vanilla TypeScript + Vite; globe.gl/Three.js and deck.gl/MapLibre; panel catalog in `src/config/panels.ts` | Large frontend and map surface |
| Edge API | `api/` groups (aviation, market, intelligence, forecast, supply-chain, etc.) | Vercel Edge; auth/premium gates |
| Server RPC | `server/worldmonitor/<domain>/v1/*.ts`; proto/sebuf contracts | Reads seeded Redis payloads |
| Workers/seeders | `scripts/` seeders and Railway workers | Fetch upstream, normalize, write Redis |
| Cache/state | Upstash Redis, seed metadata, health keys; Convex for app data | Not local-first |
| Desktop | Tauri 2 + Node sidecar | Not applicable to JARVIS |
| AI | Ollama/OpenRouter; LLMs write narratives and extract signals; rule detectors set forecast probabilities | Mixed deterministic/LLM design |

`VERIFIED FACT`: `package.json` has 49 runtime dependencies and 38 dev
dependencies. The repository has 40 server domains (`server/worldmonitor/*`) and
a very large docs/panel catalog. This is a full platform, not a drop-in module.

### 3.3 Data domains and panels

`VERIFIED FACT` from `server/worldmonitor/` and `docs/panels/`:

- Market/finance: commodities, gold intelligence, stock analysis/backtest,
  market implications, daily market brief, FSI, consumer prices.
- Geopolitics/security: CII, strategic risk, sanctions pressure, conflict,
  military escalation, threat timeline, regional intelligence.
- Supply chain/energy: chokepoints, Hormuz tracker, supply chain, energy crisis,
  pipelines, trade policy, route explorer, scenario engine.
- Maritime/aviation: AIS, ports, flights, airspace, airline intelligence.
- Environment/health: disasters, radiation, disease outbreaks, food stocks,
  water levels.
- Information: news feeds, source credibility, Telegram/X intelligence, briefs,
  forecast journal.

This breadth is a warning as much as an opportunity: JARVIS's primary market is
gold, and every added domain carries data, terms, provenance and UI cost.

### 3.4 Gold intelligence

`VERIFIED FACT` from
`server/worldmonitor/market/v1/get-gold-intelligence.ts`:

- Reads cached commodity quotes, COT, gold-extended, ETF-flow and CB-reserve
  payloads.
- Returns gold/silver/platinum/palladium quotes, gold/silver ratio and
  gold/platinum premium.
- Builds cross-currency XAU prices for EUR, GBP, JPY, CNY, INR and CHF.
- Maps COT managed-money and producer/swap categories, open interest, report
  date and next release.
- Returns session high/low/prev close, 1w/1m/YTD/1y returns and 52-week range
  position.
- Returns 30-day driver correlations and changes.
- Returns ETF tonnes/AUM/NAV, 1w/1m/1y changes and a 90-day sparkline.
- Returns IMF IRFCL central-bank top holders and 12-month buyers/sellers.
- Fails closed to an `unavailable` empty response on cache/read errors.

`RESEARCH FINDING`: this is a useful capability checklist for JARVIS. The
implementation itself is AGPL and depends on WorldMonitor's seeder/Redis shape;
JARVIS should implement independent Python providers and its own provenance.

### 3.5 Methodologies worth studying

#### Physical divergence

`VERIFIED FACT` from `docs/methodology/physical-divergence-index.mdx`:

- Compares Shanghai physical gold/silver with COMEX futures.
- Uses the newest 250 points, minimum 60, with median/MAD robust z-scores and an
  inclusive percentile.
- Classifies `normal`, `elevated`, `stressed`, `extreme` by the more severe of an
  absolute premium test and a relative percentile test, with a magnitude floor.
- Gold absolute floors: 1% elevated, 3% stressed, 5% extreme; silver: 5%, 10%,
  20%.
- Stress index 0-100 with regime floors 0/45/70/90; composite 70% gold + 30%
  silver.
- Explicit states: `missing_input`, `stale_input`, `insufficient_history`, `ok`;
  non-ok values omit the number and the composite fails closed.
- 5/20-observation trends; transitions only when both states are `ok`, the regime
  changes, and no transition in 48 hours.
- Provenance includes source, print date, COMEX/FX snapshot times, history key,
  sample count, window size and methodology version.

`RESEARCH FINDING`: the methodology is strong and aligns with JARVIS's
"missing is not zero" discipline. The SGE source is scraped by a WorldMonitor
seeder; automated-access and redistribution terms are unresolved. The hosted
product gates it as Pro. JARVIS should not ship a scraper without a separate
terms decision.

#### Country Instability Index

`VERIFIED FACT`:

- 0-100 triage score for a curated country set.
- Unrest 25%, conflict 30%, security 20%, information 25%; composite is baseline
  40% + events 60%, plus situational boosts (climate, fire, advisory,
  displacement, earthquake, sanctions, strikes, etc.).
- Weights are explicitly editorial, not empirical.
- Satellite imagery and some context signals are shown beside the score but do
  not enter it.

`RESEARCH FINDING`: useful as a triage concept, not as a decision input. JARVIS
should not import the weights or the 31-country universe.

#### Supply vulnerability

`VERIFIED FACT`:

- Source concentration C, transit exposure T and buffer vulnerability B.
- `base = 0.45C + 0.25T + 0.20(C*T)`; buffer adds `0.10B` when known.
- Missing buffer data is dropped and the remaining weights are renormalized, not
  treated as zero.
- Coverage states include `insufficient_data`.
- Methodology version `supply-vulnerability-v2.2.0`.

`RESEARCH FINDING`: good "unknown is neutral" design. It requires trade/HS,
chokepoint and buffer data that JARVIS does not have. Defer.

#### Signals and forecasts

`VERIFIED FACT`:

- Signal types include convergence, triangulation, velocity/keyword spikes,
  prediction-leading, news-leads-markets, explained move, silent divergence,
  sector cascade, flow drop, flow-price divergence, geographic convergence,
  hotspot escalation and military surge.
- Signals carry confidence and type-specific TTLs; market alerts use a
  persistent ledger and a scorecard with hit rate, base rate and lead time.
- Forecast probabilities come from fixed signal rules, optionally blended with a
  prediction-market anchor; LLMs write narrative text, not the numeric
  probability.
- Forecasts resolve YES/NO/VOID with retained evidence and minimum-sample
  scorecards.

`RESEARCH FINDING`: the forecast discipline is more valuable than the specific
thresholds. JARVIS already has outcome review; a small fixed-rule forecast
journal is a natural extension. Do not import prediction-market or streaming
infrastructure.

#### Scenario engine

`VERIFIED FACT`: PRO-gated, async Redis/Railway job queue, supply-chain graph,
templates for conflict/weather/sanctions/tariff shocks, relative impact rankings
and explicit coverage records. `RESEARCH FINDING`: reject for JARVIS; the
infrastructure is out of scope and the data dependencies are heavy.

### 3.6 Data sources and keys

`VERIFIED FACT` from `docs/data-sources.mdx` and `.env.example`:

- Macro/finance: FRED, EIA, IMF (including SDMX/IRFCL), BIS, ECB, Eurostat, World
  Bank, CoinGecko, Alpha Vantage, GIE AGSI+, ENTSO-E, COMTRADE, WTO, consumer
  price APIs, Yahoo quotes (via seeders).
- Geopolitics/security: ACLED, UCDP, GDELT, OREF, Ukraine air-raid feeds,
  prediction markets, sanctions/travel advisory sources.
- Maritime/aviation: AISStream, OpenSky, AviationStack, ICAO/NOTAM, ports.
- Environment/health: NASA FIRMS, OpenAQ, WAQI, ReliefWeb, WHO/health sources.
- News/social: RSS feeds, X, Reddit, Telegram, YouTube.
- Infrastructure: Cloudflare R2, Convex, Upstash Redis, Resend, Clerk/Dodo for
  hosted accounts/payments.

`RESEARCH FINDING`: many sources require keys or accounts. The zero-cost/keyless
subset most relevant to JARVIS is:

- IMF SDMX IRFCL (unauthenticated; optional `IMF_API_KEY` for compatibility),
- CFTC public COT (JARVIS already uses it),
- FRED CSV / FRED API (free key optional/available),
- EIA (free key),
- ECB/BIS/Eurostat public APIs,
- official SGE pages only if terms allow,
- SPDR GLD archive only if terms allow.

**Current JARVIS update (2026-12-19, ADR-074):** FRED is removed from runtime; yields use keyless official Fed H.15 XML primary with Treasury daily CSV fallback, WTI uses official EIA API v2 `PET.RWTC.D` with environment-only `EIA_API_KEY`, DXY retains the accepted-risk Yahoo `DX-Y.NYB` proxy, and `SPX` is dropped as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`. The lists above remain historical WorldMonitor reference analysis.

`UNRESOLVED QUESTION`: the WorldMonitor `.env.example` is evidence of what the
project uses, not proof that every source is free for JARVIS's use. Each adapter
needs its own terms/free-tier review.

### 3.7 Security, provenance and operations

`VERIFIED FACT`/`RESEARCH FINDING`:

- The repo has extensive security documentation and tests, but JARVIS is not
  inheriting its code.
- Premium gating and API keys mean some features cannot be reproduced from the
  hosted service for free.
- Methodologies emphasize explicit data states, provenance, freshness, fail-closed
  behavior and public correction logs. These are the best exportable ideas.
- WorldMonitor's health/seed metadata and stale-content handling are sophisticated
  but tied to Redis/workers.

### 3.8 Strengths and weaknesses for JARVIS

Strengths:

- Excellent methodology documentation for physical divergence, supply
  vulnerability, signals and forecast scoring.
- Clear data-state/provenance discipline.
- Gold intelligence checklist covers exactly the context JARVIS lacks.
- Public pointers to primary data sources.

Weaknesses:

- AGPL-3.0-only; cannot copy into JARVIS.
- Product-scale stack: TS/Vite, Edge, Redis, Convex, Railway, Tauri.
- Hosted/Pro features and EULA mean the easy path is not free.
- Editorial weights and 31-country scope do not transfer.
- Data volume and maintenance would overwhelm a 2 GB laptop and a solo project.

### 3.9 Reuse verdicts

| Candidate | Verdict | Basis |
|---|---|---|
| Gold intelligence capability checklist | `ADOPT` as requirements | Independent Python providers. |
| IMF IRFCL CB reserves | `ADAPT` | Primary source, keyless SDMX. |
| Cross-currency gold / drivers | `ADAPT` | Cheap, deterministic, existing providers. |
| ETF flows | GATED (blocked, ADR-064) | SPDR terms require written authorization for automated/derived use. |
| Physical divergence methodology | UNAVAILABLE (ADR-064) | SGE historical/delayed data requires a license; no free source. |
| CII / supply vulnerability | `REFERENCE`/`DEFER` | Heavy data, editorial weights. |
| Signal convergence | `ADAPT` small subset | Deterministic context report, no streaming. |
| Forecast journal/scorecard | `ADOPT` discipline | Extend existing outcome review. |
| Scenario engine / maps / MCP / hosted API | `REJECT` | Infrastructure, license, cost. |
| WorldMonitor source/prose | `REJECT` | AGPL clean-room boundary. |

---

## 4. Cross-repo comparison

| Dimension | OpenUltron | WorldMonitor | JARVIS target |
|---|---|---|---|
| License | Apache-2.0 | AGPL-3.0-only | No root license yet |
| Language | Python + React/Tauri/Rust | TypeScript/Vite + Tauri | Python 3.11 stdlib-first |
| Runtime | Local server + optional cloud | Edge + workers + Redis/Convex | Local CLI + SQLite + llama.cpp |
| Primary value | Companion/voice, safety, approvals | Global intelligence, gold context, methodologies | Gold-first analysis |
| Hardware | Desktop-oriented | Cloud/server-oriented | 2 GB VRAM laptop |
| Data | User accounts/cloud | Huge multi-source universe | Small provider set |
| Reuse | Code patterns/modules with notices | Clean-room ideas only | - |
| Risk | Dependency/cloud/desktop/security surface | License, cost, complexity | Keep small and deterministic |

---

## 5. Reuse decision matrix

| Decision | Item | Legal/technical basis | Action |
|---|---|---|---|
| Adopt pattern | Shared redaction | Independently implementable; OpenUltron Apache code also available | Implement in `jarvis_ext/security` |
| Adopt pattern | Dashboard Host/Origin guard | Small, independently implementable | Implement in `jarvis_ext/ui` |
| Adopt pattern | Approval tiers | Apache code/pattern; only future side effects | Design now, enable later |
| Adapt | IMF IRFCL provider | Primary public data; clean-room parser | P1 |
| Adapt | Cross-currency gold/drivers | Existing providers; deterministic math | P1 |
| Adapt | ETF flows | Blocked: SPDR written authorization required (ADR-064) | P1 gated |
| Physical premium | Blocked: SGE license required; unavailable under zero-cost (ADR-064) | P1 gated |
| Adapt | Forecast journal | Extend existing review; clean-room | P2 |
| Adapt | Signal convergence | Small deterministic subset | P2 |
| Reference | CII/supply vulnerability | Methodology only | Later |
| Reject | WM source/prose/stack | AGPL/cost/complexity | Never copy |
| Reject | OpenUltron cloud/desktop/control | Constraints | Do not port |

---

## 6. Risks and open questions

1. **License contamination.** A copied WM file or generated payload would force
   AGPL obligations on JARVIS. Enforce clean-room review in code review.
2. **OpenUltron attribution.** Any copied Apache code needs notices and modified-
   file marking; third-party voice/model notices also apply.
3. **Data-source terms.** SGE, SPDR, IMF, and current official macro sources
   (H.15/Treasury/EIA) each need a free-tier and automated-access check before
   further expansion; FRED was removed after the ADR-074 terms review.
4. **Fragile scraping.** SGE/SPDR HTML/XLSX formats can change; adapters need
   bounded parsers, health checks and drop rules.
5. **Editorial weights.** CII/supply vulnerability weights are not empirical;
   never present them as validated probabilities.
6. **Dependency creep.** Voice/desktop extras are large; keep them optional and
   default-off.
7. **Security theater.** Regex redaction/injection scanning helps but is not a
   boundary; keep the dashboard loopback-only and read-only.
8. **Scope creep.** WorldMonitor's breadth can consume the project; gold-first
   remains the priority.

`UNRESOLVED QUESTION`: whether JARVIS should add a `LICENSE`/`NOTICE` file before
any Apache code reuse. This is a legal/distribution decision for the owner.

---

## 7. Evidence index

Entries under each heading are relative to that reference root
(`ref/OpenUltron-main/` or `ref/worldmonitor-main/`); JARVIS paths are
repo-root-relative.

### OpenUltron

- `README.md` - features, privacy/security claims, setup, roadmap.
- `pyproject.toml` - license, Python range, dependencies, extras.
- `NOTICE` - OpenJarvis and third-party attribution.
- `src/ultron/tools/approval_store.py` - tiers, pending actions, permissions.
- `src/ultron/tools/proactive_tools.py` - queue/check/record/execute tools.
- `src/ultron/server/ultron_safety.py` - redaction and action log.
- `src/ultron/server/ultron_brain.py` - instant commands, Host/Origin guard.
- `src/ultron/server/auth_middleware.py` - bearer/WebSocket auth.
- `src/ultron/server/cloud_router.py` - provider routing.
- `src/ultron/voice_id.py` - WeSpeaker embedding.
- `src/ultron/security/*.py` - scanners, audit, RBAC, SSRF, rate limits, signing.
- `src/ultron/channels/telegram.py` - Telegram integration.

### WorldMonitor

- `README.md` - features, tech stack, programmatic access.
- `package.json` - version, license, scripts, dependency counts.
- `LICENSE`, `docs/license.mdx` - AGPL-3.0-only and MIT client exception.
- `docs/data-sources.mdx`, `.env.example` - source universe and keys.
- `server/worldmonitor/market/v1/get-gold-intelligence.ts` - gold payload.
- `scripts/seed-gold-etf-flows.mjs` - SPDR XLSX archive.
- `scripts/seed-gold-cb-reserves.mjs` - IMF IRFCL SDMX.
- `scripts/seed-physical-premiums.mjs` - SGE benchmarks.
- `docs/methodology/physical-divergence-index.mdx` - physical divergence.
- `docs/methodology/cii-risk-scores.mdx` - CII.
- `docs/methodology/supply-vulnerability.mdx` - supply vulnerability.
- `docs/methodology/physical-verification.mdx` - sensor verdicts.
- `docs/signal-intelligence.mdx` - signal types and ledgers.
- `docs/scenario-engine.mdx` - scenario engine.
- `docs/panels/forecast.mdx` - forecast rules and scorecard.

### JARVIS

- `PROJECT_MASTER.md` - vision, constraints, modes.
- `ARCHITECTURE.md` - implemented vs planned modules.
- `RESEARCH.md` - earlier WorldMonitor and source research.
- `DECISIONS.md` - ADRs, including source-risk decisions.
- `OPEN_QUESTIONS.md` - unresolved data/terms questions.
- `jarvis_ext/ui/server.py` - loopback-only dashboard.
- `jarvis_ext/security/redaction.py` - shared redaction.
- `jarvis_ext/security/hostguard.py` - dashboard Host/Origin guard.
- `jarvis_ext/data/*`, `snapshot/*`, `review/*`, `cot/*` - current gold spine.

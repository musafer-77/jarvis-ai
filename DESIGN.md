# DESIGN - Reference-Informed Integration Design

Status: **PROPOSAL**, except P0 (security hardening), P1a (central-bank
reserves), P1b (cross-currency and drivers), P2 (forecast journal and
convergence), and the P3 companion slice (approvals/policy, local SAPI/Kokoro
TTS, explicit local memory, offline STT, prompt context, transcript
persistence, read-only status panel, guarded snapshot Q&A, and opt-in guarded
memory/transcript/approval/permission dashboard actions including optional
low/medium approval remember), plus the nine-view specialist panel with
focused news/regime agents, which are **IMPLEMENTED** (ADR-061–063, 065–072,
075, 077, 079, 080, 082–090). This document designs
what JARVIS could adopt from `ref/OpenUltron-main` and `ref/worldmonitor-main`.
Nothing else here is implemented unless marked `IMPLEMENTED`. The current code
remains the source of truth.

Companion documents: `FEATURES.md` (inventory/verdicts) and
`REFERENCE_ANALYSIS.md` (architecture/licensing/evidence).

---

## 1. Purpose and non-goals

### 1.1 Purpose

- Harden the local dashboard and shared text handling with patterns proven in
  OpenUltron.
- Add gold context that JARVIS lacks: central-bank reserves, ETF flows,
  cross-currency prices, drivers and (conditionally) physical premiums.
- Add a disciplined fixed-rule forecast journal and a small deterministic
  convergence report without weakening the existing decision path.
- Leave a clean, optional seam for a future companion/voice slice.

### 1.2 Non-goals

- No WorldMonitor code, prose, schemas, Redis/Convex/Railway stack or hosted API.
- No trading, brokerage, order execution or position management.
- No cloud model router, telemetry, or paid data source.
- No Tauri/React/Rust orb, HUD or desktop control.
- No PC/browser automation, screen reading or file mutation.
- No LLM-authored probabilities, news truth claims or causal claims.

---

## 2. Decisions and constraints

`VERIFIED FACT` constraints:

- Windows 11, i7-1165G7, 16 GB RAM, MX450 2 GB VRAM, Python 3.11.
- Zero monetary cost, local-first, analysis-only, laptop not always on.
- SQLite for durable local state; `jarvis_ext/db.py` is the shared write seam
  (WAL, 10 s busy timeout, `BEGIN IMMEDIATE`, bounded retries).
- Provider adapters are deterministic and live behind interfaces with health,
  fallbacks and explicit data states.
- News, releases, geopolitics and reference material are context only; they never
  authorize tools and never override system instructions.

Decisions for this design:

1. **Clean-room WorldMonitor**: independent Python implementations of ideas; no
   source/prose copying.
2. **Apache-aware OpenUltron reuse**: prefer reimplementation; if code is copied,
   retain Apache notices and add a `NOTICE` update.
3. **Context, not decisions**: new gold/signal outputs do not change
   `BUY BIAS`/`SELL BIAS`/`WAIT`/`NO CLEAR DIRECTION` or confidence.
4. **Keyless first**: IMF SDMX and existing providers before any keyed source.
   Keys stay in user environment variables, never in config or logs.
5. **Ship small**: each phase is independently testable and reversible.

---

## 3. Target architecture

```text
                    +-------------------------------+
                    |  Existing JARVIS gold spine   |
                    |  price/macro/calendar/news    |
                    |  TA -> snapshot -> review     |
                    |  explanations / evidence      |
                    +---------------+---------------+
                                    |
             +----------------------+----------------------+
             |                                             |
   +---------v----------+                       +----------v-----------+
   | security/          |                       | intel/gold/          |
   | redaction          |                       | cb_reserves          |
   | host guard         |                       | etf_flows            |
   | untrusted text     |                       | cross_currency       |
   +---------+----------+                       | drivers              |
             |                                  | physical_premium     |
             |                                  +----------+-----------+
             |                                             |
   +---------v----------+                       +----------v-----------+
   | ui/server.py       |                       | CLI / dashboard      |
   | read-only panels   |<----------------------| context report       |
   +--------------------+                       +----------+-----------+
                                                           |
   +--------------------+                       +----------v-----------+
   | forecast/          |                       | signals/             |
   | fixed-rule journal |                       | deterministic        |
   | YES / NO / VOID    |                       | convergence report   |
   +--------------------+                       +----------------------+

   +--------------------+
   | companion/         |  optional, default-off
   | approvals + voice  |  no side effects without explicit approval
   +--------------------+
```

Data flow rules:

- `intel/gold` reads providers, normalizes, adds provenance, returns a report.
- The report is rendered by CLI/dashboard and may be attached to a future
  snapshot schema as context only.
- `signals` reads existing snapshot/history/context outputs; it never fetches
  new data and never changes the decision.
- `forecast` writes its own SQLite journal; it does not write snapshot history.
- `security` is shared by dashboard, logs and any model-facing text.

---

## 4. Module designs

### 4.1 `jarvis_ext/security/` (IMPLEMENTED; ADR-061, ADR-082, ADR-083)

Purpose: one small, well-tested seam for secret redaction, untrusted text and
loopback request validation.

Files:

```text
jarvis_ext/security/
  __init__.py
  redaction.py      # shared text redaction (IMPLEMENTED)
  untrusted.py      # bounded, labeled external text (IMPLEMENTED)
  hostguard.py      # dashboard Host/Origin validation (IMPLEMENTED)
```

Public interface:

```python
# redaction.py
def redact_text(value: str, *, limit: int | None = 240) -> str: ...
def redact_error_text(value: str | None, *, limit: int = 240) -> str | None: ...

# hostguard.py
class HostGuardError(ValueError): ...
def validate_dashboard_request(
    headers: Mapping[str, str],
    *,
    host: str,
    port: int,
) -> None: ...

# untrusted.py
DEFAULT_UNTRUSTED_LIMIT = 2000
MIN_UNTRUSTED_LIMIT = 64
MAX_UNTRUSTED_LIMIT = 8000

@dataclass(frozen=True, kw_only=True)
class UntrustedText:
    text: str
    label: str
    source: str | None = None
    limit: int = DEFAULT_UNTRUSTED_LIMIT
    def render(self) -> str: ...

def wrap_untrusted(
    value: str,
    *,
    label: str,
    source: str | None = None,
    limit: int = DEFAULT_UNTRUSTED_LIMIT,
) -> str: ...
```

Planned additions, not implemented: `redact_mapping()` and `contains_secret()`.

`redaction.py` requirements:

- Cover private keys, common API-key prefixes, bearer tokens, JWTs, Telegram bot
  tokens, labelled passwords/PINs, OTPs and Luhn-valid cards.
- Replace literal values of environment variables whose names contain
  KEY/TOKEN/PASSWORD/SECRET (minimum value length 8).
- Preserve harmless text; add false-positive tests.
- Optional length cap for logs; never log the original.
- Implemented clean-room; no OpenUltron code copied.

`untrusted.py` requirements:

- Redact and bound external text through `redact_text()`; cap at `limit` (64-8000,
  default 2000).
- Require a safe trimmed label and optional source; redact and cap source at 240
  characters.
- HTML-escape content and metadata, and emit deterministic `<untrusted>` boundaries.
- Treat the label as advisory prompt context, not a security boundary.
- Keep the helper usable standalone; prompt wiring lives in
  `jarvis_ext/agents/prompt_context.py` (ADR-083).

Prompt integration (`jarvis_ext/agents/prompt_context.py`, ADR-083):

- `build_prompt_payload()` deep-copies a snapshot mapping and wraps external
  news, event-risk, release-surprise, and event-derived fields without mutating
  the original payload.
- `build_prompt_manifest()` wraps evidence `detail` at the existing 320-character
  bound while preserving IDs, labels, source paths, stances, and warnings.
- `prompt_json()` emits compact ASCII JSON; Gold, Master, focused-specialist,
  and inherited Q&A prompts require treating `<untrusted>` blocks as data.
- Master builds evidence/citation metadata from the original payload; prompt-only
  synthesis uses the sanitized copy.
- Does not alter deterministic analysis, fallback, citation audit, decisions,
  providers, or config; no whole-payload wrapping or new dependency.

`hostguard.py` requirements:

- Parse `Host` defensively: strip port, handle IPv6 brackets.
- Allow only loopback hostnames plus the configured bind host; require the
  configured bind port (port 80 may omit it).
- If `Origin` is present, allow only `http://127.0.0.1:<port>`,
  `http://localhost:<port>` and `http://[::1]:<port>`; otherwise reject.
- Reject foreign Host/Origin with 403 before reading data.
- No CORS headers; no cross-origin support.
- Keep the server read-only and bound to IPv4 loopback.

Dashboard integration (`jarvis_ext/ui/server.py`):

- Call `validate_dashboard_request` at the start of `do_GET`; `do_HEAD` inherits
  it.
- Keep `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and
  `Referrer-Policy: no-referrer`; send
  `Content-Security-Policy: default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`.
- Redact problem responses through the shared redactor.
- Do not add POST routes in the P0 hardening slice (later opt-in guarded POST routes are listed in 4.6 and share the same Host/Origin and framing guards).

Tests:

- Redaction: each pattern, quoted/prefixed labels, env-name substring
  replacement, harmless strings, card Luhn.
- Untrusted text: rendering, source omission, secret/metadata redaction,
  truncation, escaping, determinism, validation, and limit boundaries.
- Host guard: valid host, host with port, IPv6 loopback, foreign host, foreign
  origin, missing origin, wrong port.
- Dashboard: 403 on bad headers; normal page still renders; all existing tests
  unchanged.

### 4.2 `jarvis_ext/intel/`

Purpose: deterministic gold context providers with explicit provenance and
states. This is a new package; it does not replace existing `data/` adapters.

```text
jarvis_ext/intel/
  __init__.py
  types.py              # Provenance, DataState, SourceRef, context dataclasses (IMPLEMENTED)
  errors.py             # IntelError / IntelProviderError / IntelCacheError (IMPLEMENTED)
  config.py             # [intel.gold] config loading + validation (IMPLEMENTED)
  paths.py              # cache dir/path resolution + repo guard (IMPLEMENTED)
  store.py              # atomic versioned JSON cache save/load (IMPLEMENTED)
  gold/
    __init__.py
    service.py          # GoldContextService aggregator (IMPLEMENTED)
    cb_reserves.py      # IMF IRFCL SDMX provider (IMPLEMENTED, ADR-062)
    format.py           # text rendering (IMPLEMENTED)
    cross_currency.py   # daily XAU crosses (IMPLEMENTED, ADR-063)
    drivers.py          # 30-day correlations (IMPLEMENTED, ADR-063)
    etf_flows.py        # SPDR archive (gated, PLANNED)
    physical_premium.py # SGE premium (gated, PLANNED)
```

#### Shared types

```python
class DataState(str, Enum):
    OK = "ok"
    MISSING = "missing"
    STALE = "stale"
    INSUFFICIENT_HISTORY = "insufficient_history"
    ERROR = "error"

@dataclass(frozen=True)
class SourceRef:
    name: str
    url: str
    as_of: str | None
    retrieved_at: str
    license_note: str

@dataclass(frozen=True)
class Provenance:
    sources: tuple[SourceRef, ...]
    state: DataState
    warnings: tuple[str, ...] = ()

@dataclass(frozen=True)
class GoldContextReport:
    as_of: str
    methodology_version: str
    cb_reserves: CbReserves | None
    etf_flows: EtfFlows | None
    cross_currency: tuple[CrossCurrencyGold, ...]
    drivers: tuple[GoldDriver, ...]
    physical_premium: PhysicalPremium | None
    provenance: Provenance
```

Rules: non-ok sections omit numbers; never substitute zero; each section carries
its own state/provenance; the report itself can be `ok` while individual
sections are missing.

#### `cb_reserves.py` - IMF IRFCL (IMPLEMENTED, ADR-062)

- Endpoint family: keyless IMF SDMX 3.0 `IMF.STA/IRFCL` dataflow, monthly
  frequency, `S1XS1311` sector, query `c[TIME_PERIOD]=ge:YYYY-MM`.
- Indicator: `IRFCLDT1_IRFCL56V_FTO` (fine troy ounces). USD pairs:
  `IRFCLDT1_IRFCL56_USD` (gold value) and `IRFCLDT1_IRFCL65_USD` (total
  reserves) in the same request for approximate percent-of-reserves.
- Parse bounded JSON with stdlib; validate series/observation dimensions,
  ignore unknown sectors/indicators and non-ISO3 aggregates (`EZB`, `G163`,
  `WBG`), and drop individual holder observations above 10,000 t with a warning
  naming the excluded codes (live AGO/BRA outliers).
- Convert fine troy ounces to tonnes with `32,150.7466 oz/t`; preserve the
  indicator, source URL, retrieval time, and methodology version.
- Expose up to 10 top holders, 12-month buyers/sellers (baseline at least 12
  months earlier with a 2-month lag tolerance), and percent of reserves only
  when data supports it, with the IMF valuation-convention caveat.
- States: `ok`; `stale` when the monthly print exceeds `stale_after_days`
  (default 45) past month end, recomputed on read; `insufficient_history` when
  fewer than 12 distinct months are available (numbers omitted); `missing`;
  `error` with a safe redacted message and no numbers. Never substitute zero.
- Cache under `%LOCALAPPDATA%\JARVIS\intel\cb_reserves.json` (atomic write,
  `JARVIS_INTEL_CACHE_DIR` or optional `[intel.gold] cache_dir` override,
  repo-local paths rejected); refuse to save `error`.
- Attribution and terms: IMF Copyright & Usage (effective 2024-10-11) permits
  reuse with attribution; automated bulk download/commercial reuse needs
  permission. JARVIS makes one bounded request, caches locally, and never
  redistributes (accepted context-only risk, ADR-062).
- Context only; no key required.

Interface:

```python
class CbReservesProvider(Protocol):
    def fetch(self) -> CbReserves: ...
```

#### `cross_currency.py` (IMPLEMENTED, ADR-063)

- Convert XAU/USD into EUR, GBP, JPY, CNY, INR, CHF.
- Prefer daily official/reference FX, official H.15/Treasury yields, or Yahoo
  DXY proxy series; do not spend
  6 extra Twelve Data credits per 15-minute run.
- Cache daily; refresh in the daily review pass, not the monitor heartbeat.
- State `stale` when the FX date is older than 3 calendar days.
- Formula: multiply for USD/XXX pairs and divide for XXX/USD, as appropriate;
  validate positive finite values.
- Implementation joins the latest common gold/FX date (no mismatched dates),
  uses keyless ECB EXR daily EUR reference rates, and attributes the ECB.

#### `drivers.py` (IMPLEMENTED, ADR-063)

- Deterministic 30-observation correlations from existing daily series:
  DXY proxy, US10Y, oil, S&P proxy, silver (only if available).
- Report symbol, label, value, change percent and correlation; no causal claim.
- State `insufficient_history` below 30 paired observations.
- No new provider dependency; reuse `jarvis_ext/data` series.
- Implementation uses Pearson correlation over 30 paired daily percent-change
  returns requiring 31 common closes; zero-variance series report an error
  instead of a fabricated zero.

#### `etf_flows.py` (gated)

- Source: SPDR Gold Shares historical archive (new XLSX API), daily.
- Gate: **BLOCKED (ADR-064)**. SPDR's Terms and Conditions permit save/display/print only for personal, non-commercial use and prohibit copying, transmission, display, derivative works, and non-navigational access/monitoring without prior written authorization from World Gold Trust Services (`sprdgoldshares@gold.org`). The XLSX endpoint is not a documented public API. Do not implement or scrape until written authorization is recorded.
- If authorized, parser: stdlib `zipfile` + `xml.etree` for one sheet; cap compressed and
  uncompressed bytes; reject macros/extra sheets; parse only date, NAV, tonnes,
  AUM.
- Cache daily; retain a bounded history (for example 90 days) for changes and
  sparkline.
- State `missing` if the provider is disabled; `stale` if the last date is older
  than 4 calendar days.
- Default `enabled = false` until the gate is cleared.

#### `physical_premium.py` (gated)

- Source: Shanghai Gold Exchange benchmark page vs COMEX; daily.
- Gate: **UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT (ADR-064)**. SGE's Licensed Market Data Distributors page states historical and delayed market data are licensed products and that without permission from SGE or its information company no institution or individual may disseminate, operate, or use SGE trading information. Do not scrape or implement.
- If a free licensed source appears, parser: bounded HTML parser; accept only the documented benchmark table; keep
  source URL, print date and contract.
- Normalization: trailing window of 250 points, minimum 60; median/MAD robust
  z-score; absolute + relative regime with magnitude floor; explicit states;
  composite 70/30 gold/silver; trend by observation count; optional transition
  report.
- Default `enabled = false`; no retries that could look abusive.
- If a source gate is not cleared, do not ship a scraper; only a manually supplied local file could be considered after a separate terms decision.

#### `service.py`

```python
class GoldContextService:
    def __init__(self, providers: GoldContextProviders, *, cache: ContextCache): ...
    def build(self, *, refresh: bool = False) -> GoldContextReport: ...
```

- Run independent providers with bounded timeouts; a failure degrades one section,
  never the whole report.
- Merge provenance and warnings; deterministic ordering.
- Never raise provider exceptions to the CLI; return `error` state with a safe
  message.
- `refresh=False` reads cache; `refresh=True` is used by a daily command/review.

#### CLI and dashboard

- Add `jarvis intel gold [--refresh] [--format text|json] [--save]`.
- Render a compact context panel; no new decision fields.
- The daily review launcher runs `intel gold --refresh --save` in a separate
  process after outcome review; it never touches the monitor credit budget.
- Optional: attach `context` to a future `gold_snapshot_v7` only after review.
  Do not silently change `gold_snapshot_v6`.

Tests:

- Fixture-based SDMX/SPDR/SGE parsers; malformed/oversized payloads.
- Unit conversions and state transitions.
- Missing/stale/error behavior; no zero substitution.
- Deterministic report ordering and JSON schema.
- CLI read-only behavior; dashboard escaping.

### 4.3 `jarvis_ext/forecast/` (IMPLEMENTED, ADR-065)

Purpose: a small, auditable fixed-rule forecast journal. It is not an LLM
oracle and not a trading signal.

```text
jarvis_ext/forecast/
  __init__.py
  config.py      # [forecast] config loader
  types.py       # Forecast, Rule, Resolution, Scorecard
  rules.py       # fixed rule definitions and validation
  store.py       # SQLite journal (shared db seam)
  resolve.py     # YES/NO/VOID resolution from stored evidence
  scorecard.py   # Brier/Wilson, minimum samples
  service.py     # saved-snapshot issuance/resolution composition
  format.py      # text/JSON
```

Core rules:

- A forecast has a question, rule id, fixed probability, deadline/horizon,
  domain, evidence snapshot and methodology version.
- The probability is set by the rule author, not an LLM.
- Resolution is YES/NO/VOID; VOID is never counted as a hit or miss.
- The original rule is retained even if corrected later.
- Evidence is stored with the forecast and resolution.
- Scorecard uses family-level counts, not repeated runs; require minimum samples
  before publishing a score (for example >= 30 families with >= 5 YES and >= 5
  NO).
- No prediction-market blending; no streaming; no paid data.
- SQLite table is append-only for forecasts/resolutions; edits create a new row.

This deliberately mirrors the *discipline* of WorldMonitor's forecast panel
without copying its code, thresholds or infrastructure.

### 4.4 `jarvis_ext/signals/` (IMPLEMENTED, ADR-066)

Purpose: a deterministic report that summarizes agreement/conflict across
existing context. It is **not** a new decision engine.

```text
jarvis_ext/signals/
  __init__.py
  types.py
  convergence.py
  format.py
  alerts.py      # bounded conflict alert builder
```

Inputs: current snapshot, history changes, TA regime, macro alignment, COT,
news category coverage, release surprises, gold context sections, price change.

Outputs: observations, conflicts, missing context, and a plain-language summary.
No score that looks like a probability; no BUY/SELL language; no confidence
change. The report is explicitly labeled "context only".

Rules:

- Only deterministic, documented rules; no LLM.
- Missing context is reported as missing, never neutral-by-default.
- Conflicts are surfaced, not averaged away.
- Deduplicate by a stable key; do not alert on every run.
- The dashboard may show a card; it must not become a decision input without a
  new ADR.

### 4.5 `jarvis_ext/companion/` (IMPLEMENTED, ADR-067/ADR-068/ADR-069; opt-in, default-off; Kokoro ADR-075)

Purpose: a safe, default-off approval seam, offline local voice (TTS + STT), and
explicit-only local facts/preferences optionally injected as prompt context. No
action executor exists and no side effect can run without explicit user approval.

```text
jarvis_ext/companion/
  __init__.py
  config.py      # [companion] config loading + validation
  errors.py      # shared CompanionError
  paths.py       # repo-path/:memory: guards + default local DB paths
  approvals.py   # SQLite pending actions, permission memory, audit, redaction
  memory.py      # explicit SQLite facts/preferences, search, metadata-only audit
  policy.py      # tiers, allowlist, permission-memory decisions
  voice.py       # LocalVoice: default Windows SAPI TTS + opt-in local Kokoro TTS
  stt.py         # fixed PowerShell Windows SAPI local STT (WAV file + mic)
  context.py     # bounded companion-memory prompt block
  format.py      # text/JSON companion renderers
```

- Approval tiers: trivial/low/medium/high; high always asks and ignores memory.
- Any action requires companion enabled + an explicit allowlist entry and a policy check.
- Remembered allow/deny applies only to low/medium; `CompanionService.claim` revalidates enabled + allowlist before the store's internal atomic single-use claim.
- Pending and approved actions expire 24h after creation; audit events are append-only; payloads/summaries are redacted and bounded.
- Local offline TTS uses built-in Windows SAPI (`System.Speech`) as the default or opt-in local Kokoro behind the same `LocalVoice.speak()` seam (ADR-075). Kokoro requires a local `tts_model_path` (validated `config.json`, `kokoro-v1_0.pth`, `voices/<voice>.pt`), lazily imports the separately installed global `kokoro` package (no repository dependency or downloads), runs on CPU, caches its pipeline per instance, converts chunks to in-memory mono 24 kHz PCM16 WAV, and plays with `winsound`; errors are redacted `VoiceError` and there is no silent fallback. Online/Edge TTS and Telegram voice remain deferred.
- Local offline STT (ADR-069) uses a fixed PowerShell `System.Speech` script behind `enabled + stt`: `transcribe <wav>` validates a local `.wav` (<=20 MB), `listen` uses the default microphone, timeout is 30s default/max 120s, transcripts are redacted and capped at 4,000 chars, and no audio or transcript is persisted; none of it is stored to memory. Live-microphone `listen` was verified manually on 2026-12-18 (exit 0 text/JSON; recognition accuracy varies with the microphone/recognizer).
- Companion memory (ADR-068) is explicit CLI/API only and requires `enabled + memory`; it uses a separate SQLite DB (a resolved path equal to the approvals DB is rejected); disabled calls and absent-DB reads/no-op deletes never create files.
- Memory kinds are `fact`/`preference` in fixed namespace `companion`: redacted content up to 1,000 chars, max 8 tags x 32 chars (case/characters preserved, folded for search/dedupe), max 500 entries, per-kind case-insensitive duplicate rejection, and deterministic newest-first token-substring search. Audit rows contain only event metadata (kind, tag counts/count), never content, tags, or queries.
- Prompt context (ADR-069) requires `enabled + memory + memory_context`. `GoldAgent`, `MasterAgent`, and focused agents lazily append a bounded, redacted `<companion_memory>` block (max 5 entries, 300 chars each, 2,000 total) matched by <=8 normalized query tokens (OR search, newest first). The block is explicitly context-only, not evidence, not instructions, and not citable; it never enters evidence, citations, decision logic, snapshots, alerts, or monitor state.
- The dashboard Companion panel (ADR-070) is read-only and counts-only: feature flags, approval/memory database presence, approval/status counts, remembered-permission/allowlist counts, and memory count (`n/a` when disabled). It never renders memory content or approval summaries/payloads, never creates databases, and degrades to an unavailable panel with a redacted warning if status loading fails.
- `jarvis companion converse` (ADR-071) is a single-turn voice ask through the existing routing/ask path: `enabled + stt` gate, one microphone listen via `LocalSpeechToText.listen()`, auto routing by default with explicit `--agent` override, shared `gold_snapshot` defaults for snapshot agents, transcript + route + answer, no TTS, no memory write, no executor, and redacted errors. Text output puts transcript/route on stderr and answer on stdout; `--json` returns `{transcript, agent, route, answer}`. `_configure_console()` configures stdout/stderr as UTF-8 with replacement errors so Unicode answers/transcripts do not crash legacy Windows consoles (ADR-072). Live-microphone smoke verified default/auto and explicit gold JSON paths on 2026-12-18; transcript persistence was later added default-off under ADR-077.
- No PC/browser control, no cloud router, no file mutation, no executor.
- No new dependencies; no OpenUltron code was copied for these slices.

### 4.6 Dashboard

- Add the Host/Origin guard and security headers from 4.1.
- Add read-only GET panels for the gold context report, forecast scorecard, and companion status/counts (ADR-070); initial HTML/JSON remain free of memory contents, approval summaries, permissions, and transcripts, and later opt-in panels load those only on demand through guarded POST routes (ADR-085-089).
- Keep the dashboard loopback-only with read-only GET panels. Guarded same-origin POST routes are limited to local snapshot Q&A (`POST /api/qa`, ADR-079: strict bounded JSON, local model only, no tools/memory/persistence/fetch/state writes) and opt-in companion actions (ADR-085 memory add/list/delete, ADR-086 transcript list/search/delete, ADR-087 approval list/approve/deny, ADR-088 permission list/revoke, ADR-089 optional low/medium approval remember; each requires the same exact request marker, strict bounded JSON, no transfer/content encoding, no CORS/OPTIONS, and delegates to the existing companion services without arbitrary permission creation, allowlist/config editing, clear-all UI, or execution/claim).
- Escape all provider text; do not render raw HTML from sources.
- Add a stale/missing badge per section; no fake freshness.
- Read companion state only from existing local DBs; never create files or mutate state while loading.

---

## 5. Data contracts

### 5.1 Central-bank reserves

| Field | Type | Notes |
|---|---|---|
| `as_of_month` | `YYYY-MM` | IMF period |
| `indicator` | string | SDMX indicator id |
| `value_is_ounces` | bool | Conversion provenance |
| `total_tonnes` | float or null | Only when ounces are valid |
| `top_holders` | list | `iso3`, `name`, `tonnes`, `pct_of_reserves` |
| `top_buyers_12m` | list | `iso3`, `name`, `delta_tonnes_12m` |
| `top_sellers_12m` | list | same |
| `state` | enum | `ok/missing/stale/insufficient_history/error` |

### 5.2 ETF flows

| Field | Type | Notes |
|---|---|---|
| `as_of_date` | date | Last archive date |
| `tonnes` | float | Positive |
| `aum_usd` | float | USD |
| `nav` | float | Per-share NAV |
| `change_w1/m1/y1_tonnes` | float or null | Bounded history |
| `change_w1/m1/y1_pct` | float or null | Derived |
| `sparkline_90d` | list[float] | Bounded |
| `state` | enum | explicit |

### 5.3 Physical premium

Per metal: `premium_pct`, `regime`, `stress_index`, `percentile`, `robust_z`,
`trend_5`, `trend_20`, `state`, `print_date`, `methodology_version`.
Composite only when both metals are `ok`.

### 5.4 Forecast

| Field | Type | Notes |
|---|---|---|
| `forecast_id` | string | Stable hash of rule/version/symbol/baseline/horizon |
| `question` | string | Human-readable |
| `rule_id` / `rule_version` | string | Fixed rule and version |
| `probability` | float | Author-set, not LLM (`0 < p < 1`) |
| `baseline_date` / `baseline_close` | date/float | Saved snapshot baseline |
| `deadline` | ISO date | Resolution time (first completed daily bar on/after) |
| `horizon_days` | int | Bounded (1-365; initial rule 5) |
| `status` | enum | `pending/yes/no/void` |
| `evidence` | JSON | Bounded (32 KiB), JSON-serializable |
| `methodology_version` | string | Audit trail |
| `revision` / `supersedes_id` | int | Append-only revision lineage |
| `issued_at` | ISO datetime | Issuance time |

---

## 6. Configuration and keys

Proposed `config/jarvis.toml` additions (all default-off or safe defaults):

Implemented for P1a/P1b (`[intel.gold]` in `config/jarvis.toml` and
`config/jarvis.bonsai.toml`):

```toml
[intel.gold]
enabled = true
cb_reserves = true
cross_currency = true
drivers = true
timeout_seconds = 20
max_response_bytes = 2000000
stale_after_days = 45
# cache_dir is optional; unset -> %LOCALAPPDATA%/JARVIS/intel
```

Implemented for P2 (`[forecast]` in `config/jarvis.toml` and
`config/jarvis.bonsai.toml`):

```toml
[forecast]
enabled = true
db_path = ""                   # empty -> %LOCALAPPDATA%/JARVIS/forecast.sqlite3
```

Implemented for P3 (`[companion]` in both profiles, default-disabled):

```toml
[companion]
enabled = false                # explicit opt-in required
voice = false                  # local TTS (SAPI default or Kokoro) requires enabled + voice
stt = false                    # local SAPI STT requires enabled + stt
memory = false                 # explicit local memory requires enabled + memory
memory_context = false         # prompt injection requires enabled + memory + memory_context
db_path = ""                   # empty -> %LOCALAPPDATA%/JARVIS/companion.sqlite3
memory_db_path = ""            # empty -> %LOCALAPPDATA%/JARVIS/companion-memory.sqlite3
tts_engine = "sapi"            # "sapi" default or "kokoro" (opt-in, local only)
tts_model_path = ""            # local Kokoro model dir; required when tts_engine="kokoro"
tts_voice = ""                 # SAPI default voice or Kokoro voice id (Kokoro default af_heart)
tts_rate = 0                   # SAPI only; bounded -10..10 (Kokoro speed fixed at 1.0)
stt_language = ""              # empty -> en-US if installed; else first installed recognizer
stt_timeout_seconds = 30.0     # bounded 1..120

[companion.allowlist]
```

Remaining proposed additions (not implemented):

```toml
[intel.gold]
etf_flows = false              # enable only after terms review
physical_premium = false       # enable only after terms review

[security]
redact_external_text = true
dashboard_host_guard = true
```

Environment variables:

- `IMF_API_KEY` (optional; keyless default).
- `EIA_API_KEY` only for the implemented WTI adapter (environment-only, never repo/config/logs). No `FRED_API_KEY` is used.
- `JARVIS_FORECAST_DB` overrides the local forecast journal path.
- `JARVIS_COMPANION_DB` overrides the companion approval DB path.
- `JARVIS_COMPANION_MEMORY_DB` overrides the companion memory DB path.
- `JARVIS_COMPANION_TTS_ENGINE` / `JARVIS_COMPANION_TTS_MODEL_PATH` override the local TTS engine/model directory; `JARVIS_COMPANION_TTS_VOICE` overrides the selected engine's voice and `JARVIS_COMPANION_TTS_RATE` overrides SAPI rate only (Kokoro speed stays 1.0).
- `JARVIS_COMPANION_STT_LANGUAGE` / `JARVIS_COMPANION_STT_TIMEOUT` override the speech recognizer culture/timeout (the WAV path/mode env vars are set internally by the fixed script launcher).
- No secrets in `config/jarvis.toml`, logs, dashboards or commits.

Zero-cost policy:

- Prefer keyless/public data.
- Cache daily data; do not poll providers every 15 minutes.
- Respect provider limits; stop on 429 and surface a stale/missing state.
- If a source becomes paid or terms conflict, disable it and keep the last state
  honest; do not silently substitute.

---

## 7. Licensing and attribution

### OpenUltron

- Default: reimplement patterns; do not copy heavy modules.
- If code is copied: retain Apache-2.0 notices, mark modified files, add
  `NOTICE`/`THIRD_PARTY_NOTICES` entries, and record the source path/version.
- Voice ID model attribution (WeSpeaker, CC BY 4.0) applies only if that model is
  adopted.

### WorldMonitor

- Clean-room only. No source/prose/schema copying.
- Cite public methodology concepts and primary data sources.
- Never vendor or call the hosted API as a dependency.
- Add a review checklist item: "Does this diff contain AGPL-derived code or text?"

### Data sources

- Each adapter records source URL, retrieval time, license/terms note and a drop
  rule.
- IMF IRFCL: attribution with reuse; automated bulk download/commercial reuse
  needs permission, so JARVIS makes one bounded context request, caches locally,
  and never redistributes. Drop rules are recorded in ADR-062.
- Unverified terms remain `UNRESOLVED QUESTION` and the adapter stays disabled.

---

## 8. Phased roadmap

### P0 - Security hardening (IMPLEMENTED, ADR-061)

Scope: `jarvis_ext/security/`, dashboard/monitor/tool error integration, tests, docs.

Acceptance:

- Redaction patterns and env values removed; harmless text unchanged.
- Dashboard rejects foreign Host/Origin with 403; loopback works.
- CSP/referrer/frame headers present.
- Existing dashboard tests plus new security tests pass.
- No new dependency.

### P1a - Central-bank reserves (IMPLEMENTED, ADR-062)

Scope: IMF IRFCL provider, cache, CLI, dashboard section.

Acceptance (met):

- Fixture parser handles valid/malformed/oversized SDMX; live keyless pull
  verified on 2026-12-17 (2026-11: 30,870.30 t, 78 holders, USA 8,133.53 t).
- Troy-ounce conversion verified; implausible per-holder values above 10,000 t
  are dropped with a warning.
- `ok/stale/missing/insufficient_history/error` states tested.
- Keyless run works; no key is stored or logged.
- No decision-path change; dashboard reads only the local cache.

### P1b - Cross-currency and drivers (IMPLEMENTED, ADR-063)

Scope: daily cached crosses, 30-day correlations.

Acceptance:

- Formula tests for multiply/divide pairs; non-positive values rejected.
- Daily refresh does not increase monitor credit use.
- Insufficient history is explicit.
- No decision-path change.

Implementation: `jarvis_ext/intel/gold/cross_currency.py` (ECB EXR reference FX,
same-date join, 3-day staleness), `jarvis_ext/intel/gold/drivers.py` (30 paired
daily percent-change return observations, DXY/US10Y/WTI/S&P plus optional
silver), service cache/CLI/dashboard panels, and the daily-review launcher hook.
`jarvis intel gold --refresh --save` is the daily refresh command and does not
write monitor state or credits.

### P1c - ETF flows (gated; BLOCKED, ADR-064)

Scope: SPDR archive parser and cache, disabled by default. Terms review on 2026-12-17 found SPDR prohibits automated access and derivative use without prior written authorization; no code is approved.

Acceptance:

- Written SPDR authorization recorded before enabling (currently not obtained).
- Bounded XLSX parser; zip-bomb/size tests.
- 90-day change/sparkline deterministic.
- Stale/missing states; no retries that could be abusive.

### P1d - Physical premium (gated; UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT, ADR-064)

Scope: SGE provider and divergence methodology, disabled by default. Terms review on 2026-12-17 found SGE historical/delayed benchmark data requires a license; no code is approved.

Acceptance:

- Free licensed source confirmed before enabling (currently none).
- Bounded parser; print-date/source provenance.
- Robust z/percentile/regime/state tests with synthetic fixtures.
- Composite fails closed if either metal is not `ok`.
- Manual-import fallback requires its own terms decision.

### P2 - Forecast journal and convergence (IMPLEMENTED, ADR-065/ADR-066)

Scope: `forecast/`, `signals/`, CLI, dashboard cards. Implemented: `jarvis forecast issue|list|resolve|scorecard`, `jarvis signals [--alert] [--format text|json] [--json]`, read-only dashboard convergence and forecast-scorecard panels, and config defaults in both profiles.

Acceptance:

- [x] Forecast rules are fixed and tested; no LLM probability (`gold_direction_5d` / `v1`, fixed `buy_bias -> 0.55`, `sell_bias -> 0.45`, `wait`/`no_clear_direction` emit nothing).
- [x] YES/NO/VOID resolution with retained evidence (append-only journal; provider errors/future bars stay pending).
- [x] Minimum-sample scorecard; VOID excluded (30 resolved families, 5 YES, 5 NO; Brier/Wilson; VOID reported separately).
- [x] Convergence report is deterministic, context-only and does not alter decisions (stable key over directions keys only; bounded observations/conflicts/missing; conflicts surfaced, not averaged).
- [x] Alerts are deduplicated and bounded (explicit `signals --alert` only; one medium/normal alert, first 3 conflicts, existing fingerprint/cooldown service; no monitor integration).

### P3 - Companion (IMPLEMENTED: approvals/policy + local SAPI/Kokoro TTS + explicit local memory + STT + memory context, ADR-067/ADR-068/ADR-069/ADR-075)

Scope: default-off approval store, policy/permission memory, offline local voice (TTS and WAV/mic STT), explicit-only local facts/preferences, default-off transcript persistence, config-gated prompt context from those memories, and the read-only status panel plus opt-in guarded dashboard memory/transcript/approval/permission actions (ADR-070/ADR-077/ADR-085-089). Online/Edge TTS, Telegram voice, executors, automatic extraction, wake word, and desktop controls remain deferred/out of scope.

Acceptance:

- [x] Default disabled; no action executor and no side effects without approval.
- [x] High tier always asks; low/medium permission memory and single-use approval claims are tested.
- [x] Local offline TTS uses built-in Windows SAPI by default; opt-in local Kokoro is implemented behind the same `LocalVoice` seam (ADR-075) with no repository dependency or model download. Online TTS is not implemented and needs a new ADR.
- [x] Dependency/licensing review complete: stdlib + built-in Windows SAPI, no new dependency, clean-room (no copied code).
- [x] No PC/browser/file mutation or cloud router.
- [x] Explicit local memory is default-off, separate-DB, redacted/bounded, metadata-audit-only, and never used as a decision/trading input (ADR-068).
- [x] Offline SAPI STT (`transcribe`/`listen`) is gated by `enabled + stt`, persists no audio/transcripts, and was smoke-verified on a WAV file and on the live microphone (ADR-069; live-mic verified 2026-12-18, recognition accuracy varies).
- [x] Explicit memories are injected into Gold/Master/focused prompts only when `enabled + memory + memory_context`; the block is bounded, redacted, labeled non-evidence/non-instructions, and never enters evidence, citations, decisions, snapshots, alerts, or monitor state (ADR-069).
- [x] Dashboard Companion status panel shows flags and counts only (no memory/transcript content or approval/permission summaries), never creates DBs, degrades with redacted warnings on load failure, and stays GET-only; opt-in on-demand action panels were added later under ADR-085-089 behind guarded POST routes while initial HTML/JSON stay content-free (ADR-070).
- [x] Single-turn `companion converse` listens once behind `enabled + stt`, routes through the existing ask path (auto default, explicit `--agent` wins, snapshot tools default), keeps transcript/route on stderr and answer on stdout, supports `--json`, handles Unicode console output safely (ADR-072), and adds no TTS, persistence, memory write, or executor (ADR-071). Live-mic text and `--agent gold --json` smoke passed 2026-12-18.
- [x] Opt-in local Kokoro TTS (ADR-075): SAPI remains default; `tts_engine`/`tts_model_path` config and env overrides, lazy global package import, local-only validation, cached CPU pipeline, in-memory WAV + `winsound`, redacted `VoiceError`, no silent fallback, no new repository dependency; live temp-config Kokoro and SAPI-override smokes passed; 831 tests pass.

---

## 9. Testing and verification

- Unit tests per provider with fixtures; no live network in tests.
- Parser fuzz/size tests for XLSX/HTML/SDMX.
- State-machine tests for missing/stale/error/ok.
- Determinism tests: same inputs -> same JSON and ordering.
- Dashboard tests: 403/headers/escaping; GET panels read-only; guarded POST routes are `/api/qa` and the opt-in companion memory/transcript/approval/permission endpoints (same-origin, per-route request marker, strict JSON/size/framing/method checks, no CORS, early-reject body drain).
- Integration tests: CLI `intel gold`, `forecast`, `signals`, and `companion` read-only paths.
- Security tests: redaction false positives, env values, host/origin edge cases.
- Run `scripts/check.ps1` (compileall, ruff, pytest) before declaring done.
- Live smoke tests only when a source gate is cleared; record what was tested and
  what was not.

---

## 10. Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Embed WorldMonitor or call its API | AGPL/cost/EULA, heavy, not local-first. |
| Port the OpenUltron desktop/orb | Too heavy; no user value for gold-first. |
| Add cloud LLM routing for summaries | Violates local-first/zero-cost. |
| Use LLM-generated probabilities | Not auditable; conflicts with deterministic rules. |
| Scrape SGE/SPDR without terms review | Legal/operational risk. |
| Add Redis/Convex/workers | Overkill for a single laptop. |
| Add PC/browser control | Analysis-only/least privilege. |
| Add trading execution | Hard safety constraint. |

---

## 11. Open questions and ADRs to write

Open questions:

1. SGE and SPDR terms/automated access (resolved/blocked in ADR-064: SPDR
   written authorization required; SGE requires a license and is unavailable
   under the zero-cost constraint).
2. IMF SDMX rate limits/attribution (resolved in ADR-062: keyless, attributed,
   one bounded request, accepted context-only risk with a drop rule).
3. Whether JARVIS needs a root `LICENSE`/`NOTICE` before Apache reuse.
4. Whether companion voice is in scope after P2 (resolved for approvals/policy + offline local TTS in ADR-067 and offline WAV/mic STT in ADR-069; live-mic STT verified 2026-12-18; online TTS and Telegram voice remain open). Explicit local companion memory was implemented in ADR-068, config-gated prompt context in ADR-069, default-off transcript persistence in ADR-077, and opt-in guarded dashboard memory/transcript/approval/permission actions in ADR-085-089; automatic extraction and use as a decision/trading input remain deferred.
5. Whether gold context should ever join the snapshot payload (and if so, as a
   new schema version with explicit context-only fields).

ADRs:

- **ADR-060** (this slice): reference reuse boundary - OpenUltron Apache with
  notices; WorldMonitor clean-room only.
- **ADR-061** (implemented): dashboard Host/Origin policy and shared redaction.
  No token auth, CORS, LAN bind, or new dependency.
- **ADR-082** (implemented): bounded, labeled `UntrustedText`/`wrap_untrusted()`
  helper with shared redaction, escaped advisory boundaries, and standalone
  opt-in use; existing prompts unchanged.
- **ADR-083** (implemented): field-level prompt-boundary wrapping via
  `jarvis_ext/agents/prompt_context.py` for Gold, Master, focused-specialist,
  and inherited Q&A prompts; preserves prompt shape, evidence IDs, and citation
  metadata, leaves originals unmodified, and remains advisory labeling.
- **ADR-062** (implemented): IMF IRFCL central-bank reserves provider,
  provenance/states, local cache, CLI, and dashboard panel; context only.
- **ADR-063** (implemented): ECB EXR cross-currency gold and deterministic
  market-driver correlations; daily review refresh; context only.
- **ADR-064** (docs-only gate): SPDR ETF flows blocked pending written
  authorization; SGE physical premium unavailable under the zero-cost
  constraint.
- **ADR-065** (implemented): fixed-rule forecast journal, deterministic IDs, YES/NO/VOID resolution, and minimum-sample scorecard; no decision input.
- **ADR-066** (implemented): deterministic context-only convergence, bounded conflict output, and explicit deduplicated alerts; no monitor integration or decision input.
- **ADR-067** (implemented): default-off companion approval policy/store/permission memory and offline Windows SAPI TTS; no executor, STT, online TTS, or desktop control.
- **ADR-068** (implemented): default-off explicit-only local companion memory in a separate SQLite DB with deterministic search, redaction/bounds, metadata-only audit, and CLI; no automatic extraction, network, dashboard action, or decision/trading input.
- **ADR-069** (implemented): default-off offline Windows SAPI STT (`transcribe`/`listen`) and config-gated bounded companion-memory prompt context in Gold/Master/focused agents; no transcript persistence at that ADR, automatic extraction, online voice, evidence/citation use, or decision input; default-off local transcript persistence was added later under ADR-077.
- **ADR-070** (implemented): read-only dashboard Companion panel showing companion flags, database presence, approval/remembered-permission/allowlist counts, and memory count only; no content/actions, no DB creation, and redacted degradation.
- **ADR-071** (implemented): single-turn `companion converse` STT -> shared ask/routing path with auto default, explicit agent override, stderr diagnostics, `--json`, redacted errors, no TTS or persistence.
- **ADR-072** (implemented): CLI `_configure_console()` uses UTF-8 with replacement errors so Unicode model answers/transcripts do not crash legacy Windows consoles; live-mic smoke verified 2026-12-18.
- **ADR-075** (implemented): `LocalVoice` keeps SAPI as default and adds opt-in local-only Kokoro TTS behind `tts_engine`/`tts_model_path`; lazy global package import, local model/voice validation, cached CPU pipeline, in-memory WAV + `winsound`, redacted `VoiceError`, no downloads or new repository dependency; no online voice, executor, scheduler, decision-path, or trading change.
- **ADR-073** (docs-only, superseded by ADR-074): paused FRED-producing tasks and researched official replacements.
- **ADR-074** (implemented): replaced FRED with official keyless Fed H.15 XML + Treasury daily CSV yields, EIA API v2 WTI (env `EIA_API_KEY`, project-contact User-Agent), Yahoo `DX-Y.NYB` DXY proxy, and dropped SPX as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`; FRED provider/tests removed and derived artifacts purged.
- **ADR-076** (rejected trial): retained LFM3 as default; Gemma-4-E2B IQ3 failed context/fallback/citation gates at 16k.
- **ADR-077** (implemented): default-off local companion transcript persistence in a separate SQLite DB (`enabled + transcripts`), redacted/bounded fields, 500-entry retention, metadata-only audit, CLI list/search/delete/clear, converse preflight/save warning, read-only status/dashboard fields.
- **ADR-078** (implemented): shared cross-process SQLite rolling Twelve Data limiter (8 credits/60.5s), one key only, no pooling/rotation/Yahoo relay.
- **ADR-079** (implemented): loopback-only local snapshot Q&A (`POST /api/qa` with same-origin/header/JSON/size guards, local model only, no tools/memory/persistence/fetch) and Ask panel.
- **ADR-080** (implemented): cached context-only Fed market-path intelligence from Atlanta Fed MPT XLSX + NY Fed EFFR CSV, atomic cache, CLI, read-only dashboard panel; no CME direct call, single-meeting odds, agent/Q&A/llama, decision-path, or trading change.
- **ADR-081** (implemented): skip Fed H.15 missing-value sentinels (`OBS_STATUS="ND"`/`OBS_VALUE="-9999"`) while preserving legitimate negative yields.
- **ADR-082** (implemented): standalone bounded, labeled `UntrustedText`/`wrap_untrusted()` helper with shared redaction and escaped advisory boundaries.
- **ADR-083** (implemented): field-level prompt-boundary wrapping via `jarvis_ext/agents/prompt_context.py` for Gold, Master, focused-specialist, and inherited Q&A prompts; original payloads/manifests unmodified.
- **ADR-084** (implemented): bounded best-effort early-reject body drain before dashboard error responses.
- **ADR-085** (implemented): guarded dashboard companion-memory list/add/delete actions behind `enabled + memory` with content-free initial HTML/JSON and opt-in on-demand panel.
- **ADR-086** (implemented): guarded dashboard companion-transcript list/search/delete actions behind `enabled + transcripts`; read/search/delete only, `clear --yes` remains CLI.
- **ADR-087** (implemented): guarded dashboard companion-approval list/approve/deny actions behind `enabled`; one-off decisions only, no execution/claim or arbitrary permissions.
- **ADR-088** (implemented): guarded dashboard companion-permission list/revoke actions behind `enabled`; newest-50 remembered permissions plus read-only config allowlist; revoke only.
- **ADR-089** (implemented): optional low/medium `remember` on guarded dashboard approval decisions, validated before store open and left pending on high/other tiers.
- **ADR-090** (implemented): split deterministic specialist panel into nine views (`news_context` and `timeframe_context` added; neutral/context-only, non-voting) and added focused `news` and `regime` agents, routing phrases, Q&A mapping, and CLI/doctor registration; 1282 tests after review follow-up.
- **ADR-091** (implemented): bounded manual daily OHLC cache from Twelve Data (`jarvis ohlc`, `[ohlc]`, atomic local cache, <=500 bars, 5-day staleness) plus a read-only server-rendered SVG candlestick dashboard panel; context-only, 1299 tests.
- **ADR-092** (implemented): opt-in manual cached CME context via the user's local loopback `cme/` session service (`jarvis cme`, `[cme]`, atomic local cache, 1-day staleness, read-only dashboard panel); explicit owner risk acceptance partially reopening ADR-080, no direct CME calls, scheduler refresh, dashboard fetch/write, agent/Q&A/decision-path/trading use; 1313 tests.

---

## 12. Implementation checklist

- [x] P0 security package + dashboard guard + tests (ADR-061), standalone untrusted-text helper (ADR-082), and prompt-boundary wiring (ADR-083).
- [x] P1a IMF IRFCL provider + cache + CLI + dashboard (ADR-062).
- [x] P1b cross-currency + drivers (ADR-063).
- [ ] P1c ETF flows after terms gate (BLOCKED pending written SPDR authorization, ADR-064).
- [ ] P1d physical premium after terms gate (UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT, ADR-064).
- [x] P2 forecast journal + convergence (ADR-065/ADR-066).
- [x] P3 companion approvals/policy + local SAPI/Kokoro TTS + explicit local memory + offline STT + prompt context + transcript persistence + dashboard status panel + guarded Q&A and opt-in dashboard memory/transcript/approval/permission actions (with optional low/medium remember) + single-turn converse + Unicode-safe CLI output (ADR-067-072/ADR-075/ADR-077/ADR-079/ADR-085-090); executors/online or Telegram voice/automatic extraction/wake word/desktop controls remain deferred.
- [x] Update `PROGRESS.md`, `TODO.md`, `HANDOFF.md`, `CHANGELOG.md`,
  `ARCHITECTURE.md` and `DECISIONS.md` after each slice.

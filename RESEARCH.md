# RESEARCH — Verified Findings

Labels: VERIFIED FACT · RESEARCH FINDING · ASSUMPTION · PROPOSAL · UNRESOLVED QUESTION.

---

## 1. Environment (VERIFIED FACT — detected 2026-12-01)
- Windows 11 Home build 26300, PowerShell 5.1.
- i7-1165G7, 4C/8T, 2.8 GHz (Tiger Lake, AVX-512).
- 16 GB RAM (15.75 usable), dual-channel 3200 MHz.
- NVIDIA MX450 **2 GB VRAM** + Intel Iris Xe.
- 954 GB NVMe, 682 GB free. Python 3.11.9. `uv` not installed. Git 2.55.
- Implication: 2 GB VRAM is the ceiling → full offload (`-ngl 99`) is fastest; CPU fallback. See §9.

## 2. OpenJarvis (VERIFIED FACT — repo + docs + source)
- Repo `github.com/open-jarvis/OpenJarvis`, Apache-2.0, active (~6.6k stars, 1,400+ commits).
- Five primitives: Intelligence, Engine, Agentic Logic, Memory, Learning.
- Engine ABC → Ollama, vLLM, SGLang, **llama.cpp**, MLX, Exo, LiteLLM, Cloud; hardware auto-detect (no GPU → llama.cpp).
- Memory → SQLite/FTS5 (default), FAISS, ColBERTv2, BM25, Hybrid.
- Agents → Simple, Orchestrator, NativeReAct, RLM, OpenHands, Operative, MonitorOperative.
- Tools → Calculator, Think, Retrieval, LLM, FileRead; plus **MCP** layer.
- **Scheduler** → `TaskScheduler` (cron/interval/once + background polling), SQLite run logs, MCP tools.
- EventBus pub/sub; Docker/Podman sandbox; Click CLI; Python SDK; FastAPI + SSE; Tauri desktop; `~/.openjarvis/config.toml`; personas (SOUL/MEMORY/USER.md).
- Verdict: near-ideal foundation; extend via registries, do not fork.

## 3. Models (VERIFIED FACT — Hugging Face)
**LFM3-1.7B-Uncensored (AtomicChat GGUF):** 1.73B dense tri-hybrid (24 layers: 13 gated short-conv + 5 sliding-window attn + 6 global attn), 256K context, 128K vocab, native tool calling, structured outputs, agent-harness post-trained. AD-Q4_K_M ≈ 1.13 GB, AD-Q6_K ≈ 1.59 GB. License **LFM Open License v1.0** (VERIFIED — see §9).

**Qwen3.5-2B-MoE-A1.3B-abliterated:** Apache-2.0, qwen35moe arch, top-12/32 experts (1.32B active). MoE conversion **not retrained**; needs bleeding-edge llama.cpp; keep thinking off. Experimental → fallback only.

## 4. WorldMonitor (VERIFIED FACT)
- `github.com/koala73/worldmonitor`, AGPL-3.0-only, TypeScript/Vite/Tauri + Redis + Node sidecar + 60+ edge functions.
- 468 feeds / 829 providers, 59 map layers, Country Instability Index, finance/commodity/energy variants; local AI via Ollama or any OpenAI-compatible endpoint.
- Self-host via Docker; provides API + OpenAPI + thin SDKs (npm/py/ruby/go, MIT).
- Verdict: separate optional on-demand service; consume via API; not a core dependency.

## 5. Free data sources (VERIFIED FACT / RESEARCH FINDING)
- **Prices:** Twelve Data free (800 req/day, XAU + 1,300 pairs, 20y); Stooq (free, now API-key gated); yfinance (free, unofficial, no key, no stated limit — research/educational); AlgoSpecial XAUUSD (60/min, 1k/day); goldapi.dev (100/hr); Dukascopy/HistData/TrueFX for deep history.
- **Yields (current, ADR-074):** Fed H.15 release XML zip (no key, public domain, all five series, T+1) primary; US Treasury daily CSV (no key, public domain, T+0) fallback. FRED is removed.
- **DXY:** Yahoo `DX-Y.NYB` proxy retained as an accepted risk (ADR-056); the planned FRED `DTWEXBGS` fallback was removed by ADR-074. No official free DXY.
- **Econ calendar:** ShowMyTrades keyless public API (UTC; forecast/previous/actual; 15-minute cache) and FXMacroData keyless USD calendar (about 100/day; ~15-minute delay) are implemented for scheduled events. Forex Factory was rejected (terms prohibit copying/redistribution; no actuals); biquote is used only for release surprises (§14); FRED release dates remain an option.
- **News:** RSS + GDELT (free); NewsAPI dev tier.
- **FedWatch:** official CME API **$25/mo (paid)**; zero-cost path was `cme-fedwatch` pip (derived from free CME settlement + official Fed EFFR, ~5-day history); not implemented.

## 6. The Free Chart (thefreechart.com) (VERIFIED FACT)
- Browser charting platform: replay from 2004, paper trading, 50+ indicators, custom indicators, **Telegram alerts**, cloud sync.
- **No public REST/data API** (SPA, client-rendered). DXY coverage unverified.
- Verdict: **manual companion only** (replay, visual study, Telegram alerts). Not an automated data source.

## 7. OpenJarvis source-level verification (VERIFIED FACT — clone @ 2e3203b, 2026-12-01)
Cloned to `openjarvis/` (shallow). Evidence:
- **Engine:** `src/openjarvis/engine/openai_compat_engines.py:11` registers `llamacpp` → `LlamaCppEngine` at `http://localhost:8080/v1`. `core/config.py:266 recommend_engine()` returns `"llamacpp"` for no-GPU and generic fallback (lines 270, 285). `core/config.py:114 _detect_nvidia_gpu()` parses `nvidia-smi` (name/VRAM).
- **Scheduler:** `src/openjarvis/scheduler/scheduler.py:77 class TaskScheduler` with `create_task/list/pause/resume/cancel`, `_poll_loop`, `_compute_next_cron`; `scheduler/store.py:52 SchedulerStore` persists run logs.
- **Memory:** `src/openjarvis/memory/service.py:42 MemoryService`; `memory/store.py:216 FactStoreRegistry.register("local")` (SQLite/FTS5).
- **Agents:** `src/openjarvis/agents/orchestrator.py:64 @AgentRegistry.register("orchestrator") class OrchestratorAgent`; also `operative.py`, `monitor_operative.py`, `native_react.py`, `morning_digest.py`, `deep_research.py`, `proactive_agent.py`.
- **Tools:** `tools/fx_macro.py` = `FXMacroData` REST tool (USD releases last 90 days + USD calendar + catalogue answer **without a key**; other currencies/full history/FX rates need `FXMACRODATA_API_KEY`). Others: web_search, http_request, calculator, think, retrieval, browser, etc.
- **MCP:** `src/openjarvis/mcp/{client,loader,protocol,server,transport}.py`.
- **Channels:** `src/openjarvis/channels/telegram.py` exists (Telegram is a first-class channel); `python-telegram-bot>=22.8` is a core dependency in `pyproject.toml`.
- **SDK/API:** `src/openjarvis/sdk.py:124 class Jarvis` with `ask/ask_full/ask_stream/ask_full_stream`.
- **Skills & workflow subsystems:** `src/openjarvis/skills/` and `src/openjarvis/workflow/` (graph/builder/engine/loader).
- **Python:** `pyproject.toml` requires `>=3.11,<3.14` (our 3.11.9 OK). Deps include `croniter`, `python-telegram-bot`, `openai`, `httpx`, `numpy` transitive.
- **Install (Windows):** native `install.ps1` (installs uv + Ollama + starter model); manual `uv sync --extra dev`.

**New findings for the plan:**
- Alerts can reuse OpenJarvis's `channels/telegram.py` instead of a bespoke client (ADR-009).
- `fx_macro` gives free USD macro/calendar data out of the box; a candidate economic-data source (ADR-010).

## 8. Zero-cost feasibility (RESEARCH FINDING)
- **Fully free:** local model, OpenJarvis, deterministic TA, memory, scheduler, Telegram bot alerts, FRED, Treasury yields, yfinance/Twelve Data/Stooq, ShowMyTrades calendar, RSS/GDELT, derived FedWatch.
- **Free with restrictions:** Twelve Data (800/day), ShowMyTrades (attribution/redistribution unresolved), FXMacroData (about 100/day, ~15-minute delay, ToS unresolved), yfinance (unofficial), WorldMonitor self-host (heavy AGPL), DXY (proxy), FedWatch (derived).
- **Difficult free:** low-latency real-time tick gold/FX; reliable historical econ actuals + revisions; institutional consensus forecasts.
- **UNAVAILABLE UNDER ZERO-COST CONSTRAINT:** official CME FedWatch API, licensed redistributable real-time market data, official DXY, Bloomberg/Reuters-tier news, professional consensus feeds at scale.

## 9. LFM license + llama.cpp runtime (VERIFIED FACT — 2026-12-01)
**License — LFM Open License v1.0 (liquid.ai/lfm-license):**
- Based on Apache 2.0: royalty-free, perpetual rights to use, modify, fine-tune, and distribute the model and derivatives. **No copyleft** (fine-tunes may stay proprietary). **Attribution required** (retain copyright/license/NOTICE, mark modified files).
- **Commercial-use threshold:** free commercial use only while the Legal Entity (incl. affiliates) has annual revenue **< $10M USD**; at/above that, a paid Liquid AI license is required.
- **Research, education, and qualified non-profit use: free with no revenue limit.**
- **Verdict for JARVIS:** personal, local, non-redistributed use is squarely permitted. Our use is free and compliant, provided we keep the LICENSE/attribution when redistributing. The AtomicChat derivative is tagged `license: other` = `lfm-open-license-v1.0`; the uncensored edit is our responsibility to use lawfully.

**llama.cpp runtime:**
- `lfm3` architecture added in llama.cpp **v0.8.0 (build b11960, 2026-10-28)**; `LLM_ARCH_LFM3` present in `src/llama-arch.h`. LFM3 **requires v0.8.0/b11960 or later** (AtomicChat merged via PR #31252 at `19cce69`).
- Windows builds: CPU `llama-*-bin-win-avx2-x64.zip`; NVIDIA `llama-*-bin-win-cu12-x64.zip` (CUDA; MX450 = Turing, compute 7.5, CUDA-12 capable).
- Download: `hf download AtomicChat/LFM3-1.7B-Uncensored-GGUF LFM3-1.7B-Uncensored-AD-Q4_K_M.gguf --local-dir .`
- Run: `llama-cli -hf AtomicChat/LFM3-1.7B-Uncensored-GGUF:AD-Q4_K_M -p "Hello"`.
- Recommended sampling (agents/tools): `temperature=0.1, top_k=50, repetition_penalty=1.1`; tool calling needs the model chat template (`--jinja` on the server).
- **Installed runtime (VERIFIED 2026-12-02):** official CUDA 12.4 build **b12900** (`llama-b12900-bin-win-cuda-12.4-x64.zip` + `cudart-…-12.4-x64.zip`) extracted to `C:\Users\rmjaw\tools\llama.cpp-cuda`; `--list-devices` → `CUDA0: NVIDIA GeForce MX450 (2047 MiB)`.
- **Benchmark (`llama-bench`, t=6, pp256/tg32):** ngl 0 → 15.8 t/s; ngl 24 → 41.8 t/s; **ngl 99 → 53.8 t/s**. Partial offload (ngl 8–16) is *worse* (5–14 t/s) from split-layer overhead → **use full offload `-ngl 99`**.
- **Context fit (ngl 99):** 4096 / 8192 / 16384 / 32768 all load and run (~50 t/s generation); at 32K VRAM = **1861 / 2048 MiB** (tight). **Default `-c 16384`** for headroom; 32K works if nothing else uses the GPU.
- **Thinking:** LFM3 reasons by default. **VERIFIED 2026-12-15 on b12900 (ADR-059):** per-request `chat_template_kwargs {"enable_thinking": false}` (object or JSON string) is ignored and `reasoning_effort: none` is unreliable (fell back into ` thinking` at 1024 tokens); an earlier probe saw a 6-token `JARVIS online` reply, but the control does not hold on the real prompt. Use the server-level `--reasoning-budget 0` in `scripts/start-llama-server.ps1` when thinking is disabled (`-1` when enabled) — deterministic 2/2 prose.
- **Scripts:** `scripts/start-llama-server.ps1` (default ctx 16384, ngl 99, `:8080`) and `scripts/stop-llama-server.ps1`.

## 10. Macro data sources (VERIFIED 2026-12-02)
- **Yahoo Finance chart endpoint (VERIFIED live):** `https://query1.finance.yahoo.com/v8/finance/chart/<symbol>?range=5d&interval=1d` returned 200 for `DX-Y.NYB` (DXY ~104.72), `^TNX` (10Y ~5.05%), `^TYX` (30Y ~5.41%), `^FVX` (5Y ~4.88%), and `^IRX` (13W ~4.21%). No API key; requires a browser-like `User-Agent`.
- **HISTORICAL (superseded by ADR-074) — FRED CSV (VERIFIED live 2026-12-02):** `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<SERIES>&cosd=<date>` returned **HTTP 200** via `curl.exe` for `DGS2`, `DGS5`, `DGS10`, `DGS30`, `DGS3MO`, `DTB3`, `DFII10`, `T10Y2Y`, and `DTWEXBGS`. Format is `observation_date,<SERIES>` with blank cells for missing days. `FredMacroProvider` is **IMPLEMENTED** as the primary yields source (`US2Y→DGS2`, `US5Y→DGS5`, `US10Y→DGS10`, `US30Y→DGS30`, `US13W→DTB3`) with Yahoo fallback; daily only; blank/malformed rows are skipped and negative values are allowed. See `OPEN_QUESTIONS.md` #11.
- **FRED terms (VERIFIED 2026-12-02; RESEARCH FINDING 2026-12-19, not legal advice):** the earlier review read the FRED Services Terms as permitting personal, non-commercial, educational use with attribution and no bulk extraction. **CAVEAT:** the current official Terms of Use prohibit storing/caching/archiving FRED content and using FRED Services/Content for AI/ML development or training; see §23 and `OPEN_QUESTIONS.md` #28. The adapter fetches one series on demand and cites FRED in output metadata, but existing JARVIS persistence and LLM use are under compliance review.
- **US Treasury CSV (UNRESOLVED):** the 2026 daily-yield-curve CSV URL still returned 404 on 2026-12-02; revisit the current endpoint before relying on it.
- **Caveat:** the Yahoo endpoint is undocumented and may rate-limit or change; label its DXY/yield output as third-party, unofficial/delayed data.
- **ToS/automated access (UNRESOLVED):** not yet verified; see `OPEN_QUESTIONS.md` #12. The adapter uses an honest `JARVIS/0.1 (local research)` User-Agent.

## 11. Economic calendar + event risk (VERIFIED live 2026-12-03)
- **ShowMyTrades (VERIFIED live):** `https://showmytrades.com/api/public/calendar/v1` returned HTTP 200 without a key; a live check returned 42 events. Responses use UTC timestamps and expose title, currency, impact, time, forecast, previous, actual, status, confidence, and stable IDs. The service documents a 15-minute cache. `currency`, `impact`, `days`, and `format=json` are query parameters. The adapter is **IMPLEMENTED** as `ShowMyTradesCalendarProvider`.
- **ShowMyTrades access (RESEARCH FINDING):** its public calendar page documents automated calendar access; the attribution/redistribution requirement is still ambiguous. Tracked in `OPEN_QUESTIONS.md` #13. The adapter sends an honest `JARVIS/0.1 (local research)` User-Agent and caches nothing beyond the request.
- **ShowMyTrades quirk (VERIFIED live):** a row can have a non-empty `actual` while `status` is still `scheduled`. The adapter treats non-empty actual as released and uses it only as recent context, not future risk.
- **FXMacroData (VERIFIED live):** `https://api.fxmacrodata.com/v1/calendar/usd` returned HTTP 200 without a key. It exposes `event_importance`, official-source URLs, time-announced status, and optional actual/forecast fields, but its free calendar does not provide complete forecasts/actuals. Free access is limited to about 100 requests/day with a reported 15-minute delay. `FXMacroDataCalendarProvider` is **IMPLEMENTED** as the USD fallback.
- **FXMacroData terms (UNRESOLVED):** the terms page returned HTTP 403 on 2026-12-03; ToS/automated-access verification is tracked in `OPEN_QUESTIONS.md` #14. Do not describe the fallback as unconditionally “free” until verified.
- **Forex Factory (VERIFIED FINDING — rejected):** terms prohibit copying/redistribution, and its weekly export lacks actuals. It is not used.
- **Implementation behavior (VERIFIED via tests):** fallback is used only when the primary provider fails or returns malformed data, not when it returns a valid empty calendar. Date-only and tentative events never get an invented time. The Gold Snapshot evaluates high-impact USD events only; missing calendar data forces WAIT, ±30 minutes is a blackout, and a 24-hour window caps confidence at medium.
- **Live verification (VERIFIED 2026-12-03):** `python -m jarvis_ext calendar --hours 24 --impact high,medium --lookback-hours 6` returned 18 events; `python -m jarvis_ext snapshot --format json` completed with event risk integrated.

## 12. Multi-timeframe price depth + context (VERIFIED live 2026-12-04)
- **Twelve Data interval support (VERIFIED):** the Basic plan accepts `4h` and `1week` for `XAU/USD`; `outputsize` accepts 1–5000. Each `/time_series` request consumes one credit.
- **`1week` depth (VERIFIED live):** a 250-bar request returned 250 bars, first `2022-02-21`, last `2026-11-30`; the full history reaches `1970-01-05`.
- **`4h` depth (VERIFIED live):** a 250-bar request returned 250 bars, first `2026-10-23 04:00:00`, last `2026-12-03 16:00:00`; the full history reaches `2020-01-24 11:00:00`.
- **`1day` depth (VERIFIED live):** a 250-bar request returned 250 bars, first `2026-01-08`, last `2026-12-03`.
- **Timezone (VERIFIED behavior):** `/time_series` now sends `timezone=UTC`; Twelve Data ignores it for daily/weekly bars and uses it for intraday timestamps.
- **Plan limits (VERIFIED):** Basic allows 8 credits/minute and 800/day. A multi-timeframe snapshot consumes 3 credits (daily + weekly + 4h), so the rate limit is the practical constraint (~266 snapshots/day).
- **Symbol classification (VERIFIED):** the pricing table marks Basic commodities as “No”, but `XAU/USD` is classified as forex and works on Basic.
- **Implemented context rules (VERIFIED via tests):** daily remains the decision timeframe. A strong weekly trend opposing the daily setup vetoes to WAIT only when the weekly context is usable and complete; missing/incomplete weekly caps confidence at medium without vetoing. A 4H trend or momentum opposing the daily setup adds a contradiction/warning but never changes bias or confidence. 4H uses `stale_after_bars=20` (~80 hours) to tolerate weekends/holidays; weekly keeps the shared TA threshold. Weekly/4H fetch, interval, symbol, or quality failures degrade to warnings; only daily failure is fatal.
- **Live snapshot (VERIFIED 2026-12-04):** `python -m jarvis_ext snapshot GOLD --format json` returned `rules_version=gold_snapshot_v2`, weekly and 4H contexts with 250 bars each and no warnings; weekly was sideways/weak and 4H was sideways/neutral, so neither changed the daily `NO CLEAR DIRECTION` read.

## 13. News feeds + context (VERIFIED live 2026-12-04; provenance 2026-12-14)
- **Default RSS feeds (VERIFIED live, HTTP 200):** Federal Reserve monetary-policy press releases (`https://www.federalreserve.gov/feeds/press_monetary.xml`, RSS, UTF-8 BOM, 15 items); BLS CPI (`https://www.bls.gov/feed/cpi.rss`, Atom, 12 items); BLS Employment Situation (`https://www.bls.gov/feed/empsit.rss`, Atom, 12 items); BEA (`https://apps.bea.gov/rss/rss.xml`, RSS, 51 items, `us-ascii`); CNBC Economy (`https://www.cnbc.com/id/20910258/device/rss/rss.html`, RSS, 30 items); Forexlive (`https://www.forexlive.com/feed/news`, HTTP 301 -> `https://investinglive.com/feed/news`, RSS). The adapter follows redirects so Forexlive is usable without a warning.
- **Tested but not selected (VERIFIED):** MarketWatch and FXStreet were not adopted; Yahoo Finance and Kitco returned 404; BLS `bls_latest` returned only 1 item; BLS `unemployment` returned 404. These are not part of the default set. See §15.1 for the 2026-12-10 editorial-reference review.
- **GDELT (VERIFIED live):** the DOC 2.0 API returned HTTP 429 in a live check. `GDELTNewsProvider` exists and handles 429 explicitly, but it is optional and not in the default composition.
- **Encoding/format behavior (VERIFIED via tests):** the adapter accepts RSS 2.0, RSS 1.0/RDF, and Atom, UTF-8 BOM, RFC-822 and ISO-8601 dates, strips HTML from summaries, canonicalizes URLs, removes tracking parameters, dedupes, and filters by recency. Feed-level failures become warnings; all-feed failure raises `NewsError`.
- **Implemented context behavior (VERIFIED via tests):** news is deterministic relevance/category/ranking context only. It never enters required `missing`, never forces WAIT, and never changes bias or confidence. Unavailable news produces a quality warning only. Headlines are untrusted external text; the snapshot sanitizes/truncates them and does not let them authorize tools or override rules.
- **Live news CLI (VERIFIED 2026-12-04):** `python -m jarvis_ext news --hours 24 --limit 5` returned 5 headlines from CNBC Economy and Forexlive with no feed warnings after redirect support. Live `snapshot --format json` returned `rules_version=gold_snapshot_v3` with a `news_context` section.
- **Source provenance + coverage (VERIFIED 2026-12-14):** exact URL or normalized-title duplicates now merge source names into `NewsItem.sources` instead of discarding them. News context reports per-category headline counts, sorted sources, a serialized `multi_source` flag, and an official-source flag for the fixed Federal Reserve/BLS CPI/BLS Employment/BEA set; the snapshot is `gold_snapshot_v6`. Coverage is computed from selected items only, and the summary states that counts indicate corroboration, not truth, and that syndication can inflate counts. The `gold_snapshot` tool exposes multi-source category count and official-source metadata; the `news` tool exposes source names, source count, multi-source item count, and official-source metadata. Live `news --hours 24 --limit 50` returned 9 headlines with no warnings; live `snapshot --format json` returned `gold_snapshot_v6`, `no_clear_direction/low`, 8 relevant headlines, 8 snapshot sources, 6 categories (3 from 2+ sources), 0 warnings, and no official source present. No paraphrase clustering or source-independence check is implemented.
- **Terms/automated access (UNRESOLVED):** RSS/Atom feeds remain third-party content. Automated polling, attribution, caching, and redistribution terms are not fully verified for every feed; track in `OPEN_QUESTIONS.md` #15. Exact-duplicate source merging does not resolve those terms. News is never presented as verified fact or complete coverage.

## 14. Economic release surprises + biquote (VERIFIED live 2026-12-04)
- **Current calendar limits (VERIFIED live):** ShowMyTrades' public calendar window starts only about 6 hours in the past and a live query returned no historical actuals; FXMacroData's current USD calendar endpoint is schedule-only. Neither can support historical actual-versus-forecast surprise calculation.
- **biquote endpoint (VERIFIED live):** `https://biquote.io/api/calendar` returned HTTP 200 without a key. The request used `countries=US`, `importance=high`, `type=indicator`, `from`, `to`, and `limit=500`. `https://biquote.io/health` returned HTTP 200 `{"status":"healthy"}`.
- **biquote limits/terms (VERIFIED):** free, keyless, no signup; reported 15,000 requests/minute per IP and roughly a 90-day rolling window; no SLA. Terms permit internal/commercial use, storage, and derived analysis; no raw-feed resale or redistribution; attribution is appreciated but not required. Treat it as a third-party aggregator, not official BLS/BEA consensus data.
- **biquote fields (VERIFIED live):** `id`, `eventId`, `time`, `period`, `countryCode`, `currency`, `name`, `importance`, `type`, `sector`, `unit`, `multiplier`, `digits`, `actual`, `forecast`, `previous`, `revisedPrevious`, `revision`, `timeMode`, `sourceUrl`, `source`. Values use unit/multiplier combinations such as `job`/`millions`, `none`/`thousands`, and `percent`; do not blindly multiply.
- **biquote revision quirk (VERIFIED live):** `revision` can be present (for example `3`) while `revisedPrevious` is null. Use `revisedPrevious` only; do not infer revisions from `revision`.
- **Live sample (VERIFIED 2026-12-04):** 72-hour high-impact USD query returned JOLTS Job Openings `7.739` vs `7.039` forecast (previous `7.523`, revised `7.525`), ADP `76` vs `88`, ISM Non-Manufacturing PMI `55.8` vs `55.2`, and S&P Global Services PMI `53.8` vs `59.9`.
- **Implemented behavior (VERIFIED via tests):** the adapter keeps only exact-time, numeric-actual, high-impact USD rows; normalizes UTC; dedupes by event ID; reports skipped approximate/malformed rows as warnings; and uses a 72-hour default lookback. The snapshot computes actual-versus-forecast direction, difference, percent difference, previous change, and revised-previous change. Release surprises are context only and never change bias/confidence or required data.
- **Live CLI (VERIFIED 2026-12-04):** `python -m jarvis_ext surprises --lookback-hours 72 --limit 8` returned 8 releases and no warnings; live `snapshot --format json` returned `gold_snapshot_v4` with `surprise_context` and 8 events, no warnings.
- **15-minute bars (VERIFIED live 2026-12-04):** `python -m jarvis_ext price XAU/USD --action time_series --interval 15min --outputsize 5` returned newest-first UTC-labeled bars. A 500-bar request covered `2026-11-29T03:45:00` through `2026-12-04T08:30:00`, about five days; this covers the 72-hour release lookback plus the 2-hour endpoint. A 250-bar `1h` request also worked but is not used.
- **Implemented post-release moves (VERIFIED via tests):** the evaluator sorts/dedupes bars, uses only completed bars, takes the last completed close at or before the release as baseline, and the first completed close at or after each window endpoint. Endpoint bars may not start before the release. Defaults are 30 and 120 minutes; a 30-minute baseline gap and one-bar endpoint gap are tolerated. Unelapsed windows or an uncompleted next bar are pending; missing/stale bars are unavailable; another high-impact USD release inside the window marks overlap.
- **Live post-release moves (VERIFIED 2026-12-04):** `python -m jarvis_ext surprises --limit 2 --with-reactions` returned complete reactions for the 15:00 releases with baseline `14:45` at `3761.82255`, 30-minute close `15:15`, and 2-hour close `16:45`; overlapping same-time releases were marked. Live `snapshot --format text` returned `gold_snapshot_v5` with observed moves for all 8 releases; no warnings.
- **Caveats:** biquote coverage, field stability, consensus source, and uptime are not guaranteed; failures degrade to a warning. The 15-minute bars are third-party and delayed. Observed moves are descriptive, may overlap other events, and do not establish causality or gold direction.

## 15. Candidate-source review - five external links (2026-12-10)

Scope: the five links reviewed for inspiration or possible reuse. None was adopted as a runtime dependency, and none enters the deterministic decision path. The exact deep-link paths were not retained in the repository; the official site or repository links below are the canonical references.

| Source | Canonical link | Access/license | Disposition | Zero-cost status |
|---|---|---|---|---|
| FXStreet | `https://www.fxstreet.com/` | Free editorial site; copyrighted content | Editorial reference only | Free to read; not free to ingest or redistribute |
| Myfxbook | `https://www.myfxbook.com/` | Free account; session-based API | Not adopted | Account/quota burden; no paid need |
| Wickline | `https://github.com/keptaduona/wickline` | MIT | Concepts only | Free |
| TradingAgents | `https://github.com/TauricResearch/TradingAgents` | Apache-2.0 | Concepts only | Free code; upstream data may be paid/gated |
| n8n | `https://github.com/n8n-io/n8n` | Fair-code Sustainable Use License | Not adopted | Free for personal/internal self-hosting |

### 15.1 FXStreet
- **VERIFIED FACT:** FXStreet publishes public market news, analysis, and economic-calendar material, including short event briefs with "what happened / why it matters / what to watch" structure.
- **RESEARCH FINDING:** The event-brief structure is useful as an editorial reference for JARVIS explanations, but the article text itself is not needed.
- **RESEARCH FINDING:** The terms reviewed in-session were read as restricting reproduction/redistribution and LLM ingestion; no article text was stored or fed to a model.
- **PROPOSAL:** Editorial reference only. Do not add an adapter, scraper, or model-ingestion path.
- **UNRESOLVED QUESTION:** The exact attribution/redistribution clauses were not re-verified. The safe operating rule is "do not ingest."

### 15.2 Myfxbook
- **VERIFIED FACT:** The public site advertises community outlook/trader-sentiment features and free account access.
- **VERIFIED FACT:** The homepage was reachable during the review, while feature pages returned HTTP 403 in the session.
- **RESEARCH FINDING:** API access is account/session-based, IP-bound, and quota-limited (about 100 requests per 24 hours was reported); it is not a clean anonymous public feed.
- **RESEARCH FINDING:** Retail positioning could be context, but it does not fill a compelling gap over the existing free data set and would add credential/quota handling.
- **PROPOSAL:** Do not adopt. If retail sentiment is revisited, use an official free source with clear redistribution terms.
- **UNRESOLVED QUESTION:** Exact API, caching, and redistribution terms remain unverified because the feature pages returned 403.

### 15.3 Wickline
- **VERIFIED FACT:** Wickline is an MIT-licensed Electron/Node desktop charting and backtesting application.
- **RESEARCH FINDING:** Useful ideas include interactive chart UX, local cache behavior, conservative backtest presentation, and script sandboxing.
- **RESEARCH FINDING:** The Electron/Node stack does not fit JARVIS's Python + stdlib dashboard; the repository is a reference, not a dependency.
- **PROPOSAL:** Borrow concepts only. Do not copy the Electron stack or wholesale code. If a small MIT-licensed code fragment is reused, retain the MIT notice and attribution.
- **ZERO-COST:** Free and compatible with the project constraint.

### 15.4 TradingAgents
- **VERIFIED FACT:** TradingAgents is Apache-2.0 licensed.
- **RESEARCH FINDING:** The project's useful concepts are specialist evidence, counterarguments, source citations, and outcome memory in a multi-agent analysis workflow.
- **RESEARCH FINDING:** The current repository/pipeline is a different TypeScript/Tauric CLI stack with paid/gated data, so it is not a drop-in dependency.
- **PROPOSAL:** Use concepts only. Keep JARVIS analysis-only, deterministic in its decision path, and free of trade execution. If a small Apache-2.0 fragment is reused, retain the license/NOTICE and attribution.
- **ZERO-COST:** The code license is free, but the upstream data path is not assumed free.

### 15.5 n8n
- **VERIFIED FACT:** n8n uses the fair-code Sustainable Use License, not an OSI open-source license. Personal/internal self-hosting is free, but commercial redistribution and hosted-service rules differ.
- **RESEARCH FINDING:** Useful concepts are workflow observability, approval gates, and run history. The existing Python + Windows Task Scheduler design is simpler for this local project.
- **PROPOSAL:** Do not adopt. Revisit only if a workflow/approval surface becomes a real requirement.
- **ZERO-COST:** Free for personal/internal self-hosting; no paid tier is required for the reviewed use.

### 15.6 Cross-source conclusions
- No paid source or SaaS is introduced.
- None of the five becomes a runtime dependency.
- Small MIT/Apache-licensed code reuse is allowed only with attribution and review; FXStreet content is not ingested.
- External content remains untrusted and cannot authorize tools or override system rules.
- The official free CFTC COT feed is the preferred positioning-context source for the later slice, not Myfxbook.
- These findings do not change `gold_snapshot_v5`, alerts, monitoring, or any decision logic.

## 16. Follow-up source verification (not one of the original five)

These were verified during the subsequent planning pass and are recorded here so the findings are not lost.

### 16.1 CFTC Commitments of Traders (COT)
- **VERIFIED FACT:** Official Socrata API, no key: `https://publicreporting.cftc.gov/resource/6dca-aqww.json` (Legacy Futures Only dataset `6dca-aqww`).
- **VERIFIED FACT:** Gold contract code `088691`, market `GOLD - COMMODITY EXCHANGE INC.`.
- **VERIFIED FACT:** Useful fields include `report_date_as_yyyy_mm_dd`, `open_interest_all`, `noncomm_positions_long_all`, `noncomm_positions_short_all`, `noncomm_postions_spread_all` (dataset spelling), `comm_positions_long_all`, `comm_positions_short_all`, `nonrept_positions_long_all`, `nonrept_positions_short_all`, and the corresponding change fields.
- **VERIFIED FACT:** CFTC Web Policy treats government information as public domain with requested attribution; private contributed items may be copyrighted.
- **RESEARCH FINDING:** Reports are weekly, positions are as of Tuesday, and release is Friday; the lag must be shown wherever COT context is displayed.
- **PROPOSAL:** Treat COT as context only, refresh no more than daily, and never let it change bias, confidence, alerts, or execution. Do not scrape the website when the JSON API is available.
- **IMPLEMENTED (2026-12-11):** `jarvis_ext/data/cot.py` + `jarvis_ext/cot/` use this official dataset with a separate local cache and dashboard panel; COT remains outside snapshots, prompts, alerts, monitoring, and decisions. See ADR-039.

### 16.2 TradingView Lightweight Charts
- **VERIFIED FACT:** `lightweight-charts` is Apache-2.0; the reviewed npm version was `5.4.0`.
- **VERIFIED FACT:** The standalone build `lightweight-charts.standalone.production.js` exposes `window.LightweightCharts`.
- **PROPOSAL:** Vendor the standalone file locally with its license/attribution; do not use a CDN or external asset.
- **RESOLVED (2026-12-11):** Saved snapshots store closes but not OHLC bars. The approved chart uses saved closes with a local interactive canvas and an SVG fallback; no third-party chart library was vendored for this line-only slice (ADR-040).
- **UNRESOLVED QUESTION:** Candlesticks require a new local OHLC source/cache, validation, staleness handling, and license review. Not approved.

## 17. Optional Bonsai model evaluation (VERIFIED local test, 2026-12-12)

### 17.1 Candidate facts
- **VERIFIED FACT:** Local file `C:\Users\rmjaw\Downloads\Models\prism-ml\Ternary-Bonsai-2-2B-gguf\Ternary-Bonsai-2-2B-Q2_0.gguf`, size `546,689,504` bytes.
- **VERIFIED FACT:** Q2_0 GGUF, text-only with no mmproj, Apache-2.0, Qwen3.5-2B derivative, 262K context, thinking enabled by default.
- **VERIFIED FACT:** Local llama.cpp CUDA build `b12900` supports the stock Q2_0 file; the smoke test loaded on the MX450 and replied `OK` at ~45.3 tok/s generation with reasoning disabled.
- **RESEARCH FINDING:** The model's recommended non-thinking sampling is `temperature=0.7`, `top_p=0.8`, `presence_penalty=1.5`. JARVIS currently hardcodes agent temperature `0.2`; the bake-off used the production setting, not the model card setting.

### 17.2 Bake-off method
- **METHOD:** `scripts/bench_explanations.py` reads saved snapshots only and performs no fetch, cache write, or state write.
- **METHOD:** Fixed snapshots `80,79,78,77,76`; fixed question; agents `master` and `technical`; 10 runs per model.
- **METHOD:** LFM3 AD-Q4_K_M at its production 16K context; Bonsai Q2_0 at 32K after 16K rejected production-sized prompts.
- **GATE:** no fallback/error, exact bias/confidence, no unknown citations, no invented numbers, no trade advice, VRAM <=1.8 GB, quality at least LFM3 on >=4/5 per agent, median latency <=2x.

### 17.3 Results
- **VERIFIED:** Bonsai at 16K failed 4/10 runs with `EngineConnectionError`; server logs showed prompts of 16,617-17,541 tokens against a 16,384 context.
- **VERIFIED:** Bonsai at 32K passed all 10 runs. VRAM was `1123/2048 MiB`; per-run latency was about `53.8-70.4 s`, versus LFM3 at `59.1-81.1 s`.
- **VERIFIED:** Bias and confidence matched LFM3 on all 10 runs. Unknown citations were zero. The numeric audit flagged no Bonsai values (LFM3 flagged several formatting/scale mismatches).
- **VERIFIED:** Bonsai `master` outputs were concise (42-87 words) and human-readable. LFM3 `master` outputs were raw JSON on 4/5 runs.
- **VERIFIED:** Bonsai `technical` outputs were substantially thinner: 53-103 words, with citation-only evidence lists on 4/5 runs. LFM3 produced grounded 230-388-word technical explanations.
- **DECISION:** Bonsai is not promoted; LFM3 remains the default. The optional profile and benchmark remain available. ADR-043/ADR-044.

### 17.4 Follow-ups
- **OPEN:** LFM3 `master` raw-JSON outputs are a real quality defect independent of Bonsai.
- **OPEN:** A Bonsai run at its recommended sampling (`0.7/0.8/1.5`) was not performed because the primary non-thinking run already failed the technical quality gate.
- **OPEN:** Bonsai thinking-mode quality/VRAM/latency remain untested.

## 18. Source terms and automated access (re-verified 2026-12-15)

**METHOD:** each terms or policy page was fetched once from this machine on 2026-12-15. Pages that returned HTTP 403, 404, or only a redirect are recorded as unresolved rather than interpreted. No adapter, credential, feed, or retention behavior was changed.

### 18.1 Twelve Data - VERIFIED (terms + pricing)
- **VERIFIED FACT:** Terms of Use last updated 2026-11-28 (`https://twelvedata.com/terms`).
- **VERIFIED FACT:** Data license is for Internal Use; redistribution or external display requires a Redistribution Rights Add-On or separate agreement (2.2-2.4). Automated tools must not exceed API rate limits (2.3(h)) and data must not be stored or cached beyond "permitted timeframes specified in the Documentation" (2.3(g)). The free tier may not be used for commercial purposes (2.3(l)).
- **VERIFIED FACT:** Individual pricing (`https://twelvedata.com/pricing`) lists Basic at 8 API credits/minute and 800/day, described as "internal non-display usage"; real-time forex market data is available on Basic.
- **RESEARCH FINDING:** Public attribution is not required for internal, non-displayed use; attribution obligations belong to the redistribution add-on.
- **APPLIED:** single-user, internal, non-commercial use with no external display; the 15-minute monitor consumes about 3-4 credits per snapshot, far below 800/day.
- **UNRESOLVED QUESTION:** 2.3(g) refers to caching timeframes "specified in the Documentation," which were not located; locally saved snapshot payloads are retained beyond any stated window.

### 18.2 Yahoo Finance - VERIFIED terms, endpoint NOT covered
- **VERIFIED FACT:** Yahoo Developer API Terms of Use, REV 3-2022 (`https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html`), require a Yahoo account/API key, the Yahoo attribution policy, no selling/leasing/sublicensing, and no excessive or abusive request volume.
- **VERIFIED FACT:** The adapter calls the undocumented `https://query1.finance.yahoo.com/v8/finance/chart` endpoint with no API key and no attribution page. That endpoint is not one of the documented, licensed Yahoo APIs the Terms describe.
- **RESEARCH FINDING:** The current Yahoo usage (DXY proxy; FRED fallback for yields) is outside the verified terms. FRED remains primary for yields; DXY has no verified free replacement yet.
- **DECIDED (2026-12-15, ADR-056):** Keep the undocumented chart endpoint as an accepted, documented risk for the internal DXY proxy and the FRED yield fallback. DXY is a required macro input, no free licensed DXY exists (FRED offers only the broad `DTWEXBGS`), and removing Yahoo would put every snapshot on the `missing-macro` blocker path. FRED remains primary for yields; snapshot text already prints `source=yahoo_macro` and the DXY evidence is labeled a proxy. The decision adds no new Yahoo-dependent features, no higher polling, and no display or redistribution, and it is reopened if Yahoo blocks the endpoint, changes its terms, or a licensed free DXY appears. **UPDATE (2026-12-19, ADR-074):** FRED is removed; Yahoo remains only for the accepted-risk DXY proxy.

### 18.3 ShowMyTrades calendar - VERIFIED (Terms of Service, updated 2026-11-26)
- **VERIFIED FACT:** `https://showmytrades.com/legal/terms-of-service` states that public APIs used as documented are authorized automated access (5.1, 10.3) and names the "economic calendar API" explicitly.
- **VERIFIED FACT:** Section 6.5 requires the free-plan credit "Data from ShowMyTrades" (visible working link, no nofollow) for data obtained through the Developer API and MCP server; the economic calendar API is listed separately and no credit is specified for it.
- **APPLIED:** the calendar endpoint is polled on the monitor cadence and displayed only in local text/dashboard output.
- **PROPOSAL:** add a courtesy "Economic calendar data from ShowMyTrades" credit to the dashboard/README; low cost, not required by the text.

### 18.4 FXMacroData - UNRESOLVED (accepted risk, ADR-058)
- **UNRESOLVED QUESTION:** `https://fxmacrodata.com/terms` returned HTTP 403 on 2026-12-15, the same as 2026-12-03; no policy text was retrievable from this client.
- **APPLIED:** unchanged fallback role for USD calendar only; no credentials, no redistribution.
- **DECIDED (2026-12-15, ADR-058):** accepted as a context/fallback risk; disable it and rely on ShowMyTrades with a coverage caveat if it becomes load-bearing or terms conflict.

### 18.5 Federal Reserve feeds - VERIFIED (feeds + website policies)
- **VERIFIED FACT:** `https://www.federalreserve.gov/feeds/feeds.htm` offers monetary-press RSS for subscription; `https://www.federalreserve.gov/website-linking-policies.htm` (updated 2026-08-28) covers privacy, monitoring, and external links, and states no reuse restriction on feed content.
- **RESEARCH FINDING:** As US-government works, Federal Reserve releases are public domain (17 U.S.C. §105); citation to the Board is conventional.
- **APPLIED:** headlines only, no article bodies, attribution shown in sources.

### 18.6 BLS feeds - UNRESOLVED (accepted risk, ADR-058)
- **UNRESOLVED QUESTION:** `https://www.bls.gov/opub/policies/` and `https://www.bls.gov/developers/` returned HTTP 403 to both the fetch client and a browser user agent on 2026-12-15; no terms text was verified.
- **APPLIED:** unchanged headline-only use for CPI and Employment Situation; the public-domain assumption was not independently verified here.
- **DECIDED (2026-12-15, ADR-058):** accepted as a headline-only context risk; drop BLS items if its terms prove restrictive.

### 18.7 BEA feed - VERIFIED (policies + citation guidelines)
- **VERIFIED FACT:** `https://www.bea.gov/about/policies-and-information` (modified 2026-02-05) covers privacy, linking, information quality, and dissemination; `https://www.bea.gov/help/guidelines-for-citing-bea` (modified 2024-09-24) asks for citation and forbids implying BEA endorsement. BEA offers RSS, an API, and bulk downloads.
- **RESEARCH FINDING:** No explicit data-reuse license was found beyond the US-government public-domain assumption; citation is expected, logo use is restricted.
- **APPLIED:** RSS headlines only; no BEA logo use.

### 18.8 CNBC - UNRESOLVED (accepted risk, ADR-058)
- **VERIFIED FACT:** `https://www.cnbc.com/terms/` (Supplemental Terms, updated 2026-04-28) incorporates the Versant Terms of Service; the RSS page lists feeds but states no feed-reuse license, and Market Data has separate terms.
- **RESEARCH FINDING:** Headline use through the offered RSS feed is not explicitly licensed; the general terms forbid scraping and repackaging of Pro/CNBC+ content.
- **UNRESOLVED QUESTION:** Keep headline-only, attributed, no-body use, or drop the feed. Owner: user, if CNBC becomes load-bearing.
- **DECIDED (2026-12-15, ADR-058):** accepted as a headline-only context risk; drop CNBC headers if it becomes load-bearing or terms conflict.

### 18.9 ForexLive - UNRESOLVED (accepted risk, ADR-058)
- **VERIFIED FACT:** `https://www.forexlive.com/terms/` redirects to `investinglive.com` (Finance Magnates CY Limited); the landing page is a glossary, not terms.
- **UNRESOLVED QUESTION:** No feed-reuse terms were found. Keep headline-only, attributed use; treat the feed as unstable.
- **DECIDED (2026-12-15, ADR-058):** accepted as a headline-only context risk; treat the feed as unstable and drop it if it fails or terms conflict.

### 18.10 GDELT - VERIFIED (Terms of Use)
- **VERIFIED FACT:** `https://www.gdeltproject.org/about.html` states all GDELT datasets are free for unlimited academic, commercial, or governmental use, and that redistribution/rehosting is allowed with a citation to the GDELT Project and a link to `https://www.gdeltproject.org/`.
- **APPLIED:** optional feed, context-only; attribution should accompany any display.

### 18.11 biquote - VERIFIED (Terms of Use, updated 2026-09-30)
- **VERIFIED FACT:** `https://biquote.io/terms` permits commercial and non-commercial use with no key; explicitly allows caching/saving quotes and OHLC bars for use in your product and permits derived signals/analytics; rate limit is 15,000 requests/minute/IP.
- **VERIFIED FACT:** Reselling/redistributing the raw feed, or presenting it as exchange-licensed/official data, is prohibited. Attribution ("Market data by biquote") is appreciated, not required.
- **APPLIED:** release-surprise actuals/forecast, context-only, about one request per snapshot.

### 18.12 Summary
- **NO CODE CHANGE REQUIRED** by any verified term for the current internal, non-commercial, non-redistributed use.
- **DECIDED (2026-12-15, ADR-056):** Yahoo endpoint coverage (18.2) is accepted as a documented risk; keep DXY proxy internal, labeled, and non-redistributed. **UPDATE (2026-12-19, ADR-074):** the FRED yield fallback is removed; DXY remains on Yahoo `DX-Y.NYB`.
- **DECIDED (2026-12-15, ADR-058):** the Twelve Data local-retention detail (18.1, 2.3(g)) is accepted with bounded internal retention (500-record history and local caches, no redistribution); prune if a shorter documented window appears.
- **DECIDED (2026-12-15, ADR-058):** FXMacroData (403), BLS (403), CNBC feed reuse, and ForexLive redirect are accepted as documented context-only risks with drop rules; they stay non-load-bearing, attributed where applicable, headline/calendar-only, and non-redistributed. Reopen if terms become available and conflict or a source becomes load-bearing.
- **STILL UNRESOLVED:** no source access question remains open; only the unlocated terms text behind the accepted risks.

## 19. IMF IRFCL central-bank reserves (VERIFIED live 2026-12-17)

- **VERIFIED FACT:** The keyless SDMX 3.0 endpoint is `https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IRFCL/+/*.{indicators}.S1XS1311.M` with query `c[TIME_PERIOD]=ge:YYYY-MM`. The response is JSON with series dimensions `COUNTRY.INDICATOR.SECTOR.FREQUENCY` and an `OBS_VALUE` dimension; observations arrive as `[value, ...]` arrays and are often numeric strings.
- **VERIFIED FACT:** The fine-troy-ounce gold reserves indicator is `IRFCLDT1_IRFCL56V_FTO` (the `V` is part of the SDMX id; the earlier design's `IRFCLDT1_IRFCL56_FTO` did not resolve). Gold value in USD is `IRFCLDT1_IRFCL56_USD`; total reserves in USD is `IRFCLDT1_IRFCL65_USD`. The sector `S1XS1311` is the monthly gold series; other sectors in the same dataflow are not used.
- **VERIFIED FACT:** The 2026-11 live payload (15-month window) contained 89 area codes: 86 ISO3 codes plus aggregates `EZB`, `G163`, `WBG`. After excluding non-ISO3 aggregates, 78 ISO3 holders reported for 2026-11 or earlier; 60 of 78 lagged before 2026-11. Totals after exclusions were 30,870.30 t, led by USA 8,133.53 t, DEU 3,349.12 t, ITA 2,451.85 t, FRA 2,437.01 t, and CHN 2,435.40 t.
- **RESEARCH FINDING:** Two live observations were implausible outliers: AGO 592,900,000 oz (18,441 t) and BRA 5,544,278,723 oz (172,446 t). The adapter drops any single holder observation above 10,000 t and warns with the excluded codes rather than silently including it or substituting zero.
- **RESEARCH FINDING:** `IRFCLDT1_IRFCL56_USD` and `IRFCLDT1_IRFCL65_USD` share the same area/sector shape, so percent-of-reserves can be derived in one request. The IMF values US gold near its ~$42.22/oz official book value while other countries use different valuation conventions, so the percentage is approximate cross-country context and is always shown with that caveat.
- **VERIFIED FACT:** IMF Copyright & Usage (effective 2024-10-11) permits reuse with attribution and requires permission for automated bulk download or commercial reuse. JARVIS makes one bounded context request, caches locally, attributes the IMF, and never redistributes; the residual terms risk is accepted as context-only with a drop rule (ADR-062).
- **APPLIED:** `jarvis_ext/intel/` implements the provider, parser, states (`ok`/`stale`/`missing`/`insufficient_history`/`error`), atomic cache, CLI, and read-only dashboard panel. `OPEN_QUESTIONS.md` #25 is resolved as context-only with the attribution/drop rule.

## 20. ECB EXR cross-currency and deterministic gold drivers (VERIFIED 2026-12-17)

- **VERIFIED FACT:** ECB Data Portal EXR daily reference rates are available keyless at `https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY+CNY+INR+CHF.EUR.SP00.A?format=csvdata&startPeriod=YYYY-MM-DD`. The CSV `TIME_PERIOD` is the rate date and `OBS_VALUE` is units of the quoted currency per EUR (`USD`, `GBP`, `JPY`, `CNY`, `INR`, `CHF` quoted against `EUR`).
- **VERIFIED FACT:** Cross-currency gold is derived, not quoted: `XAU/C = XAU/USD * (R_C / R_USD)`. For a USD-base quote pair this is a divide (`XAU/EUR = XAU/USD / R_EUR`); for a currency quoted per USD it is a multiply (`XAU/JPY = XAU/USD * R_JPY / R_USD`). All rates and closes must be positive and finite.
- **RESEARCH FINDING:** ECB Data Portal content is reusable with attribution; JARVIS makes one bounded daily request, caches locally, labels values as JARVIS calculations, and does not imply ECB endorsement. Live source terms remain documented at `https://data.ecb.europa.eu/`.
- **VERIFIED FACT (historical; superseded by ADR-074):** Existing JARVIS series covered the driver set without a new dependency: DXY proxy (`DX-Y.NYB` via Yahoo), US 10-year yield (`DGS10` via FRED), WTI oil (`DCOILWTICO` via FRED), S&P 500 proxy (`SP500` via FRED), and optional silver (`XAG/USD` via Twelve Data). Current drivers are official H.15/Treasury yields, EIA WTI, and Yahoo DXY; SPX is dropped. Driver correlations are descriptive context, not causal claims. **COMPLIANCE CAVEAT (2026-12-19):** the FRED-derived drivers are covered by the terms review in §23; their current persistence and use are not clearly compliant pending a user decision.
- **RESEARCH FINDING:** Pearson correlation is computed over the latest 30 paired daily percent-change returns, requiring 31 common closes. Fewer than 30 pairs is `insufficient_history` with no correlation number; zero-variance series raise and are reported as `error`, never as a fabricated `0.0`.
- **APPLIED:** `jarvis_ext/intel/gold/cross_currency.py` joins gold and FX on the latest common date, flags FX older than 3 calendar days as `stale`, and never pairs mismatched dates. `drivers.py` computes deterministic correlations from cached/model daily series. `service.py`, CLI, dashboard panels, and the daily-review launcher expose the sections; monitor credits and the decision path are unchanged (ADR-063).

## 21. P1c/P1d source-terms gate: SPDR and SGE (VERIFIED 2026-12-17)

- **VERIFIED FACT:** The SPDR Gold Shares Terms and Conditions (`https://www.spdrgoldshares.com/terms-and-conditions/`) permit saving, displaying, or printing website information only for personal, non-commercial use. They prohibit modifying, copying, distributing, transmitting, displaying, reproducing, publishing, licensing, framing, linking, creating derivative works from, transferring, or otherwise using the website or its materials without prior written authorization from World Gold Trust Services, with suitable accreditation; authorization requests go to `sprdgoldshares@gold.org`. They also prohibit accessing or monitoring the website or its content other than through the website's navigational structure or for a purpose expressly permitted by the terms.
- **RESEARCH FINDING:** The GLD historical archive is served at `https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en` as XLSX after a 2026 migration from CSV. The reference seeder records that the API returns a PDF unless browser-like `Origin`/`Referer` headers are supplied; the endpoint is therefore not a documented public API. The SPDR `robots.txt` (`User-agent: * / Allow: /`) does not grant automated-download or derivative-works permission.
- **VERIFIED FACT:** SGE's Licensed Market Data Distributors page (`https://en.sge.com.cn/data_Licensed`) states that SGE's trading information products include historical data and delayed market data, that interested institutions must apply to its information company, and that without permission from SGE or the information company no institution or individual may disseminate, operate, or use SGE trading information. SGE's Trading Rules likewise state that market trading information belongs to the exchange and may not be used for commercial purposes without permission; the 2020 Trading Information Management Measures require paid licensing and forbid redistribution and unauthorized derivative use.
- **RESEARCH FINDING:** Both P1c and P1d fail the zero-cost/automated-reuse gate for an unattended local adapter. SPDR personal non-commercial caching might cover a manual single-user download, but JARVIS's unattended daily fetch, derived flow calculations, and any dashboard/API display exceed the express permission and require written authorization. SGE's historical/delayed benchmark data requires a license, so the SGE physical-premium source is `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`.
- **UNRESOLVED QUESTION:** No free, licensed, machine-readable daily alternative was identified for GLD holdings/flows or SGE physical benchmark premiums. Potential alternatives (SEC filings for GLD; licensed redistributors) are either too infrequent or paid/commercial.
- **APPLIED:** Do not implement `etf_flows.py` or `physical_premium.py` or scrape either source. P1c remains gated pending written SPDR authorization; P1d is unavailable under the current zero-cost constraint. The gate outcome is recorded in ADR-064, `OPEN_QUESTIONS.md` #23/#24/#26, and the DESIGN/FEATURES checklists.

## 22. Offline Windows SAPI speech-to-text (VERIFIED local smoke, 2026-12-18)
- **VERIFIED FACT:** Windows 11 with PowerShell 5.1 exposes offline speech recognition via the built-in .NET `System.Speech.Recognition.SpeechRecognitionEngine` and the installed `en-US` recognizer; no package, API key, or network service is required. `SetInputToWaveStream` recognizes a WAV stream in-process; `SetInputToDefaultAudioDevice` uses the default microphone.
- **RESEARCH FINDING:** After the WAV stream reaches EOF, an additional `Recognize()` call throws `"No audio input is supplied to this recognizer..."` rather than returning null. The fixed script therefore breaks on that exception only after at least one result, and still surfaces a first-call failure. `SetInputToWaveFile` was not used because it failed in the local probe while `SetInputToWaveStream` succeeded.
- **VERIFIED FACT (local smoke):** A generated TTS WAV in the temp directory transcribed through `python -m jarvis_ext companion transcribe` as `Hello Jarvis what is the gold bias` (text and JSON, exit 0) with `enabled + stt` in a temp config. The repo default remains disabled.
- **VERIFIED FACT (live-microphone manual smoke, 2026-12-18):** With a temp config (`enabled + stt`) and the default Windows microphone, `jarvis companion listen` and `companion listen --json` completed with exit 0 and returned redacted transcripts (`{transcript, source: "microphone"}`); `jarvis companion converse` and `converse --agent gold --json` completed with exit 0, printing transcript/route diagnostics and an answer (JSON `agent: "gold"`, `route: "explicit"`). A no-speech attempt returned a redacted error with exit 1, and the default-disabled repo config returned `companion speech-to-text is disabled.` with exit 1 and no capture. Live SAPI recognition accuracy varied across utterances and was noticeably worse than the generated TTS WAV; it depends on microphone selection/level, recognizer culture, and environment. The smoke exposed a cp1252 `UnicodeEncodeError` when printing U+2212 from the model answer, fixed by `_configure_console()` (UTF-8, errors=`replace`, ADR-072). Audio files and transcripts are not persisted, and transcripts never enter companion memory.
- **ASSUMPTION:** Live recognition quality will depend on the microphone/audio environment and the installed Windows recognizer; no accuracy guarantee is made.

## 23. FRED terms compliance and persistence audit (OBSERVED 2026-12-19; historical pre-ADR-074 audit)

- **RESEARCH FINDING (not legal advice):** The current official FRED Terms of Use at `https://fred.stlouisfed.org/legal/terms_of_use` apply to all use, including non-commercial, educational, and personal use, and prohibit storing, caching, or archiving FRED Content; incorporating FRED Content into any database, compilation, archive, cache, or other medium; and using FRED Services/Content in connection with developing or training software, machine-learning, or AI systems, including LLMs. Direct retrieval of the page timed out/reset during this review, so the operative text was verified through indexed official-page results and the quoted prohibitions recorded in `OPEN_QUESTIONS.md` #28; verify directly or with counsel before relying on this summary.
- **RESEARCH FINDING (series notices; not legal advice):** The official `SP500` series page identifies `S&P Dow Jones Indices LLC` as the source and displays `Copyright © 2016, S&P Dow Jones Indices LLC. All rights reserved.` with a prohibition on reproduction without prior written permission. The official `DGS10`, `DTB3`, and `DCOILWTICO` pages show Board of Governors H.15 or EIA sourcing and suggested citations; no copyright notice was observed in the indexed page text. `DGS2`, `DGS5`, and `DGS30` were not individually re-verified. The FRED terms above apply to service/content use independent of any series-level notice.
- **VERIFIED FACT (snapshot persistence):** `jarvis_ext/data/__init__.py` builds `FallbackMacroProvider(FredMacroProvider(), YahooMacroProvider())`; snapshots require `US10Y` and store `US2Y`/`US10Y` macro readings. `%USERPROFILE%\.openjarvis\snapshot_history.sqlite3` held 150 snapshots (`2026-12-05T07:13:05+00:00` through `2026-12-18T19:00:20+00:00`); all 150 payloads contained `fred_macro`, with 300 FRED macro records (`US2Y` 150, `US10Y` 150) and 148 `yahoo_macro` records. Stored readings include the value, change, previous close, change in basis points, `as_of`, `fetched_at`, and source. The outcome table (600 rows) is gold-price data, not FRED-derived. The 15-minute monitor writes these snapshots.
- **VERIFIED FACT (driver cache):** `%LOCALAPPDATA%\JARVIS\intel\drivers.json` was saved `2026-12-18T14:39:34+00:00` with four drivers: Yahoo DXY and FRED-derived `US10Y` (`DGS10`), `OIL` (`DCOILWTICO`), and `SPX` (`SP500`). Each FRED entry stores values, changes, correlations, dates, source labels, and `source_url` links to FRED series pages. `intel gold --refresh --save` writes this cache after outcome review.
- **VERIFIED FACT (explanation cache and LLM use):** `%USERPROFILE%\.openjarvis\master_explanation.json` contained 29 sources; FRED-derived entries `S7` (US10Y), `S8` (US2Y), `S11` (US2Y price), and `S12` (US10Y price) include FRED-derived values in their details, and the cached content repeats those values. The explanation is produced by the local LLM from snapshot evidence that includes macro readings, then persisted.
- **VERIFIED FACT (scheduled log):** `%LOCALAPPDATA%\JARVIS\scheduled-tasks.log` was 961,730 bytes / 15,360 lines and contained 360 `fred_macro` matches plus repeated `US10Y`/`US2Y` output, including probe values. It is a plaintext persisted FRED-derived history.
- **VERIFIED FACT (alerts, monitor state, forecast):** `alert_state.sqlite3` had 10 delivery rows and 10 condition rows; none contained FRED tokens or US10Y/US2Y tokens. Alert payloads store snapshot summary fields and changes, not macro readings; convergence alerts include labels/summaries only. `alerts.log` also had no FRED tokens. `monitor_state.sqlite3` had one row with no FRED tokens. The default `forecast.sqlite3` does not exist on this machine; forecast evidence stores symbol/baseline/bias/regime and resolution gold prices, not macro readings. No current FRED persistence was found in these surfaces, but future template changes could alter that.
- **VERIFIED FACT (repo/docs/tests):** No SQLite/log/database artifacts are tracked by git. However, `PROGRESS.md`, `HANDOFF.md`, and `OPEN_QUESTIONS.md` #27 already contain probe values; `tests/test_intel_p1b.py` embeds two mock FRED CSV observations that match the persisted driver cache, while `tests/test_fred.py` uses synthetic values. Git history retains those values from commit `4293c6c` onward. This audit added no new raw FRED observations.
- **VERIFIED FACT (automation trigger):** The installed `JARVIS Gold Monitor` task runs every 15 minutes and saves FRED-derived snapshot payloads. `JARVIS Gold Outcome Review` runs daily at 07:00 local and invokes `intel gold --refresh --save`; the next run is `2026-12-20 07:00` local. Neither task nor its FRED provider was changed or paused during this review.
- **RESEARCH FINDING (risk assessment):** Current JARVIS use is not clearly compliant with the current FRED terms: it persistently caches and archives FRED-derived values (snapshot history, driver cache, explanation cache, scheduled log) and feeds FRED-derived content into local LLM explanation generation. The `SP500` driver has an additional express S&P Dow Jones Indices reproduction restriction. This is a compliance risk assessment, not a legal opinion.
- **PROPOSAL (recommended direction):** Replace FRED in runtime paths with direct official zero-cost sources after verifying each source's current terms, endpoints, caching rules, and automated-access permission: official U.S. Treasury or Federal Reserve Board H.15 data for yields, EIA data for WTI, and drop the `SP500` driver or adopt a genuinely free source only if its terms permit and cost is zero (otherwise `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`). Keep the separate Yahoo/DXY accepted-risk decision unchanged unless revisited. After an approved replacement, remove or migrate persisted FRED-derived artifacts and test/doc copies according to the user's retention decision; do not rewrite git history without explicit approval.
- **PROPOSAL (fallback options):** (1) Pause or redirect the FRED refresh paths before the next scheduled run and accept degraded macro/driver coverage as an interim measure; this needs user approval because it changes required macro inputs and scheduler behavior. (2) Keep FRED only transiently and remove persistence/AI use; not recommended without legal review because the current terms also restrict AI-related use. (3) Status quo is not recommended.
- **HISTORICAL (superseded 2026-12-20; retained for research trail) — UNRESOLVED QUESTION:** The user must choose the remediation direction, approve any interim pause/provider change, and decide how to handle existing local caches, snapshot history, logs, docs, test fixtures, and git history. Alternative-source verification is still required before implementation. Owner: user/engineering.
- **APPLIED:** Docs-only compliance audit and recommendation; no provider, cache, scheduler, runtime, test, or config changes. `OPEN_QUESTIONS.md` #28 now carries the audit outcome and decision request; no new FRED observations were added to repository docs.
- **UPDATE (2026-12-19):** after this audit, both scheduled FRED-producing tasks were disabled and replacement-source research was completed; see §24.

## 24. FRED replacement source research (2026-12-19, docs-only)

- **HISTORICAL (superseded 2026-12-20; tasks re-enabled) — APPLIED (operational pause):** Both `JARVIS Gold Monitor` and `JARVIS Gold Outcome Review` were disabled elevated on 2026-12-19 and verified `Disabled`; the monitor last ran at 12:15 local before the disable and no active `pythonw` process remained. Tasks stay disabled until a compliant replacement is implemented and verified and the user approves re-enabling. No FRED refresh, cache cleanup, or provider change was made during this research.
- **VERIFIED FACT (official yield endpoints):** Keyless probes returned HTTP 200 for the Federal Reserve Board H.15 release XML zip (`https://www.federalreserve.gov/releases/h15/data/FRB_h15_xml.zip`), the H.15 release page, and Treasury's 2026 par-yield and bill-rate CSV downloads. Treasury also publishes documented XML feed URLs (`https://home.treasury.gov/treasury-daily-interest-rate-xml-feed`) and current JSON endpoints; those JSON endpoints lack public SLA documentation. No raw rate observations were added to repo docs.
- **VERIFIED FACT (H.15 mapping and coverage):** H.15 provides all five required series in one keyless download: `US2Y → RIFLGFCY02_N.B`, `US5Y → RIFLGFCY05_N.B`, `US10Y → RIFLGFCY10_N.B`, `US30Y → RIFLGFCY30_N.B`, and `US13W → RIFSGFSM03_N.B` (3-month bill secondary-market discount basis, matching the FRED `DTB3` basis). H.15 begins in 1954 for the 13-week bill, 1962 for 5Y/10Y, 1976 for 2Y, and 1977 for 30Y; 30Y has a 2002-02-18 through 2006-01-16 gap. The release is posted weekdays at 4:15pm Eastern and is T+1; the release XML zip is overwritten each release, so JARVIS must retain its own dated snapshots.
- **RESEARCH FINDING (DDP retirement):** The Board's retirement FAQ states DDP Output/Choose URLs are scheduled for removal on 2027-03-31 (`https://www.federalreserve.gov/data/ddp-retirement-frequently-asked-questions.htm`); the H.15 release-page XML remains the documented replacement path.
- **VERIFIED FACT (H.15 terms):** The Board's disclaimer states: “Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed without permission. Please cite to the Board as the source of the information.” (`https://www.federalreserve.gov/disclaimer.htm`). No explicit AI/LLM clause, dataset-specific caching rule, or published rate limit was found; cite the Board and preserve source metadata. **UNRESOLVED QUESTION:** there is no explicit AI/LLM permission clause.
- **VERIFIED FACT (Treasury fallback):** Treasury's daily rates are U.S. Government works in the public domain under 17 U.S.C. §105 (`https://www.law.cornell.edu/uscode/text/17/105`), and Treasury `robots.txt` allows `/`. No dataset-specific license, rate limit, or AI/LLM clause was found. Treasury CSVs are T+0; par-yield rows cover 2Y/5Y/10Y/30Y from 1990, and the bill-rate CSV covers `13 WEEKS BANK DISCOUNT` from 2005. Use the bill discount column for `US13W`, not the 3-month CMT. **UNRESOLVED QUESTION:** no explicit AI/LLM terms were located.
- **VERIFIED FACT (EIA access):** The official EIA series for WTI Cushing spot, dollars per barrel, daily, is API v2 `PET.RWTC.D` (source key `RWTC`; `https://www.eia.gov/opendata/`). The API requires a free registered key; docs state registration is free, and a keyless API probe returned HTTP 403 `API_KEY_MISSING`. Current guidance is under ~9,000 requests/hour and under 5 requests/second to avoid throttling. JSON API responses cap at 5,000 rows (XML at 300), so full history needs pagination/date filtering. Official keyless bulk JSON/XLSX downloads exist, but direct `www.eia.gov` downloads returned 403 in this environment. History starts 1986-01-02; rows are weekdays/trading days only, with holidays omitted.
- **VERIFIED FACT (EIA terms):** EIA states U.S. government publications are in the public domain and may be used/distributed; API terms require source identification as “EIA” or “U.S. Energy Information Administration,” prohibit implying endorsement, and require written permission for the EIA logo (`https://www.eia.gov/about/copyrights_reuse.php`, `https://www.eia.gov/opendata/terms-of-service.php`). Cite as `Source: U.S. Energy Information Administration (<publication date>)`. No explicit API AI/LLM or caching/retention clause was found.
- **RESEARCH FINDING (S&P 500):** No genuinely zero-cost, terms-compliant source was found for automated daily S&P 500 collection plus local cache/history plus derived correlation plus local-LLM explanation. S&P DJI licensing/terms prohibit historical databases, derived data, storage, and redistribution without permission; FRED `SP500` is prohibited by the FRED terms; Yahoo, Stooq, MarketWatch, Investing.com, and Cboe prohibit or restrict automated collection/storage/derivatives; FMP's free `^GSPC` bars its archive/retention pattern; Alpha Vantage SPX and Nasdaq Data Link are premium; Tiingo does not offer official `^GSPC`. **PROPOSAL:** drop the `SPX` driver as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`. A free SPY ETF proxy is a different instrument and would require a new ADR, relabeling, and terms confirmation.
- **PROPOSAL (historical; ACCEPTED via ADR-074):** Use the Fed H.15 release XML zip as primary for all five yield series, with Treasury daily par-yield and bill-rate CSVs as same-day fallback. Use EIA API v2 `PET.RWTC.D` for WTI with a free user-registered EIA key (keyless official bulk files as fallback only if reachable); keep the key in the environment, never in repo/config/logs. Drop `SPX`. Only after user approval: implement replacement adapters and an ADR, verify with no FRED calls, then inventory and confirm destructive cleanup/migration of FRED-derived artifacts/fixtures, and only then re-enable tasks.
- **HISTORICAL QUESTION (resolved by ADR-074):** User approved the final source plan and implementation. EIA account/key registration is a user step; no account or key was created here. Open questions: explicit AI/LLM silence at Fed/Treasury/EIA and whether to prefer T+0 Treasury over T+1 H.15 as primary. Owner: user/engineering.
- **Primary sources:** `https://www.federalreserve.gov/releases/h15/`; `https://www.federalreserve.gov/releases/h15/data/FRB_h15_xml.zip`; `https://www.federalreserve.gov/disclaimer.htm`; `https://www.federalreserve.gov/data/ddp-retirement-frequently-asked-questions.htm`; `https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology`; `https://home.treasury.gov/treasury-daily-interest-rate-xml-feed`; `https://home.treasury.gov/robots.txt`; `https://www.eia.gov/opendata/`; `https://www.eia.gov/about/copyrights_reuse.php`; `https://www.eia.gov/opendata/terms-of-service.php`; `https://www.spglobal.com/terms-of-use`; `https://www.spglobal.com/spdji/en/disclaimers/`; `https://www.cboe.com/en/terms`; `https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html`; `https://stooq.com/terms.html`.
- **DECIDED (2026-12-19, ADR-074):** The user approved the recommended source plan. H.15 XML zip is primary for all five yields, Treasury daily CSV is the fallback, EIA API v2 `PET.RWTC.D` is the official WTI source using an environment-only free user key, Yahoo `DX-Y.NYB` remains the accepted-risk DXY proxy, and `SPX` is dropped as `UNAVAILABLE UNDER CURRENT ZERO-COST CONSTRAINT`. Legal notes say no explicit AI/LLM clause was found; this is not legal advice.
- **APPLIED (2026-12-19):** Implemented `FedH15MacroProvider`, `TreasuryMacroProvider`, `EiaMacroProvider`, `FallbackMacroProvider`, and updated `get_macro_provider()` and driver attribution. Deleted the FRED provider/tests and stale `FRED_*` constants, updated license mappings/tool descriptions, and changed `tests/test_yahoo.py` plus driver tests. `.\scripts\check.ps1` passes 815 tests (ruff and compileall clean). A pre-existing dashboard clock-expiry test failure on 2026-12-19 was fixed in `jarvis_ext/ui/data.py` by forwarding the dashboard `now` into `CompanionService`.
- **HISTORICAL (superseded 2026-12-20) — VERIFIED LIVE (2026-12-19, read-only smoke):** H.15 returned 7 bars for `US10Y`/`US13W` as of 2026-12-17 from the Federal Reserve H.15 source URL; Treasury returned 8 bars for `US10Y`/`US13W` as of 2026-12-18; Yahoo returned 5 bars for `DXY` from `https://finance.yahoo.com/quote/DX-Y.NYB/`. EIA correctly returned a credential-safe unavailable error because `EIA_API_KEY` is not configured. No raw values were persisted.
- **HISTORICAL (superseded 2026-12-20) — UNRESOLVED / PENDING:** Set `EIA_API_KEY` (process or User environment) without printing it, then run live `OIL` smoke. Fresh artifact inventory is unchanged from §15: 150 snapshots with `fred_macro` payloads, 600 outcomes, `driver` cache has three FRED drivers plus SPX, `master_explanation.json` has 29 sources including four FRED-derived source entries (`S7`, `S8`, `S11`, `S12`), `scheduled-tasks.log` has 360 `fred_macro` matches, and living docs contain FRED-derived values. Cleanup requires exact-path/impact confirmation; do not rewrite snapshot or git history. Both scheduled tasks remain disabled until approval.
- **UPDATE (2026-12-19, approved in-place cleanup completed):** Added `scripts/purge_fred.py` (dry-run default, `--apply`) and `tests/test_purge_fred.py` (8 tests). Scrubbed all 150 snapshot payloads in `snapshot_history.sqlite3` (300 FRED macro entries, 150 sources, 300 evidence entries, 618 strings removed), recomputed payload SHA-256 and updated 600 outcome hashes, then `VACUUM`/WAL truncate; scrubbed `scheduled-tasks.log` (729 FRED/derived lines dropped, 120 tokens removed); deleted old `intel\drivers.json` and `master_explanation.json`; regenerated the #150 explanation (`fallback=False`, 25 sources, 0 unknown citations, 33 citations) and stopped llama-server; scrubbed numeric FRED probe values from living docs. Runtime-dir raw-byte/SQL scans found no FRED/US2Y/US10Y tokens; `.\scripts\check.ps1` passes 823 tests (ruff/compileall clean). **Historical (resolved 2026-12-20):** the next-session plan was completed; see the 2026-12-20 update below. No git-history rewrite.
- **CURRENT UPDATE (2026-12-20, EIA smoke, driver rebuild, and task re-enable completed) — RESEARCH FINDING:** The earlier edge 403 was caused by Akamai rejecting bare/browser User-Agents (`JARVIS/0.1 (local research)` and a browser UA returned HTTP 403 HTML `Access Denied`), not the API key. A descriptive UA with a project contact URL (`JARVIS/0.1 (+https://github.com/musafer-77/jarvis-ai)`) returned 200 JSON; `jarvis_ext/data/eia.py` now sends that UA, with a regression test in `tests/test_eia.py` and a fixed-clock `tests/test_intel_p1b.py` CLI test (`6fee01f`). Live `OIL` smoke passed (`eia_macro`, price 77.73, as of 2026-12-15, `PET.RWTC.D`). `jarvis intel gold --refresh --save` rebuilt `drivers.json` (`saved_at 2026-12-20T10:16:38+00:00`) with DXY `yahoo_macro` ok 2026-12-18, US10Y `treasury_macro` ok 2026-12-18, and OIL `eia_macro` ok 2026-12-15; no FRED/SPX tokens and no key leak. Both scheduled tasks were enabled elevated, manually triggered, and verified (`LastTaskResult=0`, `State=Ready`, MissedRuns=0, no leftover `pythonw`): monitor ran `market_closed` (Sunday) with no new snapshot and healthy closed age; daily-review refreshed intel caches. Next runs: monitor 16:00 local 2026-12-20; review 07:00 local 2026-12-21. Snapshots remain 150 / outcomes 600; runtime key/FRED-token scans clean. `.\scripts\check.ps1` passes 824 tests (ruff/compileall clean).

## 25. Local TTS benchmark and Kokoro adapter (VERIFIED local benchmark/smoke, 2026-12-21)
- **VERIFIED FACT (local benchmark, `kokoro 0.9.4`, local Kokoro-82M model):** Kokoro loaded in ~5.6 s cold, used ~1.15-1.7 GB RSS, and ran at RTF ~0.52-0.66 on CPU; Whisper WER on prose was 0-0.05, with `bf_emma` short text mishearing "narrow" as "error" (WER 0.167) and "Spot" as "Spark" in a numbers sample. SAPI took ~0.5-0.7 s per call in the isolated benchmark but sounded robotic. VoXtream3 was rejected: CC-BY-NC-4.0, ~5.2-5.8 GB RSS, RTF 2.7-3.3, 17-71 s per clip, and garbled numbers.
- **RESEARCH FINDING (licensing):** Kokoro-82M model card lists Apache-2.0 (`https://huggingface.co/hexgrad/Kokoro-82M`); the `kokoro` Python package is installed globally (`0.9.4`) and is not added to repository dependencies. VoXtream3's CC-BY-NC-4.0 terms rule it out under the zero-cost/non-commercial project constraint. No model weights are committed or downloaded by JARVIS.
- **VERIFIED FACT (implementation behavior):** The adapter passes local config/model paths and `repo_id` to `KModel`/`KPipeline`, so Kokoro does not fetch from Hugging Face; source inspection of the installed package confirmed downloads occur only when local config/model are absent. Kokoro was configured on CPU (`device="cpu"`) to fit the 2 GB MX450; SAPI remains default.
- **VERIFIED FACT (live smoke, 2026-12-21):** With a temp config enabling `[companion] enabled + voice` and `tts_engine="kokoro"` + local `tts_model_path`, `.\scripts\jarvis.ps1 companion speak "Kokoro local voice smoke test."` exited 0 and printed `Spoke local companion message.`; with `JARVIS_COMPANION_TTS_ENGINE=sapi`, the same temp config exited 0 for the SAPI fallback smoke. Temp config removed; repository config stayed default-disabled, no audio/transcript persisted.
- **UNRESOLVED / FOLLOW-UP:** Kokoro's SAPI timeout does not hard-bound in-process synthesis; future work may add a synthesis cancellation/timeout design if needed. The approved Gemma-4-E2B explanation trial was run on 2026-12-21 and rejected in §26/ADR-076.

## 26. Gemma-4-E2B IQ3 explanation trial and rejection (VERIFIED local benchmark, 2026-12-21)
- **VERIFIED FACT (trial setup):** Read-only `scripts/bench_explanations.py` runs on saved snapshots `#156`, `#151`, and `#150` with agents `master,technical` (6 runs each) and the repo's default `lfm3` alias. Baseline LFM3 used the default launcher; Gemma used `scripts/start-llama-server.ps1 -ModelPath "C:\Users\rmjaw\Downloads\Models\turintech\gemma-4-E2B-it-Artemis-GGUF\gemma-4-E2B-it-Artemis-IQ3_XXS.gguf" -Alias lfm3 -ContextSize 16384`.
- **VERIFIED FACT (resources):** Gemma reached health in 10.7 s and `nvidia-smi` reported 1710 MiB used of 2048 MiB (baseline run: 1715 MiB). Server logs showed Gemma prompt eval around 384-463 tokens/s and generation around 30-34 tokens/s in successful runs.
- **VERIFIED FACT (LFM3 baseline):** 6/6 non-fallback; elapsed 55.8-92.8 s (avg 79.4 s); citation compliance `ok` 2, `repaired` 3, `failed` 1 (master #156 cited 0 IDs after failed repair); numeric audit clean 2/6; 0 unknown citations, 0 trade-advice flags, 6/6 bias/confidence matches.
- **VERIFIED FACT (Gemma IQ3 at 16k):** 3/6 fallbacks, all context overflow: master #156 initial request 16,663 tokens; master #150 initial 18,895; technical #150 initial 18,433; in addition technical #156's successful initial call was followed by a failed citation-repair request (16,438 tokens), leaving 0 citations. Non-fallback runs: master #151 (39.3 s, repaired), technical #156 (50.1 s, citation failed), technical #151 (36.3 s, repaired), avg 41.9 s; numeric audit clean 5/6 overall; 0 unknown citations, 0 trade-advice flags, 6/6 bias/confidence matches.
- **RESEARCH FINDING (quality):** Where Gemma fit, its master/technical prose was concise, neutral, and consistent with the snapshot; master #151 and technical #151 matched the deterministic bias/confidence and cited the macro-conflict evidence. However, concision and speed do not offset the 16k overflow failures at current prompt sizes, and 32k context would risk VRAM spill on the 2 GB GPU.
- **DECIDED (2026-12-21, ADR-076):** Keep LFM3 as the default explanation model and stop the Gemma-4-E2B track. No config change, no 32k trial, no further Gemma work unless reopened by a new request. Evidence: `%TEMP%\opencode\gemma_trial_lfm3.json`, `%TEMP%\opencode\gemma_trial_gemma_e2b_iq3_ctx16384.json`.

## 27. Twelve Data shared rate limiting and reference-repo review (VERIFIED 2026-12-21)
- **VERIFIED FACT (quota and burst behavior):** Twelve Data Basic is 8 credits/minute and 800 credits/day. A gold snapshot costs 3-4 credits (daily, weekly, 4H, plus 15m reactions when releases exist) and outcome review costs 1 daily credit. Reported usage was 117 of 800 daily credits with a 4/8 minutely average but 11/8 maximum, so the risk is minute-level bursts across separate scheduler, manual CLI, review, and health processes rather than daily exhaustion.
- **RESEARCH FINDING (terms; not legal advice):** Twelve Data's Terms of Use (updated 2026-11-28, `https://twelvedata.com/terms`) sections 2.3(h), 2.3(i), 2.3(m), and 4.1(c) were read as prohibiting exceeding usage limits, circumventing limitations, sharing credentials, or disclosing credentials. Do not create multiple accounts or pool/rotate keys; one key with shared pacing remains the compliant approach. This is a research reading, not legal advice.
- **VERIFIED FACT (OpenTick):** `repo\opentick-main\opentick-main` has no reusable gold/forex/macro source: its native adapter uses simulated random-walk candles, and its demo streams cover only Binance crypto. Rejected; no code or dependency reused.
- **VERIFIED FACT (Wickline):** `repo\wickline-main\wickline-main` is not a drop-in spot-gold source. Its MIT-licensed local Node relay maps XAU to keyless Yahoo `GC=F` futures (`XAUUSD=X` returned 404), not spot `XAU/USD`; Yahoo is an unofficial endpoint already restricted by ADR-056. Rejected as a data source.
- **DECIDED / APPLIED (ADR-078):** Reuse only the rolling-window pacing concept from `public/js/twelvedata.js` lines 20-35; implement independently in Python. `jarvis_ext/data/rate_limit.py` provides a shared SQLite schema v1 rolling limiter (`rate_limit_events`) at `%USERPROFILE%\.openjarvis\twelve_data_rate_limit.sqlite3` (`JARVIS_TWELVE_DATA_RATE_LIMIT_DB` override), 8 credits per 60.5 seconds, atomic reservations through `jarvis_ext.db.run_write`, pruning, and waiting when full. `TwelveDataProvider` reserves before every HTTP GET and fails closed with credential-safe errors; HTTP/429 handling and no-retry behavior are unchanged. No Wickline/OpenTick code, Node process, Yahoo relay, calendar, UI, or dependency was added. `tests/test_rate_limit.py` plus extended `tests/test_twelve_data.py` and `tests/conftest.py` isolation verify behavior; code-review follow-up hardened repo/`:memory:` path validation in both constructor and default helper, rejected pre-existing unrelated SQLite files, and wrapped any limiter failure credential-safely (4 added tests); `.\scripts\check.ps1` passes **871 tests**.

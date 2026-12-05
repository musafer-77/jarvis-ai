# OPEN QUESTIONS

Unresolved items requiring research or user input.

---

1. ~~**LFM Open License v1.0 — personal use.**~~ **RESOLVED (2026-12-01):** Apache-2.0-based; personal/research/non-profit use free with no revenue limit; commercial free under $10M. See `RESEARCH.md` §9.
2. ~~**Twelve Data free key.**~~ **RESOLVED (2026-12-02):** stored as User env var `TWELVE_DATA_API_KEY`; adapter + `market_price` tool verified against `XAU/USD`.
3. **Telegram bot token/chat ID.** Optional: the local JSONL alert log is always used. To enable Telegram, provide `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` and set `[alerts] telegram_enabled=true`; live delivery remains unverified. (Owner: user.)
4. ~~**llama.cpp MX450 offload tuning.**~~ **RESOLVED (2026-12-02):** full offload `-ngl 99` is fastest (~50 t/s); default ctx 16384 (32K fits at 1861/2048 MiB). See ADR-012.
5. **FedWatch derivation reliability.** Validate `cme-fedwatch` against the official tool on a few dates; document the ~5-day history limit. (Owner: Phase 9.)
6. ~~**Forex Factory access.**~~ **RESOLVED (2026-12-03):** Forex Factory is not used; its terms prohibit copying/redistribution and its export lacks actuals. The calendar slice uses ShowMyTrades as primary with FXMacroData USD as fallback. Coverage/attribution caveats are tracked in #13 and #14.
7. **DXY proxy divergence.** Quantify how closely `DX-Y.NYB` and FRED `DTWEXBGS` track ICE DXY for our use. (Owner: Phase 4.)
8. **WorldMonitor footprint.** Measure Docker stack RAM/CPU on this laptop; decide on-demand trigger policy. (Owner: Phase 10.)
9. ~~**Git tracking of skills.**~~ **RESOLVED (2026-12-01):** `.agents/` + `skills-lock.json` committed; `.claude/` (absolute-path symlink mirror) gitignored. Commit `b6555d0`.
10. **Twelve Data ToS / automated access.** Confirm the free-plan terms permit automated polling and state the required attribution; record the verification. (Owner: Phase 1.)
11. ~~**FRED / Treasury CSV reachability.**~~ **RESOLVED (2026-12-02):** FRED `fredgraph.csv` returned HTTP 200 for `DGS2`, `DGS5`, `DGS10`, `DGS30`, `DGS3MO`, `DTB3`, `DFII10`, `T10Y2Y`, and `DTWEXBGS`; missing days are blank cells. `FredMacroProvider` is implemented as the primary yields source with Yahoo fallback. FRED terms verified for personal, non-commercial use with attribution; the adapter fetches one series on demand and does no bulk extraction. The Treasury 2026 CSV still returns 404 and is not used. (Owner: Phase 1.)
12. **Yahoo Finance ToS / automated access.** Confirm the chart endpoint's terms permit automated polling and the required attribution; the endpoint is undocumented. (Owner: Phase 1.)
13. **ShowMyTrades calendar attribution/redistribution.** Confirm the exact attribution, caching, and redistribution requirements for the public calendar endpoint, and whether automated polling is permitted at our request rate. (Owner: Phase 8.)
14. **FXMacroData calendar ToS / free-tier limits.** The terms page returned HTTP 403 on 2026-12-03; verify automated access, attribution, daily limits, and the 15-minute delay before relying on it as a fallback. (Owner: Phase 8.)
15. **RSS/GDELT terms and attribution.** Verify automated polling, attribution, caching, and redistribution terms for the six default RSS feeds and GDELT; the feeds are third-party content and may change or block automated access. (Owner: Phase 7.)
16. **biquote reliability and field stability.** Terms permit internal use and derived analysis, but biquote has no SLA, is a third-party aggregator rather than official consensus, and its fields/coverage may change. Monitor availability and validate `revisedPrevious`/`timeMode` behavior; do not redistribute the raw feed. (Owner: Phase 8.)

17. **Post-release move attribution and intraday quality.** Validate Twelve Data 15-minute coverage/delays around releases, the 500-bar window, and overlap detection against a second source. Observed moves are descriptive only; do not treat them as causal. (Owner: Phase 8.)

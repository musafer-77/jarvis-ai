# OPEN QUESTIONS

Unresolved items requiring research or user input.

---

1. ~~**LFM Open License v1.0 — personal use.**~~ **RESOLVED (2026-12-01):** Apache-2.0-based; personal/research/non-profit use free with no revenue limit; commercial free under $10M. See `RESEARCH.md` §9.
2. **Twelve Data free key.** Provide when Phase 1 starts. (Owner: user.)
3. **Telegram bot token.** Provide when alerting is wired (Phase 12). (Owner: user.)
4. **llama.cpp MX450 offload tuning.** Determine optimal `-ngl` / context / quant on 2 GB VRAM by benchmark. (Owner: Phase 1.)
5. **FedWatch derivation reliability.** Validate `cme-fedwatch` against the official tool on a few dates; document the ~5-day history limit. (Owner: Phase 9.)
6. **Forex Factory access.** Confirm which free export format (weekly JSON/XML/CSV) is stable and ToS-acceptable for automated polling. (Owner: Phase 8.)
7. **DXY proxy divergence.** Quantify how closely `DX-Y.NYB` and FRED `DTWEXBGS` track ICE DXY for our use. (Owner: Phase 4.)
8. **WorldMonitor footprint.** Measure Docker stack RAM/CPU on this laptop; decide on-demand trigger policy. (Owner: Phase 10.)
9. ~~**Git tracking of skills.**~~ **RESOLVED (2026-12-01):** `.agents/` + `skills-lock.json` committed; `.claude/` (absolute-path symlink mirror) gitignored. Commit `b6555d0`.

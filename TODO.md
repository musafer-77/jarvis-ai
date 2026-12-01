# TODO — live actionable checklist

Granular, current work. Phase-level view in `TASKS.md`. Updated every feature.

## Now — Phase 0 close-out
- [x] Scaffold 12 project docs
- [x] Clone OpenJarvis into `openjarvis/` (@ `2e3203b`)
- [x] Inspect source: Engine, Memory, Agent, Tool, Scheduler, MCP, config
- [x] Update `ARCHITECTURE.md` + `RESEARCH.md` with file-level evidence
- [x] Verify LFM Open License v1.0 personal-use terms → recorded in `RESEARCH.md` §9
- [x] Confirm llama.cpp LFM3 support (>= v0.8.0/b11960) + MX450 `-ngl` partial-offload flags
- [x] Commit Phase 0 docs as feature #1
- [x] Commit agent skill set (`.agents/` + `skills-lock.json`)

## Next — Phase 1
- [x] Get Twelve Data free key (stored as User env var `TWELVE_DATA_API_KEY`; XAU/USD verified)
- [x] Install llama.cpp CUDA (b12900), use downloaded LFM3 AD-Q4_K_M
- [x] Benchmark tok/s + VRAM on laptop (~50 t/s full offload)
- [x] Add start/stop server scripts
- [ ] Wire OpenJarvis Engine → llama.cpp server
- [ ] Build price/yields/DXY adapters + validation
- [ ] Build deterministic TA tool
- [ ] Build Gold Snapshot pipeline + CLI briefing
- [ ] Tests for stale/missing/conflict/outage

## Backlog (captured, not now)
- [ ] Specialist agents (Gold/Forex/USD/News/Econ/Fed/Risk/Regime/Global)
- [ ] Scheduler-driven adaptive monitoring
- [ ] Telegram alerting
- [ ] Dashboard
- [ ] Companion mode
- [ ] WorldMonitor integration
- [ ] Voice / computer-use / ICT-SMC research

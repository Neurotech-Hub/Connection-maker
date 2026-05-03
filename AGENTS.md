# AGENTS.md — Connection Maker Shared Context

> **Phase:** Step 1 — PI Persona Engine (PubMed RSS → Ollama → GPT-4o → Dashboard)  
> **Status:** Planning complete, ready for execution  
> **Updated:** 2026-05-02

---

## Decisions Log

| # | Decision | Rationale |
|---|----------|-----------|
| D1 | SQLModel for all DB models | Same code for SQLite (local) and PostgreSQL (Render) |
| D2 | Ollama llama3.1:8b for persona building | Best speed/quality tradeoff for structured JSON extraction |
| D3 | GPT-4o for relevancy scoring + newsletter | Quality matters for strategic analysis and writing |
| D4 | `pi_id` slug as stable FK everywhere | Human-readable, consistent across all tables |
| D5 | `pi_content_chunks` as unified content store | Source-agnostic — works for RSS, web crawl, Scholar, etc. |
| D6 | Prompts in `api/prompts/` as Python modules | Versionable, testable, template-substitution via f-strings |
| D7 | Persona updates are incremental diffs | Preserves history, enables "what changed" newsletter |
| D8 | `RSS_Generator/pi_pubmed_rss.json` is PI source of truth | Already has 35 PIs with real RSS URLs |
| D9 | Digital twin pages auto-update on cron cycle | No manual refresh needed |
| D10 | Separate `prompts/` dir for all LLM templates | Clean separation of concerns, easy to iterate |

---

## Blocked / Open Questions

| # | Question | Impact | Status |
|---|----------|--------|--------|
| Q1 | 4 PIs have empty RSS URLs (Edward Han, Cheng Huang, David Van Essen, Karen O'Malley) — regenerate or skip? | Ingestion will skip them gracefully for now | **Open** |
| Q2 | PubMed RSS URLs expire — need periodic re-generation via `RSS_URL_Generator.py` | Add a manual trigger or cron for URL refresh? | **Open** |
| Q3 | Ollama RAM on Render Standard (2GB) — CPU mode at ~5-8 tok/sec acceptable? | May need to fallback to GPT-4o-mini for cloud persona builds | **Open** |
| Q4 | NTH persona (`nth_persona.json`) — manually curate or auto-crawl first? | Affects quality of relevancy scoring from day one | **Open** |

---

## File Index (critical files only)

| Path | Purpose |
|------|---------|
| `AGENTS.md` | This file — shared agent context and coordination |
| `Brain-Storming/Step_1_pubmed-rss-render-ollama-plan.md` | Full execution-ready plan for Step 1 |
| `.cursor/rules/baserules.mdc` | Cursor agent rules (always applied) |
| `RSS_Generator/pi_pubmed_rss.json` | Source of truth: 35 PIs with RSS URLs |
| `api/db/models.py` | SQLModel table definitions |
| `api/prompts/` | All 4 LLM prompt templates |
| `api/agents/` | Agent tool implementations (ingestion, persona, relevancy, newsletter) |
| `api/main.py` | FastAPI app + REST API routes |
| `api/scheduler.py` | APScheduler cron jobs (daily scan, weekly score, weekly newsletter) |
| `data/pi_pubmed_rss.json` | Runtime PI registry (copied + enriched from RSS_Generator) |
| `data/nth_persona.json` | NTH identity card for relevancy matching |
| `web/src/app/pi/[pi_id]/page.tsx` | Digital twin detail page |
| `scripts/check_parity.py` | Pre-deploy smoke test |

---

## Execution Stages

| Stage | Description | Status |
|-------|-------------|--------|
| S1.1 | Environment + repo scaffold | `[ ]` |
| S1.2 | Data schemas + PI registry | `[ ]` |
| S1.3 | Database layer (SQLModel) | `[ ]` |
| S1.4 | RSS ingestion engine | `[ ]` |
| S1.5 | Persona builder (Ollama) | `[ ]` |
| S1.6 | Opportunity analyzer (GPT-4o) | `[ ]` |
| S1.7 | Newsletter generator | `[ ]` |
| S1.8 | Scheduler (cron jobs) | `[ ]` |
| S1.9 | FastAPI backend + REST API | `[ ]` |
| S1.10 | PI Digital Twin web dashboard | `[ ]` |
| S1.11 | Docker + deployment config | `[ ]` |
| S1.12 | NTH website scraper (crawl4ai) | `[ ]` |
| S1.13 | Parity check + smoke tests | `[ ]` |

---

## Agent Handoff Protocol

1. **Read this file first** — check status and decisions.
2. **Claim your stage** — update status to `[/] In progress`.
3. **Follow the plan** — execute as specified in `Step_1_pubmed-rss-render-ollama-plan.md`.
4. **Update on completion** — mark `[x] Complete`, log new decisions.
5. **Never create files outside File Index** without updating this file.
6. **Commit format:** `[S1.N] short description`.

---

## Known Constraints

- **PubMed RSS rate limit:** 1-second delay between requests.
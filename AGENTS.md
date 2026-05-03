# AGENTS.md — Connection Maker Shared Context

> **Phase:** Step 1 — PI Persona Engine (PubMed RSS → Ollama → GPT-4o → Dashboard)
> **Status:** Local implementation complete — S1.14 + S1.15 also complete
> **Updated:** 2026-05-03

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
| D11 | RSS ingestion + persona build are direct Python functions | Fixed pipeline, scheduler knows inputs — no MCP ceremony needed |
| D12 | Only `score_relevancy` + `generate_newsletter` are MCP tools | LLM decides inputs/framing for strategic tasks; tool schema exposure adds value here |
| D13 | Python 3.13 via `py` launcher (`.venv`) | System `python` is 3.10; `py` launcher resolves 3.13.5 |
| D14 | `pi_content_chunks.metadata` renamed to `chunk_metadata` | `metadata` is reserved by SQLAlchemy DeclarativeMeta |
| D15 | PubMed RSS fetched via curl when available (+ browser-like headers / Referer) | NIH returns HTTP 403 for Python TLS (httpx); curl matches blocked edge checks; Docker already installs curl |
| D16 | `scripts/check_parity.py` RSS check uses `_pubmed_http_get` | Same as ingestion — bare httpx got 403 and 0 entries for first registry PI (Linda J. Richards) |
| D17 | NTH persona auto-updates via crawl4ai scraper on cron | Keeps `nth_persona.json` fresh — scraper diffs new info against existing and appends only net-new content |
| D18 | `pi_content_chunks.source_url` stores PubMed article hyperlink | Enables clickable publication links on digital twin pages; stored per chunk at ingestion time |
| D19 | `RSS_Generator/` moved to `scripts/rss_generator/` | Root-level tooling dirs are not ideal; all scripts live under `scripts/` |
| D20 | Windows: UTF-8 `stdout`/`stderr` before crawl4ai | Rich/crawl4ai log arrows (`→`) raise `UnicodeEncodeError` on cp1252 consoles; reconfigure avoids scraper crashes locally |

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
| `scripts/rss_generator/pi_pubmed_rss.json` | Source of truth: 35 PIs with RSS URLs |
| `scripts/rss_generator/RSS_URL_Generator.py` | Selenium script to regenerate PubMed RSS URLs |
| `api/db/models.py` | SQLModel table definitions |
| `api/prompts/` | All 4 LLM prompt templates |
| `api/agents/` | Agent tool implementations (ingestion, persona, relevancy, newsletter) |
| `api/main.py` | FastAPI app + REST API routes |
| `api/scheduler.py` | APScheduler cron jobs (daily scan, weekly score, weekly newsletter, weekly NTH scan) |
| `data/pi_pubmed_rss.json` | Runtime PI registry (copied + enriched from RSS_Generator) |
| `data/nth_persona.json` | NTH identity card for relevancy matching |
| `web/app/pi/[pi_id]/page.tsx` | Digital twin detail page — renders clickable publication links |
| `scripts/check_parity.py` | Pre-deploy smoke test |
| `scripts/test_nth_scraper.py` | Manual NTH crawl (optional `--merge` into `nth_persona.json`) |
| `api/agents/nth_scraper.py` | NTH website crawler (crawl4ai BFS) + Ollama merge into nth_persona.json |
| `api/prompts/nth_persona.py` | Merge-preserve prompt template for NTH persona updates |
| `data/nth_persona_backups/` | Auto-created timestamped backups of nth_persona.json (last 10 kept) |

---

## Execution Stages

| Stage | Description | Status |
|-------|-------------|--------|
| S1.1 | Environment + repo scaffold | `[x] Complete` |
| S1.2 | Data schemas + PI registry | `[x] Complete` |
| S1.3 | Database layer (SQLModel) | `[x] Complete` |
| S1.4 | RSS ingestion engine | `[x] Complete` |
| S1.5 | Persona builder (Ollama) | `[x] Complete` |
| S1.6 | Opportunity analyzer (GPT-4o) | `[x] Complete` |
| S1.7 | Newsletter generator | `[x] Complete` |
| S1.8 | Scheduler (cron jobs) | `[x] Complete` |
| S1.9 | FastAPI backend + REST API | `[x] Complete` |
| S1.10 | PI Digital Twin web dashboard | `[x] Complete` |
| S1.11 | Docker + deployment config | `[x] Complete` |
| S1.12 | NTH website scraper (crawl4ai) | `[x] Complete` — `scripts/test_nth_scraper.py` |
| S1.13 | Parity check + smoke tests | `[x] Complete` |
| S1.14 | NTH persona auto-update (cron scraper) | `[x] Complete` |
| S1.15 | Publication hyperlinks in PI digital twin UI | `[x] Complete` |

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
- **NTH scraper:** crawl4ai deep-crawl of neurotechhub.wustl.edu + hublink.cloud; diff against existing `nth_persona.json` to append only new info.
- **Publication URLs:** PubMed RSS entries include `<link>` elements with direct article URLs — extract at ingestion time into `source_url` field.
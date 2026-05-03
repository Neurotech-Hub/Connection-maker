# Connection Maker — Local → Render Deployment Plan
## Prompt-Ready Engineering Blueprint for Execution

---

### Changelog

| Date | Notes |
|------|-------|
| 2026-05-02 | Initial plan created — 9 phases, all prompt templates, Docker + Render deployment |
| 2026-05-02 23:28 CST | **Amendments:** (1) NTH persona auto-update via crawl4ai scraper on every cron cycle — diffs new content against existing `nth_persona.json`. (2) Publication hyperlinks — `source_url` field in `pi_content_chunks` stores PubMed article URLs, surfaced as clickable links in digital twin UI. See AGENTS.md D17–D19 and stages S1.14–S1.15. |

---

## Overview

This document is a complete, prompt-ready engineering blueprint for building the Connection Maker system locally with Docker Compose, then deploying identically to Render. Every section is structured as a self-contained prompt block you can hand directly to an AI coding agent (Cursor, Claude Code, Copilot, etc.) for execution.

The core design principle: **write it once locally in Docker, ship it unchanged to Render.** Environment variables are the only thing that changes between local and production.

---

## Repository Structure

```
connection-maker/
├── docker-compose.yml          ← Local dev: all services
├── docker-compose.prod.yml     ← Render override (no Ollama sidecar)
├── .env.example                ← Template — commit this
├── .env                        ← Secrets — NEVER commit
├── render.yaml                 ← Render Infrastructure-as-Code
│
├── api/                        ← FastAPI backend + MCP agent core
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── scheduler.py
│   ├── agents/
│   │   ├── ingestion.py
│   │   ├── persona_builder.py
│   │   ├── relevancy.py
│   │   └── newsletter.py
│   ├── mcp_server.py
│   └── db/
│       ├── models.py
│       └── database.py
│
├── web/                        ← Next.js dashboard
│   ├── Dockerfile
│   ├── package.json
│   └── src/
│
├── scraper/                    ← NTH website scraper (crawl4ai)
│   ├── Dockerfile
│   ├── scrape_nth.py
│   └── requirements.txt
│
└── data/
    ├── pi_pubmed_rss.json      ← PI RSS feed + source registry (multi-source ready)
    └── nth_persona.json        ← NTH identity card (auto-generated + manually edited)
```

---

## Phase 0 — Prerequisites Prompt

> **PROMPT FOR AGENT — Environment Setup**
>
> Set up the local development environment for the Connection Maker project. Do the following:
>
> 1. Verify Docker Desktop is installed and running. If not, print installation instructions for macOS (Apple Silicon) and Windows WSL2.
> 2. Verify Python 3.11+ is available. Create a virtualenv at `./venv` using `python3 -m venv venv`.
> 3. Verify Node.js 20+ is available for the Next.js frontend.
> 4. Install Ollama natively: download from `https://ollama.com/download` for the host OS. After install, run `ollama pull llama3.1:8b` to download the 8B model — best balance of speed and reasoning quality for persona building. Alternatively `ollama pull llama3.2:8b` if available.
> 5. Create the full directory structure shown in the Repository Structure section above.
> 6. Copy `.env.example` to `.env` and confirm all required variables are present.
> 7. Print a checklist confirming each step passed.

---

## Phase 1 — Core Data Schema Prompt

> **PROMPT FOR AGENT — Input Data Schemas**
>
> Create the following two JSON schema files in the `data/` directory.
>
> ---
>
> ### File: `data/pi_pubmed_rss.json`
>
> This is the master PI source registry. The schema is designed to be **multi-source ready** — today it uses PubMed RSS as the primary content feed, but future versions will support crawling PI lab websites, Google Scholar, ORCID, and institutional profile pages. Each PI entry describes *what sources to pull from*, not just an RSS URL.
>
> **Current schema (v1 — RSS primary):**
> ```json
> [
>   {
>     "pi_id": "kepecs_a_washu",
>     "name": "Adam Kepecs",
>     "institution": "Washington University in St. Louis",
>     "department": "Neuroscience",
>     "enabled": true,
>     "sources": {
>       "pubmed_rss": {
>         "enabled": true,
>         "author_query": "Kepecs A[au]",
>         "filters": "AND Washington University[ad]",
>         "items_displayed": 100,
>         "rss_url": "https://pubmed.ncbi.nlm.nih.gov/rss/search/1nCmaYatDJZRUy0gaAjsje1GLGqndpeKBmBpLgz2j-TLtLnglN/?limit=100&utm_campaign=pubmed-2&fc=20260502181207",
>         "last_etag": null,
>         "last_scanned": null
>       },
>       "lab_website": {
>         "enabled": false,
>         "url": null,
>         "last_crawled": null
>       },
>       "google_scholar": {
>         "enabled": false,
>         "profile_id": null
>       },
>       "orcid": {
>         "enabled": false,
>         "orcid_id": null
>       }
>     },
>     "tags": [],
>     "notes": ""
>   }
> ]
> ```
>
> **Design notes for future upgrade:**
> - The `sources` object is the extension point. To add a PI's lab website as a content source, set `lab_website.enabled = true` and provide the URL. The ingestion agent checks each enabled source independently.
> - Crawled website content and papers should both be stored in a unified `pi_content_chunks` table (see Phase 2) so the LLM persona builder always reads from the same interface regardless of source.
> - When `lab_website` is enabled, use crawl4ai to spider the lab site and store chunked text in `pi_content_chunks` with `source_type = "lab_website"`.
> - The `pi_id` slug is the stable identifier across all tables and the persona store.
>
> Create 3 example entries: Adam Kepecs (use the real RSS URL above), and 2 additional realistic WashU neuroscience PIs with placeholder RSS URLs following PubMed's RSS format.
>
> ---
>
> ### File: `data/nth_persona.json`
>
> Single object representing Neurotech Hub's identity card:
> - `name`: "Neurotech Hub at Washington University in St. Louis"
> - `website`: "https://neurotechhub.wustl.edu"
> - `services`: array of objects, each with `name`, `description`, `keywords[]`
> - `collaboration_models`: array of strings (membership, hourly, grant collaboration, etc.)
> - `target_domains`: array (neuroscience, biomedical engineering, neural interfaces, etc.)
> - `products`: array including Hublink.cloud and Hublink Hypervisor with descriptions
> - `strengths`: array of key differentiators
>
> Pre-populate with known NTH services: flexible PCB fabrication, SMD assembly, biocompatible 3D printing (≥25µm resolution), laser cutting, Hublink IoT cloud platform, custom electronics prototyping.
>
> Validate both files parse as valid JSON and print their structure summary.

---

## Phase 2 — Database Layer Prompt

> **PROMPT FOR AGENT — SQLite → PostgreSQL Database Models**
>
> In `api/db/`, create database models using SQLModel (which supports both SQLite locally and PostgreSQL on Render via the same code). The `DATABASE_URL` env var switches between them automatically.
>
> Create the following tables:
>
> **Table: `pi_personas`**
> - `id` (UUID primary key)
> - `pi_id` (string, unique, references pi_pubmed_rss.json slug)
> - `name`, `institution`, `department` (strings)
> - `research_focus` (JSON array)
> - `methods` (JSON array)
> - `keywords` (JSON array, up to 20)
> - `funding_signals` (JSON array)
> - `collab_openness_score` (float, 0–10)
> - `paper_count_last_90d` (int)
> - `raw_papers_snapshot` (JSON, last 25 papers from RSS)
> - `created_at`, `updated_at` (datetime)
> - `sources_last_scanned` (JSON, map of source_type → last_scanned datetime — future-proofs multi-source)
>
> **Table: `pi_content_chunks`** *(multi-source ready — unified content store)*
> - `id` (UUID primary key)
> - `pi_id` (string, FK to pi_personas)
> - `source_type` (enum: `pubmed_rss`, `lab_website`, `google_scholar`, `orcid`)
> - `source_url` (string)
> - `content_type` (enum: `paper_abstract`, `webpage`, `profile_bio`)
> - `title` (string)
> - `body` (text, full content chunk)
> - `metadata` (JSON — DOI, authors, pubdate, etc.)
> - `crawled_at` (datetime)
> - `content_hash` (string, SHA256 for deduplication)
>
> **Table: `match_scores`**
> - `id` (UUID primary key)
> - `pi_id` (string, FK to pi_personas)
> - `match_score` (int, 0–100)
> - `top_services` (JSON array)
> - `rationale` (text)
> - `email_draft` (text)
> - `scored_at` (datetime)
> - `model_used` (string, e.g. "gpt-4o")
> - `is_current` (bool, only one current per pi_id)
>
> **Table: `cron_run_log`**
> - `id` (UUID primary key)
> - `job_name` (string)
> - `started_at`, `finished_at` (datetime)
> - `status` (enum: running, success, failed)
> - `pis_processed` (int)
> - `new_papers_found` (int)
> - `error_message` (text, nullable)
>
> **Table: `newsletters`**
> - `id` (UUID primary key)
> - `week_of` (date)
> - `html_content` (text)
> - `top_matches` (JSON array)
> - `sent_at` (datetime, nullable)
> - `generated_at` (datetime)
>
> In `api/db/database.py`, create an `init_db()` function that creates all tables on startup. Use `DATABASE_URL` environment variable. Default to `sqlite:///./connection_maker.db` for local dev.

---

## Phase 3 — MCP Agent Tools Prompt

> **PROMPT FOR AGENT — MCP Server with 4 Agent Tools**
>
> In `api/mcp_server.py`, implement a FastMCP server with the following four typed tools. Use `httpx` for async HTTP, `feedparser` for RSS parsing, and `ollama` Python SDK for local LLM calls.
>
> **Tool 1: `fetch_pi_rss`**
> ```
> Input: pi_entry (dict from pi_pubmed_rss.json), since_date (str | None)
> Output: dict with keys:
>   - papers: list of {title, abstract, authors, doi, pubdate, pmid}
>   - new_count: int (papers newer than since_date)
>   - etag: str | None
>   - last_pubdate: str | None
> Logic:
>   - Read rss_url from pi_entry["sources"]["pubmed_rss"]["rss_url"]
>   - Use httpx with If-None-Match header if last_etag is known
>   - Parse with feedparser
>   - Filter entries by since_date if provided
>   - Return structured paper list, max items_displayed (default 100) entries
>   - Handle HTTP 304 (not modified) gracefully — return empty papers list
>   - Write each paper as a pi_content_chunks row with source_type="pubmed_rss"
>   - Use SHA256 of PMID as content_hash for deduplication
> ```
>
> **Tool 2: `build_pi_persona`**
>
> > **NOTE — Current implementation:** The primary content source for persona building is `pi_pubmed_rss.json` RSS feed data. Persona is constructed from paper titles, abstracts, and metadata fetched from the PubMed RSS URL. All content is stored in `pi_content_chunks` before persona building begins.
> >
> > **Future upgrade path:** When `lab_website`, `google_scholar`, or `orcid` sources are enabled in `pi_pubmed_rss.json`, the persona builder will read from ALL enabled `pi_content_chunks` rows for that PI, regardless of `source_type`. The LLM prompt will be enriched with website bio, publications list, and profile data alongside RSS papers. No structural code change needed — just enable the source and populate the chunks table.
>
> ```
> Input: pi_id (str), pi_name (str), institution (str)
>        (reads content from pi_content_chunks table — not passed directly)
> Output: dict matching pi_personas table schema
> Logic:
>   - Query pi_content_chunks WHERE pi_id = ? ORDER BY crawled_at DESC LIMIT 50
>   - Currently this will return pubmed_rss paper abstracts only
>   - Format chunks into prompt (title + abstract truncated to 250 chars each)
>   - Call Ollama at OLLAMA_BASE_URL (default: http://localhost:11434)
>   - Model: env var OLLAMA_MODEL (default: llama3.1:8b) — 8B chosen for best
>     speed/quality tradeoff for structured JSON extraction
>   - Use the Persona Builder prompt template (see Prompt Templates section)
>   - Parse JSON response, validate required fields
>   - Fallback: if Ollama unavailable, use OpenAI gpt-4o-mini as backup
>   - Upsert result to pi_personas table via SQLModel session
> ```
>
> **Tool 3: `score_relevancy`**
> ```
> Input: pi_id (str), pi_persona (dict), nth_persona (dict)
> Output: dict with match_score (int), top_services (list), rationale (str), email_draft (str)
> Logic:
>   - ALWAYS use OpenAI GPT-4o (model: gpt-4o, not mini — quality matters here)
>   - Load API key from OPENAI_API_KEY env var
>   - Use the Relevancy Judge prompt template (see Prompt Templates section)
>   - Set response_format={"type": "json_object"} for guaranteed JSON output
>   - Validate match_score is 0–100 integer
>   - Write result to match_scores table, set is_current=True, set previous is_current=False
>   - Log token usage to cron_run_log
> ```
>
> **Tool 4: `generate_newsletter`**
> ```
> Input: week_of (str), top_matches (list[dict]), new_papers_summary (list[dict])
> Output: str (HTML email content)
> Logic:
>   - Use GPT-4o for writing quality
>   - System prompt: NTH branding, professional neuroscience tone
>   - Include: week header, top 5 match cards (PI name, score, recommended service,
>     one-line rationale), new papers section, call-to-action
>   - Output valid HTML email (inline styles, max-width 600px, mobile-friendly)
>   - Save to newsletters table
>   - If RESEND_API_KEY env var set, send via Resend API to NEWSLETTER_RECIPIENTS
>     env var (comma-separated emails)
> ```
>
> Expose all tools via FastMCP and also mount the FastMCP server into the FastAPI app at `/mcp`.

---

## Phase 4 — FastAPI Backend Prompt

> **PROMPT FOR AGENT — FastAPI Application with REST Endpoints**
>
> In `api/main.py`, build a FastAPI application with the following routes. All endpoints read from the SQLModel database. Authentication: use a simple `X-API-Key` header check against `API_SECRET_KEY` env var for all POST/trigger endpoints.
>
> **GET /api/personas** — List all PI personas, sorted by updated_at desc. Support query params: `search` (keyword filter on name/keywords), `min_score` (filter by current match score), `limit` (default 50), `offset`.
>
> **GET /api/personas/{pi_id}** — Full PI persona detail including match score history.
>
> **GET /api/matches** — All current match scores, sorted by match_score desc. Include PI name and top_services.
>
> **GET /api/matches/{pi_id}** — Match detail for one PI: score, rationale, email_draft, scoring history.
>
> **GET /api/newsletters** — List all newsletters (id, week_of, generated_at, sent_at). No HTML body.
>
> **GET /api/newsletters/{id}** — Full newsletter HTML for one entry.
>
> **POST /api/run/delta-scan** — Trigger the daily RSS delta scan job manually. Returns job_id.
>
> **POST /api/run/relevancy** — Trigger weekly relevancy scoring manually. Returns job_id.
>
> **POST /api/run/newsletter** — Trigger newsletter generation manually. Returns job_id.
>
> **GET /api/jobs/{job_id}** — Poll job status from cron_run_log.
>
> **GET /api/health** — Returns `{"status": "ok", "ollama": bool, "db": bool}`. Check Ollama availability at OLLAMA_BASE_URL/api/tags.
>
> Mount the MCP server from mcp_server.py. Enable CORS for the Next.js frontend URL (FRONTEND_URL env var). Add request logging middleware.

---

## Phase 5 — Scheduler Prompt

> **PROMPT FOR AGENT — APScheduler Cron Jobs**
>
> In `api/scheduler.py`, implement APScheduler with AsyncIOScheduler. Wire up three jobs:
>
> **Job 1: `daily_delta_scan`** — Cron: `0 6 * * *` (6am daily)
> ```
> Steps:
> 1. Load all entries from pi_pubmed_rss.json (only where enabled=true)
> 2. For each PI, call fetch_pi_rss() MCP tool with last_scanned date from
>    pi_content_chunks (most recent crawled_at for that pi_id + source_type)
> 3. If new_count > 0: call build_pi_persona() to rebuild persona from chunks
> 4. Update sources_last_scanned in pi_personas table
> 5. Flag PIs with keyword change >30% for priority re-scoring
> 6. Write summary to cron_run_log
> ```
>
> **Job 2: `weekly_relevancy_score`** — Cron: `0 7 * * 1` (Monday 7am)
> ```
> Steps:
> 1. Load all PI personas updated since last weekly run OR flagged for priority
> 2. Load nth_persona.json
> 3. For each PI: call score_relevancy() MCP tool
> 4. Collect top 10 matches by score for newsletter
> 5. Write to match_scores table
> 6. Write summary to cron_run_log
> ```
>
> **Job 3: `weekly_newsletter`** — Cron: `0 8 * * 1` (Monday 8am)
> ```
> Steps:
> 1. Load top 5 match scores from this week's scoring run
> 2. Load new papers summary from delta scan logs
> 3. Call generate_newsletter() MCP tool
> 4. Save to newsletters table
> 5. If RESEND_API_KEY set: send email
> 6. Write to cron_run_log
> ```
>
> Start the scheduler in a FastAPI lifespan event (not startup). Ensure graceful shutdown on SIGTERM. Add a `RUN_SCHEDULER` env var (default True) to disable scheduler in worker-only mode for testing.

---

## Phase 6 — Docker Configuration Prompt

> **PROMPT FOR AGENT — Docker Compose for Local Development**
>
> Create `docker-compose.yml` for local development with these services:
>
> **Service: `api`**
> - Build from `./api/Dockerfile`
> - Port: 8000:8000
> - Volumes: `./api:/app` (hot reload), `./data:/data`
> - Environment: load from `.env` file
> - `OLLAMA_BASE_URL=http://host.docker.internal:11434` (connects to native Ollama on host Mac/Windows)
> - `DATABASE_URL=sqlite:////data/connection_maker.db`
> - Depends on: none (Ollama runs natively, not in Docker for local dev)
> - Command: `uvicorn main:app --reload --host 0.0.0.0 --port 8000`
>
> **Service: `web`**
> - Build from `./web/Dockerfile`
> - Port: 3000:3000
> - Environment: `NEXT_PUBLIC_API_URL=http://localhost:8000`
> - Volumes: `./web:/app`, `/app/node_modules`, `/app/.next`
> - Command: `npm run dev`
>
> **`api/Dockerfile`** requirements:
> - Base: `python:3.11-slim`
> - Install: `feedparser`, `httpx`, `fastapi`, `uvicorn`, `sqlmodel`, `openai`,
>   `ollama`, `apscheduler`, `mcp[fastmcp]`, `resend`, `crawl4ai`
> - WORKDIR `/app`
> - No root user in production: add `appuser`
>
> **`.env.example`** must include:
> ```
> # LLM
> OLLAMA_BASE_URL=http://localhost:11434
> OLLAMA_MODEL=llama3.1:8b
> OPENAI_API_KEY=sk-...
>
> # Database
> DATABASE_URL=sqlite:///./connection_maker.db
>
> # App
> API_SECRET_KEY=change-me-in-production
> FRONTEND_URL=http://localhost:3000
>
> # Email (optional)
> RESEND_API_KEY=
> NEWSLETTER_RECIPIENTS=your@email.com
>
> # Render (leave blank locally)
> PORT=8000
> ```

---

## Phase 7 — Render Deployment Prompt

> **PROMPT FOR AGENT — Render Infrastructure-as-Code**
>
> Create `render.yaml` defining all Render services as Infrastructure-as-Code. This file lets `render blueprint sync` deploy the entire stack from one command.
>
> ```yaml
> # render.yaml
> services:
>   - type: web
>     name: connection-maker-api
>     runtime: docker
>     dockerfilePath: ./api/Dockerfile
>     dockerContext: ./api
>     plan: starter          # $7/mo — always-on, no cold starts
>     healthCheckPath: /api/health
>     envVars:
>       - key: DATABASE_URL
>         fromDatabase:
>           name: connection-maker-db
>           property: connectionString
>       - key: OLLAMA_BASE_URL
>         value: https://YOUR-OLLAMA-SERVICE.onrender.com   # fill after Ollama deploy
>       - key: OLLAMA_MODEL
>         value: llama3.1:8b
>       - key: OPENAI_API_KEY
>         sync: false        # set manually in Render dashboard — never in code
>       - key: API_SECRET_KEY
>         generateValue: true
>       - key: RESEND_API_KEY
>         sync: false
>       - key: NEWSLETTER_RECIPIENTS
>         sync: false
>
>   - type: web
>     name: connection-maker-web
>     runtime: node
>     buildCommand: cd web && npm install && npm run build
>     startCommand: cd web && npm start
>     plan: free
>     envVars:
>       - key: NEXT_PUBLIC_API_URL
>         fromService:
>           name: connection-maker-api
>           type: web
>           property: host
>
>   - type: web
>     name: connection-maker-ollama
>     runtime: docker
>     image: ollama/ollama:latest
>     plan: standard         # $25/mo — needs RAM for 8B LLM inference
>     disk:
>       name: ollama-models
>       mountPath: /root/.ollama
>       sizeGB: 10           # llama3.1:8b is ~4.7GB — 10GB gives room for 2 models
>     envVars:
>       - key: OLLAMA_HOST
>         value: 0.0.0.0
>
> databases:
>   - name: connection-maker-db
>     plan: free             # 1GB PostgreSQL, no expiry
>     databaseName: connection_maker
>     user: cm_user
> ```
>
> Also create a `render-deploy.sh` script that:
> 1. Checks `render` CLI is installed (install instructions if not)
> 2. Runs `render blueprint sync --yes`
> 3. Prints the live URLs for api, web, and ollama services
> 4. Prints reminder to set OPENAI_API_KEY and RESEND_API_KEY manually in Render dashboard

---

## Phase 8 — NTH Website Scraper Prompt (crawl4ai)

> **PROMPT FOR AGENT — NTH Full-Site Scraper using crawl4ai**
>
> In `scraper/scrape_nth.py`, build a comprehensive deep-crawl scraper for `https://neurotechhub.wustl.edu` and `https://hublink.cloud` using **crawl4ai** (not BeautifulSoup). The goal is to capture all content pages and subpages across both sites to build a complete, accurate `nth_persona.json`.
>
> **crawl4ai setup:**
> ```python
> from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
> from crawl4ai.deep_crawling import BFSDeepGraphCrawler
> ```
>
> **Crawl configuration:**
> - Use `BFSDeepGraphCrawler` (breadth-first) for both sites to capture all linked subpages
> - `max_depth=4` — captures home → section → subpage → detail levels
> - `max_pages=200` — cap to avoid infinite crawl of blog/news archives
> - `same_domain_only=True` — stay within each domain
> - Excluded URL patterns: `/wp-admin`, `/login`, `/cart`, `/checkout`, `?s=`, `#`
> - `CacheMode.ENABLED` — cache pages locally so re-runs are fast during dev
> - For each crawled page, extract: `result.markdown` (crawl4ai's clean markdown output — preferred over raw HTML) and `result.metadata` (title, description, url)
>
> **Two-pass crawl:**
> - Pass 1: crawl `https://neurotechhub.wustl.edu` — captures services, equipment, store, about, team, and all subpages
> - Pass 2: crawl `https://hublink.cloud` — captures Hublink product pages, documentation, pricing
>
> **After crawling:**
> - Concatenate all page markdown content, deduplicated by URL
> - Chunk content into sections of ~2000 tokens each
> - Call GPT-4o with all chunks and prompt:
>   ```
>   You have the complete scraped content from the Neurotech Hub website
>   (neurotechhub.wustl.edu) and Hublink.cloud. Extract a comprehensive
>   structured nth_persona.json following this schema: [schema].
>   Be thorough — include all services, equipment, pricing tiers if mentioned,
>   team capabilities, and Hublink product features.
>   ```
> - Write output to `data/nth_persona.json`
> - Also write raw crawl output to `data/nth_raw_crawl.json` for reference
> - Print: pages crawled per domain, total content size, and a summary of what was found
>
> **CLI flags:**
> - `--dry-run`: print crawled page list and content sizes without calling GPT-4o
> - `--domain`: crawl only one domain (`nth` or `hublink`) — useful for partial refresh
> - `--no-cache`: force fresh crawl ignoring cache
>
> Install dependencies in `scraper/requirements.txt`:
> ```
> crawl4ai>=0.4.0
> openai
> httpx
> ```
>
> Run this scraper once to initialize `nth_persona.json`. Review and edit the output manually before committing it as your ground-truth NTH identity card. Re-run with `--domain nth` whenever NTH updates their website.

---

## Phase 9 — Local → Render Migration Checklist Prompt

> **PROMPT FOR AGENT — Environment Parity Validation**
>
> Create a script `scripts/check_parity.py` that validates local and production environments are equivalent. The script must:
>
> 1. **Database check**: Confirm `DATABASE_URL` is set. If SQLite, warn that Render will use PostgreSQL — run `alembic check` or equivalent to confirm schema migrations exist.
> 2. **Ollama check**: Ping `OLLAMA_BASE_URL/api/tags`. Print available models. Warn if `OLLAMA_MODEL` is not in the list.
> 3. **OpenAI check**: Make a minimal GPT-4o-mini call (`max_tokens=5`). Confirm API key works and model is accessible.
> 4. **RSS feed check**: Pick the first enabled entry from `pi_pubmed_rss.json` and fetch its `sources.pubmed_rss.rss_url`. Confirm at least 1 paper is returned.
> 5. **Persona build test**: Run `build_pi_persona` on the first PI's RSS content. Print the resulting persona JSON. Confirm all required fields are present.
> 6. **Relevancy test**: Run `score_relevancy` on the test persona vs `nth_persona.json`. Print the match score and top services. This is a live GPT-4o call — confirm the output is sensible.
> 7. **Database write test**: Write a test persona to DB, read it back, delete it. Confirm round-trip works.
> 8. Print a pass/fail summary. Exit code 1 if any check fails.
>
> This script runs identically locally and on Render. Use it as a pre-deploy smoke test.

---

## Prompt Templates Reference

### Persona Builder (Ollama 8B — llama3.1:8b)

> **NOTE ON CONTENT SOURCE:** The current implementation feeds PubMed RSS abstracts as the primary input. All content — regardless of source type — is first stored in the `pi_content_chunks` table. The persona builder always reads from `pi_content_chunks` for a given `pi_id`. This means when future sources (lab website via crawl4ai, Google Scholar, ORCID) are enabled, the same prompt receives richer, multi-source content automatically with no code change to the template itself.

```
SYSTEM:
You are a scientific research intelligence analyst specializing in neuroscience.
Given a set of content chunks about a principal investigator (PI) — currently
sourced from their PubMed publication feed — extract a precise structured persona.
Be specific. Avoid generic phrases. Focus on what is unique to this PI's work.
Respond with valid JSON only. No explanation text.

USER:
PI Name: {{pi_name}}
Institution: {{institution}}
Department: {{department}}
Content chunks (from {{source_types}} — {{n}} items):
{{content_chunks_json}}

Return this exact JSON structure:
{
  "research_focus": ["topic 1", "topic 2", "topic 3"],
  "methods": ["method 1", "method 2", ...],
  "keywords": ["kw1", "kw2", ... up to 20],
  "current_projects": ["inferred project 1", ...],
  "funding_signals": ["NIH R01", "NSF", ...],
  "collab_openness_score": 0-10,
  "notes": "1-2 sentence summary of what makes this PI distinctive"
}
```

### Relevancy Judge (GPT-4o)

```
SYSTEM:
You are the strategic partnerships analyst for the Neurotech Hub (NTH) at
Washington University in St. Louis. Your job is to evaluate whether a PI's
research represents a genuine collaboration opportunity for NTH.

NTH provides: custom flexible PCB fabrication, SMD assembly, biocompatible
3D printing (≥25µm), laser cutting, Hublink IoT cloud platform for sensor
data management, and full-stack custom electronics prototyping for neuroscience labs.

Ideal PI collaboration indicators:
- Building custom implantable or wearable neural recording devices
- Needing rapid prototyping of bioelectronics
- Running chronic in-vivo experiments requiring custom hardware
- Interested in IoT/cloud data pipelines for neural data (Hublink)
- Have active grant funding (NIH R01, DARPA, NSF, DOD)
- Located at WashU or nearby St. Louis institutions (highest priority)

Be critical and honest. A match_score above 70 means NTH should proactively
reach out. Below 40 means low priority. Respond with valid JSON only.

USER:
PI Persona:
{{pi_persona_json}}

NTH Capabilities:
{{nth_persona_json}}

Return this exact JSON:
{
  "match_score": 0-100,
  "top_services": ["service 1", "service 2"],
  "rationale": "2-3 sentences explaining why this PI is or isn't a good match",
  "email_draft": "Subject: [subject line]\n\nDear Dr. [Name],\n\n[3-paragraph email body tailored to their specific research]",
  "priority": "high|medium|low",
  "next_action": "one specific recommended action for NTH"
}
```

---

## Local Development Quick-Start

```bash
# 1. Clone and setup
git clone <your-repo>
cd connection-maker
cp .env.example .env
# Edit .env — add OPENAI_API_KEY

# 2. Pull Ollama model (runs natively, not in Docker)
ollama pull llama3.1:8b

# 3. Initialize NTH persona (one-time — crawls both sites)
cd scraper && pip install -r requirements.txt
python scrape_nth.py
# Review and edit data/nth_persona.json manually

# 4. Start all services
docker compose up --build

# 5. Validate everything works end-to-end
python scripts/check_parity.py

# 6. API is live at http://localhost:8000
#    Dashboard at http://localhost:3000
#    API docs at http://localhost:8000/docs
```

## Render Deployment Quick-Start

```bash
# 1. Install Render CLI
brew install render  # macOS

# 2. Login
render login

# 3. Deploy all services from render.yaml
render blueprint sync --yes

# 4. Set secrets in Render dashboard (never in code):
#    OPENAI_API_KEY, RESEND_API_KEY, NEWSLETTER_RECIPIENTS

# 5. Pull Ollama model on the Render Ollama service (one-time):
render ssh connection-maker-ollama
ollama pull llama3.1:8b

# 6. Run smoke test against production
OLLAMA_BASE_URL=https://connection-maker-ollama.onrender.com \
DATABASE_URL=<render-postgres-url> \
python scripts/check_parity.py
```

---

## Cost Estimate (Render)

| Service | Plan | Monthly Cost |
|---|---|---|
| FastAPI + Scheduler (API) | Starter | $7 |
| Ollama (8B LLM worker) | Standard (2GB RAM) | $25 |
| PostgreSQL | Free (1GB) | $0 |
| Next.js Dashboard | Free | $0 |
| **Total Infrastructure** | | **~$32/mo** |
| GPT-4o API (weekly, ~50 PIs) | Pay-per-use | ~$3–8/mo |
| **Total All-In** | | **~$35–40/mo** |

To reduce cost to ~$7/mo: skip Ollama, use `gpt-4o-mini` for persona building (set `OLLAMA_BASE_URL` to empty, fallback triggers automatically in `build_pi_persona`).

---

## Key Design Decisions

**Why crawl4ai instead of BeautifulSoup for NTH scraper?**
crawl4ai uses a headless browser (Playwright) and returns clean `result.markdown` output — it handles JavaScript-rendered pages, navigates pagination, and follows links automatically via `BFSDeepGraphCrawler`. BeautifulSoup only parses static HTML and requires manual link following. Since NTH and Hublink may have dynamic content, crawl4ai is significantly more reliable and captures subpages in a single call.

**Why llama3.1:8b instead of a smaller model?**
The 8B model provides substantially better structured JSON output reliability compared to 1B–3B models. Persona building requires consistent JSON schema adherence across 50+ PIs — a 3B model produces more formatting errors and hallucinated fields. The 8B fits in 8GB RAM (standard on most workstations) and runs at ~20–30 tokens/sec on Apple Silicon M2+. On Render's Standard plan (2GB RAM), it runs in CPU mode at ~5–8 tokens/sec — slower but functional for background batch jobs.

**Why Docker for local dev instead of native Python?**
Render runs Docker containers. Using Docker Compose locally means zero surprise between `it works on my machine` and production. The only variable is `DATABASE_URL` (SQLite vs PostgreSQL) and `OLLAMA_BASE_URL` (localhost vs Render URL).

**Why is Ollama native (not Docker) in local dev?**
Ollama's Docker image requires NVIDIA GPU passthrough configuration that varies by OS. On Apple Silicon Macs and Windows, running Ollama natively gives full Metal/CUDA acceleration. The API is identical either way — `http://localhost:11434` or `http://host.docker.internal:11434`.

**Why `pi_content_chunks` as a unified content store?**
All content — whether from RSS, a lab website crawl, or Google Scholar — lands in the same table with a `source_type` tag. The persona builder always queries this table. This means adding a new source (e.g., enabling `lab_website` in `pi_pubmed_rss.json`) automatically enriches the persona without changing the LLM pipeline. The `content_hash` field prevents duplicate chunks if the same paper appears in multiple sources.

**Why APScheduler inside FastAPI instead of separate cron container?**
For a single-team tool, in-process scheduling is simpler to deploy and debug. On Render, one service = one bill line. If the job load grows, split into a dedicated Celery worker later.

**Why SQLite locally → PostgreSQL on Render?**
SQLModel's ORM handles both without code changes. The `DATABASE_URL` env var is the only switch. This avoids running Postgres locally (Docker overhead) while keeping production on a durable managed DB.

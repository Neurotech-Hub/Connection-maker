# Connection Maker - Neurotech Hub

The Connection Maker is a platform designed for the Neurotech Hub at WashU to automatically ingest, analyze, and map the research output of Principal Investigators (PIs), creating detailed digital twin personas. It aims to match researchers with potential collaborators, relevant grants, and generate automated insights for the hub.

## Project Status & Roadmap

**Step 1 Completed: PI Persona Engine**
 This phase focuses on creating "Digital Twins" (personas) for PIs by ingesting their PubMed RSS feeds and processing the chunked content using a local LLM (Ollama). 

**Upcoming Steps:**
* **Matchmaker:** An intelligent matching system to connect PIs based on their digital twin personas, fostering intra-hub collaborations and synergy.
* **Grant Opportunity Scanner:** Automated scanning of grant databases and funding opportunities, scored against PI personas for relevancy (powered by GPT-4o).
* **Newsletter Generator:** Automated summarization of new PI publications, recent achievements, and grant opportunities into a concise weekly newsletter.

## Tech Stack

The project relies on a modern, AI-integrated stack tailored for both local development and scalable cloud deployment:

* **Backend Framework:** Python 3.11+ via FastAPI (for the REST API) and APScheduler (for background cron jobs).
* **Frontend Framework:** Next.js (React 19) and Tailwind CSS.
* **Database:** SQLModel (SQLite for local development, PostgreSQL for Render production).
* **AI & LLMs:**
  * **Ollama (llama3.1:8b):** Used for structured JSON extraction and incremental persona building.
  * **OpenAI (GPT-4o):** Used for high-quality, strategic tasks like relevancy scoring and newsletter writing.
* **Web Scraping:** `crawl4ai` for ingesting institutional data and building the overarching Neurotech Hub persona.

## File Index

The repository is structured to clearly separate API concerns, data storage, frontend interfaces, background tasks, and agent prompts.

### Core Architecture & Configuration
* `AGENTS.md` - Shared agent context, decisions log, and current phase tracking (crucial for AI agent handoffs).
* `.cursor/rules/baserules.mdc` - Global AI agent rules, coding style, and architecture conventions.
* `Brain-Storming/Step_1_pubmed-rss-render-ollama-plan.md` - Full execution-ready plan for the initial phase.

### Backend (`api/`)
* `api/main.py` - FastAPI application entry point and REST API routes.
* `api/db/models.py` - SQLModel table definitions (using `pi_id` slug as the stable primary/foreign key).
* `api/scheduler.py` - APScheduler cron jobs for daily RSS scans, weekly relevancy scoring, and newsletter generation.
* `api/agents/` - Implementations of various agent tools:
  * `ingestion.py` - RSS ingestion engine.
  * `newsletter.py` - AI newsletter generator tool.
  * `nth_scraper.py` - Web crawler (crawl4ai) for keeping the NTH persona updated.
* `api/prompts/` - Versioned, f-string based Python modules for all LLM prompt templates (e.g., `nth_persona.py`).

### Data Storage & Config (`data/`)
* `data/pi_pubmed_rss.json` - Active PI registry at runtime (copied and enriched from the source of truth).
* `data/nth_persona.json` - NTH identity card used as the baseline for relevancy matching.
* `data/nth_persona_backups/` - Auto-created timestamped backups of the NTH persona.

### Frontend (`web/`)
* `web/app/pi/[pi_id]/page.tsx` - Next.js UI component representing the Digital Twin detail page (including clickable publication links).

### Scripts & Utilities (`scripts/`)
* `scripts/rss_generator/pi_pubmed_rss.json` - Source of truth registry containing the initial 35 PIs with their PubMed RSS URLs.
* `scripts/rss_generator/RSS_URL_Generator.py` - Selenium automation script used to generate PubMed RSS URLs.
* `scripts/check_parity.py` - Pre-deploy smoke test to verify database parity and test ingestion paths.

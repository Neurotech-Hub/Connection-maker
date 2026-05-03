# Connection Maker — Infrastructure Analysis

> An AI-powered departmental intelligence platform for the Department of Neuroscience.  
> *"Dr. Gaidica published something new — here's who should know, and why."*

---

## The Vision in Three Phases

```mermaid
graph LR
    subgraph Phase1["Phase 1 — Feed of Feeds"]
        A[PubMed RSS] --> D[Ingestion Engine]
        B[Lab Websites] --> D
        C[Hublink API] --> D
        D --> E[(Change DB)]
    end
    subgraph Phase2["Phase 2 — Web Interface"]
        E --> F[REST API]
        F --> G[News Dashboard]
        F --> H[Weekly Newsletter]
    end
    subgraph Phase3["Phase 3 — Connection Maker"]
        E --> I[Embeddings Store]
        I --> J[AI Reasoning]
        J --> K[Collaboration Suggestions]
        J --> L[Auto-drafted Abstracts]
    end
```

---

## Phase 1: Feed of Feeds (The Data Engine)

This is the backbone — a scheduled system that monitors sources, detects changes, and normalizes everything into a unified feed.

### Data Sources & How to Tap Them

| Source | Method | Rate Limits | Cost |
|:---|:---|:---|:---|
| **PubMed** (publications) | NCBI E-utilities API + RSS feeds | 10 req/sec with free API key | **$0** |
| **Lab Websites** (~30–50 pages) | HTML scraping via `cheerio` or Firecrawl, with diff detection. This is also how we detect **hiring changes** (new postdoc/tech postings, etc.) | Self-managed = no limits | **$0** (self-hosted) or ~$16/mo (Firecrawl) |
| **Hublink** | Direct API or webhook (you control this) | N/A | **$0** |
| **NIH Reporter** (grants/funding) | Public API | Generous limits | **$0** |

### How Change Detection Works

```
┌─────────────────────────────────────────────────────────┐
│                    Daily Cron Job                         │
│                                                           │
│  1. Fetch current snapshot of each monitored URL/feed     │
│  2. Hash content → compare to stored hash                 │
│  3. If changed:                                           │
│     a. Extract structured diff (new items, removed items) │
│     b. Run GPT-4o-mini to classify & summarize change     │
│     c. Store: { source, type, summary, raw, timestamp }   │
│  4. If unchanged: skip                                    │
│                                                           │
└─────────────────────────────────────────────────────────┘
```

> [!TIP]
> **Self-hosted change detection** is the move here. For ~30–50 monitored pages checked once/day, you don't need a paid service. A simple Node.js script with `fetch` + content hashing handles this trivially. [changedetection.io](https://github.com/dgtlmoon/changedetection.io) is also excellent open-source tooling if you want a UI for managing monitors.

### PubMed Strategy (Key Detail)

PubMed is the richest, most structured source. Two approaches work together:

1. **Author-based RSS feeds** — Create one per faculty member. PubMed lets you build RSS feeds from any search query (e.g., `Gaidica M[Author]`). Poll these daily.
2. **E-utilities `esearch` + `efetch`** — For programmatic access to abstracts, MeSH terms, author affiliations. This is what powers Phase 3's semantic matching.

A typical department of ~40 faculty produces maybe **5–15 new publications per week**. Each abstract is ~250 words (~350 tokens). The data volume here is *tiny*.

---

## Phase 2: Web Interface + Newsletter

### Architecture

```mermaid
graph TD
    subgraph Backend
        API[Next.js API Routes]
        DB[(Supabase Postgres)]
        CRON[Cron: Daily Scrape]
        EMAIL[Resend Email API]
    end
    subgraph Frontend
        DASH[News Dashboard]
        FILTER[Filter by Type]
        PROFILE[Faculty Profiles]
    end
    CRON --> DB
    API --> DB
    DASH --> API
    FILTER --> API
    PROFILE --> API
    API --> EMAIL
```

### Tech Stack Recommendation

| Layer | Technology | Why |
|:---|:---|:---|
| **Frontend** | Next.js (App Router) | SSR for SEO, API routes built-in, fast |
| **Database** | Supabase (Postgres) | Free tier is generous (500 MB), built-in auth, real-time subscriptions |
| **Hosting** | Vercel | Free tier covers this easily, native Next.js support |
| **Email** | Resend | Free tier: 3,000 emails/mo (weekly newsletter to ~50 people = 200/mo) |
| **Scheduling** | Vercel Cron Jobs | Free: 1x/day trigger (exactly what you need) |
| **Change Detection** | Custom Node.js + content hashing | No external dependency needed |

### The Weekly Newsletter Pipeline

```
Friday 6 AM → Cron triggers "compile newsletter" function
    ↓
Query DB for all changes since last newsletter
    ↓
Group by category: Publications | Hiring | Hublink | Other
    ↓
Send to GPT-4o-mini: "Write a concise, engaging newsletter from these items"
    ↓
Render HTML email template
    ↓
Send via Resend to subscriber list
    ↓
Archive to web dashboard
```

---

## Phase 3: The Connection Maker (AI Layer)

This is where it gets powerful. The AI doesn't just report — it *reasons* about relationships.

### How It Works

```mermaid
graph TD
    A[New Publication Detected] --> B[Extract: Abstract, Keywords, Methods, Authors]
    B --> C[Generate Embedding via text-embedding-3-small]
    C --> D[(Vector Store in Supabase pgvector)]
    D --> E[Similarity Search: Find related faculty profiles]
    E --> F[GPT-4o Reasoning Call]
    F --> G["Insight: Dr. X's new calcium imaging paper
    aligns with Dr. Y's grant on neural circuits.
    Dr. Z's genomics expertise could extend the
    approach to single-cell resolution."]
    G --> H[Surface in Dashboard + Newsletter]
```

### Faculty Profile Construction

Each faculty member gets an auto-built profile from their data trail:

```json
{
  "name": "Dr. Gaidica",
  "publications": ["embedding_id_1", "embedding_id_2", ...],
  "keywords": ["BLE", "wearable neuroscience", "embedded systems"],
  "grants": ["R01-NS12345"],
  "hiring": { "active": true, "roles": ["Postdoc", "Lab Tech"] },
  "hublink_activity": ["new dataset uploaded 2026-04-15"],
  "embedding": [0.023, -0.145, ...],  // aggregate profile vector
  "last_updated": "2026-04-29"
}
```

### The "Connection" Prompt (Phase 3 Core)

When a significant change is detected (new pub, new grant, new hire posting), the system runs something like:

```
System: You are a scientific collaboration advisor for the Department
of Neuroscience at [University]. Given a new development and a set of
faculty profiles, identify non-obvious collaboration opportunities.
Be specific about methodology overlaps, complementary expertise, and
potential funding synergies.

User: NEW DEVELOPMENT: Dr. Gaidica published "Wireless calcium imaging
in freely moving mice using miniaturized BLE sensors" (abstract: ...).

FACULTY PROFILES WITH HIGH SIMILARITY:
- Dr. Y (neural circuits, optogenetics, R01 funded)
- Dr. Z (single-cell genomics, spatial transcriptomics)
- Dr. W (computational neuroscience, signal processing)

Generate collaboration insights and, if appropriate, a draft
abstract for a potential joint project.
```

---

## Cost Projections

### Your Actual Scale

- **Lab websites to crawl:** ~10 pages
- **PubMed feeds:** ~40 (one per faculty member)
- **Hublink:** 1 source (you control it)
- **Newsletter subscribers:** ~50 people
- **Scan frequency:** 1x/day

### What Happens on a Typical Day

Here's the key insight: **most daily scans cost $0 in AI.** The system fetches a page, hashes it, and compares to yesterday's hash. If nothing changed → no AI call, no cost. AI only fires when content actually differs.

```
Daily cron fires → fetch 10 lab pages + 40 PubMed feeds + Hublink
                          │
                    Hash each page
                          │
              ┌───────────┴───────────┐
         No change (95%)         Change detected (5%)
              │                       │
           Skip ($0)          Send to GPT-4o-mini
                                 for classification
                                   (~$0.001/call)
```

**A typical day:**
- 10 lab pages fetched → maybe **0–1** actually changed
- 40 PubMed feeds checked → maybe **1–3** new papers found
- Hublink checked → maybe **0–1** change
- **AI calls today: 1–4** (change classification only)
- **Daily AI cost: $0.001–$0.004**

**A typical week:**
- ~3–5 lab page changes detected
- ~8–12 new publications found
- ~2–3 Hublink changes
- 1 newsletter compiled
- ~10–15 connection insights generated (Phase 3)
- **Weekly AI cost: ~$0.20–$0.50**

### Cost Per AI Call

| Task | Model | Cost/Call | What it does |
|:---|:---|:---|:---|
| **Change classification** | GPT-4o-mini | **~$0.001** | Classifies a scraped page as hiring/publication/update |
| **Connection insights** | GPT-4o | **~$0.035** | Generates collaboration suggestions from new events + faculty profiles |
| **Newsletter** | GPT-4o-mini | **~$0.001** | Compiles weekly changes into a formatted email |
| **Embeddings** | text-embedding-3-small | **~$0.00001** | Encodes a publication for similarity search |

> [!NOTE]
> Connection insights are ~95% of the AI cost. Everything else is rounding error.

---

### Putting It All Together — Monthly Totals

#### Typical Month

| Task | Calls/Month | Cost/Call | Monthly Cost |
|:---|:---|:---|:---|
| Change classification (GPT-4o-mini) | ~50 | $0.001 | **$0.05** |
| Connection insights (GPT-4o) | ~30 | $0.035 | **$1.05** |
| Newsletter generation (GPT-4o-mini) | 4 | $0.001 | **< $0.01** |
| Embeddings | ~60 | $0.00001 | **< $0.01** |
| | | **AI Total:** | **~$1.10/mo** |

#### High-Activity Month (lots of publications + hiring season)

| Task | Calls/Month | Cost/Call | Monthly Cost |
|:---|:---|:---|:---|
| Change classification (GPT-4o-mini) | ~120 | $0.001 | **$0.13** |
| Connection insights (GPT-4o) | ~60 | $0.035 | **$2.10** |
| Newsletter generation (GPT-4o-mini) | 4 | $0.001 | **< $0.01** |
| Embeddings | ~120 | $0.00001 | **< $0.01** |
| | | **AI Total:** | **~$2.25/mo** |

> [!NOTE]
> **The overwhelming majority of cost is GPT-4o connection insights** (~95% of the total). If you wanted to cut costs further, you could run insights on GPT-4o-mini instead — dropping from $0.035/call to ~$0.001/call — but the quality of collaboration suggestions would decrease. Everything else (classification, newsletters, embeddings) is essentially rounding error.

#### Infrastructure Costs

| Service | Tier | Monthly Cost |
|:---|:---|:---|
| **Vercel** (hosting + cron) | Hobby (Free) | **$0** |
| **Supabase** (Postgres + pgvector + auth) | Free | **$0** |
| **Resend** (email) | Free (3K emails/mo) | **$0** |
| **PubMed / NCBI** | Free API | **$0** |
| **Domain name** | .cloud / .dev / .science | **~$10/yr** |
| | **Infra Total:** | **~$1/mo** |

### Total Monthly Operating Cost

| Scenario | Monthly Cost |
|:---|:---|
| **MVP (Phase 1 + 2, free tiers)** | **~$1–2/mo** |
| **Full platform (Phase 3, free tiers)** | **~$2–5/mo** |
| **Production (Pro tiers for reliability)** | **~$70/mo** |

> [!IMPORTANT]
> **The "production" tier is optional.** A department of 40–50 people generates so little traffic that free tiers genuinely cover it. You'd only upgrade for: guaranteed uptime SLAs, daily database backups, or if the system expands university-wide.

---

## Production Tier Breakdown (If Scaling Up)

If this catches on and you want bulletproof infrastructure:

| Service | Pro Tier | Monthly |
|:---|:---|:---|
| Vercel Pro | Higher limits, faster cron | $20 |
| Supabase Pro | 8 GB DB, backups, no pause | $25 |
| Resend Pro | 50K emails/mo | $20 |
| OpenAI API | Same pay-as-you-go | ~$5 |
| **Total** | | **~$70/mo** |

---

## Architecture Decision: Why Not Over-Engineer

```mermaid
graph LR
    subgraph Tempting["❌ Over-Engineered"]
        K1[Kafka] --> K2[Kubernetes]
        K2 --> K3[Elasticsearch]
        K3 --> K4[Redis]
        K4 --> K5[Pinecone]
    end
    subgraph Right["✅ Right-Sized"]
        R1[Vercel Cron] --> R2[Next.js API]
        R2 --> R3[Supabase]
        R3 --> R4[OpenAI API]
    end
```

For a 40-person department:
- **You don't need** a dedicated vector database (Pinecone, Weaviate). Supabase supports `pgvector` natively — store embeddings in the same Postgres instance.
- **You don't need** a message queue. A daily cron job processing ~80 URLs sequentially takes < 2 minutes.
- **You don't need** a caching layer. The data changes once/day.
- **You DO need** good schema design, clean API routes, and thoughtful AI prompts.

---

## Key Risks & Mitigations

| Risk | Impact | Mitigation |
|:---|:---|:---|
| Lab websites change structure | Scraper breaks | Use CSS selector fallbacks + AI-based HTML parsing as backup |
| PubMed API changes | Publication feed breaks | RSS feeds are more stable than API; use both |
| AI hallucinations in insights | Bad collaboration suggestions | Always link to source data; frame as "suggestions" not "recommendations" |
| Faculty don't submit their links | Incomplete coverage | Seed with public data (PubMed, university directory); make submission dead simple |
| Scope creep → university-wide | Infrastructure strain | Free tiers handle ~200 users fine; only upgrade if active users > 500 |

---

## Suggested Development Timeline

| Phase | Scope | Effort |
|:---|:---|:---|
| **Phase 1** — Feed engine | Cron + scraping + PubMed integration + change DB | 2–3 weekends |
| **Phase 2** — Dashboard + newsletter | Next.js frontend + Resend integration | 2–3 weekends |
| **Phase 3** — Connection maker | Embeddings + AI reasoning + profile builder | 3–4 weekends |
| **Total** | Fully functional platform | ~2 months of weekend work |

---

## Summary

| Question | Answer |
|:---|:---|
| **Can it run on free tiers?** | Yes, comfortably. The data volume is tiny. |
| **What's the real monthly cost?** | **~$2–5/mo** all-in, mostly AI tokens. |
| **What's the most expensive part?** | Your time building it, not the infrastructure. |
| **Biggest technical challenge?** | Robust scraping of inconsistently-structured lab websites. |
| **Biggest non-technical challenge?** | Getting faculty to submit/verify their monitored links. |
| **Could this scale to a whole university?** | Yes, but you'd upgrade to ~$70/mo in Pro tiers. |

> [!TIP]
> The beauty of this architecture is that Phase 1 is genuinely useful on its own — even as a simple RSS-like feed. Each phase adds value independently, so you can ship early and iterate. The "connection maker" AI layer is the wow factor, but the "feed of feeds" is what people will use every day.

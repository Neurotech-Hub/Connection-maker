# DoN Feed — Phase 1 Implementation Plan

Department of Neuroscience Feed — a news aggregator. Cron scans daily, AI detects changes across entire lab websites and PubMed, generates brief summaries with hyperlinks to originals.

## Scope

**In:**
- Daily cron scanning of lab websites (all sub-pages), PubMed authors, and product pages
- AI summarization for every detected change (including publications)
- News dashboard with category filtering + links to originals
- **Source management page** — add, edit, delete monitored sources from the UI
- Manual "Run Scan" button

**Out (future phases):**
- Connection maker / collaboration insights
- Newsletter emails
- Faculty profiles / embeddings

---

## Sources (Confirmed)

### Lab Websites (full crawl — all sub-pages)

| Site | Homepage | Sub-pages | Total Pages |
|:---|:---|:---|:---|
| Kepecs Lab | kepecslab.org | Research, Team, Publications, Photos, Resources, Contact | ~7 |
| Kravitz Lab | kravitzlab.com | Research, Techniques, People, Publications, Talks, Contact | ~7 |
| Neurotech Hub | neurotechhub.wustl.edu | About, Our Work, Lab, Membership, Contact, blog posts | ~10 |
| Hublink | hublink.cloud | About, Pricing, Docs | ~4 |
| | | **Total pages to scan daily:** | **~28** |

### PubMed Authors (7)

| Author Query | Notes |
|:---|:---|
| `Gaidica M` | 12 publications |
| `Kepecs A` | ~200+ publications |
| `Kravitz AV` | ~80+ publications |
| `Creed MC` | Megan Creed |
| `Papouin T` | Thomas Papouin |
| `Richards LJ` | Linda Richards |
| `Holy TE` | Tim Holy |

> [!IMPORTANT]
> **Still needed: OpenAI API key.** Do you have one, or need to set one up?

---

## Proposed Changes

### Project Structure

```
Connection maker/
├── app/
│   ├── layout.js              # Root layout, fonts, metadata, nav
│   ├── page.js                # News dashboard (home)
│   ├── sources/
│   │   └── page.js            # Source management page (add/edit/delete)
│   ├── globals.css            # Design system
│   └── api/
│       ├── cron/route.js      # GET — daily cron (Vercel Cron)
│       ├── scan/route.js      # POST — manual scan trigger
│       ├── feed/route.js      # GET — returns news items
│       └── sources/route.js   # GET/POST/PUT/DELETE — source CRUD
├── lib/
│   ├── seed.js                # Initial source data (runs once)
│   ├── crawler.js             # Multi-page website crawler
│   ├── pubmed.js              # NCBI E-utilities wrapper
│   ├── hasher.js              # SHA-256 change detection
│   ├── summarizer.js          # GPT-4o-mini change summarizer
│   └── db.js                  # Supabase client
├── vercel.json                # Cron schedule
├── .env.local                 # API keys
└── package.json
```

---

### Database (Supabase Free Tier)

#### [NEW] Supabase schema

Three tables:

**`sources`** — What we monitor (one row per page, not per site)
```sql
CREATE TABLE sources (
  id TEXT PRIMARY KEY,          -- e.g. "kepecs-publications"
  site TEXT NOT NULL,            -- e.g. "kepecslab.org" (groups pages by site)
  type TEXT NOT NULL,            -- 'lab_website' | 'pubmed' | 'product'
  name TEXT NOT NULL,            -- display name
  url TEXT,                      -- full page URL
  config JSONB,                  -- { "author": "Kepecs A" } for PubMed
  last_hash TEXT,
  last_scanned_at TIMESTAMPTZ
);
```

**`feed_items`** — Every detected change
```sql
CREATE TABLE feed_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id TEXT REFERENCES sources(id),
  category TEXT NOT NULL,        -- 'publication' | 'hiring' | 'product_update' | 'general'
  title TEXT NOT NULL,
  summary TEXT NOT NULL,         -- AI-generated brief summary
  source_url TEXT NOT NULL,      -- hyperlink to original content
  detected_at TIMESTAMPTZ DEFAULT now()
);
```

**`seen_pmids`** — Tracks which PubMed articles we've already processed
```sql
CREATE TABLE seen_pmids (
  pmid TEXT PRIMARY KEY,
  source_id TEXT REFERENCES sources(id),
  seen_at TIMESTAMPTZ DEFAULT now()
);
```

---

### Data Engine (`lib/`)

#### [NEW] [crawler.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/crawler.js) — replaces `scraper.js`

A **multi-page website crawler**, not a single-page fetcher. For each lab website source:

1. Start at the homepage URL
2. Parse HTML with `cheerio` — extract all internal links (same domain only)
3. Follow each discovered link (limit: max 20 pages per site, max depth 2)
4. For each page: strip HTML to visible text, return `{ url, text }` pairs
5. Skip duplicate URLs, skip non-HTML resources (PDFs, images)

Each discovered page is stored as its own row in the `sources` table (auto-registered on first crawl). This means each page gets its own hash and is tracked independently — so if only the "People" page on kepecslab.org changes, only that page triggers an AI summary.

```
crawlSite("https://kepecslab.org/")
  → discovers: /research/, /team/, /publications/, /photos/, /resources/, /contact-us/
  → fetches each, strips HTML
  → returns: [
      { url: "https://kepecslab.org/", text: "..." },
      { url: "https://kepecslab.org/research/", text: "..." },
      { url: "https://kepecslab.org/team/", text: "..." },
      ...
    ]
```

---

#### [NEW] [pubmed.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/pubmed.js)

NCBI E-utilities wrapper:

1. **`searchAuthor(name)`** — `esearch` → returns PMIDs
2. **`fetchArticles(pmids)`** — `efetch` with XML mode → parses title, authors, abstract, journal, date
3. **New publication detection** — compares returned PMIDs against `seen_pmids` table

Each new publication gets sent to the AI summarizer (unlike previous plan, we do NOT skip AI for publications).

---

#### [NEW] [hasher.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/hasher.js)

SHA-256 of page text. Compared against `sources.last_hash`. If different → change detected → pass to summarizer.

---

#### [NEW] [summarizer.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/summarizer.js)

Single GPT-4o-mini call for **every** detected change — including PubMed publications. The prompt is fully generic:

```
System: You are a news summarizer for an academic department feed.
You will receive content from a webpage or a scientific publication.
Provide a brief, informative news summary.

Respond in JSON:
{
  "category": "publication" | "hiring" | "product_update" | "general",
  "title": "A concise headline for this update",
  "summary": "1-2 sentence summary of the key news"
}
```

For publications, the input includes: title, authors, journal, date, and full abstract. The AI generates a meaningful plain-language summary rather than just echoing the metadata.

---

#### [NEW] [db.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/db.js)

Supabase client. Helpers: `getSources()`, `upsertSource()`, `updateSourceHash()`, `addFeedItem()`, `getFeedItems()`, `getSeenPmids()`, `markPmidsSeen()`.

---

#### [NEW] [seed.js](file:///e:/NeurotechHub/Programming/Connection%20maker/lib/seed.js)

Initial seed data — runs once on first deployment to populate the `sources` table with defaults. After that, all management happens through the UI. Sub-pages are auto-discovered by the crawler and registered in the DB dynamically.

```js
export const seedSources = [
  // Lab websites (crawler discovers sub-pages automatically)
  { id: "kepecs-lab", type: "lab_website", name: "Kepecs Lab", url: "https://kepecslab.org/" },
  { id: "kravitz-lab", type: "lab_website", name: "Kravitz Lab", url: "https://kravitzlab.com/" },
  { id: "neurotechhub", type: "lab_website", name: "Neurotech Hub", url: "https://neurotechhub.wustl.edu/" },
  { id: "hublink", type: "product", name: "Hublink", url: "https://hublink.cloud/" },

  // PubMed authors
  { id: "pubmed-gaidica", type: "pubmed", name: "Dr. Gaidica", config: { author: "Gaidica M" } },
  { id: "pubmed-kepecs", type: "pubmed", name: "Dr. Kepecs", config: { author: "Kepecs A" } },
  { id: "pubmed-kravitz", type: "pubmed", name: "Dr. Kravitz", config: { author: "Kravitz AV" } },
  { id: "pubmed-creed", type: "pubmed", name: "Dr. Creed", config: { author: "Creed MC" } },
  { id: "pubmed-papouin", type: "pubmed", name: "Dr. Papouin", config: { author: "Papouin T" } },
  { id: "pubmed-richards", type: "pubmed", name: "Dr. Richards", config: { author: "Richards LJ" } },
  { id: "pubmed-holy", type: "pubmed", name: "Dr. Holy", config: { author: "Holy TE" } },
];
```

---

### API Routes

#### [NEW] [cron/route.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/api/cron/route.js)

`GET /api/cron` — Daily cron pipeline:

```
For each lab_website / product source:
  → crawl all sub-pages (auto-discover links)
  → for each page: hash content → compare to stored hash
  → if changed: send to AI summarizer → save feed item + update hash

For each pubmed source:
  → esearch author → get PMIDs
  → filter out previously seen PMIDs
  → efetch new articles → send each to AI summarizer → save feed items
  → mark PMIDs as seen
```

Protected by `CRON_SECRET`.

#### [NEW] [scan/route.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/api/scan/route.js)

`POST /api/scan` — Same pipeline, triggered manually. Returns `{ scanned, newItems }`.

#### [NEW] [feed/route.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/api/feed/route.js)

`GET /api/feed?category=&limit=` — Returns feed items sorted by `detected_at` desc. Each item includes `source_url` as a clickable hyperlink.

#### [NEW] [sources/route.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/api/sources/route.js)

Full CRUD for source management:

- `GET /api/sources` — List all sources, grouped by type
- `POST /api/sources` — Add a new source. Body: `{ type, name, url?, config? }`
- `PUT /api/sources` — Update a source. Body: `{ id, name?, url?, config? }`
- `DELETE /api/sources?id=` — Remove a source and its associated feed items

---

### Frontend

#### [NEW] [globals.css](file:///e:/NeurotechHub/Programming/Connection%20maker/app/globals.css)

- Dark navy theme (`#0a0f1e`)
- Category accent colors: teal (publications), amber (hiring), violet (product), slate (general)
- Inter font (Google Fonts)
- Glassmorphism cards with `backdrop-filter: blur`
- Fade-in card animations
- Responsive

#### [NEW] [layout.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/layout.js)

Root layout — Inter font, `<title>DoN Feed</title>`. Includes a minimal nav bar with two links: **Feed** (home) and **Sources** (management page).

#### [NEW] [page.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/page.js)

News dashboard:
- **Header:** "DoN Feed" + last scan time + "Run Scan" button
- **Filter bar:** All | Publications | Hiring | Updates
- **Feed cards:** category badge, title (hyperlinked to original), AI summary, source name, timestamp
- **Empty state:** prompt to run first scan
- **Loading:** skeleton cards + spinner during scan

#### [NEW] [sources/page.js](file:///e:/NeurotechHub/Programming/Connection%20maker/app/sources/page.js)

Source management page — add, edit, and remove monitored sources:

**Source list:**
- Grouped by type: Lab Websites | PubMed Authors | Products
- Each source shows: name, URL or author query, last scanned time
- **Edit** button → inline edit mode (update name, URL, author query)
- **Delete** button → confirmation dialog → removes source + its feed items

**Add source form:**
- **Type selector:** dropdown with three options:
  - **Lab Website** — fields: Name, Homepage URL
  - **PubMed Author** — fields: Name, Author Query (e.g. `Kepecs A`)
  - **Product Page** — fields: Name, URL
- **Add** button → saves to DB via `POST /api/sources`
- Form validates: name required, URL required for websites/products, author query required for PubMed

**Source type definitions:**

| Type | What it monitors | How it scans |
|:---|:---|:---|
| `lab_website` | All sub-pages within a domain | Crawler follows internal links from homepage |
| `pubmed` | New publications by author | E-utilities esearch by author name |
| `product` | A single product page (like Hublink) | Single-page fetch + hash |

---

### Deployment

#### [NEW] vercel.json

```json
{
  "crons": [{
    "path": "/api/cron",
    "schedule": "0 12 * * *"
  }]
}
```

#### [NEW] .env.local

```
OPENAI_API_KEY=sk-...
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_ANON_KEY=eyJ...
CRON_SECRET=...
```

---

## Verification Plan

### Automated

1. Crawl kepecslab.org → verify ~7 sub-pages discovered
2. PubMed esearch "Gaidica M" → verify PMIDs returned
3. Hash same content twice → same hash; modify → different hash
4. `POST /api/scan` → verify feed_items populated in Supabase
5. `GET /api/feed` → verify items returned with `source_url` hyperlinks
6. AI summary for a PubMed abstract → verify meaningful plain-language output

### Manual

1. Open deployed URL → empty state
2. Navigate to /sources → see pre-seeded sources grouped by type
3. Add a new PubMed author → verify it appears in the list
4. Edit a source name → verify it updates
5. Delete a source → verify it's removed along with its feed items
6. Go back to Feed → click "Run Scan" → cards populate with real data
7. Verify each card title links to the original page
8. Verify PubMed publications have meaningful AI summaries
9. "Run Scan" again → no duplicates
10. Filter by category → works
11. Wait 24h → cron adds new items

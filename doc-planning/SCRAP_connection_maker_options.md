# Connection Maker — Options & Architecture Analysis

> **Your two goals:** (1) Connection Maker — build researcher profiles, find collaboration opportunities weekly, and (2) Newsletter — aggregate updates from PubMed, lab sites, etc. and distribute.

---

## The Three Architecture Paths

There are three realistic ways to build this. Each is viable — they differ in **how much you code vs. configure**, and **how much flexibility you get**.

```mermaid
graph TD
    subgraph A["Path A: Code-First (Next.js + OpenAI API)"]
        A1[Your current plan] --> A2[Custom Node.js scripts]
        A2 --> A3[Full control, most effort]
    end
    subgraph B["Path B: Visual Workflow (n8n or Dify)"]
        B1[Self-hosted platform] --> B2[Drag-and-drop pipelines]
        B2 --> B3[Fast to build, moderate flexibility]
    end
    subgraph C["Path C: Agent Framework (CrewAI / LangGraph)"]
        C1[Python agent library] --> C2[Multi-agent orchestration]
        C2 --> C3[Most powerful AI layer, steepest learning curve]
    end
```

---

## Path A: Code-First (Your Current Plan)

**What it is:** The Next.js + Supabase + OpenAI API architecture from your [infrastructure doc](file:///e:/NeurotechHub/Programming/Connection%20maker/connection_maker_infrastructure.md).

| Pros | Cons |
|:---|:---|
| Full control over every detail | You write and maintain everything |
| Clean, deployable web app with dashboard | More boilerplate code for simple tasks |
| Vercel free tier covers hosting | No visual workflow editor |
| Familiar web stack (JS/TS) | Adding new sources requires code changes |

**Best for:** You want a polished, production web app that you fully own and understand.

**Your markdown files idea fits here as:** A `/knowledge` directory of `.md` files per researcher, read at runtime and injected into prompts. Simple, version-controllable, no database needed for the profiles themselves.

---

## Path B: Visual Workflow Platforms

These are **self-hosted, open-source platforms** that give you a drag-and-drop UI for building AI pipelines. You're essentially replacing your custom cron scripts and API routes with a visual canvas.

### Option B1: n8n (The Workflow Automator)

> [!TIP]
> **n8n is probably your strongest option for the Newsletter side.** It was literally built for "trigger → process → deliver" flows, and has pre-built nodes for RSS, email, HTTP, and LLMs.

| Feature | Details |
|:---|:---|
| **What it is** | Self-hosted workflow automation (like Zapier, but open source) |
| **How it runs** | Docker container on any machine |
| **Local LLM** | ✅ Native Ollama integration via AI Agent nodes |
| **RSS/PubMed** | ✅ Built-in RSS node, HTTP nodes for E-utilities |
| **Email/Newsletter** | ✅ Built-in SMTP, Gmail, SendGrid nodes |
| **Knowledge base** | ✅ RAG nodes with vector DB integration |
| **Scheduling** | ✅ Built-in cron triggers |
| **Cost** | **$0** (self-hosted community edition) |
| **AI Starter Kit** | [github.com/n8n-io/self-hosted-ai-starter-kit](https://github.com/n8n-io/self-hosted-ai-starter-kit) — spins up n8n + Ollama + vector DB in one `docker-compose` |

**Example workflow for your Newsletter:**
```
Cron (weekly) → RSS Feed nodes (PubMed per author) → Filter new items
    → Ollama node: "Summarize these publications"
    → HTML Template node: Format newsletter
    → Email node: Send to subscriber list
```

**Example workflow for Connection Maker:**
```
Cron (weekly) → Read markdown profile files → Gather new publications
    → Ollama node: "Find collaboration opportunities between these researchers"
    → GPT-4o node (fallback for deep reasoning): "Generate detailed collaboration insights"
    → Email/Webhook: Deliver results
```

### Option B2: Dify (The AI App Builder)

| Feature | Details |
|:---|:---|
| **What it is** | Open-source LLM app platform with visual workflow builder |
| **How it runs** | Docker (self-hosted) or Dify Cloud |
| **Local LLM** | ✅ Native Ollama integration in Settings → Model Providers |
| **RAG/Knowledge** | ✅ Built-in document upload, chunking, vector search |
| **Custom tools** | ✅ 50+ built-in tools, plus custom HTTP tools |
| **API exposure** | ✅ Every workflow auto-generates a REST API |
| **Cost** | **$0** (self-hosted community edition) |

**Where Dify shines:** Its RAG pipeline is best-in-class for the "feed markdown files to an AI" pattern. You upload your researcher profiles as documents, Dify chunks/embeds them, and your agent can query across all profiles to find connections.

**Where Dify is weaker:** It's more focused on chatbots and RAG apps than on scheduled automation. You'd still need a cron trigger (could be a simple script that calls Dify's API).

---

## Path C: Python Agent Frameworks

These are **code libraries** for building multi-agent AI systems. They're more powerful than the visual tools for complex reasoning, but require Python and more architecture decisions.

### Option C1: CrewAI

| Feature | Details |
|:---|:---|
| **What it is** | Role-based multi-agent framework ("assign a team to a task") |
| **Local LLM** | ✅ Native Ollama integration, "local-first" philosophy |
| **Knowledge** | ✅ Built-in `Knowledge` module — drop `.md` files into a `/knowledge` folder |
| **Markdown → AI** | ✅ This is *exactly* the "list of markdown files fed to an agent" pattern you described |
| **Best for** | "Researcher Agent reads profiles → Connector Agent finds overlaps → Writer Agent drafts newsletter" |

```python
# Simplified CrewAI example
from crewai import Agent, Task, Crew

researcher = Agent(
    role="Research Monitor",
    goal="Check PubMed for new publications from department faculty",
    llm="ollama/llama3.2"  # Local model
)

connector = Agent(
    role="Connection Maker", 
    goal="Find collaboration opportunities between faculty based on their profiles",
    llm="openai/gpt-4o"    # Cloud API for deep reasoning
)

writer = Agent(
    role="Newsletter Writer",
    goal="Compile findings into a weekly department newsletter",
    llm="ollama/llama3.2"  # Local model — simple formatting task
)
```

### Option C2: LangGraph

| Feature | Details |
|:---|:---|
| **What it is** | Graph-based stateful workflow engine (by LangChain) |
| **Local LLM** | ✅ Via LangChain's Ollama/vLLM integrations |
| **Best for** | Complex, branching logic with checkpoints and human-in-the-loop |
| **Learning curve** | Steepest of all options |

**When to choose LangGraph over CrewAI:** If you need fine-grained control over state transitions, retry logic, or conditional branching (e.g., "if a connection score > 0.8, escalate to GPT-4o; otherwise, skip").

---

## The Hybrid LLM Strategy (Your Best Idea)

> *"Maybe reserve token usage for anything that needs 'deep thinking' — the rest is relatively simple with open source stuff."*

This is exactly right. Here's how it maps to your two products:

```mermaid
graph LR
    subgraph Local["🏠 Local LLM (Ollama — $0)"]
        L1[RSS parsing & classification]
        L2[Change detection summaries]
        L3[Newsletter formatting]
        L4[Profile updates from new pubs]
    end
    subgraph Cloud["☁️ Cloud API (GPT-4o — pay per token)"]
        C1[Connection insights — deep reasoning]
        C2[Draft collaboration abstracts]
        C3[Complex cross-profile analysis]
    end
    
    L1 --> C1
    L4 --> C1
```

### Task-by-Task Model Assignment

| Task | Complexity | Model | Cost |
|:---|:---|:---|:---|
| Classify a webpage change (hiring / publication / general) | Simple | **Ollama (Llama 3.2 8B)** | $0 |
| Summarize a PubMed abstract into 2 sentences | Simple | **Ollama (Llama 3.2 8B)** | $0 |
| Format newsletter from collected summaries | Simple | **Ollama (Llama 3.2 8B)** | $0 |
| Update researcher profile from new publication | Medium | **Ollama (Llama 3.2 8B)** | $0 |
| Embed publication for similarity search | Medium | **Ollama (nomic-embed-text)** | $0 |
| Find non-obvious collaboration opportunities | **Hard** | **GPT-4o (cloud API)** | ~$0.035/call |
| Draft a joint research abstract | **Hard** | **GPT-4o (cloud API)** | ~$0.05/call |
| Cross-reference grants + publications + hiring | **Hard** | **GPT-4o (cloud API)** | ~$0.035/call |

### Revised Monthly Cost with Hybrid Approach

| Component | Before (all cloud) | After (hybrid) |
|:---|:---|:---|
| Classification (~50 calls/mo) | $0.05 | **$0** (local) |
| Summaries (~50 calls/mo) | $0.05 | **$0** (local) |
| Newsletter (4/mo) | $0.004 | **$0** (local) |
| Embeddings (~60/mo) | $0.006 | **$0** (local) |
| Connection insights (~30/mo) | $1.05 | **$1.05** (cloud) |
| **Total** | **~$1.10/mo** | **~$1.05/mo** |

> [!NOTE]
> The savings are modest because your current plan already costs almost nothing. The real value of local LLMs here is **data sovereignty** (no research data leaving your network) and **zero dependency on API availability** for routine tasks. The cost savings become significant only at scale (hundreds of researchers, multiple departments).

### Hardware Requirements for Local LLMs

| Model | VRAM Needed | What It Handles |
|:---|:---|:---|
| Llama 3.2 8B (Q4) | ~5 GB | Classification, summarization, formatting |
| Llama 3.2 3B (Q4) | ~2 GB | Lighter tasks if GPU is limited |
| nomic-embed-text | ~1 GB | Embeddings for similarity search |

> A machine with a **6+ GB GPU** (or even a modern CPU with 16 GB RAM, just slower) can run all the "simple" tasks. Any department workstation or a $200 used GPU handles this.

---

## Framework Comparison Matrix

| | Path A: Code-First | Path B1: n8n | Path B2: Dify | Path C1: CrewAI |
|:---|:---|:---|:---|:---|
| **Language** | JavaScript/TypeScript | No-code (visual) | No-code (visual) | Python |
| **Setup effort** | High | Low | Low | Medium |
| **Flexibility** | Unlimited | High | Moderate | High |
| **Local LLM** | Manual (Ollama API calls) | ✅ Native | ✅ Native | ✅ Native |
| **Markdown profiles** | Read from filesystem | Read via File nodes | Upload as knowledge base | ✅ Built-in `/knowledge` dir |
| **Scheduling** | Vercel Cron / system cron | ✅ Built-in | Needs external trigger | Needs external trigger |
| **Web dashboard** | ✅ You build it (Next.js) | ❌ Not its purpose | ❌ Not its purpose | ❌ Not its purpose |
| **Newsletter delivery** | Custom (Resend API) | ✅ Built-in email nodes | Via custom HTTP tool | Via custom code |
| **Self-hosted** | Vercel (free) or VPS | ✅ Docker | ✅ Docker | ✅ Python script |
| **Best for your use case** | Full platform with dashboard | Newsletter automation | RAG over researcher profiles | Connection Maker AI logic |

---

## My Recommendation: The Best-Fit Combo

You don't have to pick just one. The best approach for your specific needs is a **hybrid architecture**:

```mermaid
graph TD
    subgraph Orchestration["n8n (Scheduler + Glue)"]
        CRON[Weekly Cron Trigger]
        RSS[RSS / PubMed Fetch]
        EMAIL[Newsletter Email]
    end
    subgraph Intelligence["CrewAI or Direct Ollama (AI Brain)"]
        PROFILES[Markdown Researcher Profiles]
        LOCAL[Ollama — Simple Tasks]
        CLOUD[GPT-4o — Connection Insights]
    end
    subgraph Output["Delivery"]
        NEWSLETTER[Weekly Newsletter]
        DASHBOARD[Web Dashboard — optional Phase 2]
    end
    
    CRON --> RSS
    RSS --> LOCAL
    LOCAL --> PROFILES
    PROFILES --> CLOUD
    CLOUD --> EMAIL
    EMAIL --> NEWSLETTER
    LOCAL --> DASHBOARD
```

### Phase 1: Start with n8n + Ollama
1. **Self-host n8n** via Docker on a department machine (or your workstation)
2. **Run Ollama** alongside it (same machine or a GPU box)
3. Build two workflows:
   - **Newsletter flow:** Cron → fetch PubMed RSS per author → Ollama summarizes → compile HTML → email via SMTP
   - **Profile updater:** When new pub detected → Ollama extracts keywords/methods → appends to researcher's `.md` profile
4. **Markdown profiles live in a Git repo** — version-controlled, human-readable, editable

### Phase 2: Add Connection Maker
5. **Weekly "Connection Maker" workflow** in n8n:
   - Reads all `.md` profiles + recent publications
   - Sends to **GPT-4o** (via HTTP node) for deep reasoning about collaboration opportunities
   - Outputs connection insights to newsletter or a simple web page

### Phase 3 (Optional): Add Dashboard
6. If you want a polished web dashboard, **build it in Next.js** and have n8n push results to Supabase
7. The dashboard reads from Supabase and displays the feed + connection insights

---

## Open Questions

> [!IMPORTANT]
> **Hardware:** Do you have a machine in the department that could run Ollama? It doesn't need to be beefy — any workstation with 16+ GB RAM works. A GPU makes it faster but isn't required for your volume (~50 small tasks/week).

> [!IMPORTANT]
> **Deployment preference:** Would you prefer everything running on a department server (fully self-hosted), or are you okay with a hybrid where the web dashboard lives on Vercel but the AI runs locally?

> [!IMPORTANT]
> **Complexity appetite:** Are you comfortable with Python (for CrewAI) or do you want to stay JavaScript-only? n8n's visual approach avoids both — you'd only write code for edge cases.

> [!IMPORTANT]
> **The markdown profiles concept:** You mentioned "a list of markdown files which I can feed to an AI agent." This is a solid pattern. Each PI gets a file like `profiles/kepecs.md` containing their publications, keywords, grants, and lab info. The question is: do you want these auto-generated from PubMed data, manually curated, or a hybrid (auto-generated then human-editable)?

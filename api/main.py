"""
FastAPI application for Connection Maker.
All REST endpoints + MCP server mounted at /mcp.
Scheduler runs in lifespan context.
"""

import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.database import get_session, init_db
from api.db.models import (
    CronRunLog,
    JobStatus,
    MatchScore,
    Newsletter,
    PIPersona,
)
from api.mcp_server import mcp

load_dotenv()
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

_REGISTRY_PATH = Path(__file__).parent.parent / "data" / "pi_pubmed_rss.json"
_NTH_PERSONA_PATH = Path(__file__).parent.parent / "data" / "nth_persona.json"

# ── Auth ──────────────────────────────────────────────────────────────────────


def verify_api_key(request: Request) -> None:
    secret = os.getenv("API_SECRET_KEY", "change-me-in-production")
    provided = request.headers.get("X-API-Key", "")
    if provided != secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Invalid API key", "code": "UNAUTHORIZED"},
        )


# ── Lifespan ──────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    run_scheduler = os.getenv("RUN_SCHEDULER", "true").lower() == "true"
    scheduler = None
    if run_scheduler:
        from api.scheduler import create_scheduler
        scheduler = create_scheduler()
        scheduler.start()
        logger.info("Scheduler started with %d jobs", len(scheduler.get_jobs()))

    yield

    if scheduler:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


# ── App ───────────────────────────────────────────────────────────────────────


app = FastAPI(
    title="Connection Maker API",
    description="Neurotech Hub PI Intelligence Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_URL", "http://localhost:3000"), "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount MCP server
app.mount("/mcp", mcp.streamable_http_app())


# ── Health ────────────────────────────────────────────────────────────────────


@app.get("/api/health")
async def health_check():
    ollama_ok = False
    db_ok = False

    try:
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{base_url}/api/tags")
            ollama_ok = resp.status_code == 200
    except Exception:
        pass

    try:
        async with AsyncSessionLocal_() as session:
            await session.exec(select(PIPersona).limit(1))
            db_ok = True
    except Exception:
        pass

    return {"status": "ok", "ollama": ollama_ok, "db": db_ok}


def AsyncSessionLocal_():
    from api.db.database import AsyncSessionLocal
    return AsyncSessionLocal()


# ── Personas ──────────────────────────────────────────────────────────────────


@app.get("/api/personas")
async def list_personas(
    search: str | None = Query(None),
    min_score: int | None = Query(None, ge=0, le=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    query = select(PIPersona).order_by(PIPersona.updated_at.desc()).offset(offset).limit(limit)
    result = await session.exec(query)
    personas = list(result.all())

    if search:
        s = search.lower()
        personas = [
            p for p in personas
            if s in p.name.lower()
            or any(s in kw.lower() for kw in (p.keywords or []))
        ]

    if min_score is not None:
        # Filter by current match score
        scored_ids_result = await session.exec(
            select(MatchScore.pi_id).where(
                MatchScore.is_current == True,  # noqa: E712
                MatchScore.match_score >= min_score,
            )
        )
        scored_ids = set(scored_ids_result.all())
        personas = [p for p in personas if p.pi_id in scored_ids]

    return [_persona_summary(p) for p in personas]


@app.get("/api/personas/{pi_id}")
async def get_persona(pi_id: str, session: AsyncSession = Depends(get_session)):
    result = await session.exec(select(PIPersona).where(PIPersona.pi_id == pi_id))
    persona = result.first()
    if not persona:
        raise HTTPException(404, {"error": "PI not found", "code": "NOT_FOUND"})

    # Include match score history
    scores_result = await session.exec(
        select(MatchScore)
        .where(MatchScore.pi_id == pi_id)
        .order_by(MatchScore.scored_at.desc())
        .limit(10)
    )
    scores = list(scores_result.all())

    return {**_persona_detail(persona), "match_history": [_score_summary(s) for s in scores]}


def _persona_summary(p: PIPersona) -> dict:
    return {
        "pi_id": p.pi_id,
        "name": p.name,
        "institution": p.institution,
        "department": p.department,
        "keywords": p.keywords[:8] if p.keywords else [],
        "research_focus": p.research_focus[:3] if p.research_focus else [],
        "paper_count_last_90d": p.paper_count_last_90d,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _persona_detail(p: PIPersona) -> dict:
    return {
        "pi_id": p.pi_id,
        "name": p.name,
        "institution": p.institution,
        "department": p.department,
        "research_focus": p.research_focus,
        "methods": p.methods,
        "keywords": p.keywords,
        "current_projects": p.current_projects,
        "funding_signals": p.funding_signals,
        "collab_openness_score": p.collab_openness_score,
        "notes": p.notes,
        "paper_count_last_90d": p.paper_count_last_90d,
        "raw_papers_snapshot": p.raw_papers_snapshot[:10] if p.raw_papers_snapshot else [],
        "sources_last_scanned": p.sources_last_scanned,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


# ── Matches ───────────────────────────────────────────────────────────────────


@app.get("/api/matches")
async def list_matches(session: AsyncSession = Depends(get_session)):
    result = await session.exec(
        select(MatchScore, PIPersona)
        .join(PIPersona, MatchScore.pi_id == PIPersona.pi_id)
        .where(MatchScore.is_current == True)  # noqa: E712
        .order_by(MatchScore.match_score.desc())
    )
    rows = list(result.all())
    return [
        {
            **_score_summary(score),
            "name": persona.name,
            "institution": persona.institution,
        }
        for score, persona in rows
    ]


@app.get("/api/matches/{pi_id}")
async def get_match(pi_id: str, session: AsyncSession = Depends(get_session)):
    result = await session.exec(
        select(MatchScore)
        .where(MatchScore.pi_id == pi_id)
        .order_by(MatchScore.scored_at.desc())
        .limit(10)
    )
    scores = list(result.all())
    if not scores:
        raise HTTPException(404, {"error": "No match scores for this PI", "code": "NOT_FOUND"})

    current = next((s for s in scores if s.is_current), scores[0])
    return {
        **_score_detail(current),
        "history": [_score_summary(s) for s in scores[1:]],
    }


def _score_summary(s: MatchScore) -> dict:
    return {
        "id": s.id,
        "pi_id": s.pi_id,
        "match_score": s.match_score,
        "top_services": s.top_services,
        "priority": s.priority,
        "is_current": s.is_current,
        "scored_at": s.scored_at.isoformat() if s.scored_at else None,
    }


def _score_detail(s: MatchScore) -> dict:
    return {
        **_score_summary(s),
        "rationale": s.rationale,
        "email_draft": s.email_draft,
        "next_action": s.next_action,
        "model_used": s.model_used,
    }


# ── Newsletters ───────────────────────────────────────────────────────────────


@app.get("/api/newsletters")
async def list_newsletters(session: AsyncSession = Depends(get_session)):
    result = await session.exec(
        select(Newsletter).order_by(Newsletter.generated_at.desc()).limit(20)
    )
    newsletters = list(result.all())
    return [
        {
            "id": n.id,
            "week_of": n.week_of.isoformat() if n.week_of else None,
            "generated_at": n.generated_at.isoformat() if n.generated_at else None,
            "sent_at": n.sent_at.isoformat() if n.sent_at else None,
        }
        for n in newsletters
    ]


@app.get("/api/newsletters/{newsletter_id}")
async def get_newsletter(newsletter_id: str, session: AsyncSession = Depends(get_session)):
    result = await session.exec(select(Newsletter).where(Newsletter.id == newsletter_id))
    newsletter = result.first()
    if not newsletter:
        raise HTTPException(404, {"error": "Newsletter not found", "code": "NOT_FOUND"})
    return {
        "id": newsletter.id,
        "week_of": newsletter.week_of.isoformat() if newsletter.week_of else None,
        "html_content": newsletter.html_content,
        "top_matches": newsletter.top_matches,
        "generated_at": newsletter.generated_at.isoformat() if newsletter.generated_at else None,
        "sent_at": newsletter.sent_at.isoformat() if newsletter.sent_at else None,
    }


# ── Manual triggers ───────────────────────────────────────────────────────────


class JobResponse(BaseModel):
    job_id: str
    message: str


@app.post("/api/run/delta-scan", dependencies=[Depends(verify_api_key)])
async def trigger_delta_scan() -> JobResponse:
    import asyncio
    from api.scheduler import daily_delta_scan
    job_id = str(uuid.uuid4())
    asyncio.create_task(daily_delta_scan())
    return JobResponse(job_id=job_id, message="daily_delta_scan started")


@app.post("/api/run/relevancy", dependencies=[Depends(verify_api_key)])
async def trigger_relevancy() -> JobResponse:
    import asyncio
    from api.scheduler import weekly_relevancy_score
    job_id = str(uuid.uuid4())
    asyncio.create_task(weekly_relevancy_score())
    return JobResponse(job_id=job_id, message="weekly_relevancy_score started")


@app.post("/api/run/newsletter", dependencies=[Depends(verify_api_key)])
async def trigger_newsletter() -> JobResponse:
    import asyncio
    from api.scheduler import weekly_newsletter
    job_id = str(uuid.uuid4())
    asyncio.create_task(weekly_newsletter())
    return JobResponse(job_id=job_id, message="weekly_newsletter started")


@app.post("/api/run/nth-scan", dependencies=[Depends(verify_api_key)])
async def trigger_nth_scan() -> JobResponse:
    import asyncio
    from api.scheduler import weekly_nth_scan
    job_id = str(uuid.uuid4())
    asyncio.create_task(weekly_nth_scan())
    return JobResponse(job_id=job_id, message="weekly_nth_scan started")


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str, session: AsyncSession = Depends(get_session)):
    # Jobs don't have a UUID from cron_run_log (we create a transient job_id for tracking)
    # Return the most recent cron log entry as a proxy
    result = await session.exec(
        select(CronRunLog).order_by(CronRunLog.started_at.desc()).limit(1)
    )
    log = result.first()
    if not log:
        raise HTTPException(404, {"error": "No jobs found", "code": "NOT_FOUND"})
    return {
        "job_id": job_id,
        "job_name": log.job_name,
        "status": log.status,
        "started_at": log.started_at.isoformat() if log.started_at else None,
        "finished_at": log.finished_at.isoformat() if log.finished_at else None,
        "pis_processed": log.pis_processed,
        "new_papers_found": log.new_papers_found,
        "error_message": log.error_message,
    }

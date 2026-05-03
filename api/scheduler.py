"""
APScheduler cron jobs for Connection Maker.
Runs inside FastAPI lifespan — not a separate process.
Set RUN_SCHEDULER=false in .env to disable during testing.

Jobs:
  daily_delta_scan   — 6am daily  — fetch new papers, rebuild personas
  weekly_relevancy   — Monday 7am — score all updated PIs against NTH
  weekly_newsletter  — Monday 8am — generate and (optionally) send newsletter
"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.database import AsyncSessionLocal, init_db
from api.db.models import CronRunLog, JobStatus, MatchScore, PIPersona

load_dotenv()
logger = logging.getLogger(__name__)

_REGISTRY_PATH = Path(__file__).parent.parent / "data" / "pi_pubmed_rss.json"
_NTH_PERSONA_PATH = Path(__file__).parent.parent / "data" / "nth_persona.json"


def _load_registry() -> list[dict]:
    return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))


def _load_nth_persona() -> dict:
    return json.loads(_NTH_PERSONA_PATH.read_text(encoding="utf-8"))


def _persona_to_dict(p: PIPersona) -> dict:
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
    }


# ── Job 1: Daily delta scan ────────────────────────────────────────────────────


async def daily_delta_scan() -> None:
    """Fetch new RSS papers and rebuild personas for PIs with new content."""
    from api.agents.ingestion import fetch_pi_rss
    from api.agents.persona_builder import build_pi_persona

    started_at = datetime.utcnow()
    log_id: str | None = None

    async with AsyncSessionLocal() as session:
        log = CronRunLog(job_name="daily_delta_scan", started_at=started_at, status=JobStatus.running.value)
        session.add(log)
        await session.commit()
        await session.refresh(log)
        log_id = log.id

    pis_processed = 0
    new_papers_total = 0
    error_msg: str | None = None

    try:
        registry = _load_registry()
        enabled = [p for p in registry if p.get("enabled", True)]
        logger.info("daily_delta_scan: processing %d enabled PIs", len(enabled))

        for pi_entry in enabled:
            pi_id = pi_entry["pi_id"]
            async with AsyncSessionLocal() as session:
                try:
                    result = await fetch_pi_rss(pi_entry=pi_entry, session=session)
                    new_papers_total += result["new_count"]

                    if result["new_count"] > 0:
                        await build_pi_persona(
                            pi_id=pi_id,
                            pi_name=pi_entry["name"],
                            institution=pi_entry["institution"],
                            department=pi_entry["department"],
                            session=session,
                        )

                    pis_processed += 1
                except Exception as exc:
                    logger.error("PI %s: delta scan failed — %s", pi_id, exc)

        logger.info("daily_delta_scan complete: %d PIs, %d new papers", pis_processed, new_papers_total)

    except Exception as exc:
        error_msg = str(exc)
        logger.error("daily_delta_scan error — %s", exc)

    finally:
        async with AsyncSessionLocal() as session:
            result = await session.exec(select(CronRunLog).where(CronRunLog.id == log_id))
            log = result.first()
            if log:
                log.finished_at = datetime.utcnow()
                log.status = JobStatus.failed.value if error_msg else JobStatus.success.value
                log.pis_processed = pis_processed
                log.new_papers_found = new_papers_total
                log.error_message = error_msg
                session.add(log)
                await session.commit()


# ── Job 2: Weekly relevancy scoring ────────────────────────────────────────────


async def weekly_relevancy_score() -> None:
    """Score all PI personas updated in the last 8 days against NTH capabilities."""
    from api.agents.relevancy import score_relevancy

    started_at = datetime.utcnow()
    cutoff = datetime.utcnow() - timedelta(days=8)

    async with AsyncSessionLocal() as session:
        log = CronRunLog(job_name="weekly_relevancy_score", started_at=started_at, status=JobStatus.running.value)
        session.add(log)
        await session.commit()
        await session.refresh(log)
        log_id = log.id

    pis_processed = 0
    error_msg: str | None = None

    try:
        nth_persona = _load_nth_persona()

        async with AsyncSessionLocal() as session:
            result = await session.exec(
                select(PIPersona).where(PIPersona.updated_at >= cutoff)
            )
            personas = list(result.all())

        logger.info("weekly_relevancy_score: scoring %d updated PIs", len(personas))

        for persona in personas:
            async with AsyncSessionLocal() as session:
                try:
                    await score_relevancy(
                        pi_id=persona.pi_id,
                        pi_persona=_persona_to_dict(persona),
                        nth_persona=nth_persona,
                        session=session,
                    )
                    pis_processed += 1
                except Exception as exc:
                    logger.error("PI %s: relevancy scoring failed — %s", persona.pi_id, exc)

    except Exception as exc:
        error_msg = str(exc)
        logger.error("weekly_relevancy_score error — %s", exc)

    finally:
        async with AsyncSessionLocal() as session:
            result = await session.exec(select(CronRunLog).where(CronRunLog.id == log_id))
            log = result.first()
            if log:
                log.finished_at = datetime.utcnow()
                log.status = JobStatus.failed.value if error_msg else JobStatus.success.value
                log.pis_processed = pis_processed
                log.error_message = error_msg
                session.add(log)
                await session.commit()


# ── Job 3: Weekly newsletter ────────────────────────────────────────────────────


async def weekly_newsletter() -> None:
    """Generate the weekly NTH PI Opportunity Newsletter from top match scores."""
    from api.agents.newsletter import generate_newsletter

    started_at = datetime.utcnow()
    week_of = datetime.utcnow().strftime("%Y-%m-%d")

    async with AsyncSessionLocal() as session:
        log = CronRunLog(job_name="weekly_newsletter", started_at=started_at, status=JobStatus.running.value)
        session.add(log)
        await session.commit()
        await session.refresh(log)
        log_id = log.id

    error_msg: str | None = None

    try:
        async with AsyncSessionLocal() as session:
            # Top 5 current match scores
            scores_result = await session.exec(
                select(MatchScore, PIPersona)
                .join(PIPersona, MatchScore.pi_id == PIPersona.pi_id)
                .where(MatchScore.is_current == True)  # noqa: E712
                .order_by(MatchScore.match_score.desc())
                .limit(5)
            )
            top = [
                {
                    "pi_id": score.pi_id,
                    "name": persona.name,
                    "institution": persona.institution,
                    "match_score": score.match_score,
                    "top_services": score.top_services,
                    "rationale": score.rationale,
                    "email_draft_subject": score.email_draft.split("\n")[0] if score.email_draft else "",
                    "priority": score.priority,
                }
                for score, persona in scores_result.all()
            ]

            await generate_newsletter(
                week_of=week_of,
                top_matches=top,
                new_papers_summary=[],
                session=session,
            )

    except Exception as exc:
        error_msg = str(exc)
        logger.error("weekly_newsletter error — %s", exc)

    finally:
        async with AsyncSessionLocal() as session:
            result = await session.exec(select(CronRunLog).where(CronRunLog.id == log_id))
            log = result.first()
            if log:
                log.finished_at = datetime.utcnow()
                log.status = JobStatus.failed.value if error_msg else JobStatus.success.value
                log.error_message = error_msg
                session.add(log)
                await session.commit()


# ── Job 4: Weekly NTH website scan ────────────────────────────────────────────


async def weekly_nth_scan() -> None:
    """
    Deep-crawl neurotechhub.wustl.edu + hublink.cloud.
    If any pages have changed, merge new content into nth_persona.json via Ollama.
    Runs Sunday 9pm — 10 hours before Monday 7am relevancy scoring.
    """
    from api.agents.nth_scraper import crawl_nth_websites, update_nth_persona

    started_at = datetime.utcnow()

    async with AsyncSessionLocal() as session:
        log = CronRunLog(
            job_name="weekly_nth_scan",
            started_at=started_at,
            status=JobStatus.running.value,
        )
        session.add(log)
        await session.commit()
        await session.refresh(log)
        log_id = log.id

    error_msg: str | None = None
    pages_changed = 0

    try:
        async with AsyncSessionLocal() as session:
            changed_pages = await crawl_nth_websites(session)

        pages_changed = len(changed_pages)
        logger.info("weekly_nth_scan: %d pages changed", pages_changed)

        if changed_pages:
            updated = await update_nth_persona(changed_pages=changed_pages)
            if updated:
                logger.info("weekly_nth_scan: nth_persona.json refreshed")
            else:
                logger.warning("weekly_nth_scan: persona merge failed or no-op")

    except Exception as exc:
        error_msg = str(exc)
        logger.error("weekly_nth_scan error — %s", exc)

    finally:
        async with AsyncSessionLocal() as session:
            result = await session.exec(select(CronRunLog).where(CronRunLog.id == log_id))
            log = result.first()
            if log:
                log.finished_at = datetime.utcnow()
                log.status = JobStatus.failed.value if error_msg else JobStatus.success.value
                log.pis_processed = pages_changed
                log.error_message = error_msg
                session.add(log)
                await session.commit()


# ── Scheduler factory ──────────────────────────────────────────────────────────


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        daily_delta_scan,
        CronTrigger(hour=6, minute=0),
        id="daily_delta_scan",
        replace_existing=True,
    )
    scheduler.add_job(
        weekly_relevancy_score,
        CronTrigger(day_of_week="mon", hour=7, minute=0),
        id="weekly_relevancy_score",
        replace_existing=True,
    )
    scheduler.add_job(
        weekly_newsletter,
        CronTrigger(day_of_week="mon", hour=8, minute=0),
        id="weekly_newsletter",
        replace_existing=True,
    )
    scheduler.add_job(
        weekly_nth_scan,
        CronTrigger(day_of_week="sun", hour=21, minute=0),
        id="weekly_nth_scan",
        replace_existing=True,
    )

    return scheduler

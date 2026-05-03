"""
Persona builder agent — direct Python function (no MCP wrapping).
Reads pi_content_chunks for a PI, calls Ollama, upserts pi_personas.
Called directly by the scheduler after RSS ingestion.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any

import ollama
from dotenv import load_dotenv
from sqlalchemy import desc
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.models import PIContentChunk, PIPersona
from api.prompts import persona as persona_prompt

load_dotenv()

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
MAX_CHUNKS = 50
ABSTRACT_TRUNCATE = 300


def _format_chunks(chunks: list[PIContentChunk]) -> list[dict]:
    """Format content chunks into compact dicts for the LLM prompt."""
    out = []
    for c in chunks:
        out.append({
            "source": c.source_type,
            "title": c.title[:200] if c.title else "",
            "abstract": c.body[:ABSTRACT_TRUNCATE] if c.body else "",
        })
    return out


def _parse_ollama_response(raw: str) -> dict[str, Any] | None:
    """Extract JSON from Ollama response, handling common formatting issues."""
    text = raw.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(
            line for line in lines
            if not line.startswith("```")
        ).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find the first {...} block
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
    return None


async def build_pi_persona(
    pi_id: str,
    pi_name: str,
    institution: str,
    department: str,
    session: AsyncSession,
) -> dict | None:
    """
    Build or update a PI persona from their stored content chunks.

    Args:
        pi_id: Stable PI slug
        pi_name: Display name
        institution: PI's institution
        department: PI's department
        session: Async DB session

    Returns:
        The persona dict as written to DB, or None on failure.
    """
    # Load most recent chunks for this PI (all source types)
    result = await session.exec(
        select(PIContentChunk)
        .where(PIContentChunk.pi_id == pi_id)
        .order_by(desc(PIContentChunk.crawled_at))
        .limit(MAX_CHUNKS)
    )
    chunks = list(result.all())

    if not chunks:
        logger.warning("PI %s: no content chunks found — cannot build persona", pi_id)
        return None

    source_types = list({c.source_type for c in chunks})
    formatted = _format_chunks(chunks)

    system_msg = persona_prompt.SYSTEM
    user_msg = persona_prompt.build_user_message(
        pi_name=pi_name,
        institution=institution,
        department=department,
        source_types=source_types,
        content_chunks=formatted,
    )

    # Try Ollama first
    persona_data: dict[str, Any] | None = None

    try:
        client = ollama.AsyncClient(host=OLLAMA_BASE_URL)
        response = await client.chat(
            model=OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            options={"temperature": 0.1},
        )
        raw = response["message"]["content"]
        persona_data = _parse_ollama_response(raw)

        if persona_data is None:
            logger.warning("PI %s: Ollama returned unparseable JSON — raw: %s", pi_id, raw[:200])

    except Exception as exc:
        logger.warning("PI %s: Ollama unavailable (%s) — falling back to GPT-4o-mini", pi_id, exc)

    # Fallback to GPT-4o-mini if Ollama fails
    if persona_data is None:
        try:
            from openai import AsyncOpenAI  # imported lazily to avoid hard dep on key
            openai_client = AsyncOpenAI()
            completion = await openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
            )
            raw = completion.choices[0].message.content or ""
            persona_data = _parse_ollama_response(raw)
        except Exception as exc2:
            logger.error("PI %s: both Ollama and GPT-4o-mini failed — %s", pi_id, exc2)
            return None

    if persona_data is None:
        logger.error("PI %s: persona data is None after all attempts", pi_id)
        return None

    # Validate required fields
    missing = persona_prompt.REQUIRED_FIELDS - set(persona_data.keys())
    if missing:
        logger.warning("PI %s: persona missing fields %s — filling defaults", pi_id, missing)
        for field in missing:
            persona_data[field] = [] if field != "collab_openness_score" and field != "notes" else (0.0 if field == "collab_openness_score" else "")

    # Count papers from last 90 days
    from datetime import timedelta
    cutoff_90d = datetime.utcnow() - timedelta(days=90)
    recent_chunks = [c for c in chunks if c.crawled_at and c.crawled_at >= cutoff_90d]

    # Raw papers snapshot (last 25) — source_url carries the PubMed article link
    raw_snapshot = [
        {
            "title": c.title,
            "pubdate": c.chunk_metadata.get("pubdate"),
            "pmid": c.chunk_metadata.get("pmid"),
            "link": c.source_url or None,
        }
        for c in chunks[:25]
    ]

    now = datetime.utcnow()

    # Upsert pi_personas
    existing_result = await session.exec(
        select(PIPersona).where(PIPersona.pi_id == pi_id)
    )
    existing = existing_result.first()

    if existing:
        existing.research_focus = persona_data.get("research_focus", [])
        existing.methods = persona_data.get("methods", [])
        existing.keywords = persona_data.get("keywords", [])
        existing.current_projects = persona_data.get("current_projects", [])
        existing.funding_signals = persona_data.get("funding_signals", [])
        existing.collab_openness_score = float(persona_data.get("collab_openness_score", 0.0))
        existing.notes = persona_data.get("notes", "")
        existing.paper_count_last_90d = len(recent_chunks)
        existing.raw_papers_snapshot = raw_snapshot
        existing.sources_last_scanned = {**existing.sources_last_scanned, "pubmed_rss": now.isoformat()}
        existing.updated_at = now
        persona_row = existing
    else:
        persona_row = PIPersona(
            pi_id=pi_id,
            name=pi_name,
            institution=institution,
            department=department,
            research_focus=persona_data.get("research_focus", []),
            methods=persona_data.get("methods", []),
            keywords=persona_data.get("keywords", []),
            current_projects=persona_data.get("current_projects", []),
            funding_signals=persona_data.get("funding_signals", []),
            collab_openness_score=float(persona_data.get("collab_openness_score", 0.0)),
            notes=persona_data.get("notes", ""),
            paper_count_last_90d=len(recent_chunks),
            raw_papers_snapshot=raw_snapshot,
            sources_last_scanned={"pubmed_rss": now.isoformat()},
            created_at=now,
            updated_at=now,
        )
        session.add(persona_row)

    await session.commit()
    await session.refresh(persona_row)

    logger.info(
        "PI %s: persona built | keywords=%d | score=%.1f",
        pi_id,
        len(persona_data.get("keywords", [])),
        float(persona_data.get("collab_openness_score", 0.0)),
    )

    return {
        "pi_id": pi_id,
        "name": pi_name,
        **persona_data,
        "paper_count_last_90d": len(recent_chunks),
    }

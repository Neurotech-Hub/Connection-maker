"""
FastMCP server exposing 2 MCP tools:
  - score_relevancy: LLM-strategic relevancy analysis (GPT-4o)
  - generate_newsletter: LLM-strategic newsletter writing (GPT-4o)

RSS ingestion and persona building are direct Python functions in api/agents/
and are NOT exposed as MCP tools — they run as fixed-input scheduled jobs.

Mount into FastAPI: app.mount("/mcp", mcp.streamable_http_app())
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)

mcp = FastMCP(
    name="connection-maker",
    instructions=(
        "Tools for strategic partnership analysis at the Neurotech Hub. "
        "Use score_relevancy to evaluate PI collaboration fit, "
        "and generate_newsletter to write the weekly digest."
    ),
)

_NTH_PERSONA_PATH = Path(__file__).parent.parent / "data" / "nth_persona.json"
_nth_persona_cache: dict | None = None


def _load_nth_persona() -> dict:
    global _nth_persona_cache
    if _nth_persona_cache is None:
        _nth_persona_cache = json.loads(_NTH_PERSONA_PATH.read_text(encoding="utf-8"))
    return _nth_persona_cache


# ── Tool 1: score_relevancy ───────────────────────────────────────────────────


@mcp.tool()
async def score_relevancy(
    pi_id: str,
    pi_persona: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate how well a PI's research aligns with Neurotech Hub capabilities.

    Args:
        pi_id: Stable PI slug (e.g. "kepecs_a_washu")
        pi_persona: PI persona dict from pi_personas table

    Returns:
        match_score (0-100), top_services, rationale, email_draft, priority, next_action
    """
    from api.db.database import AsyncSessionLocal
    from api.agents.relevancy import score_relevancy as _score

    nth_persona = _load_nth_persona()

    async with AsyncSessionLocal() as session:
        result = await _score(
            pi_id=pi_id,
            pi_persona=pi_persona,
            nth_persona=nth_persona,
            session=session,
        )

    if result is None:
        return {"error": "scoring failed", "code": "RELEVANCY_ERROR"}
    return result


# ── Tool 2: generate_newsletter ───────────────────────────────────────────────


@mcp.tool()
async def generate_newsletter(
    week_of: str,
    top_matches: list[dict[str, Any]],
    new_papers_summary: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Generate the weekly NTH PI Opportunity Newsletter.

    Args:
        week_of: ISO date string for week start (e.g. "2026-05-04")
        top_matches: List of match score dicts (sorted by score desc, top 5 used)
        new_papers_summary: Optional list of new paper summaries from delta scan

    Returns:
        newsletter_id, week_of, html_content, sent (bool), tokens_used
    """
    from api.db.database import AsyncSessionLocal
    from api.agents.newsletter import generate_newsletter as _gen

    async with AsyncSessionLocal() as session:
        result = await _gen(
            week_of=week_of,
            top_matches=top_matches,
            new_papers_summary=new_papers_summary or [],
            session=session,
        )

    if result is None:
        return {"error": "newsletter generation failed", "code": "NEWSLETTER_ERROR"}
    return result

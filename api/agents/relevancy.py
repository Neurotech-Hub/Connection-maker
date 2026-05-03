"""
Relevancy scoring agent — exposed as MCP tool.
Always uses GPT-4o (quality matters for strategic analysis).
Writes results to match_scores table.
"""

import json
import logging
import os
from datetime import datetime
from typing import Any

from dotenv import load_dotenv
from openai import AsyncOpenAI
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.models import MatchScore
from api.prompts import relevancy as relevancy_prompt

load_dotenv()

logger = logging.getLogger(__name__)

OPENAI_MODEL = "gpt-4o"


async def score_relevancy(
    pi_id: str,
    pi_persona: dict[str, Any],
    nth_persona: dict[str, Any],
    session: AsyncSession,
) -> dict[str, Any] | None:
    """
    Score how well a PI's research aligns with NTH capabilities.

    Args:
        pi_id: Stable PI slug
        pi_persona: Dict from pi_personas table (or build_pi_persona output)
        nth_persona: Loaded from data/nth_persona.json
        session: Async DB session

    Returns:
        Scored result dict written to match_scores, or None on failure.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY not set — cannot run score_relevancy")
        return None

    client = AsyncOpenAI(api_key=api_key)

    try:
        completion = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": relevancy_prompt.SYSTEM},
                {
                    "role": "user",
                    "content": relevancy_prompt.build_user_message(pi_persona, nth_persona),
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
    except Exception as exc:
        logger.error("PI %s: GPT-4o relevancy call failed — %s", pi_id, exc)
        return None

    raw = completion.choices[0].message.content or ""
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        logger.error("PI %s: relevancy response not valid JSON — %s", pi_id, raw[:200])
        return None

    # Validate required fields
    missing = relevancy_prompt.REQUIRED_FIELDS - set(result.keys())
    if missing:
        logger.warning("PI %s: relevancy missing fields %s", pi_id, missing)

    match_score = int(result.get("match_score", 0))
    match_score = max(0, min(100, match_score))

    now = datetime.utcnow()

    # Retire previous is_current scores for this PI
    await session.exec(
        update(MatchScore)
        .where(MatchScore.pi_id == pi_id, MatchScore.is_current == True)  # noqa: E712
        .values(is_current=False)
    )

    score_row = MatchScore(
        pi_id=pi_id,
        match_score=match_score,
        top_services=result.get("top_services", []),
        rationale=result.get("rationale", ""),
        email_draft=result.get("email_draft", ""),
        priority=result.get("priority", "medium"),
        next_action=result.get("next_action", ""),
        scored_at=now,
        model_used=OPENAI_MODEL,
        is_current=True,
    )
    session.add(score_row)
    await session.commit()
    await session.refresh(score_row)

    logger.info(
        "PI %s: score=%d priority=%s top_services=%s",
        pi_id,
        match_score,
        result.get("priority"),
        result.get("top_services", [])[:2],
    )

    return {
        "pi_id": pi_id,
        "match_score": match_score,
        "top_services": result.get("top_services", []),
        "rationale": result.get("rationale", ""),
        "email_draft": result.get("email_draft", ""),
        "priority": result.get("priority", "medium"),
        "next_action": result.get("next_action", ""),
        "tokens_used": completion.usage.total_tokens if completion.usage else None,
    }

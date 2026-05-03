"""
Newsletter generator agent — exposed as MCP tool.
Always uses GPT-4o for writing quality.
Writes HTML newsletter to newsletters table.
Optionally sends via Resend API.
"""

import logging
import os
from datetime import date, datetime
from typing import Any

import resend
from dotenv import load_dotenv
from openai import AsyncOpenAI
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.models import Newsletter
from api.prompts import newsletter as newsletter_prompt

load_dotenv()

logger = logging.getLogger(__name__)

OPENAI_MODEL = "gpt-4o"


async def generate_newsletter(
    week_of: str,
    top_matches: list[dict[str, Any]],
    new_papers_summary: list[dict[str, Any]],
    session: AsyncSession,
) -> dict[str, Any] | None:
    """
    Generate the weekly NTH PI Opportunity Newsletter.

    Args:
        week_of: ISO date string for the week start (e.g. "2026-05-04")
        top_matches: List of match score dicts from score_relevancy (top 5)
        new_papers_summary: List of new paper summaries from delta scan log
        session: Async DB session

    Returns:
        dict with html_content and newsletter id, or None on failure.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY not set — cannot generate newsletter")
        return None

    client = AsyncOpenAI(api_key=api_key)

    try:
        completion = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": newsletter_prompt.SYSTEM},
                {
                    "role": "user",
                    "content": newsletter_prompt.build_user_message(
                        week_of=week_of,
                        top_matches=top_matches[:5],
                        new_papers_summary=new_papers_summary,
                    ),
                },
            ],
            temperature=0.4,
            max_tokens=4096,
        )
    except Exception as exc:
        logger.error("Newsletter GPT-4o call failed — %s", exc)
        return None

    html_content = completion.choices[0].message.content or ""
    if not html_content.strip().startswith("<"):
        # Sometimes GPT wraps in markdown — strip it
        start = html_content.find("<")
        if start >= 0:
            html_content = html_content[start:]

    now = datetime.utcnow()
    week_date = date.fromisoformat(week_of)

    newsletter_row = Newsletter(
        week_of=week_date,
        html_content=html_content,
        top_matches=top_matches[:5],
        generated_at=now,
        sent_at=None,
    )
    session.add(newsletter_row)
    await session.commit()
    await session.refresh(newsletter_row)

    logger.info("Newsletter generated: %s (%d chars)", newsletter_row.id, len(html_content))

    # Optionally send via Resend
    resend_key = os.getenv("RESEND_API_KEY")
    recipients_raw = os.getenv("NEWSLETTER_RECIPIENTS", "")
    if resend_key and recipients_raw.strip():
        recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]
        try:
            resend.api_key = resend_key
            resend.Emails.send({
                "from": "NTH Intelligence <noreply@neurotechhub.wustl.edu>",
                "to": recipients,
                "subject": f"NTH Weekly PI Intelligence — Week of {week_of}",
                "html": html_content,
            })
            newsletter_row.sent_at = datetime.utcnow()
            session.add(newsletter_row)
            await session.commit()
            logger.info("Newsletter sent to %d recipients", len(recipients))
        except Exception as exc:
            logger.error("Resend failed — %s", exc)

    return {
        "newsletter_id": newsletter_row.id,
        "week_of": week_of,
        "html_content": html_content,
        "sent": newsletter_row.sent_at is not None,
        "tokens_used": completion.usage.total_tokens if completion.usage else None,
    }

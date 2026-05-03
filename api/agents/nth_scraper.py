"""
NTH website scraper — direct Python function (no MCP wrapping).

Two entry points:
  crawl_nth_websites(session)  — deep-crawl neurotechhub.wustl.edu + hublink.cloud,
                                  store/update pages in nth_web_pages table,
                                  return list of changed-page dicts.

  update_nth_persona(changed_pages) — merge changed content into nth_persona.json
                                       via Ollama, write backup, atomic replace.

Called by weekly_nth_scan() in api/scheduler.py (Sunday 9pm cron).
"""

import hashlib
import json
import logging
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.models import NTHWebPage
from api.prompts import nth_persona as nth_prompt

load_dotenv()
logger = logging.getLogger(__name__)

_NTH_PERSONA_PATH = Path(__file__).parent.parent.parent / "data" / "nth_persona.json"
_BACKUP_DIR = Path(__file__).parent.parent.parent / "data" / "nth_persona_backups"
_MAX_BACKUPS = 10

_CRAWL_TARGETS = [
    ("https://neurotechhub.wustl.edu", "neurotechhub"),
    ("https://hublink.cloud", "hublink"),
]

_MARKDOWN_TRUNCATE = 4000  # chars per page sent to LLM (avoids context overflow)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")


# ── Utilities ─────────────────────────────────────────────────────────────────


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _get_markdown(result: Any) -> str:
    """Extract clean markdown from a CrawlResult, preferring fit_markdown."""
    try:
        md = result.fit_markdown
        if md and len(md) > 100:
            return md
    except Exception:
        pass
    try:
        md = result.markdown
        if md and isinstance(md, str) and len(md) > 50:
            return md
        # markdown may be a MarkdownGenerationResult object
        if hasattr(md, "raw_markdown"):
            return md.raw_markdown or ""
        if hasattr(md, "fit_markdown"):
            return md.fit_markdown or ""
    except Exception:
        pass
    return ""


# ── DB helpers ─────────────────────────────────────────────────────────────────


async def _get_page(session: AsyncSession, url: str) -> NTHWebPage | None:
    result = await session.exec(select(NTHWebPage).where(NTHWebPage.url == url))
    return result.first()


async def _upsert_page(
    session: AsyncSession,
    url: str,
    domain: str,
    title: str,
    markdown: str,
    content_hash: str,
) -> None:
    now = datetime.utcnow()
    existing = await _get_page(session, url)
    if existing:
        existing.title = title
        existing.markdown = markdown
        existing.content_hash = content_hash
        existing.last_crawled_at = now
        existing.last_changed_at = now
        session.add(existing)
    else:
        session.add(
            NTHWebPage(
                url=url,
                domain=domain,
                title=title,
                markdown=markdown,
                content_hash=content_hash,
                last_crawled_at=now,
                last_changed_at=now,
            )
        )


# ── Crawl ─────────────────────────────────────────────────────────────────────


async def crawl_nth_websites(session: AsyncSession) -> list[dict]:
    """
    Deep-crawl neurotechhub.wustl.edu and hublink.cloud using BFS.
    Compare per-page SHA256 hashes against nth_web_pages table.
    Upsert changed pages. Return list of changed-page dicts for the merge step.

    Args:
        session: Async DB session for nth_web_pages reads/writes.

    Returns:
        List of {"url": str, "title": str, "markdown": str} for changed pages.
        Empty list if nothing changed.
    """
    # crawl4ai / Rich emit UTF-8; Windows consoles default to cp1252 → UnicodeEncodeError
    if sys.platform == "win32":
        try:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            if hasattr(sys.stderr, "reconfigure"):
                sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass

    from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
    from crawl4ai.deep_crawling import BFSDeepCrawlStrategy
    from crawl4ai.content_filter_strategy import PruningContentFilter

    changed_pages: list[dict] = []
    total_crawled = 0

    config = CrawlerRunConfig(
        deep_crawl_strategy=BFSDeepCrawlStrategy(
            max_depth=4,
            max_pages=200,
            include_external=False,
        ),
        cache_mode=CacheMode.ENABLED,
        word_count_threshold=20,
        exclude_external_links=True,
        exclude_social_media_links=True,
        exclude_domains=["facebook.com", "twitter.com", "linkedin.com", "instagram.com"],
        verbose=False,
    )

    async with AsyncWebCrawler(verbose=False) as crawler:
        for root_url, domain in _CRAWL_TARGETS:
            logger.info("nth_scraper: crawling %s (domain=%s)", root_url, domain)
            try:
                container = await crawler.arun(url=root_url, config=config)
            except Exception as exc:
                logger.error("nth_scraper: crawl failed for %s — %s", root_url, exc)
                continue

            results = list(container) if hasattr(container, "__iter__") else [container]

            for r in results:
                if not getattr(r, "success", False):
                    continue

                url = getattr(r, "url", "") or getattr(r, "redirected_url", "") or root_url
                title = ""
                try:
                    meta = getattr(r, "metadata", {}) or {}
                    if isinstance(meta, dict):
                        title = meta.get("title", "") or meta.get("og:title", "") or ""
                except Exception:
                    pass

                md = _get_markdown(r)
                if not md.strip():
                    continue

                page_hash = _hash(md)
                total_crawled += 1

                existing = await _get_page(session, url)
                if existing and existing.content_hash == page_hash:
                    # Unchanged — just update crawled_at timestamp
                    existing.last_crawled_at = datetime.utcnow()
                    session.add(existing)
                else:
                    await _upsert_page(
                        session=session,
                        url=url,
                        domain=domain,
                        title=title,
                        markdown=md,
                        content_hash=page_hash,
                    )
                    changed_pages.append(
                        {
                            "url": url,
                            "title": title,
                            "markdown": md[:_MARKDOWN_TRUNCATE],
                        }
                    )
                    logger.debug("nth_scraper: changed page %s", url)

            await session.commit()
            logger.info(
                "nth_scraper: %s — %d pages crawled, %d changed",
                domain,
                total_crawled,
                len([p for p in changed_pages if domain in p["url"]]),
            )

    logger.info(
        "nth_scraper: crawl complete — %d total pages, %d changed",
        total_crawled,
        len(changed_pages),
    )
    return changed_pages


# ── NTH persona merge ─────────────────────────────────────────────────────────


def _write_backup(persona: dict) -> Path:
    """Write a timestamped backup of the current nth_persona.json. Keep last N."""
    _BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_path = _BACKUP_DIR / f"nth_persona_{ts}.json"
    backup_path.write_text(json.dumps(persona, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("nth_scraper: backup written to %s", backup_path)

    # Prune old backups
    backups = sorted(_BACKUP_DIR.glob("nth_persona_*.json"))
    for old in backups[:-_MAX_BACKUPS]:
        old.unlink(missing_ok=True)

    return backup_path


def _parse_ollama_response(raw: str) -> dict | None:
    """Strip markdown fences and parse JSON from Ollama response."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(l for l in lines if not l.startswith("```")).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
    return None


async def update_nth_persona(changed_pages: list[dict]) -> bool:
    """
    Merge new web content into nth_persona.json using Ollama.
    Writes a timestamped backup before any overwrite.
    Uses atomic write (tmp → os.replace) to avoid partial writes.

    Args:
        changed_pages: List of {"url", "title", "markdown"} dicts from crawl_nth_websites().

    Returns:
        True if nth_persona.json was updated, False if skipped or failed.
    """
    if not changed_pages:
        logger.info("nth_scraper: no changed pages — nth_persona.json unchanged")
        return False

    if not _NTH_PERSONA_PATH.exists():
        logger.error("nth_scraper: %s not found — cannot merge", _NTH_PERSONA_PATH)
        return False

    try:
        existing_persona = json.loads(_NTH_PERSONA_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.error("nth_scraper: failed to load nth_persona.json — %s", exc)
        return False

    system_msg = nth_prompt.SYSTEM
    user_msg = nth_prompt.build_user_message(
        existing_persona=existing_persona,
        changed_pages=changed_pages,
    )

    updated: dict | None = None

    # Try Ollama first
    try:
        import ollama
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
        updated = _parse_ollama_response(raw)
        if updated is None:
            logger.warning("nth_scraper: Ollama returned unparseable JSON — raw: %s", raw[:300])
    except Exception as exc:
        logger.warning("nth_scraper: Ollama unavailable (%s) — falling back to GPT-4o-mini", exc)

    # Fallback: GPT-4o-mini
    if updated is None:
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI()
            completion = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
            )
            raw = completion.choices[0].message.content or ""
            updated = _parse_ollama_response(raw)
        except Exception as exc2:
            logger.error("nth_scraper: both Ollama and GPT-4o-mini failed — %s", exc2)
            return False

    if updated is None:
        logger.error("nth_scraper: merge produced no valid JSON — aborting update")
        return False

    # Validate required top-level keys
    missing = nth_prompt.REQUIRED_TOP_LEVEL_KEYS - set(updated.keys())
    if missing:
        logger.error(
            "nth_scraper: merged persona missing required keys %s — aborting update", missing
        )
        return False

    # Backup existing file
    _write_backup(existing_persona)

    # Atomic write via tmp file in same directory
    tmp_path = _NTH_PERSONA_PATH.with_suffix(".tmp")
    try:
        tmp_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp_path), str(_NTH_PERSONA_PATH))
    except Exception as exc:
        logger.error("nth_scraper: atomic write failed — %s", exc)
        tmp_path.unlink(missing_ok=True)
        return False

    new_services = len(updated.get("services", []))
    old_services = len(existing_persona.get("services", []))
    logger.info(
        "nth_scraper: nth_persona.json updated — services: %d -> %d, %d changed pages merged",
        old_services,
        new_services,
        len(changed_pages),
    )
    return True

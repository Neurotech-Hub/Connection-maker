"""
RSS ingestion agent — direct Python function (no MCP wrapping).
Fetches PubMed RSS for a PI, stores results in pi_content_chunks.
Called directly by the scheduler.
"""

import asyncio
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from api.db.models import PIContentChunk, SourceType, ContentType

logger = logging.getLogger(__name__)

_RATE_LIMIT_SECONDS = 1.0  # PubMed RSS rate limit

# PubMed rejects many Python TLS stacks with 403; curl matches browser expectations.
# Dockerfile / Windows 10+ both ship curl.
_PUBMED_RSS_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml,application/xml;q=0.9,text/xml;q=0.8,*/*;q=0.5",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://pubmed.ncbi.nlm.nih.gov/",
}


def _find_curl_exe() -> str | None:
    return shutil.which("curl") or shutil.which("curl.exe")


def _curl_get(url: str, headers: dict[str, str]) -> tuple[int, str, str | None]:
    """GET via curl subprocess. Returns (status, body text, response ETag if any)."""
    exe = _find_curl_exe()
    if not exe:
        raise FileNotFoundError("curl")

    with tempfile.TemporaryDirectory() as tmp:
        body_path = os.path.join(tmp, "body")
        hdr_path = os.path.join(tmp, "hdr")
        cmd: list[str] = [
            exe,
            "-sS",
            "--compressed",
            "--max-time",
            "30",
            "-L",
            "-w",
            "%{http_code}",
            "-o",
            body_path,
            "-D",
            hdr_path,
        ]
        for key, val in headers.items():
            cmd.extend(["-H", f"{key}: {val}"])
        cmd.append(url)

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
        )

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            raise RuntimeError(f"curl exit {proc.returncode}: {stderr or 'unknown error'}")

        code_txt = proc.stdout.strip()
        if not code_txt.isdigit():
            raise RuntimeError(f"unexpected curl write-out {code_txt!r}")

        with open(body_path, "rb") as fh:
            body = fh.read().decode("utf-8", errors="replace")

        new_etag: str | None = None
        with open(hdr_path, "r", errors="replace") as fh:
            for raw in fh:
                if raw.lower().startswith("etag:"):
                    new_etag = raw.split(":", 1)[1].strip().strip('"')
                    break

        return int(code_txt), body, new_etag


async def _pubmed_http_get(
    rss_url: str,
    headers: dict[str, str],
) -> tuple[int, str, dict[str, str]]:
    """GET PubMed RSS: prefer curl (avoids NIH 403 on Python stacks), fallback httpx."""
    if _find_curl_exe():
        status, body, etag = await asyncio.to_thread(_curl_get, rss_url, headers)
        resp_headers = {"etag": etag} if etag else {}
        return status, body, resp_headers

    logger.warning(
        "curl not found on PATH — using httpx for PubMed RSS (may receive 403; install curl)"
    )
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(rss_url, headers=headers)
    etag = resp.headers.get("ETag")
    hdrs = {"etag": etag} if etag else {}
    return resp.status_code, resp.text, hdrs


def _make_content_hash(pmid: str) -> str:
    """SHA256 of PMID for deduplication."""
    return hashlib.sha256(pmid.encode()).hexdigest()


def _extract_pmid(entry: Any) -> str:
    """Extract PMID from feedparser entry (id field or link)."""
    # PubMed RSS entries have id like "https://pubmed.ncbi.nlm.nih.gov/12345678/"
    raw_id = getattr(entry, "id", "") or getattr(entry, "link", "")
    parts = raw_id.rstrip("/").split("/")
    for part in reversed(parts):
        if part.isdigit():
            return part
    return raw_id  # fallback


def _parse_pubdate(entry: Any) -> str | None:
    if hasattr(entry, "published"):
        return entry.published
    if hasattr(entry, "updated"):
        return entry.updated
    return None


def _extract_abstract(entry: Any) -> str:
    """Best-effort abstract extraction from feedparser entry."""
    if hasattr(entry, "summary"):
        return entry.summary or ""
    if hasattr(entry, "description"):
        return entry.description or ""
    return ""


async def fetch_pi_rss(
    pi_entry: dict,
    session: AsyncSession,
    since_date: str | None = None,
) -> dict:
    """
    Fetch PubMed RSS for a single PI and store new papers in pi_content_chunks.

    Args:
        pi_entry: One entry from data/pi_pubmed_rss.json
        session: Async DB session
        since_date: ISO date string — skip papers older than this (optional)

    Returns:
        dict with keys: pi_id, papers, new_count, etag, last_pubdate
    """
    pi_id = pi_entry["pi_id"]
    rss_cfg = pi_entry["sources"]["pubmed_rss"]

    if not rss_cfg.get("enabled") or not rss_cfg.get("rss_url"):
        logger.warning("PI %s: pubmed_rss disabled or no URL — skipping", pi_id)
        return {"pi_id": pi_id, "papers": [], "new_count": 0, "etag": None, "last_pubdate": None}

    rss_url = rss_cfg["rss_url"]
    last_etag = rss_cfg.get("last_etag")

    headers = dict(_PUBMED_RSS_HEADERS)
    if last_etag:
        headers["If-None-Match"] = last_etag

    try:
        status, body_text, extra_hdr = await _pubmed_http_get(rss_url, headers)

        if status == 304:
            logger.info("PI %s: RSS not modified (304)", pi_id)
            return {"pi_id": pi_id, "papers": [], "new_count": 0, "etag": last_etag, "last_pubdate": None}

        if status >= 400:
            logger.error("PI %s: RSS HTTP %s", pi_id, status)
            return {"pi_id": pi_id, "papers": [], "new_count": 0, "etag": last_etag, "last_pubdate": None}

        new_etag = extra_hdr.get("etag") or None

    except (RuntimeError, OSError, FileNotFoundError) as exc:
        logger.error("PI %s: RSS fetch failed — %s", pi_id, exc)
        return {"pi_id": pi_id, "papers": [], "new_count": 0, "etag": last_etag, "last_pubdate": None}
    except httpx.HTTPError as exc:
        logger.error("PI %s: RSS fetch failed — %s", pi_id, exc)
        return {"pi_id": pi_id, "papers": [], "new_count": 0, "etag": last_etag, "last_pubdate": None}

    feed = feedparser.parse(body_text)
    entries = feed.entries or []

    since_dt: datetime | None = None
    if since_date:
        try:
            since_dt = datetime.fromisoformat(since_date).replace(tzinfo=timezone.utc)
        except ValueError:
            logger.warning("PI %s: invalid since_date %s — ignoring", pi_id, since_date)

    papers: list[dict] = []
    new_count = 0
    last_pubdate: str | None = None

    # Collect existing hashes to avoid re-inserting duplicates
    existing_hashes_result = await session.exec(
        select(PIContentChunk.content_hash).where(
            PIContentChunk.pi_id == pi_id,
            PIContentChunk.source_type == SourceType.pubmed_rss.value,
        )
    )
    existing_hashes: set[str] = set(existing_hashes_result.all())

    for entry in entries[: rss_cfg.get("items_displayed", 100)]:
        pmid = _extract_pmid(entry)
        content_hash = _make_content_hash(pmid)
        title = getattr(entry, "title", "") or ""
        abstract = _extract_abstract(entry)
        pubdate = _parse_pubdate(entry)
        link = getattr(entry, "link", rss_url)

        # Collect author names
        authors: list[str] = []
        if hasattr(entry, "authors"):
            authors = [a.get("name", "") for a in entry.authors if a.get("name")]
        elif hasattr(entry, "author"):
            authors = [entry.author]

        paper_dict = {
            "title": title,
            "abstract": abstract[:500] if abstract else "",
            "authors": authors,
            "doi": None,
            "pubdate": pubdate,
            "pmid": pmid,
            "link": link,
        }
        papers.append(paper_dict)
        if last_pubdate is None:
            last_pubdate = pubdate

        # Skip if already in DB
        if content_hash in existing_hashes:
            continue

        # Filter by since_date if provided
        if since_dt and pubdate:
            try:
                pub_dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                if pub_dt <= since_dt:
                    continue
            except Exception:
                pass

        chunk = PIContentChunk(
            pi_id=pi_id,
            source_type=SourceType.pubmed_rss.value,
            source_url=link,
            content_type=ContentType.paper_abstract.value,
            title=title,
            body=abstract,
            chunk_metadata={
                "pmid": pmid,
                "authors": authors,
                "pubdate": pubdate,
                "doi": None,
            },
            crawled_at=datetime.utcnow(),
            content_hash=content_hash,
        )
        session.add(chunk)
        new_count += 1

    if new_count > 0:
        await session.commit()

    await asyncio.sleep(_RATE_LIMIT_SECONDS)

    logger.info("PI %s: %d total papers, %d new stored", pi_id, len(papers), new_count)
    return {
        "pi_id": pi_id,
        "papers": papers,
        "new_count": new_count,
        "etag": new_etag or last_etag,
        "last_pubdate": last_pubdate,
    }

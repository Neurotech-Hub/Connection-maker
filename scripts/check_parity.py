"""
Pre-deploy smoke test for Connection Maker.
Validates local and production environments are equivalent.
Run: python scripts/check_parity.py

Exit code 1 if any check fails.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
results: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str = "") -> None:
    results.append((name, status, detail))
    icon = "[+]" if status == PASS else ("[-]" if status == FAIL else "[~]")
    print(f"  {icon} {name}: {detail}")


async def check_database() -> None:
    from api.db.database import init_db, AsyncSessionLocal
    from sqlmodel import text

    try:
        await init_db()
        async with AsyncSessionLocal() as session:
            await session.exec(text("SELECT 1"))
        db_url = os.getenv("DATABASE_URL", "")
        db_type = "PostgreSQL" if "postgresql" in db_url else "SQLite"
        record("Database", PASS, f"{db_type} connection OK")
        if "sqlite" in db_url:
            print("    NOTE: Render will use PostgreSQL — schema is identical via SQLModel")
    except Exception as e:
        record("Database", FAIL, str(e))


async def check_ollama() -> None:
    import httpx

    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{base_url}/api/tags")
        models = [m["name"] for m in resp.json().get("models", [])]
        if any(model.split(":")[0] in m for m in models):
            record("Ollama", PASS, f"{model} available at {base_url}")
        else:
            record("Ollama", FAIL, f"{model} not found. Available: {models}. Run: ollama pull {model}")
    except Exception as e:
        record("Ollama", FAIL, f"Cannot reach {base_url} — {e}. Is Ollama running?")


async def check_openai() -> None:
    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key or api_key == "sk-...":
        record("OpenAI", FAIL, "OPENAI_API_KEY not set in .env")
        return
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=api_key)
        completion = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=5,
        )
        record("OpenAI", PASS, f"gpt-4o-mini responds: {completion.choices[0].message.content!r}")
    except Exception as e:
        record("OpenAI", FAIL, str(e))


async def check_rss_feed() -> None:
    registry_path = Path("data/pi_pubmed_rss.json")
    if not registry_path.exists():
        record("RSS Feed", FAIL, "data/pi_pubmed_rss.json not found — run: python scripts/transform_pi_registry.py")
        return

    pis = json.loads(registry_path.read_text(encoding="utf-8"))
    enabled = [p for p in pis if p.get("enabled") and p["sources"]["pubmed_rss"].get("rss_url")]
    if not enabled:
        record("RSS Feed", FAIL, "No enabled PIs with RSS URLs in registry")
        return

    test_pi = enabled[0]
    import feedparser
    from api.agents.ingestion import _PUBMED_RSS_HEADERS, _pubmed_http_get

    rss_url = test_pi["sources"]["pubmed_rss"]["rss_url"]
    try:
        status, body_text, _ = await _pubmed_http_get(rss_url, dict(_PUBMED_RSS_HEADERS))
        if status >= 400:
            record("RSS Feed", FAIL, f"{test_pi['name']}: HTTP {status} (use curl path like ingestion)")
            return
        feed = feedparser.parse(body_text)
        count = len(feed.entries)
        record("RSS Feed", PASS if count > 0 else FAIL,
               f"{test_pi['name']}: {count} papers returned")
    except Exception as e:
        record("RSS Feed", FAIL, str(e))


async def check_persona_build() -> None:
    registry_path = Path("data/pi_pubmed_rss.json")
    if not registry_path.exists():
        record("Persona Build", SKIP, "registry not found")
        return

    pis = json.loads(registry_path.read_text(encoding="utf-8"))
    enabled = [p for p in pis if p.get("enabled") and p["sources"]["pubmed_rss"].get("rss_url")]
    if not enabled:
        record("Persona Build", SKIP, "no enabled PIs")
        return

    test_pi = enabled[0]

    try:
        from api.db.database import init_db, AsyncSessionLocal
        from api.agents.ingestion import fetch_pi_rss
        from api.agents.persona_builder import build_pi_persona
        from api.prompts.persona import REQUIRED_FIELDS

        await init_db()
        async with AsyncSessionLocal() as session:
            await fetch_pi_rss(pi_entry=test_pi, session=session)
            persona = await build_pi_persona(
                pi_id=test_pi["pi_id"],
                pi_name=test_pi["name"],
                institution=test_pi["institution"],
                department=test_pi["department"],
                session=session,
            )

        if persona is None:
            record("Persona Build", FAIL, "returned None — check Ollama logs")
            return

        missing = REQUIRED_FIELDS - set(persona.keys())
        if missing:
            record("Persona Build", FAIL, f"missing fields: {missing}")
        else:
            kw_count = len(persona.get("keywords", []))
            score = persona.get("collab_openness_score", 0)
            record("Persona Build", PASS, f"{test_pi['name']}: {kw_count} keywords, collab_score={score}")
    except Exception as e:
        record("Persona Build", FAIL, str(e))


async def check_relevancy() -> None:
    nth_path = Path("data/nth_persona.json")
    if not nth_path.exists():
        record("Relevancy Score", SKIP, "nth_persona.json not found")
        return

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key or api_key == "sk-...":
        record("Relevancy Score", SKIP, "OPENAI_API_KEY not set — skipping (costs ~$0.02)")
        return

    try:
        from api.db.database import init_db, AsyncSessionLocal
        from api.db.models import PIPersona
        from api.agents.relevancy import score_relevancy
        from sqlmodel import select

        nth_persona = json.loads(nth_path.read_text(encoding="utf-8"))

        await init_db()
        async with AsyncSessionLocal() as session:
            result = await session.exec(select(PIPersona).limit(1))
            persona_row = result.first()

        if not persona_row:
            record("Relevancy Score", SKIP, "no personas in DB yet — run persona build first")
            return

        persona_dict = {
            "pi_id": persona_row.pi_id,
            "name": persona_row.name,
            "research_focus": persona_row.research_focus,
            "methods": persona_row.methods,
            "keywords": persona_row.keywords,
            "funding_signals": persona_row.funding_signals,
            "collab_openness_score": persona_row.collab_openness_score,
            "notes": persona_row.notes,
        }

        async with AsyncSessionLocal() as session:
            result = await score_relevancy(
                pi_id=persona_row.pi_id,
                pi_persona=persona_dict,
                nth_persona=nth_persona,
                session=session,
            )

        if result and "match_score" in result:
            record("Relevancy Score", PASS,
                   f"{persona_row.name}: score={result['match_score']} priority={result.get('priority')}")
        else:
            record("Relevancy Score", FAIL, "no result returned")

    except Exception as e:
        record("Relevancy Score", FAIL, str(e))


async def check_db_roundtrip() -> None:
    try:
        from api.db.database import init_db, AsyncSessionLocal
        from api.db.models import PIPersona
        from sqlmodel import select
        from datetime import datetime

        await init_db()
        test_id = "parity_check_test_pi"

        async with AsyncSessionLocal() as session:
            row = PIPersona(
                pi_id=test_id,
                name="Parity Check Test",
                institution="Test University",
                department="Test Dept",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            session.add(row)
            await session.commit()

        async with AsyncSessionLocal() as session:
            result = await session.exec(select(PIPersona).where(PIPersona.pi_id == test_id))
            found = result.first()
            assert found is not None, "row not found after insert"
            assert found.name == "Parity Check Test"

        async with AsyncSessionLocal() as session:
            result = await session.exec(select(PIPersona).where(PIPersona.pi_id == test_id))
            row = result.first()
            if row:
                await session.delete(row)
                await session.commit()

        record("DB Roundtrip", PASS, "insert → read → delete OK")
    except Exception as e:
        record("DB Roundtrip", FAIL, str(e))


async def main() -> None:
    print("\n" + "=" * 60)
    print("Connection Maker — Environment Parity Check")
    print("=" * 60)

    print("\nChecking prerequisites...")
    await check_database()
    await check_ollama()
    await check_openai()

    print("\nChecking data & pipeline...")
    await check_rss_feed()
    await check_persona_build()
    await check_relevancy()
    await check_db_roundtrip()

    # Summary
    passed = sum(1 for _, s, _ in results if s == PASS)
    failed = sum(1 for _, s, _ in results if s == FAIL)
    skipped = sum(1 for _, s, _ in results if s == SKIP)

    print("\n" + "=" * 60)
    print(f"Results: {passed} passed  {failed} failed  {skipped} skipped")
    print("=" * 60)

    if failed > 0:
        print("\nFailed checks:")
        for name, status, detail in results:
            if status == FAIL:
                print(f"  [-] {name}: {detail}")
        sys.exit(1)
    else:
        print("\nAll checks passed.")


if __name__ == "__main__":
    asyncio.run(main())

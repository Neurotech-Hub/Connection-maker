"""
Phase 4 end-to-end test:
1. Fetch PubMed RSS for Adam Kepecs (first PI with a known-good RSS URL)
2. Store papers in pi_content_chunks
3. Build persona using Ollama
4. Print results

Run: python scripts/test_persona_builder.py
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

from api.db.database import init_db, AsyncSessionLocal
from api.agents.ingestion import fetch_pi_rss
from api.agents.persona_builder import build_pi_persona


async def main() -> None:
    print("=" * 60)
    print("Phase 4 End-to-End Test")
    print("=" * 60)

    # Initialize DB (idempotent)
    await init_db()

    # Load PI registry
    registry_path = Path("data/pi_pubmed_rss.json")
    pis = json.loads(registry_path.read_text(encoding="utf-8"))

    # Use Adam Kepecs as the test PI
    test_pi = next(p for p in pis if "kepecs" in p["pi_id"])
    print(f"\nTest PI: {test_pi['name']} ({test_pi['pi_id']})")
    print(f"RSS URL: {test_pi['sources']['pubmed_rss']['rss_url'][:60]}...")

    async with AsyncSessionLocal() as session:
        # Step 1: Fetch RSS
        print("\n[1/2] Fetching PubMed RSS...")
        result = await fetch_pi_rss(pi_entry=test_pi, session=session)
        print(f"  Papers returned: {len(result['papers'])}")
        print(f"  New papers stored: {result['new_count']}")
        if result["papers"]:
            print(f"  Latest title: {result['papers'][0]['title'][:80]}...")

        # Step 2: Build persona
        print(f"\n[2/2] Building persona with Ollama ({import_ollama_model()})...")
        persona = await build_pi_persona(
            pi_id=test_pi["pi_id"],
            pi_name=test_pi["name"],
            institution=test_pi["institution"],
            department=test_pi["department"],
            session=session,
        )

    if persona:
        print("\nPersona built successfully!")
        print(f"  Research focus: {persona.get('research_focus', [])}")
        print(f"  Keywords ({len(persona.get('keywords', []))}): {persona.get('keywords', [])[:5]}...")
        print(f"  Collab openness score: {persona.get('collab_openness_score')}")
        print(f"  Notes: {persona.get('notes', '')[:150]}")
    else:
        print("\nERROR: Persona build failed.")
        print("If step 1 returned 0 papers, fix RSS ingestion first (check logs above).")
        print("Otherwise ensure Ollama is reachable and the model exists: ollama list")
        sys.exit(1)

    print("\n" + "=" * 60)
    print("Phase 4 PASSED")
    print("=" * 60)


def import_ollama_model() -> str:
    import os
    from dotenv import load_dotenv
    load_dotenv()
    return os.getenv("OLLAMA_MODEL", "llama3.1:8b")


if __name__ == "__main__":
    asyncio.run(main())

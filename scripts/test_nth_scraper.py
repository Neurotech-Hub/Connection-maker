"""
Manual test for Neurotech Hub website scraper (crawl4ai BFS).

  python scripts/test_nth_scraper.py              # crawl + DB upserts only
  python scripts/test_nth_scraper.py --merge       # also merge into nth_persona.json via Ollama/GPT fallback

Uses the same crawl_nth_websites / update_nth_persona entry points as weekly_nth_scan.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# crawl4ai / Rich emit UTF-8 on Windows consoles that default to cp1252
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        pass

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")


async def _run(*, merge: bool) -> None:
    from api.db.database import init_db, AsyncSessionLocal
    from api.agents.nth_scraper import crawl_nth_websites, update_nth_persona

    await init_db()

    async with AsyncSessionLocal() as session:
        changed = await crawl_nth_websites(session)

    print(f"\nCrawl finished. Changed / new pages: {len(changed)}")
    for p in changed[:15]:
        print(f"  - {p['url'][:100]}{'...' if len(p['url']) > 100 else ''}")
    if len(changed) > 15:
        print(f"  ... and {len(changed) - 15} more")

    if not merge:
        print("\n(No --merge; nth_persona.json left unchanged.)")
        return

    updated = await update_nth_persona(changed)
    print(f"\nPersona merge: {'updated' if updated else 'skipped or failed'}")


def main() -> None:
    p = argparse.ArgumentParser(description="Test NTH crawler (see module docstring).")
    p.add_argument(
        "--merge",
        action="store_true",
        help="If pages changed, run Ollama/GPT merge into data/nth_persona.json.",
    )
    args = p.parse_args()
    asyncio.run(_run(merge=args.merge))


if __name__ == "__main__":
    main()

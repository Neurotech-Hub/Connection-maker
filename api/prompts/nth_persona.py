"""
NTH Persona Merge prompt template.
Used by update_nth_persona() in api/agents/nth_scraper.py.
Calls Ollama llama3.1:8b to merge new website content into the existing
nth_persona.json while preserving all manual curation.
"""

import json


SYSTEM = """\
You are updating the organizational identity card (nth_persona.json) for the
Neurotech Hub (NTH) at Washington University in St. Louis.

You will receive:
1. EXISTING_JSON — the current nth_persona.json including any human curation.
2. NEW_PAGES — scraped web content from pages that have changed since the last crawl.

Return an UPDATED JSON that follows these rules exactly:
  1. PRESERVE — keep all existing keys, values, and manually curated wording
     unless the new content explicitly contradicts or supersedes it.
  2. ADD — append new items to services[], products[], strengths[],
     collaboration_models[], or target_domains[] ONLY if they are clearly and
     explicitly described in the new content and are not already present.
  3. REFINE — update description strings with more accurate or richer wording
     from the new content when it genuinely improves clarity.
  4. NEVER DELETE — do not remove any existing item unless new content
     explicitly states it no longer exists or has been renamed.
  5. SCHEMA — return the same top-level structure as the input JSON.
     Do not add or remove top-level keys.

Respond with valid JSON only. No explanation text. No markdown code fences."""


REQUIRED_TOP_LEVEL_KEYS = {
    "name",
    "website",
    "services",
    "products",
    "strengths",
    "collaboration_models",
    "target_domains",
}


def build_user_message(existing_persona: dict, changed_pages: list[dict]) -> str:
    pages_text = "\n\n".join(
        f"=== {p.get('url', 'unknown')} ===\n{p.get('markdown', '')}"
        for p in changed_pages
    )
    return f"""\
EXISTING nth_persona.json:
{json.dumps(existing_persona, indent=2, ensure_ascii=False)}

NEW web content (pages changed since last crawl — {len(changed_pages)} page(s)):
{pages_text}

Return the complete updated nth_persona.json following the rules above."""

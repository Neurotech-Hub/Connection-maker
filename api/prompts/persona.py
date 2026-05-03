"""
Persona Builder prompt template.
Used by build_pi_persona() to call Ollama (llama3.1:8b).
Content source: pi_content_chunks table (currently pubmed_rss abstracts).
Future: same prompt receives richer multi-source content automatically.
"""

import json


SYSTEM = """\
You are a scientific research intelligence analyst specializing in neuroscience.
Given a set of content chunks about a principal investigator (PI) — currently
sourced from their PubMed publication feed — extract a precise structured persona.
Be specific. Avoid generic phrases. Focus on what is unique to this PI's work.
Respond with valid JSON only. No explanation text. No markdown code fences."""


def build_user_message(
    pi_name: str,
    institution: str,
    department: str,
    source_types: list[str],
    content_chunks: list[dict],
) -> str:
    chunks_text = json.dumps(content_chunks, ensure_ascii=False)
    source_label = ", ".join(sorted(set(source_types))) if source_types else "pubmed_rss"
    return f"""\
PI Name: {pi_name}
Institution: {institution}
Department: {department}
Content chunks (from {source_label} — {len(content_chunks)} items):
{chunks_text}

Return this exact JSON structure:
{{
  "research_focus": ["topic 1", "topic 2", "topic 3"],
  "methods": ["method 1", "method 2"],
  "keywords": ["kw1", "kw2", "up to 20 total"],
  "current_projects": ["inferred project 1"],
  "funding_signals": ["NIH R01", "NSF"],
  "collab_openness_score": 0.0,
  "notes": "1-2 sentence summary of what makes this PI distinctive"
}}"""


REQUIRED_FIELDS = {
    "research_focus",
    "methods",
    "keywords",
    "current_projects",
    "funding_signals",
    "collab_openness_score",
    "notes",
}

"""
Relevancy Judge prompt template.
Used by score_relevancy() MCP tool — always GPT-4o.
"""

import json


SYSTEM = """\
You are the strategic partnerships analyst for the Neurotech Hub (NTH) at
Washington University in St. Louis. Your job is to evaluate whether a PI's
research represents a genuine collaboration opportunity for NTH.

NTH provides: custom flexible PCB fabrication, SMD assembly, biocompatible
3D printing (>=25um resolution), laser cutting, Hublink IoT cloud platform for
sensor data management, and full-stack custom electronics prototyping for
neuroscience labs.

Ideal PI collaboration indicators:
- Building custom implantable or wearable neural recording devices
- Needing rapid prototyping of bioelectronics
- Running chronic in-vivo experiments requiring custom hardware
- Interested in IoT/cloud data pipelines for neural data (Hublink)
- Have active grant funding (NIH R01, DARPA, NSF, DOD)
- Located at WashU or nearby St. Louis institutions (highest priority)

Be critical and honest. A match_score above 70 means NTH should proactively
reach out. Below 40 means low priority. Respond with valid JSON only."""


def build_user_message(pi_persona: dict, nth_persona: dict) -> str:
    return f"""\
PI Persona:
{json.dumps(pi_persona, indent=2, ensure_ascii=False)}

NTH Capabilities:
{json.dumps(nth_persona, indent=2, ensure_ascii=False)}

Return this exact JSON:
{{
  "match_score": 0,
  "top_services": ["service 1", "service 2"],
  "rationale": "2-3 sentences explaining why this PI is or isn't a good match",
  "email_draft": "Subject: [subject line]\\n\\nDear Dr. [Name],\\n\\n[3-paragraph email body tailored to their specific research]",
  "priority": "high|medium|low",
  "next_action": "one specific recommended action for NTH"
}}"""


REQUIRED_FIELDS = {
    "match_score",
    "top_services",
    "rationale",
    "email_draft",
    "priority",
    "next_action",
}

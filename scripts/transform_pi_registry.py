"""
One-time script to transform RSS_Generator/pi_pubmed_rss.json (flat format)
into data/pi_pubmed_rss.json (multi-source schema with pi_id slugs).
"""

import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = ROOT / "RSS_Generator" / "pi_pubmed_rss.json"
DST = ROOT / "data" / "pi_pubmed_rss.json"


def slugify(name: str) -> str:
    """'Linda J. Richards' → 'richards_lj_washu'"""
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")
    # Split into parts: ["Linda", "J.", "Richards"]
    parts = name.strip().split()
    if not parts:
        return "unknown_washu"
    last = parts[-1].lower()
    last = re.sub(r"[^a-z0-9]", "", last)
    initials = "".join(
        re.sub(r"[^a-z]", "", p.lower())[0]
        for p in parts[:-1]
        if re.sub(r"[^a-z]", "", p.lower())
    )
    if initials:
        return f"{last}_{initials}_washu"
    return f"{last}_washu"


def infer_department(name: str) -> str:
    """Best-effort department assignment from known PI list."""
    dept_map = {
        "Chanda": "Neuroscience",
        "Gereau": "Anesthesiology",
        "Hershey": "Psychiatry",
        "Kipnis": "Pathology and Immunology",
        "Perlmutter": "Neurology",
        "Van Essen": "Neuroscience",
        "Burkhalter": "Neuroscience",
        "Dikranian": "Neuroscience",
        "Nonet": "Neuroscience",
        "Taghert": "Neuroscience",
        "Shaw": "Neuroscience",
        "Salkoff": "Neuroscience",
        "Snyder": "Neuroscience",
        "Zhao": "Neuroscience",
        "Richards": "Neuroscience",
        "Bagnall": "Neuroscience",
        "Cavalli": "Neuroscience",
        "Gabel": "Neuroscience",
        "Goodhill": "Neuroscience",
        "Holy": "Neuroscience",
        "Kepecs": "Neuroscience",
        "Monosov": "Neuroscience",
        "Oviedo": "Neuroscience",
        "Padoa-Schioppa": "Neuroscience",
        "Papouin": "Neuroscience",
        "Tavoni": "Neuroscience",
        "Franken": "Neuroscience",
        "Han": "Biomedical Engineering",
        "Huang": "Neuroscience",
        "Li": "Neuroscience",
        "Yi": "Biomedical Engineering",
        "Bauernfeind": "Neuroscience",
        "Prufrock": "Neuroscience",
        "Morhardt": "Neuroscience",
        "Pappas": "Neuroscience",
        "O'Malley": "Neuroscience",
        "OMalley": "Neuroscience",
    }
    for key, dept in dept_map.items():
        if key.lower() in name.lower():
            return dept
    return "Neuroscience"


def transform(src_path: Path, dst_path: Path) -> None:
    with open(src_path, encoding="utf-8") as f:
        pis = json.load(f)

    output = []
    seen_ids: dict[str, int] = {}

    for pi in pis:
        name = pi["name"]
        raw_id = slugify(name)

        # Handle duplicate slugs (e.g. two "Lawrence" PIs)
        if raw_id in seen_ids:
            seen_ids[raw_id] += 1
            pi_id = f"{raw_id}_{seen_ids[raw_id]}"
        else:
            seen_ids[raw_id] = 0
            pi_id = raw_id

        rss_url = pi.get("rss_url") or None

        entry = {
            "pi_id": pi_id,
            "name": name,
            "institution": "Washington University in St. Louis",
            "department": infer_department(name),
            "enabled": pi.get("enabled", True),
            "sources": {
                "pubmed_rss": {
                    "enabled": bool(rss_url),
                    "author_query": pi.get("author_query", ""),
                    "filters": pi.get("filters", "AND Washington University[ad]"),
                    "items_displayed": pi.get("items_displayed", 100),
                    "rss_url": rss_url,
                    "last_etag": None,
                    "last_scanned": None,
                },
                "lab_website": {
                    "enabled": False,
                    "url": None,
                    "last_crawled": None,
                },
                "google_scholar": {
                    "enabled": False,
                    "profile_id": None,
                },
                "orcid": {
                    "enabled": False,
                    "orcid_id": None,
                },
            },
            "tags": [],
            "notes": "",
        }
        output.append(entry)

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with open(dst_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Transformed {len(output)} PIs -> {dst_path}")
    no_rss = [e["name"] for e in output if not e["sources"]["pubmed_rss"]["rss_url"]]
    if no_rss:
        print(f"  WARNING: {len(no_rss)} PIs have no RSS URL: {no_rss}")
    else:
        print(f"  All {len(output)} PIs have RSS URLs.")


if __name__ == "__main__":
    transform(SRC, DST)

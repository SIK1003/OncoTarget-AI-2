"""
A plain-language evidence tier for each ranked target, with the reasons and the papers behind it.

The tier is about how much published support was retrieved, and of what kind. It is not a
clinical validity rating, and it never says a target works. The numeric score is left alone.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List

CLINICAL = {"Randomized controlled trial", "Clinical trial", "Systematic review / meta-analysis"}
OBSERVATIONAL = {"Observational study"}
_ORDER = {"Randomized controlled trial": 0, "Systematic review / meta-analysis": 1, "Clinical trial": 2,
          "Observational study": 3, "Preclinical study": 4, "Case report": 5, "Review / commentary": 6,
          "Study protocol": 7, "Unclassified": 8}
MAX_SOURCES = 8

TIERS = {
    "strong": ("Strong literature support",
               "Several independent papers, including clinical studies, point the same way. Still not clinical validation."),
    "moderate": ("Moderate literature support",
                 "More than one paper, with some clinical or observational evidence. Read the sources before relying on it."),
    "limited": ("Limited literature support",
                "Some published support was found, but it is thin or mostly not from patients."),
    "preliminary": ("Preliminary signal only",
                    "One paper, or only preclinical, case-report, review or unclassified evidence."),
    "none": ("No evidence found",
             "No retrieved paper supports this target. Absence here does not mean absence in the literature."),
}

REVIEWS_FILE = Path(__file__).resolve().parent / "data" / "expert_reviews.json"


@lru_cache(maxsize=2)
def _reviews(path: str, modified: float) -> Dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def expert_review(target: str) -> Dict[str, Any]:
    """Only a record someone actually wrote in backend/data/expert_reviews.json counts as a review."""
    if REVIEWS_FILE.is_file():
        entry = _reviews(str(REVIEWS_FILE), REVIEWS_FILE.stat().st_mtime).get(str(target).upper())
        if isinstance(entry, dict) and entry.get("reviewer") and entry.get("date"):
            return {"status": "reviewed", "reviewer": str(entry["reviewer"]), "date": str(entry["date"]),
                    "note": str(entry.get("note") or ""),
                    "text": f"Reviewed by {entry['reviewer']} on {entry['date']}."}
    return {"status": "not_reviewed", "text": "Not reviewed by an independent expert."}


def _mentions(finding: Dict[str, Any], target: str) -> bool:
    targets = finding.get("targets")
    return isinstance(targets, list) and target.upper() in {str(item).upper() for item in targets}


def _count(designs: Iterable[str]) -> str:
    designs = list(designs)
    clinical = sum(d in CLINICAL for d in designs)
    observational = sum(d in OBSERVATIONAL for d in designs)
    other = len(designs) - clinical - observational
    parts = []
    if clinical:
        parts.append(f"{clinical} clinical trial or review of trials" if clinical == 1 else f"{clinical} clinical trials or reviews of trials")
    if observational:
        parts.append(f"{observational} observational")
    if other:
        parts.append(f"{other} preclinical, case-report or other")
    return ", ".join(parts)


def target_tier(row: Dict[str, Any], findings: List[Any], contradictions: List[Any]) -> Dict[str, Any]:
    target = str(row.get("target") or "")
    papers: Dict[str, Dict[str, Any]] = {}
    for finding in findings or []:
        if isinstance(finding, dict) and _mentions(finding, target):
            key = str(finding.get("pmid") or finding.get("title") or len(papers))
            papers.setdefault(key, finding)
    designs = [str(p.get("study_design") or "Unclassified") for p in papers.values()]
    n = len(papers)
    clinical = sum(d in CLINICAL for d in designs)
    observational = sum(d in OBSERVATIONAL for d in designs)
    average = float(row.get("average_evidence_score") or 0)
    # The wording must be about this target: the paper has to list it AND the flagged sentence has to name it.
    flagged = [c for c in contradictions or [] if isinstance(c, dict)
               and target.upper() in {str(t).upper() for t in (c.get("targets") or [])}
               and re.search(rf"(?<![A-Za-z0-9]){re.escape(target)}(?![A-Za-z0-9])", str(c.get("passage") or ""), re.IGNORECASE)]

    if n == 0:
        key = "none"
    elif n >= 3 and clinical >= 1 and average >= 6:
        key = "strong"
    elif n >= 2 and (clinical or observational) and average >= 5:
        key = "moderate"
    elif clinical or observational or n >= 2:
        key = "limited"
    else:
        key = "preliminary"
    capped = key == "strong" and bool(flagged)
    if capped:
        key = "moderate"

    reasons = [f"{n} independent paper{'s' if n != 1 else ''} retrieved: {_count(designs)}."] if n else []
    if n:
        reasons.append(f"Average literature score {average:.1f} out of 10 across those papers.")
    caveats = ["Based on abstracts and titles only, not full text."]
    if n and not clinical:
        caveats.append("No clinical trial or review of trials was found among the retrieved papers.")
    if n == 1:
        caveats.append("Only one paper supports this target, so nothing has been cross-checked.")
    if flagged:
        count = len({str(c.get("pmid") or c.get("passage")) for c in flagged})
        caveats.append(f"{count} abstract{'s' if count != 1 else ''} {'contains' if count == 1 else 'contain'} wording that may report no effect. Read {'it' if count == 1 else 'them'} first.")
    if capped:
        caveats.append("The tier was lowered one step because of that wording.")
    caveats.append("This is a literature signal, not clinical validity or treatment guidance.")

    ordered = sorted(papers.values(), key=lambda p: (_ORDER.get(str(p.get("study_design") or "Unclassified"), 9),
                                                     -int(str(p.get("publication_year") or "0")[:4] or 0)))
    sources = []
    for paper in ordered[:MAX_SOURCES]:
        pmid = str(paper.get("pmid") or "")
        sources.append({"pmid": pmid or None, "year": str(paper.get("publication_year") or "") or None,
                        "journal": paper.get("journal") or None, "design": paper.get("study_design") or "Unclassified",
                        "title": str(paper.get("title") or "")[:200],
                        "url": paper.get("pubmed_url") or (f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None)})
    label, meaning = TIERS[key]
    return {"tier": key, "label": label, "meaning": meaning, "reasons": reasons, "caveats": caveats,
            "sources": sources, "sources_total": n, "review": expert_review(target)}

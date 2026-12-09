"""
Flag negative wording that is actually present in a retrieved abstract.

These are candidate passages for review, not adjudicated contradictions.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List


_CUES = (
    "no significant",
    "not significant",
    "did not",
    "failed to",
    "was not associated",
    "were not associated",
    "no association",
    "not associated",
    "lack of",
    "no evidence",
    "did not improve",
    "was not observed",
)


def contradictory_passages(text: str, pmid: str | None = None) -> List[Dict[str, Any]]:
    if not text or not str(text).strip():
        return []
    sentences = re.split(r"(?<=[.!?])\s+", str(text).strip())
    found = []
    for sentence in sentences:
        lowered = sentence.casefold()
        hits = [cue for cue in _CUES if cue in lowered]
        if not hits:
            continue
        found.append(
            {
                "passage": sentence.strip(),
                "cues": hits,
                "pmid": pmid,
                "classification": (
                    "Possible negative or contradictory wording in the source abstract. "
                    "This is not an adjudicated contradiction."
                ),
            }
        )
    return found


def collect_contradictions(findings: List[Any]) -> List[Dict[str, Any]]:
    rows = []
    for finding in findings or []:
        if not isinstance(finding, dict):
            continue
        pmid = str(finding.get("pmid") or "").strip() or None
        for passage in contradictory_passages(str(finding.get("abstract") or ""), pmid):
            passage["title"] = finding.get("title")
            passage["targets"] = finding.get("targets") if isinstance(finding.get("targets"), list) else []
            rows.append(passage)
    return rows

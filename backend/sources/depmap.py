"""Gene dependency from a summary the operator builds from a public Broad DepMap release (CC BY 4.0)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from backend.sources.base import Source, env


@lru_cache(maxsize=2)
def _load(path: str, modified: float) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _needs() -> str:
    path = env("DEPMAP_SUMMARY_PATH")
    if path and Path(path).is_file():
        return ""
    return ("Download CRISPRGeneEffect.csv from a Broad DepMap public release, run "
            "scripts/build_depmap_summary.py and set DEPMAP_SUMMARY_PATH.")


def depmap(gene: str) -> List[Dict[str, Any]]:
    path = Path(env("DEPMAP_SUMMARY_PATH"))
    data = _load(str(path), path.stat().st_mtime)
    row = data["genes"].get(gene)
    return [{**row, "release": data.get("release"), "threshold": data.get("threshold"),
             "url": f"https://depmap.org/portal/gene/{gene}"}] if row else []


SOURCES = [
    Source("depmap", "DepMap (Broad)", "gene dependency", "CC BY 4.0 (Broad public releases).",
           "https://depmap.org", depmap, _needs,
           note="Use Broad files only, and check the licence shown beside the file you download."),
]

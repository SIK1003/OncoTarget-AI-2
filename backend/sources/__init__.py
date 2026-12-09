"""Enrichment from openly licensed databases, and corroboration of extracted drug-target links."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterable, List, Optional

from backend.sources import depmap, open_sources
from backend.sources.base import Source

REGISTRY: Dict[str, Source] = {s.key: s for s in open_sources.SOURCES + depmap.SOURCES}
# Sources that state which drugs act on a gene.
DRUG_SOURCES = ("civic", "chembl", "dgidb")


def catalogue() -> List[Dict[str, Any]]:
    return [source.describe() for source in REGISTRY.values()]


def enrich(genes: Iterable[str], keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    chosen = [REGISTRY[k] for k in (keys or REGISTRY)]
    genes = list(genes)
    jobs = [(source, gene) for gene in genes for source in chosen]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda job: job[0].lookup(job[1]), jobs))
    return {
        "genes": {gene: [r for r in results if r["gene"] == gene] for gene in genes},
        "limitations": [
            "Records are copied from each database. An empty or missing source is not evidence of absence.",
            "Research use only. Not a treatment recommendation.",
        ],
    }


def _same_drug(name: str, other: str) -> bool:
    """'OSIMERTINIB MESYLATE' is osimertinib; 'TRASTUZUMAB DERUXTECAN' is not trastuzumab."""
    salts = r"\b(?:mesylate|mesilate|hydrochloride|dimaleate|maleate|ditosylate|tosylate|succinate|citrate|sulfate|phosphate|sodium|potassium|anhydrous)\b"
    clean = lambda v: " ".join(re.sub(salts, " ", str(v).lower()).split())
    return clean(name) == clean(other)


def corroborate(gene: str, drug: str) -> Dict[str, Any]:
    """Which curated databases also connect this drug with this gene."""
    results = [REGISTRY[k].lookup(gene) for k in DRUG_SOURCES]
    support, checked = [], []
    for result in results:
        if result["status"] not in ("ok", "empty"):
            continue
        checked.append(result["source"])
        for record in result["records"]:
            if result["source"] == "civic":
                # Only supporting predictive evidence of sensitivity counts.
                match = (record.get("evidence_type") == "PREDICTIVE" and record.get("direction") == "SUPPORTS"
                         and "SENSITIVITY" in str(record.get("significance"))
                         and any(_same_drug(t, drug) for t in record["therapies"]))
            else:
                match = _same_drug(record.get("drug", ""), drug)
            if match:
                support.append({"source": result["source"], "record": record})
                break
    if support:
        status = "corroborated"
    elif checked:
        status = "not_found_in_checked_sources"
    else:
        status = "not_checked"
    return {"gene": gene, "drug": drug, "status": status, "checked": checked, "support": support,
            "note": "A database match supports the pairing. It does not verify this paper's claim."}

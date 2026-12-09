"""Live sources published under open licences. Attribution is required."""
from __future__ import annotations

import re
from typing import Any, Dict, List

from backend import pathways
from backend.sources.base import (
    Source, SourceError, graphql, request_json, request_text)
from backend.structures import lookup_uniprot

CIVIC_URL = "https://civicdb.org/api/graphql"
DGIDB_URL = "https://dgidb.org/api/graphql"
CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
SIGNOR_URL = "https://signor.uniroma2.it/getData.php"

CIVIC_QUERY = """
query Evidence($name: String!) {
  evidenceItems(molecularProfileName: $name, status: ACCEPTED, first: 100) {
    nodes {
      id evidenceType evidenceLevel evidenceDirection significance
      molecularProfile { name }
      disease { name }
      therapies { name }
      source { citationId sourceType }
    }
  }
}
"""

DGIDB_QUERY = """
query Interactions($genes: [String!]) {
  genes(names: $genes) {
    nodes { name interactions { drug { name conceptId } interactionTypes { type } sources { fullName } } }
  }
}
"""

# DGIdb aggregates dozens of databases under different terms. Only claims from these
# openly licensed ones are shown; any other or unrecognised upstream is dropped.
OPEN_UPSTREAM = re.compile(
    r"\bcivic\b|\bchembl|guide ?to ?pharmacology|\bpharmgkb\b|\bclinpgx\b|pharmacogenomics knowledge ?base|\bfda\b",
    re.IGNORECASE)


def civic(gene: str) -> List[Dict[str, Any]]:
    data = graphql(CIVIC_URL, CIVIC_QUERY, {"name": gene})
    # The name filter is a substring match, so keep profiles that name this gene exactly.
    word = re.compile(r"(?<![A-Za-z0-9])" + re.escape(gene) + r"(?![A-Za-z0-9])", re.IGNORECASE)
    records = []
    for node in data["evidenceItems"]["nodes"]:
        profile = (node.get("molecularProfile") or {}).get("name") or ""
        if not word.search(profile):
            continue
        source = node.get("source") or {}
        records.append({
            "id": f"EID{node['id']}",
            "molecular_profile": profile,
            "disease": (node.get("disease") or {}).get("name"),
            "therapies": [t["name"] for t in node.get("therapies") or [] if t.get("name")],
            "evidence_type": node.get("evidenceType"),
            "evidence_level": node.get("evidenceLevel"),
            "direction": node.get("evidenceDirection"),
            "significance": node.get("significance"),
            "pmid": source.get("citationId") if source.get("sourceType") == "PUBMED" else None,
            "url": f"https://civicdb.org/evidence/{node['id']}",
        })
    records.sort(key=lambda r: (str(r["evidence_level"] or "Z"), r["id"]))
    return records


def dgidb(gene: str) -> List[Dict[str, Any]]:
    data = graphql(DGIDB_URL, DGIDB_QUERY, {"genes": [gene]})
    records = []
    for node in data["genes"]["nodes"]:
        if str(node.get("name", "")).upper() != gene:
            continue
        for item in node.get("interactions") or []:
            named = [s.get("fullName") for s in item.get("sources") or [] if s.get("fullName")]
            sources = [s for s in named if OPEN_UPSTREAM.search(s)]
            if not sources:
                continue
            # Interaction types are merged across upstreams, so keep them only when all are open.
            types = item.get("interactionTypes") or [] if len(sources) == len(named) else []
            drug = item.get("drug") or {}
            if drug.get("name"):
                records.append({
                    "drug": drug["name"], "concept_id": drug.get("conceptId"),
                    "interaction_types": [t["type"] for t in types if t.get("type")],
                    "reported_by": sources,
                })
    records.sort(key=lambda r: (-len(r["reported_by"]), r["drug"]))
    return records


def chembl(gene: str) -> List[Dict[str, Any]]:
    targets = request_json("get", f"{CHEMBL}/target.json", params={
        "target_synonym__iexact": gene, "organism": "Homo sapiens",
        "target_type": "SINGLE PROTEIN", "limit": 5}).get("targets") or []
    exact = [t for t in targets if any(
        str(s.get("component_synonym", "")).upper() == gene and s.get("syn_type") == "GENE_SYMBOL"
        for c in t.get("target_components") or [] for s in c.get("target_component_synonyms") or [])]
    if not exact:
        return []
    target_id = exact[0]["target_chembl_id"]
    mechanisms = request_json("get", f"{CHEMBL}/mechanism.json", params={
        "target_chembl_id": target_id, "limit": 100}).get("mechanisms") or []
    ids = sorted({m["molecule_chembl_id"] for m in mechanisms if m.get("molecule_chembl_id")})
    names: Dict[str, Dict[str, Any]] = {}
    for start in range(0, len(ids), 50):
        batch = request_json("get", f"{CHEMBL}/molecule.json", params={
            "molecule_chembl_id__in": ",".join(ids[start:start + 50]), "limit": 50})
        names.update({m["molecule_chembl_id"]: m for m in batch.get("molecules") or []})
    records = []
    for item in mechanisms:
        molecule = names.get(item.get("molecule_chembl_id"), {})
        records.append({
            "drug": molecule.get("pref_name") or item.get("molecule_chembl_id"),
            "molecule_chembl_id": item.get("molecule_chembl_id"),
            "target_chembl_id": target_id,
            "mechanism": item.get("mechanism_of_action"),
            "action_type": item.get("action_type"),
            "max_phase": item.get("max_phase"),
            "url": f"https://www.ebi.ac.uk/chembl/explore/compound/{item.get('molecule_chembl_id')}",
        })
    records.sort(key=lambda r: (-float(r["max_phase"] or 0), str(r["drug"])))
    return records


# getData.php returns tab-separated rows without a header, in this order.
SIGNOR_COLUMNS = (
    "entitya typea ida databasea entityb typeb idb databaseb effect mechanism residue sequence tax_id "
    "cell_data tissue_data modulator_complex target_complex modificationa modaseq modificationb modbseq "
    "pmid direct notes annotator sentence signor_id score").split()


def signor(gene: str) -> List[Dict[str, Any]]:
    entry = lookup_uniprot(gene)
    if not entry or not entry.get("accession"):
        return []
    text = request_text("get", SIGNOR_URL, params={"organism": "9606", "id": entry["accession"]})
    records = []
    for line in text.splitlines():
        cells = line.split("\t")
        if len(cells) < 27 or cells[0].upper() == "ENTITYA":
            continue
        row = dict(zip(SIGNOR_COLUMNS, cells))
        if entry["accession"] not in (row["ida"], row["idb"]):
            raise SourceError("Unexpected SIGNOR column layout.")
        records.append({
            "regulator": row["entitya"], "target": row["entityb"], "effect": row["effect"],
            "mechanism": row["mechanism"], "pmid": row["pmid"] if row["pmid"].isdigit() else None,
            "direct": row["direct"], "score": row.get("score"), "signor_id": row.get("signor_id"),
        })
    if text.strip() and not records and "no result" not in text.lower():
        raise SourceError("SIGNOR returned an unreadable response.")
    records.sort(key=lambda r: -_number(r["score"]))
    return records


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def reactome(gene: str) -> List[Dict[str, Any]]:
    result = pathways.resolve_pathways(gene)
    if result.get("status") == "unavailable":
        raise SourceError("Reactome could not be reached.")
    return [{"id": p["st_id"], "name": p["name"], "url": p["source_url"]} for p in result.get("pathways") or []]


SOURCES = [
    Source("reactome", "Reactome", "pathway", "CC0 / CC BY 4.0.", "https://reactome.org", reactome),
    Source("civic", "CIViC", "clinical evidence", "Public domain (CC0).", "https://civicdb.org", civic),
    Source("signor", "SIGNOR", "signalling", "CC BY 4.0.", "https://signor.uniroma2.it", signor),
    Source("chembl", "ChEMBL", "drug mechanism", "CC BY-SA 3.0.", "https://www.ebi.ac.uk/chembl/", chembl,
           note="Share-alike applies if you redistribute ChEMBL data."),
    Source("dgidb", "DGIdb", "drug-gene interaction", "Openly licensed upstream sources only; their attribution and share-alike terms apply.",
           "https://dgidb.org", dgidb,
           note="Shows claims from CIViC, ChEMBL, Guide to Pharmacology, PharmGKB/ClinPGx and FDA only."),
]

"""
Resolve experimental structures for a gene symbol.

A structure is returned only when UniProt identifies the human gene and
PDBe lists best structures under that exact accession. Title text search
is not used. Nothing is substituted when validation fails.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import requests

from backend.extractor import TARGET_ALIASES


UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
PDBE_BEST = "https://www.ebi.ac.uk/pdbe/api/mappings/best_structures/{accession}"
PDBE_SUMMARY = "https://www.ebi.ac.uk/pdbe/api/pdb/entry/summary/{pdb_id}"
PDBE_LIGANDS = "https://www.ebi.ac.uk/pdbe/api/pdb/entry/ligand_monomers/{pdb_id}"

_PDB_ID = re.compile(r"^[0-9][A-Za-z0-9]{3}$")
_GENE = re.compile(r"^[A-Za-z][A-Za-z0-9]{1,14}(?:-[0-9]{1,2})?$")  # e.g. NKX2-1
_CACHE: Dict[str, Any] = {}
_CACHE_TTL = 60 * 60


def accepted_gene_symbols(symbol: str) -> set:
    """Official symbols and aliases already maintained by the extractor."""
    raw = str(symbol or "").strip()
    key = raw.upper()
    accepted = {key}
    if key in TARGET_ALIASES:
        accepted.update(alias.upper() for alias in TARGET_ALIASES[key])
    for name, aliases in TARGET_ALIASES.items():
        upper_aliases = {alias.upper() for alias in aliases}
        if key == name or key in upper_aliases:
            accepted.add(name)
            accepted.update(upper_aliases)
    return {item for item in accepted if item}


def normalize_gene_symbol(symbol: str) -> str:
    text = str(symbol or "").strip()
    if not _GENE.match(text):
        raise ValueError("Gene symbol format is not valid.")
    return text.upper()


def uniprot_gene_names(entry: Dict[str, Any]) -> List[str]:
    names: List[str] = []
    for gene in entry.get("genes") or []:
        if not isinstance(gene, dict):
            continue
        primary = (gene.get("geneName") or {}).get("value")
        if primary:
            names.append(str(primary))
        for synonym in gene.get("synonyms") or []:
            if isinstance(synonym, dict) and synonym.get("value"):
                names.append(str(synonym["value"]))
    return names


def entry_matches_gene(entry: Dict[str, Any], symbol: str) -> bool:
    accepted = accepted_gene_symbols(symbol)
    found = {name.upper() for name in uniprot_gene_names(entry)}
    return bool(accepted & found)


def validate_best_structures(payload: Any, accession: str) -> List[Dict[str, Any]]:
    """Accept rows only from the object key equal to the requested accession."""
    if not isinstance(payload, dict):
        return []
    matched_key = None
    for key in payload:
        if str(key).upper() == str(accession).upper():
            matched_key = key
            break
    if matched_key is None:
        return []
    rows = payload.get(matched_key)
    if not isinstance(rows, list):
        return []
    structures = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        pdb_id = str(row.get("pdb_id") or "").strip()
        if not _PDB_ID.match(pdb_id):
            continue
        structures.append(
            {
                "pdb_id": pdb_id.upper(),
                "chain_id": row.get("chain_id"),
                "experimental_method": row.get("experimental_method"),
                "resolution": row.get("resolution"),
                "coverage": row.get("coverage"),
                "unp_start": row.get("unp_start"),
                "unp_end": row.get("unp_end"),
                "tax_id": row.get("tax_id"),
                "mapping_accession": str(matched_key),
                "mapping_source": "PDBe best_structures",
            }
        )
    return structures


def _cache_get(key: str):
    item = _CACHE.get(key)
    if not item:
        return None
    if time.time() - item["stored_at"] > _CACHE_TTL:
        _CACHE.pop(key, None)
        return None
    return item["value"]


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = {"stored_at": time.time(), "value": value}


def _get_json(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
    response = requests.get(
        url,
        params=params,
        timeout=(10, 25),
        headers={"User-Agent": "OncoTarget-AI/2.2 (structure resolution)", "Accept": "application/json"},
    )
    response.raise_for_status()
    return response.json()


def lookup_uniprot(symbol: str) -> Optional[Dict[str, Any]]:
    accepted = sorted(accepted_gene_symbols(symbol))
    # Query the requested symbol. Alias acceptance happens on the returned record.
    payload = _get_json(
        UNIPROT_SEARCH,
        {
            "query": f"(gene_exact:{symbol}) AND (organism_id:9606) AND (reviewed:true)",
            "fields": "accession,gene_names,protein_name,organism_name,xref_ensembl",
            "format": "json",
            "size": 5,
        },
    )
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        return None
    for entry in results:
        if isinstance(entry, dict) and entry_matches_gene(entry, symbol):
            names = uniprot_gene_names(entry)
            official = names[0] if names else symbol
            protein = (
                ((entry.get("proteinDescription") or {}).get("recommendedName") or {})
                .get("fullName", {})
                .get("value")
            )
            ensembl = []
            for xref in ((entry.get("uniProtKBCrossReferences") or [])):
                if isinstance(xref, dict) and xref.get("database") == "Ensembl" and xref.get("id"):
                    ensembl.append(xref["id"])
            return {
                "accession": entry.get("primaryAccession"),
                "gene_symbol": official,
                "gene_names": names,
                "accepted_symbols": accepted,
                "protein_name": protein,
                "organism": ((entry.get("organism") or {}).get("scientificName")),
                "ensembl_ids": ensembl,
                "source_url": f"https://www.uniprot.org/uniprotkb/{entry.get('primaryAccession')}",
            }
    return None


def _summary_for(pdb_id: str) -> Dict[str, Any]:
    try:
        payload = _get_json(PDBE_SUMMARY.format(pdb_id=pdb_id.lower()))
    except requests.RequestException:
        return {}
    if not isinstance(payload, dict):
        return {}
    rows = payload.get(pdb_id.lower()) or payload.get(pdb_id.upper())
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0]
    return {}


def _ligands_for(pdb_id: str) -> List[Dict[str, Any]]:
    try:
        payload = _get_json(PDBE_LIGANDS.format(pdb_id=pdb_id.lower()))
    except requests.RequestException:
        return []
    if not isinstance(payload, dict):
        return []
    rows = payload.get(pdb_id.lower()) or payload.get(pdb_id.upper()) or []
    ligands = []
    if not isinstance(rows, list):
        return []
    for row in rows:
        if not isinstance(row, dict):
            continue
        chem = row.get("chem_comp_id") or row.get("chem_comp_ids")
        ligands.append(
            {
                "ligand_id": chem,
                "name": row.get("chem_comp_name"),
                "context": (
                    "Recorded in this PDB entry. "
                    "Presence in the coordinate file is not a clinical binding claim."
                ),
                "source": "PDBe ligand_monomers",
            }
        )
    return ligands


def resolve_structures(symbol: str, limit: int = 8) -> Dict[str, Any]:
    try:
        gene = normalize_gene_symbol(symbol)
    except ValueError as exc:
        return {
            "status": "invalid_target",
            "message": str(exc),
            "structures": [],
        }

    cached = _cache_get(f"struct:{gene}:{limit}")
    if cached is not None:
        return cached

    try:
        identity = lookup_uniprot(gene)
    except requests.RequestException as exc:
        result = {
            "status": "unavailable",
            "message": "UniProt could not be reached. No structure is shown.",
            "error": str(exc),
            "structures": [],
        }
        return result

    if not identity or not identity.get("accession"):
        result = {
            "status": "not_found",
            "message": "No verified matching structure was found for this target.",
            "detail": "No reviewed human UniProt entry matched this gene symbol.",
            "structures": [],
        }
        _cache_set(f"struct:{gene}:{limit}", result)
        return result

    accession = identity["accession"]
    try:
        payload = _get_json(PDBE_BEST.format(accession=accession))
    except requests.RequestException as exc:
        return {
            "status": "unavailable",
            "message": "PDBe could not be reached. No structure is shown.",
            "error": str(exc),
            "identity": identity,
            "structures": [],
        }

    rows = validate_best_structures(payload, accession)[: max(1, min(limit, 12))]
    if not rows:
        result = {
            "status": "not_found",
            "message": "No verified matching structure was found for this target.",
            "detail": "PDBe did not return a best-structure mapping for the matched UniProt accession.",
            "identity": identity,
            "structures": [],
        }
        _cache_set(f"struct:{gene}:{limit}", result)
        return result

    ids = [row["pdb_id"] for row in rows]
    with ThreadPoolExecutor(max_workers=6) as pool:
        summaries = dict(zip(ids, pool.map(_summary_for, ids)))
        ligand_map = dict(zip(ids, pool.map(_ligands_for, ids)))

    structures = []
    for row in rows:
        summary = summaries[row["pdb_id"]]
        ligands = ligand_map[row["pdb_id"]]
        pdb_id = row["pdb_id"]
        structures.append(
            {
                **row,
                "protein_name": identity.get("protein_name"),
                "gene_symbol": identity.get("gene_symbol"),
                "uniprot_accession": accession,
                "organism": summary.get("organism_scientific_name") or identity.get("organism"),
                "experimental_method": summary.get("experimental_method") or row.get("experimental_method"),
                "resolution": summary.get("resolution") if summary.get("resolution") is not None else row.get("resolution"),
                "title": summary.get("title"),
                "ligands": ligands,
                "missing_residue_note": (
                    "Coverage is the UniProt span mapped by PDBe. "
                    "Unmapped residues are not present in this coordinate selection."
                ),
                "pdb_url": f"https://www.rcsb.org/structure/{pdb_id}",
                "download_url": f"https://files.rcsb.org/download/{pdb_id}.pdb",
                "limitations": [
                    "Structure identity was checked by UniProt gene match and PDBe accession mapping.",
                    "Ligands are those deposited with the entry, not evidence of clinical activity.",
                    "A structure does not by itself establish a therapeutic target.",
                ],
            }
        )

    result = {
        "status": "ok",
        "message": "Structures are limited to PDBe mappings for the matched UniProt accession.",
        "identity": identity,
        "structures": structures,
    }
    _cache_set(f"struct:{gene}:{limit}", result)
    return result

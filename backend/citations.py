"""Validate citation identifiers against retrieved source records."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional


_PMID = re.compile(r"^\d{1,9}$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)


def _norm_pmid(value: Any) -> str:
    return str(value or "").strip()


def _norm_doi(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text, flags=re.IGNORECASE)
    return text


def validate_citation(record: Any, source_records: Iterable[Any]) -> Dict[str, Any]:
    """
    A PMID or DOI is valid only when it appears on a source record
    that also has a non-empty title. Identifiers are never invented.
    """
    if not isinstance(record, dict):
        return {
            "valid": False,
            "reason": "Citation record is missing.",
            "pmid": None,
            "doi": None,
            "source_url": None,
        }

    pmid = _norm_pmid(record.get("pmid"))
    doi = _norm_doi(record.get("doi"))
    sources = [item for item in source_records if isinstance(item, dict)]

    matched: Optional[Dict[str, Any]] = None
    if pmid:
        if not _PMID.match(pmid):
            return {
                "valid": False,
                "reason": "PMID format is not numeric.",
                "pmid": pmid,
                "doi": doi or None,
                "source_url": None,
            }
        for source in sources:
            if _norm_pmid(source.get("pmid")) == pmid:
                matched = source
                break
        if matched is None:
            return {
                "valid": False,
                "reason": "PMID was not found on a retrieved source record.",
                "pmid": pmid,
                "doi": doi or None,
                "source_url": None,
            }
    elif doi:
        if not _DOI.match(doi):
            return {
                "valid": False,
                "reason": "DOI format was not recognized.",
                "pmid": None,
                "doi": doi,
                "source_url": None,
            }
        for source in sources:
            if _norm_doi(source.get("doi")).casefold() == doi.casefold():
                matched = source
                break
        if matched is None:
            return {
                "valid": False,
                "reason": "DOI was not found on a retrieved source record.",
                "pmid": None,
                "doi": doi,
                "source_url": None,
            }
    else:
        return {
            "valid": False,
            "reason": "No PMID or DOI was present.",
            "pmid": None,
            "doi": None,
            "source_url": None,
        }

    title = str(matched.get("title") or "").strip()
    if not title:
        return {
            "valid": False,
            "reason": "Source record has no title.",
            "pmid": _norm_pmid(matched.get("pmid")) or None,
            "doi": _norm_doi(matched.get("doi")) or None,
            "source_url": None,
        }

    source_url = matched.get("pubmed_url") or matched.get("url")
    if not source_url and matched.get("pmid"):
        source_url = f"https://pubmed.ncbi.nlm.nih.gov/{_norm_pmid(matched.get('pmid'))}/"
    source_doi = _norm_doi(matched.get("doi"))
    if doi and not source_doi:
        doi_status = "DOI was not on the source record and is omitted."
        doi_out = None
    elif doi and source_doi.casefold() != doi.casefold():
        doi_status = "Submitted DOI does not match the source record; the record DOI is shown."
        doi_out = source_doi
    else:
        doi_status = "DOI matches the source record." if doi else "No DOI on the source record."
        doi_out = _norm_doi(matched.get("doi")) or None

    return {
        "valid": True,
        "reason": "Identifier matched a retrieved source record with a title. " + doi_status,
        "pmid": _norm_pmid(matched.get("pmid")) or None,
        "doi": doi_out,
        "title": title,
        "authors": matched.get("authors") if isinstance(matched.get("authors"), list) else [],
        "publication_year": matched.get("publication_year") or None,
        "source_url": source_url,
        "abstract_only": bool(matched.get("abstract_only", True)),
    }


def citation_validity_rate(records: List[Any], sources: List[Any]) -> Dict[str, Any]:
    if not records:
        return {"measured": False, "reason": "No citation records were supplied."}
    checks = [validate_citation(record, sources) for record in records]
    valid = sum(1 for item in checks if item["valid"])
    return {
        "measured": True,
        "records": len(checks),
        "valid": valid,
        "citation_validity_rate": round(valid / len(checks), 4),
    }

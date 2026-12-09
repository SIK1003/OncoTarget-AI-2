"""
Reactome pathway relationships.

Edges are created only from input and output participants of contained
events returned by the Reactome Content Service. No edges are inferred.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List
from urllib.parse import quote

import requests


SEARCH_URL = "https://reactome.org/ContentService/search/query"
EVENTS_URL = "https://reactome.org/ContentService/data/pathway/{st_id}/containedEvents"
EVENT_URL = "https://reactome.org/ContentService/data/query/{st_id}"

_CACHE: Dict[str, Any] = {}
_TTL = 60 * 60


def _cached(key: str):
    item = _CACHE.get(key)
    if not item:
        return None
    if time.time() - item["at"] > _TTL:
        _CACHE.pop(key, None)
        return None
    return item["value"]


def _store(key: str, value: Any) -> None:
    _CACHE[key] = {"at": time.time(), "value": value}


def _get(url: str, params: Dict[str, Any] | None = None) -> Any:
    response = requests.get(
        url,
        params=params,
        timeout=(10, 30),
        headers={"Accept": "application/json", "User-Agent": "OncoTarget-AI/2.2"},
    )
    response.raise_for_status()
    return response.json()


def _flatten_results(search: Any) -> List[Dict[str, Any]]:
    """Reactome clustered search groups hits as results[].entries[]."""
    rows: List[Dict[str, Any]] = []
    results = search.get("results") if isinstance(search, dict) else None
    for item in results if isinstance(results, list) else []:
        if not isinstance(item, dict):
            continue
        entries = item.get("entries")
        for row in entries if isinstance(entries, list) else [item]:
            if isinstance(row, dict) and row.get("stId"):
                name = str(row.get("name") or "")
                for tag in ('<span class="highlighting" >', '<span class="highlighting">', "</span>"):
                    name = name.replace(tag, "")
                rows.append({**row, "name": name})
    return rows


def _participant_name(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return str(item.get("displayName") or item.get("name") or "").split("[")[0].strip()


def edges_from_event(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Curated Reactome relationships for one event. Empty if participants are absent."""
    if not isinstance(event, dict):
        return []
    inputs = [_participant_name(item) for item in event.get("input") or []]
    outputs = [_participant_name(item) for item in event.get("output") or []]
    inputs = [item for item in inputs if item]
    outputs = [item for item in outputs if item]
    reaction = str(event.get("displayName") or event.get("stId") or "Reactome event")
    schema = event.get("schemaClass") or "Event"
    edges = []
    for source in inputs:
        edges.append(
            {
                "source": source,
                "target": reaction,
                "relation": "input of",
                "evidence_class": "Curated database relationship",
                "source_database": "Reactome",
                "schema_class": schema,
                "event_id": event.get("stId"),
            }
        )
    for product in outputs:
        edges.append(
            {
                "source": reaction,
                "target": product,
                "relation": "output of",
                "evidence_class": "Curated database relationship",
                "source_database": "Reactome",
                "schema_class": schema,
                "event_id": event.get("stId"),
            }
        )
    return edges


def resolve_pathways(gene: str, event_limit: int = 8) -> Dict[str, Any]:
    from backend.structures import normalize_gene_symbol

    try:
        symbol = normalize_gene_symbol(gene)
    except ValueError as exc:
        return {"status": "invalid_target", "message": str(exc), "pathways": [], "edges": []}

    cached = _cached(symbol)
    if cached is not None:
        return cached

    try:
        search = _get(
            SEARCH_URL,
            {"query": symbol, "species": "Homo sapiens", "types": "Pathway", "cluster": "true"},
        )
    except requests.RequestException as exc:
        return {
            "status": "unavailable",
            "message": "Reactome could not be reached. No pathway edges are shown.",
            "error": str(exc),
            "pathways": [],
            "edges": [],
        }

    results = _flatten_results(search)
    if not isinstance(results, list) or not results:
        result = {
            "status": "not_found",
            "message": "No curated Reactome pathway was returned for this gene symbol.",
            "pathways": [],
            "edges": [],
        }
        _store(symbol, result)
        return result

    pathways = []
    for row in results[:6]:
        if not isinstance(row, dict) or not row.get("stId"):
            continue
        pathways.append(
            {
                "st_id": row.get("stId"),
                "name": row.get("name"),
                "species": row.get("species"),
                "source_url": f"https://reactome.org/content/detail/{row.get('stId')}",
                "evidence_class": "Curated database relationship",
            }
        )

    edges: List[Dict[str, Any]] = []
    selected = pathways[0] if pathways else None
    if selected:
        try:
            contained = _get(EVENTS_URL.format(st_id=quote(str(selected["st_id"]), safe="")))
        except requests.RequestException:
            contained = []
        events = contained if isinstance(contained, list) else []
        for event in events[:event_limit]:
            if not isinstance(event, dict) or not event.get("stId"):
                continue
            try:
                detail = _get(EVENT_URL.format(st_id=quote(str(event["stId"]), safe="")))
            except requests.RequestException:
                continue
            if isinstance(detail, dict):
                edges.extend(edges_from_event(detail))

    result = {
        "status": "ok" if pathways else "not_found",
        "message": (
            "Edges are Reactome event inputs and outputs. "
            "Computational predictions are not added."
        ),
        "gene": symbol,
        "pathways": pathways,
        "selected_pathway": selected,
        "edges": edges,
        "limitations": [
            "Reactome search is by gene symbol and may include pathway hits that are not cancer-specific.",
            "Only contained events with explicit input or output participants produce edges.",
            "KEGG is not queried.",
        ],
    }
    _store(symbol, result)
    return result

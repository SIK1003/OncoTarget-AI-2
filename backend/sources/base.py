"""
Common behaviour of the enrichment sources.

Every source returns the same envelope, so one that is slow, down or not
set up never breaks the others. Records are copied from the source; nothing
is inferred when a source returns nothing.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

USER_AGENT = "OncoTarget-AI/2.3 (research enrichment)"
TIMEOUT = (5, 15)
MAX_RECORDS = 25
_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()
_TTL = 6 * 60 * 60
_CACHE_LIMIT = 2000


class SourceError(RuntimeError):
    """The source answered with something that cannot be used."""


def env(name: str) -> str:
    return os.environ.get(name, "").strip()


def request_json(method: str, url: str, **kwargs) -> Any:
    response = _send(method, url, **kwargs)
    try:
        return response.json()
    except ValueError as exc:
        raise SourceError("The response was not JSON.") from exc


def request_text(method: str, url: str, **kwargs) -> str:
    return _send(method, url, **kwargs).text


def _send(method: str, url: str, session: Optional[requests.Session] = None, **kwargs):
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    sender = session or requests
    response = getattr(sender, method)(url, headers=headers, timeout=TIMEOUT, **kwargs)
    response.raise_for_status()
    return response


def graphql(url: str, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
    body = request_json("post", url, json={"query": query, "variables": variables})
    if not isinstance(body, dict) or body.get("errors") or not isinstance(body.get("data"), dict):
        raise SourceError("The GraphQL query was rejected.")
    return body["data"]


class Source:
    """One database. fetch(gene) returns a list of records."""

    def __init__(self, key: str, name: str, kind: str, licence: str, url: str,
                 fetch: Callable[[str], List[Dict[str, Any]]],
                 requirement: Optional[Callable[[], str]] = None, note: str = ""):
        self.key, self.name, self.kind = key, name, kind
        self.licence, self.url, self.note = licence, url, note
        self._fetch = fetch
        self._requirement = requirement

    def blocked_reason(self) -> str:
        """Empty when the source may be queried."""
        return self._requirement() if self._requirement else ""

    def describe(self) -> Dict[str, Any]:
        reason = self.blocked_reason()
        return {"id": self.key, "name": self.name, "kind": self.kind, "licence": self.licence,
                "url": self.url, "note": self.note, "enabled": not reason, "disabled_reason": reason}

    def lookup(self, gene: str) -> Dict[str, Any]:
        envelope = {"source": self.key, "name": self.name, "kind": self.kind, "gene": gene,
                    "attribution": f"{self.name}. {self.licence}", "url": self.url, "records": []}
        reason = self.blocked_reason()
        if reason:
            return {**envelope, "status": "disabled", "message": reason}
        with _CACHE_LOCK:
            hit = _CACHE.get((self.key, gene))
        if hit and time.time() - hit[0] < _TTL:
            return hit[1]
        try:
            records = self._fetch(gene)
        except (requests.RequestException, SourceError, OSError, ValueError, KeyError, TypeError, AttributeError):
            # Details go to the log only: request errors can carry tokens in URLs.
            logging.getLogger("oncotarget").warning("source %s failed", self.key, exc_info=True)
            return {**envelope, "status": "unavailable",
                    "message": f"{self.name} could not be read. Nothing is shown from it."}
        result = {**envelope, "status": "ok" if records else "empty",
                  "records": records[:MAX_RECORDS], "total": len(records),
                  "message": "" if records else f"{self.name} returned no record for this gene."}
        with _CACHE_LOCK:
            if len(_CACHE) >= _CACHE_LIMIT:
                _CACHE.clear()
            _CACHE[(self.key, gene)] = (time.time(), result)
        return result


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()

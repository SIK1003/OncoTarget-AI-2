"""
OncoTarget AI - PubMed Retrieval Layer

Robust PubMed / NCBI E-utilities client.

Responsibilities:
    1. Search PubMed for article IDs.
    2. Fetch article metadata and abstracts.
    3. Retry transient network failures.
    4. Handle NCBI throttling/server errors.
    5. Parse PubMed XML safely.
    6. Return a stable structure to the rest of OncoTarget AI.

The public function used by the rest of the project is:

    search_pubmed(query, max_results=10)
"""

from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

import requests
from requests.adapters import HTTPAdapter


# ============================================================
# NCBI / PUBMED ENDPOINTS
# ============================================================

PUBMED_SEARCH_URL = (
    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
)

PUBMED_FETCH_URL = (
    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
)


# ============================================================
# NETWORK CONFIGURATION
# ============================================================

# Connection timeout, read timeout.
# A longer read timeout is useful when NCBI is slow.
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 60

REQUEST_TIMEOUT = (
    CONNECT_TIMEOUT,
    READ_TIMEOUT,
)

MAX_RETRIES = 3

USER_AGENT = (
    "OncoTarget-AI/1.0 "
    "(biomedical literature research application)"
)


# ============================================================
# SESSION CREATION
# ============================================================

def _create_session() -> requests.Session:
    """Session without adapter retries: _get_with_retry is the single retry layer."""
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=0, pool_connections=5, pool_maxsize=5)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "*/*"})
    return session


# ============================================================
# HELPER: SAFE REQUEST
# ============================================================

def _get_with_retry(
    session: requests.Session,
    url: str,
    params: Dict[str, Any],
) -> requests.Response:
    """
    Perform a GET request with explicit retry handling.

    This adds another layer of protection around the HTTP adapter
    so transient connection/read timeouts do not immediately break
    the entire research pipeline.
    """

    last_error: Exception | None = None

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )

            # Raise immediately for HTTP errors.
            response.raise_for_status()

            return response

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ) as exc:

            last_error = exc

            if attempt < MAX_RETRIES:

                # 1.5s, 3s, etc.
                sleep_seconds = 1.5 * attempt

                time.sleep(sleep_seconds)

                continue

            raise RuntimeError(
                "Unable to reach NCBI PubMed after "
                f"{MAX_RETRIES} attempts. "
                f"Last network error: {exc}"
            ) from exc

        except requests.exceptions.HTTPError as exc:

            status_code = getattr(
                exc.response,
                "status_code",
                None,
            )

            # Retry common temporary NCBI server errors.
            if status_code in {
                429,
                500,
                502,
                503,
                504,
            } and attempt < MAX_RETRIES:

                sleep_seconds = 1.5 * attempt

                time.sleep(sleep_seconds)

                continue

            raise RuntimeError(
                "NCBI PubMed returned an HTTP error"
                + (
                    f" (status {status_code})"
                    if status_code
                    else ""
                )
                + f": {exc}"
            ) from exc

        except requests.exceptions.RequestException as exc:

            last_error = exc

            if attempt < MAX_RETRIES:

                time.sleep(1.5 * attempt)

                continue

            raise RuntimeError(
                f"PubMed request failed: {exc}"
            ) from exc

    raise RuntimeError(
        f"PubMed request failed: {last_error}"
    )


# ============================================================
# HELPER: CLEAN XML TEXT
# ============================================================

def _element_text(element: ET.Element | None) -> str:
    """
    Safely extract all text from an XML element.
    """

    if element is None:
        return ""

    return "".join(
        element.itertext()
    ).strip()


# ============================================================
# PUBMED SEARCH
# ============================================================

def _ncbi_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """Attach the NCBI tool identity. Email is included only when configured."""
    enriched = dict(params)
    enriched["tool"] = os.environ.get("NCBI_TOOL", "OncoTarget-AI")
    email = os.environ.get("NCBI_EMAIL", "").strip()
    if email:
        enriched["email"] = email
    return enriched


def _search_pubmed_ids(
    session: requests.Session,
    query: str,
    max_results: int,
) -> List[str]:
    """
    Search PubMed and return PMID strings.
    """

    search_params = _ncbi_params({
        "db": "pubmed",
        "term": query,
        "retmode": "json",
        "retmax": max_results,
    })

    response = _get_with_retry(
        session,
        PUBMED_SEARCH_URL,
        search_params,
    )

    try:
        search_data = response.json()

    except ValueError as exc:

        raise RuntimeError(
            "NCBI returned an invalid JSON response "
            "during PubMed search."
        ) from exc

    esearch_result = search_data.get(
        "esearchresult",
        {},
    )

    pmids = esearch_result.get(
        "idlist",
        [],
    )

    return [
        str(pmid).strip()
        for pmid in pmids
        if str(pmid).strip()
    ]


# ============================================================
# PUBMED FETCH
# ============================================================

def _fetch_pubmed_articles(
    session: requests.Session,
    pmids: List[str],
) -> List[Dict[str, Any]]:
    """
    Fetch PubMed article records using EFetch XML.
    """

    if not pmids:
        return []

    fetch_params = _ncbi_params({
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    })

    response = _get_with_retry(
        session,
        PUBMED_FETCH_URL,
        fetch_params,
    )

    try:
        root = ET.fromstring(
            response.content
        )

    except ET.ParseError as exc:

        raise RuntimeError(
            "NCBI returned malformed PubMed XML."
        ) from exc

    papers: List[Dict[str, Any]] = []

    for article in root.findall(
        ".//PubmedArticle"
    ):

        # ----------------------------------------------------
        # PMID
        # ----------------------------------------------------

        pmid_element = article.find(
            ".//MedlineCitation/PMID"
        )

        if pmid_element is None:
            pmid_element = article.find(
                ".//PMID"
            )

        pmid = _element_text(
            pmid_element
        )

        # ----------------------------------------------------
        # TITLE
        # ----------------------------------------------------

        title_element = article.find(
            ".//ArticleTitle"
        )

        title = _element_text(
            title_element
        )

        # ----------------------------------------------------
        # ABSTRACT
        # ----------------------------------------------------

        abstract_parts: List[str] = []

        for abstract_text in article.findall(
            ".//Abstract/AbstractText"
        ):

            text = _element_text(
                abstract_text
            )

            if text:

                # Preserve section labels such as:
                # BACKGROUND
                # METHODS
                # RESULTS
                # CONCLUSIONS
                label = (
                    abstract_text.attrib.get(
                        "Label",
                        ""
                    )
                    .strip()
                )

                if label:

                    abstract_parts.append(
                        f"{label}: {text}"
                    )

                else:

                    abstract_parts.append(
                        text
                    )

        abstract = " ".join(
            abstract_parts
        ).strip()

        # ----------------------------------------------------
        # JOURNAL
        # ----------------------------------------------------

        journal_element = article.find(
            ".//Journal/Title"
        )

        journal = _element_text(
            journal_element
        )

        # ----------------------------------------------------
        # PUBLICATION YEAR
        # ----------------------------------------------------

        publication_year = ""

        year_candidates = [
            article.find(
                ".//PubDate/Year"
            ),
            article.find(
                ".//PubDate/MedlineDate"
            ),
        ]

        for candidate in year_candidates:

            candidate_text = _element_text(
                candidate
            )

            if candidate_text:

                publication_year = (
                    candidate_text[:4]
                )

                break

        # ----------------------------------------------------
        # PUBMED URL
        # ----------------------------------------------------

        pubmed_url = (
            f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            if pmid
            else None
        )

        authors = []
        for author in article.findall(".//AuthorList/Author"):
            collective = _element_text(author.find("CollectiveName"))
            if collective:
                authors.append(collective)
                continue
            last = _element_text(author.find("LastName"))
            fore = _element_text(author.find("ForeName"))
            if last and fore:
                authors.append(f"{last}, {fore}")
            elif last:
                authors.append(last)

        publication_types = []
        for pub_type in article.findall(".//PublicationType"):
            text = _element_text(pub_type)
            if text and text not in publication_types:
                publication_types.append(text)

        doi = ""
        for article_id in article.findall("./PubmedData/ArticleIdList/ArticleId"):
            if article_id.attrib.get("IdType", "").lower() == "doi":
                doi = _element_text(article_id)
                if doi:
                    break
        if not doi:
            for locator in article.findall(".//ELocationID"):
                if locator.attrib.get("EIdType", "").lower() == "doi":
                    doi = _element_text(locator)
                    if doi:
                        break

        papers.append(
            {
                "pmid": pmid,
                "title": title,
                "abstract": abstract,
                "journal": journal,
                "publication_year": publication_year,
                "authors": authors,
                "doi": doi or None,
                "publication_types": publication_types,
                "pubmed_url": pubmed_url,
                "abstract_only": True,
            }
        )

    return papers


# ============================================================
# PUBLIC API
# ============================================================

def search_pubmed(
    query: str,
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Search PubMed and return structured article information.

    Parameters
    ----------
    query:
        PubMed search query.

    max_results:
        Maximum number of PubMed articles to retrieve.

    Returns
    -------
    list of dictionaries

    Each article contains:

        pmid
        title
        abstract
        journal
        publication_year
        pubmed_url

    The function intentionally keeps the same public interface
    used by the rest of OncoTarget AI.
    """

    # --------------------------------------------------------
    # INPUT VALIDATION
    # --------------------------------------------------------

    if not isinstance(
        query,
        str,
    ):
        raise ValueError(
            "PubMed query must be a string."
        )

    query = query.strip()

    if not query:

        raise ValueError(
            "PubMed query cannot be empty."
        )

    try:

        max_results = int(
            max_results
        )

    except (
        TypeError,
        ValueError,
    ):

        max_results = 10

    # Keep requests reasonable.
    max_results = max(
        1,
        min(
            max_results,
            100,
        ),
    )

    # --------------------------------------------------------
    # CREATE SESSION
    # --------------------------------------------------------

    session = _create_session()

    try:

        # ----------------------------------------------------
        # STEP 1: SEARCH
        # ----------------------------------------------------

        pmids = _search_pubmed_ids(
            session=session,
            query=query,
            max_results=max_results,
        )

        if not pmids:
            return []

        # ----------------------------------------------------
        # STEP 2: FETCH ARTICLES
        # ----------------------------------------------------

        papers = _fetch_pubmed_articles(
            session=session,
            pmids=pmids,
        )

        return papers

    finally:

        session.close()


# ============================================================
# LOCAL TEST
# ============================================================

if __name__ == "__main__":

    print(
        "Testing OncoTarget AI PubMed client..."
    )

    test_query = (
        "lung adenocarcinoma EGFR"
    )

    try:

        results = search_pubmed(
            test_query,
            max_results=5,
        )

        print(
            f"\nPubMed returned "
            f"{len(results)} papers.\n"
        )

        for index, paper in enumerate(
            results,
            start=1,
        ):

            print(
                f"{index}. "
                f"{paper.get('pmid', '')} - "
                f"{paper.get('title', '')}"
            )

        print(
            "\n✅ PubMed test completed successfully."
        )

    except Exception as exc:

        print(
            "\n❌ PubMed test failed:"
        )

        print(
            str(exc)
        )
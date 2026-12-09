
"""
OncoTarget AI - FastAPI Backend

Research pipeline:
    Query -> PubMed -> Extraction -> Evidence scoring
          -> Target ranking -> Biomarker aggregation
          -> Drug-target evidence aggregation
          -> Research hypotheses

For biomedical research support only.
This is not a clinical decision system and does not provide treatment advice.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException, Request

from backend.pubmed import search_pubmed
from backend.extractor import extract_findings
from backend.scoring import run_scoring_pipeline
from backend.recommender import generate_recommendations


APP_VERSION = "2.2.0"


def _safe_failure(message: str) -> str:
    """Log the traceback; do not send internal exception text to clients."""
    logging.getLogger("oncotarget").exception(message)
    return f"{message}. See server logs."

from backend.security import assert_production_config, metered

assert_production_config()

app = FastAPI(
    title="OncoTarget AI",
    description="AI-Powered Cancer Target & Biomarker Discovery",
    version=APP_VERSION,
)


# ============================================================
# GENERAL HELPERS
# ============================================================

def _as_list(value: Any) -> List[Any]:
    """Convert supported values into a list."""
    if value is None:
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, (tuple, set)):
        return list(value)

    if isinstance(value, str):
        value = value.strip()
        return [value] if value else []

    return [value]


def _unique_strings(values: Any) -> List[str]:
    """Return unique, non-empty strings while preserving order."""
    results = []
    seen = set()

    for value in _as_list(values):
        if value is None:
            continue

        item = str(value).strip()

        if item and item.casefold() not in seen:
            seen.add(item.casefold())
            results.append(item)

    return results


def _validate(query: str, max_results: int) -> str:
    """Validate a research request."""

    if not isinstance(query, str) or not query.strip():
        raise HTTPException(
            status_code=400,
            detail="Research query cannot be empty.",
        )

    if not isinstance(max_results, int) or not 1 <= max_results <= 50:
        raise HTTPException(
            status_code=400,
            detail="max_results must be between 1 and 50.",
        )

    return query.strip()


# ============================================================
# BIOMARKER AGGREGATION
# ============================================================

def _resolve_biomarker_targets(
    biomarker: Any,
    targets: Any,
) -> List[str]:
    """
    Associate a biomarker with a target conservatively.

    Rules:
    1. Explicitly target-qualified biomarkers are associated
       with the matching target.
    2. A generic biomarker may inherit a target only when
       exactly one target exists in the finding.
    3. Never guess an association across multiple targets.
    """

    name = str(biomarker or "").strip()

    clean_targets = _unique_strings(targets)

    if not name or not clean_targets:
        return []

    name_lower = name.casefold()

    explicit = []

    for target in clean_targets:
        target_lower = target.casefold()

        if (
            name_lower == target_lower
            or name_lower.startswith(target_lower + " ")
        ):
            explicit.append(target)

    if explicit:
        return explicit

    if len(clean_targets) == 1:
        return clean_targets

    return []


def _aggregate_biomarkers(
    findings: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Aggregate biomarkers and their supporting papers."""

    records: Dict[str, Dict[str, Any]] = {}

    for finding in findings:
        if not isinstance(finding, dict):
            continue

        pmid = str(finding.get("pmid", "")).strip()

        targets = _unique_strings(
            finding.get("targets", [])
        )

        biomarkers = _unique_strings(
            finding.get("biomarkers", [])
        )

        for biomarker in biomarkers:
            associated_targets = _resolve_biomarker_targets(
                biomarker,
                targets,
            )

            if not associated_targets:
                continue

            key = biomarker.casefold()

            record = records.setdefault(
                key,
                {
                    "biomarker": biomarker,
                    "supporting_papers": set(),
                    "evidence_items": 0,
                    "targets": set(),
                    "pmids": set(),
                },
            )

            record["evidence_items"] += 1

            if pmid:
                record["supporting_papers"].add(pmid)
                record["pmids"].add(pmid)

            record["targets"].update(associated_targets)

    results = []

    for record in records.values():
        results.append(
            {
                "biomarker": record["biomarker"],
                "supporting_papers": len(
                    record["supporting_papers"]
                ),
                "evidence_items": record["evidence_items"],
                "targets": sorted(record["targets"]),
                "pmids": sorted(record["pmids"]),
            }
        )

    results.sort(
        key=lambda item: (
            -item["supporting_papers"],
            -item["evidence_items"],
            item["biomarker"].casefold(),
        )
    )

    return results


# ============================================================
# SCORING RESULT NORMALIZATION
# ============================================================

def _normalize_scoring_result(
    scoring: Any,
) -> Dict[str, Any]:
    """
    Normalize the scoring pipeline output.

    Supports scoring implementations that return either:
        {"findings": [...], "target_ranking": [...]}

    or:
        {"scored_findings": [...], "target_ranking": [...]}
    """

    if not isinstance(scoring, dict):
        scoring = {}

    scored_findings = scoring.get("scored_findings")

    if not isinstance(scored_findings, list):
        scored_findings = scoring.get("findings", [])

    if not isinstance(scored_findings, list):
        scored_findings = []

    target_ranking = scoring.get("target_ranking", [])

    if not isinstance(target_ranking, list):
        target_ranking = []

    return {
        "scoring": scoring,
        "scored_findings": scored_findings,
        "target_ranking": target_ranking,
    }


# ============================================================
# AUTHORITATIVE RESEARCH PIPELINE
# ============================================================

def _run_pipeline(
    query: str,
    max_results: int,
) -> Dict[str, Any]:
    """
    Execute the complete research pipeline.

    1. Search PubMed.
    2. Extract evidence from papers.
    3. Score extracted findings.
    4. Rank cancer targets.
    5. Aggregate biomarkers.
    6. Generate research recommendations.

    The recommender receives scored findings, not raw findings.
    """

    clean_query = _validate(query, max_results)

    try:

        # ----------------------------------------------------
        # STEP 1: PUBMED SEARCH
        # ----------------------------------------------------

        papers = search_pubmed(
            clean_query,
            max_results=max_results,
        )

        if not isinstance(papers, list):
            papers = []

        # ----------------------------------------------------
        # STEP 2: EVIDENCE EXTRACTION
        # ----------------------------------------------------

        raw_findings = extract_findings(papers)

        if not isinstance(raw_findings, list):
            raw_findings = []

        # ----------------------------------------------------
        # STEP 3: EVIDENCE SCORING
        # ----------------------------------------------------

        scoring_result = run_scoring_pipeline(
            raw_findings
        )

        normalized = _normalize_scoring_result(
            scoring_result
        )

        scoring = normalized["scoring"]
        scored_findings = normalized["scored_findings"]
        target_ranking = normalized["target_ranking"]

        # ----------------------------------------------------
        # STEP 4: BIOMARKER AGGREGATION
        # ----------------------------------------------------

        biomarkers = _aggregate_biomarkers(
            raw_findings
        )

        # ----------------------------------------------------
        # STEP 5: RESEARCH RECOMMENDATIONS
        # ----------------------------------------------------

        # IMPORTANT:
        # Pass scored findings to the recommender.
        #
        # This allows drug-target evidence to be aggregated
        # across supporting PubMed papers while retaining
        # scoring information.
        #
        # The recommender applies its own conservative
        # relationship checks to avoid false associations.

        recommendations = generate_recommendations(
            target_ranking,
            scored_findings,
        )

        if not isinstance(recommendations, list):
            recommendations = []

        # ----------------------------------------------------
        # STEP 6: RESPONSE
        # ----------------------------------------------------

        result = {
            "project": "OncoTarget AI",
            "version": APP_VERSION,
            "query": clean_query,

            "papers_found": len(papers),
            "findings_extracted": len(raw_findings),

            # Scored findings are the authoritative findings.
            "scored_findings": scored_findings,

            # Backward-compatible alias.
            "findings": scored_findings,

            # Raw extraction data is available for debugging.
            "raw_findings": raw_findings,

            # Target ranking.
            "target_ranking": target_ranking,
            "targets_found": len(target_ranking),

            # Biomarker aggregation.
            "biomarkers": biomarkers,
            "biomarkers_found": len(biomarkers),

            # Drug-target research recommendations.
            "recommendations": recommendations,

            # Complete scoring output.
            # Summary only: findings and ranking are already top-level.
            "analysis": {
                key: value for key, value in scoring.items()
                if key not in ("findings", "scored_findings", "target_ranking")
            },
        }
        from backend.platform_api import prepare_result
        return prepare_result(result)

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=_safe_failure("Research pipeline failed"),
        ) from exc


def _metered_pipeline(request: Request | None, query: str, max_results: int) -> Dict[str, Any]:
    """Run the pipeline under the caller's plan; a failed run is not billed."""
    with metered(request, max_results, "search") as charge:
        return _run_pipeline(query, charge.limit)


# ============================================================
# ROOT AND HEALTH ENDPOINTS
# ============================================================

@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "project": "OncoTarget AI",
        "status": "running",
        "version": APP_VERSION,
        "description": (
            "AI-Powered Cancer Target "
            "& Biomarker Discovery"
        ),
    }


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "healthy",
        "service": "OncoTarget AI API",
        "version": APP_VERSION,
    }


# ============================================================
# PUBMED SEARCH ENDPOINT
# ============================================================

@app.get("/research/search")
def research_search(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:

    with metered(request, max_results, "search") as charge:
        clean_query = _validate(query, charge.limit)

        try:
            papers = search_pubmed(
                clean_query,
                max_results=charge.limit,
            )

            if not isinstance(papers, list):
                papers = []

            return {
                "query": clean_query,
                "papers_found": len(papers),
                "papers": papers,
            }

        except HTTPException:
            raise

        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=_safe_failure("PubMed search failed"),
            ) from exc


# ============================================================
# CANONICAL INTELLIGENCE ENDPOINT
# ============================================================

@app.get("/research/intelligence")
def research_intelligence(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:
    return _metered_pipeline(request, query, max_results)


# ============================================================
# COMPLETE RESEARCH ANALYSIS
# ============================================================

@app.get("/research/analyze")
def research_analyze(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:
    return _metered_pipeline(request, query, max_results)


# ============================================================
# TARGET RANKING ENDPOINT
# ============================================================

@app.get("/research/targets")
def research_targets(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:

    result = _metered_pipeline(request, query, max_results)

    return {
        "query": result["query"],
        "papers_found": result["papers_found"],
        "findings_extracted": result["findings_extracted"],
        "targets_found": result["targets_found"],
        "target_ranking": result["target_ranking"],
        "biomarkers_found": result["biomarkers_found"],
        "biomarkers": result["biomarkers"],
    }


# ============================================================
# EVIDENCE ENDPOINT
# ============================================================

@app.get("/research/evidence")
def research_evidence(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:

    result = _metered_pipeline(request, query, max_results)

    return {
        "query": result["query"],
        "papers_found": result["papers_found"],
        "findings_extracted": result["findings_extracted"],

        "findings": result["scored_findings"],
        "scored_findings": result["scored_findings"],

        "biomarkers_found": result["biomarkers_found"],
        "biomarkers": result["biomarkers"],

        "raw_findings": result["raw_findings"],
    }


# ============================================================
# RESEARCH RECOMMENDATIONS ENDPOINT
# ============================================================

@app.get("/research/recommendations")
def research_recommendations(
    query: str,
    max_results: int = 5,
    request: Request = None,
) -> Dict[str, Any]:

    result = _metered_pipeline(request, query, max_results)

    return {
        "project": result["project"],
        "version": result["version"],
        "query": result["query"],

        "papers_found": result["papers_found"],
        "findings_extracted": result["findings_extracted"],

        "targets_found": result["targets_found"],
        "target_ranking": result["target_ranking"],

        "biomarkers_found": result["biomarkers_found"],
        "biomarkers": result["biomarkers"],

        "recommendations": result["recommendations"],

        "scored_findings": result["scored_findings"],
        "findings": result["scored_findings"],
    }


from backend.platform_api import register_platform

register_platform(app)

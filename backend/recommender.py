"""
OncoTarget AI — Drug-Target Verification & Clinical Evidence Assessment

Features:
1. Conservative drug-target relationship extraction
2. Sentence-level evidence verification
3. Combination-therapy false-association protection
4. Clinical study classification
5. Trial phase extraction
6. NCT trial registry ID extraction
7. Evidence traceability to PubMed papers
8. Research recommendation generation

IMPORTANT:
This module provides literature-based research support.
It does not establish clinical efficacy, regulatory approval,
or suitability of a treatment for an individual patient.
"""

from __future__ import annotations

import re
from typing import Any

from backend.textmatch import alias_pattern, find_drugs, link_targets, normalize_receptor_names
from backend.vocabulary import DRUGS, TARGET_ALIASES


KNOWN_DRUGS = DRUGS


# ============================================================
# HELPERS
# ============================================================

def _clean(value: Any) -> str:
    return str(value or "").strip()


def _as_list(value: Any) -> list:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, (tuple, set)):
        return list(value)

    if isinstance(value, str):
        return [value] if value.strip() else []

    return [value]


def _unique(values: Any) -> list[str]:
    result = []
    seen = set()

    for value in _as_list(values):
        text = _clean(value)

        if not text:
            continue

        key = text.casefold()

        if key not in seen:
            seen.add(key)
            result.append(text)

    return result


def _word_pattern(value: str) -> str:
    return (
        r"(?<![A-Za-z0-9])"
        + re.escape(value.strip())
        + r"(?![A-Za-z0-9])"
    )


def _split_sentences(text: str) -> list[str]:
    """
    Preserve sentence-level evidence.

    Semicolons are treated as clause boundaries for more
    conservative drug-target association.
    """

    if not text:
        return []

    chunks = re.split(
        r"(?<=[.!?])\s+|;\s*",
        text,
    )

    return [
        item.strip()
        for item in chunks
        if item.strip()
    ]


def _paper_details(finding: dict) -> dict:
    pmid = _clean(finding.get("pmid"))

    url = _clean(finding.get("pubmed_url"))

    if (
        not url
        and pmid
        and pmid.isdigit()
    ):
        url = (
            "https://pubmed.ncbi.nlm.nih.gov/"
            + pmid
            + "/"
        )

    return {
        "pmid": pmid or None,
        "title": _clean(finding.get("title")) or None,
        "pubmed_url": url or None,
    }


def _paper_text(finding: dict) -> str:
    return " ".join(
        [
            _clean(finding.get("title")),
            _clean(finding.get("abstract")),
        ]
    ).strip()


# ============================================================
# TARGET MATCHING
# ============================================================

def _target_matches(sentence: str, target: str) -> bool:
    text = normalize_receptor_names(sentence)
    aliases = TARGET_ALIASES.get(target.upper(), [target])
    return any(alias_pattern(alias).search(text) for alias in aliases)


def _find_targets(finding: dict) -> list[str]:
    """
    Use extracted targets first.

    If the extractor has not supplied targets, detect supported
    target aliases from the paper text.
    """

    existing = _unique(
        finding.get("targets", [])
    )

    text = _paper_text(finding)

    if not text:
        return existing

    found = list(existing)

    for target in TARGET_ALIASES:
        if target in found:
            continue

        if _target_matches(text, target):
            found.append(target)

    return found


# ============================================================
# DRUG CANDIDATE EXTRACTION
# ============================================================

def _find_drugs(finding: dict) -> list[str]:
    """
    Combine extractor candidates and known-drug matches.

    Generic terms such as therapy, treatment and drug are
    deliberately excluded from named drug candidates.
    """

    candidates = []

    for item in _as_list(
        finding.get("therapeutic_candidates", [])
    ):
        if isinstance(item, dict):
            name = (
                item.get("name")
                or item.get("therapy")
                or item.get("drug")
                or item.get("candidate")
            )
        else:
            name = item

        name = _clean(name)

        if name:
            candidates.append(name)

    text = _paper_text(finding)

    for drug in KNOWN_DRUGS:
        if re.search(
            _word_pattern(drug),
            text,
            re.IGNORECASE,
        ):
            candidates.append(drug)

    result = []
    seen = set()

    for candidate in candidates:
        key = candidate.casefold()

        if key not in seen:
            seen.add(key)
            result.append(candidate)

    return result


# ============================================================
# DRUG-TARGET MECHANISM VERIFICATION
# ============================================================

MECHANISM_PATTERNS = [
    re.compile(
        r"\b(?:"
        r"targets?|targeting|"
        r"inhibits?|inhibition of|"
        r"antagonizes?|"
        r"blocks?|inhibited by|degrader|antagonist"
        r")\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:"
        r"tyrosine[\s-]*kinase[\s-]*inhibitor|"
        r"kinase[\s-]*inhibitor|"
        r"inhibitor|"
        r"TKI"
        r")\b",
        re.IGNORECASE,
    ),
]


def _aliases(target: str) -> list:
    return TARGET_ALIASES.get(target.upper(), [target])


def _has_mechanism_wording(sentence: str) -> bool:
    return any(
        pattern.search(sentence)
        for pattern in MECHANISM_PATTERNS
    )


def _extract_relationships(finding: dict) -> list[dict]:
    """One named drug, a target and non-negated mechanism wording in one sentence."""
    abstract = _clean(finding.get("abstract"))
    if not abstract:
        return []
    targets = _find_targets(finding)
    drugs = _find_drugs(finding)
    if not targets or not drugs:
        return []

    relationships, seen = [], set()
    for sentence in _split_sentences(abstract):
        if not _has_mechanism_wording(sentence):
            continue
        for drug, target in link_targets(sentence, drugs, targets, _aliases):
            key = (drug.casefold(), target.casefold(), sentence.casefold())
            if key in seen:
                continue
            seen.add(key)
            relationships.append({
                "therapy": drug,
                "target": target,
                "relationship_type": "explicit_target_mechanism",
                "supporting_sentence": sentence,
                "source": "abstract",
                "verification_status": "Explicit relationship extracted from source abstract",
                "verification_level": "Literature-supported",
                "automated_verification": True,
                "independent_verification": False,
                "requires_manual_review": True,
            })
    return relationships


# ============================================================
# CLINICAL EVIDENCE CLASSIFICATION
# ============================================================

def _clinical_metadata(finding: dict) -> dict:
    """
    Classify the clinical research design described by PubMed.

    The result describes the publication's evidence type.
    It does not establish efficacy or clinical approval.
    """

    abstract = _clean(finding.get("abstract"))
    title = _clean(finding.get("title"))

    text = (title + " " + abstract).casefold()

    publication_types = [
        _clean(item).casefold()
        for item in _as_list(
            finding.get("publication_types", [])
        )
    ]

    # Support alternate field names from different PubMed parsers.
    publication_types.extend(
        _clean(item).casefold()
        for item in _as_list(
            finding.get("pub_types", [])
        )
    )

    phase_matches = re.findall(
        r"\bphase\s*(?:i{1,3}|iv|1|2|3|4)\b",
        text,
        re.IGNORECASE,
    )

    phases = _unique(
        [
            re.sub(
                r"\s+",
                " ",
                phase.strip().upper(),
            )
            for phase in phase_matches
        ]
    )

    nct_ids = _unique([
        value.upper()
        for value in re.findall(
            r"\bNCT\d{8}\b",
            text,
            re.IGNORECASE,
        )
    ])

    randomized_patterns = (
        r"(?<!non-)(?<!non )\brandomi[sz]ed\b",
        r"\brandomi[sz]ation\b",
        r"\brandomly\s+assign(?:ed|ing)?\b",
        r"\brandomly\s+allocat(?:ed|ing)?\b",
        r"\bassigned\s+at\s+random\b",
        r"\ballocated\s+at\s+random\b",
    )
    randomized = (
        any(re.search(pattern, text, re.IGNORECASE)
            for pattern in randomized_patterns)
        or any(
            "randomized controlled trial" in item
            or "randomised controlled trial" in item
            or "randomized" in item
            or "randomised" in item
            for item in publication_types
        )
    )

    meta_analysis = (
        "meta-analysis" in text
        or "meta analysis" in text
        or any(
            "meta-analysis" in item
            or "meta analysis" in item
            for item in publication_types
        )
    )

    systematic_review = (
        "systematic review" in text
        or any(
            "systematic review" in item
            for item in publication_types
        )
    )

    case_report = (
        "case report" in text
        or any(
            "case reports" in item
            or "case report" in item
            for item in publication_types
        )
    )

    observational = (
        "observational study" in text
        or "prospective observational" in text
        or "retrospective study" in text
        or "real-world study" in text
        or "cohort study" in text
        or "case-control study" in text
    )

    clinical_trial = (
        "clinical trial" in text
        or "clinical study" in text
        or "patients were randomized" in text
        or "patients were enrolled" in text
        or randomized
        or bool(phases)
        or any(
            "clinical trial" in item
            for item in publication_types
        )
    )

    preclinical = any(
        term in text
        for term in [
            "in vitro",
            "xenograft",
            "mouse model",
            "mice",
            "murine model",
            "cell line",
            "animal model",
        ]
    )

    if meta_analysis:
        study_type = "Meta-analysis"
        evidence_category = "Evidence synthesis"

    elif systematic_review:
        study_type = "Systematic review"
        evidence_category = "Evidence synthesis"

    elif randomized and clinical_trial:
        study_type = "Randomized clinical trial"
        evidence_category = "Clinical study"

    elif clinical_trial:
        study_type = "Clinical trial or clinical study"
        evidence_category = "Clinical study"

    elif observational:
        study_type = "Observational study"
        evidence_category = "Clinical observational evidence"

    elif case_report:
        study_type = "Case report"
        evidence_category = "Clinical case evidence"

    elif preclinical:
        study_type = "Preclinical research"
        evidence_category = "Preclinical evidence"

    elif not abstract:
        study_type = "Insufficient abstract information"
        evidence_category = "Not assessed"

    else:
        study_type = "Other or unspecified study"
        evidence_category = "Not classified"

    if phases:
        phase_label = ", ".join(phases)
    else:
        phase_label = "Not reported"

    if nct_ids:
        registry_status = "Registry identifier found"
    else:
        registry_status = "No NCT identifier detected"

    if evidence_category == "Clinical study":
        validation_status = (
            "Clinical study evidence detected; expert review required"
        )
    elif evidence_category == "Clinical observational evidence":
        validation_status = (
            "Observational clinical evidence detected; expert review required"
        )
    elif evidence_category == "Clinical case evidence":
        validation_status = (
            "Case-level clinical evidence detected; expert review required"
        )
    elif evidence_category == "Evidence synthesis":
        validation_status = (
            "Evidence synthesis detected; underlying studies require review"
        )
    elif evidence_category == "Preclinical evidence":
        validation_status = (
            "Preclinical evidence only; clinical validation not established"
        )
    elif evidence_category == "Not assessed":
        validation_status = (
            "Insufficient information to assess clinical evidence"
        )
    else:
        validation_status = (
            "Clinical validation not established from available metadata"
        )

    return {
        "study_type": study_type,
        "evidence_category": evidence_category,
        "clinical_validation": validation_status,
        "clinical_evidence_detected": (
            evidence_category in {
                "Clinical study",
                "Clinical observational evidence",
                "Clinical case evidence",
            }
        ),
        "randomized": bool(randomized),
        "trial_phases": phases,
        "trial_phase": phase_label,
        "trial_registry_ids": nct_ids,
        "trial_registry_status": registry_status,
        "publication_types": publication_types,
        "clinical_use": False,
        "clinical_efficacy_established": False,
        "requires_expert_review": True,
    }


# ============================================================
# EVIDENCE SUMMARY
# ============================================================

def _source_evidence(finding: dict) -> dict:
    fields = [
        "evidence_score",
        "evidence_level",
        "evidence_reasons",
        "evidence_breakdown",
        "evidence_strength_percent",
    ]

    return {
        field: finding[field]
        for field in fields
        if finding.get(field) is not None
    }


# ============================================================
# MAIN RECOMMENDATION GENERATOR
# ============================================================


# ============================================================
# AGGREGATED RESEARCH RECOMMENDATIONS
# ============================================================

def generate_recommendations(
    target_ranking: Any,
    scored_findings: Any = None,
) -> list[dict]:
    """
    Aggregate literature-supported drug-target relationships across papers.

    A recommendation is emitted only when a named drug and target are
    explicitly linked by mechanism wording in the same abstract sentence.
    Clinical metadata is aggregated only from papers supporting that
    specific drug-target relationship.
    """
    if not isinstance(target_ranking, list):
        target_ranking = []
    if not isinstance(scored_findings, list):
        scored_findings = []

    rank_by_target = {
        _clean(item.get("target")).casefold(): item
        for item in target_ranking
        if isinstance(item, dict) and _clean(item.get("target"))
    }

    grouped: dict[tuple[str, str], dict[str, Any]] = {}

    for finding in scored_findings:
        if not isinstance(finding, dict):
            continue

        paper = _paper_details(finding)
        clinical = _clinical_metadata(finding)
        relationships = _extract_relationships(finding)

        for relation in relationships:
            drug = _clean(relation.get("therapy"))
            target = _clean(relation.get("target"))
            sentence = _clean(relation.get("supporting_sentence"))
            if not drug or not target or not sentence:
                continue

            key = (drug.casefold(), target.casefold())
            group = grouped.setdefault(key, {
                "therapy": drug,
                "target": target,
                "relationships": [],
                "papers": {},
                "clinical_records": [],
                "sentences": [],
                "source_evidence": [],
            })

            identity = (
                paper.get("pmid")
                or (paper.get("title") or "").casefold()
                or f"paper-{len(group['papers']) + 1}"
            )
            identity = str(identity).casefold()

            # One evidence record per source paper and drug-target pair.
            if identity in group["papers"]:
                continue

            paper_record = {
                **paper,
                "study_type": clinical["study_type"],
                "evidence_category": clinical["evidence_category"],
                "clinical_validation": clinical["clinical_validation"],
                "trial_phase": clinical["trial_phase"],
                "trial_phases": clinical["trial_phases"],
                "trial_registry_ids": clinical["trial_registry_ids"],
                "randomized": clinical["randomized"],
            }
            group["papers"][identity] = paper_record
            group["clinical_records"].append(clinical)
            group["sentences"].append(sentence)
            group["relationships"].append(relation)
            source_evidence = _source_evidence(finding)
            if source_evidence:
                group["source_evidence"].append({
                    "pmid": paper.get("pmid"),
                    **source_evidence,
                })

    recommendations = []

    for group in grouped.values():
        drug = group["therapy"]
        target = group["target"]
        ranked = rank_by_target.get(target.casefold(), {})
        papers = list(group["papers"].values())
        clinical_records = group["clinical_records"]

        categories = _unique([
            record.get("evidence_category")
            for record in clinical_records
        ])
        study_types = _unique([
            record.get("study_type")
            for record in clinical_records
        ])
        phases = _unique([
            phase
            for record in clinical_records
            for phase in record.get("trial_phases", [])
        ])
        nct_ids = _unique([
            nct
            for record in clinical_records
            for nct in record.get("trial_registry_ids", [])
        ])

        clinical_papers = [
            paper for paper in papers
            if paper.get("evidence_category") in {
                "Clinical study",
                "Clinical observational evidence",
                "Clinical case evidence",
            }
        ]
        randomized_papers = [
            paper for paper in papers if paper.get("randomized")
        ]
        preclinical_papers = [
            paper for paper in papers
            if paper.get("evidence_category") == "Preclinical evidence"
        ]

        if clinical_papers:
            clinical_status = (
                "Clinical research evidence detected in "
                f"{len(clinical_papers)} relationship-supporting paper(s); "
                "this is not proof of efficacy or approval."
            )
        elif preclinical_papers:
            clinical_status = (
                "Only preclinical evidence was detected among the "
                "relationship-supporting papers."
            )
        else:
            clinical_status = (
                "No clinical study classification was established from "
                "the available relationship-supporting abstracts."
            )

        recommendation = {
            "rank": ranked.get("rank"),
            "target": target,
            "therapy": drug,
            "reason": (
                "The drug-target relationship was extracted from explicit "
                "mechanism wording in the cited abstract sentence(s)."
            ),
            "evidence_type": "Aggregated literature-linked research hypothesis",
            "evidence_status": "Requires independent scientific review",
            "drug_target_verification": {
                "status": "Explicit relationship extracted from source abstract",
                "level": "Literature-supported",
                "relationship_type": "explicit_target_mechanism",
                "supporting_sentences": group["sentences"],
                "automated_verification": True,
                "independent_verification": False,
                "requires_manual_review": True,
            },
            "clinical_assessment": {
                "clinical_validation": clinical_status,
                "study_types": study_types,
                "evidence_categories": categories,
                "clinical_evidence_detected": bool(clinical_papers),
                "clinical_supporting_papers": len(clinical_papers),
                "randomized_supporting_papers": len(randomized_papers),
                "preclinical_supporting_papers": len(preclinical_papers),
                "trial_phases": phases,
                "trial_phase": ", ".join(phases) if phases else "Not reported",
                "trial_registry_ids": nct_ids,
                "trial_registry_status": (
                    "Registry identifier(s) found"
                    if nct_ids else "No NCT identifier detected"
                ),
                "clinical_use": False,
                "clinical_efficacy_established": False,
                "requires_expert_review": True,
            },
            # Backward-compatible fields.
            "clinical_validation": clinical_status,
            "clinical_use": False,
            "clinical_efficacy_established": False,
            "supporting_papers": len(papers),
            "target_supporting_papers": ranked.get("supporting_papers", 0),
            "source_papers": papers,
            "supporting_sentences": group["sentences"],
            "supporting_sentence": group["sentences"][0],
            "relationship_type": "explicit_target_mechanism",
            "total_evidence_score": ranked.get("total_evidence_score"),
            "average_evidence_score": ranked.get("average_evidence_score"),
            "target_specific_therapeutic_score": (
                ranked.get("evidence_profile", {}).get("therapeutic", 0)
                if isinstance(ranked.get("evidence_profile", {}), dict)
                else 0
            ),
            "source_evidence": group["source_evidence"],
            "pmids": _unique([
                paper.get("pmid") for paper in papers if paper.get("pmid")
            ]),
            "pubmed_urls": _unique([
                paper.get("pubmed_url") for paper in papers if paper.get("pubmed_url")
            ]),
            "requires_manual_review": True,
            "recommendation_rank": ranked.get("rank"),
        }
        recommendations.append(recommendation)

    recommendations.sort(
        key=lambda item: (
            item["rank"] is None,
            item["rank"] if item["rank"] is not None else float("inf"),
            -item["supporting_papers"],
            item["target"].casefold(),
            item["therapy"].casefold(),
        )
    )
    return recommendations
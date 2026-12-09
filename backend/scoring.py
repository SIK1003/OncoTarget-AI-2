
"""
OncoTarget AI
Evidence scoring and target ranking.

This is a research-literature heuristic, not a clinical
decision system or a substitute for expert review.
"""

import re
from statistics import mean


# ============================================================
# HELPERS
# ============================================================

def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [
            item for item in value
            if item is not None and str(item).strip()
        ]
    if isinstance(value, str):
        value = value.strip()
        return [value] if value else []
    return [value]


def _unique_strings(values):
    result = []
    seen = set()

    for value in _as_list(values):
        item = str(value).strip()
        key = item.casefold()

        if item and key not in seen:
            result.append(item)
            seen.add(key)

    return result


def _safe_score(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def classify_evidence_level(score):
    score = _safe_score(score)

    if score >= 8:
        return "Strong"
    if score >= 5:
        return "Moderate"
    return "Weak"


# Compatibility alias for code that uses this name.
def classify_score(score):
    return classify_evidence_level(score)


EVIDENCE_WEIGHTS = {
    "molecular_target": 2,
    "biomarker": 2,
    "therapeutic": 2,
    "clinical": 1,
    "mechanistic": 1,
    "resistance": 1,
    "title_relevance": 1,
}


# ============================================================
# STUDY DESIGN CONTEXT
# ============================================================

def classify_study_design(finding):
    """Conservatively classify study design from PubMed metadata and text."""
    def result(design, weight, note):
        return {"study_design": design, "design_weight": weight, "design_note": note}

    if not isinstance(finding, dict):
        return result("Unclassified", 0.60, "Insufficient metadata to classify study design.")

    pub_types = " ".join(_unique_strings(finding.get("publication_types", []))).casefold()
    title = str(finding.get("title", "")).casefold()
    abstract = str(finding.get("abstract", "")).casefold()
    text = f"{pub_types} {title} {abstract}"
    heading = f"{pub_types} {title}"

    # A methods "protocol" mentioned in an abstract is not a study protocol.
    if any(t in heading for t in (
        "study protocol", "protocol for", "trial protocol", "protocol of a", "protocol paper",
    )) or "this study protocol" in abstract or "this protocol describes" in abstract:
        return result("Study protocol", 0.35,
                      "Protocol describes planned methods; outcome evidence is not established.")
    if any(t in pub_types for t in ("meta-analysis", "systematic review")) \
            or "systematic review and meta-analysis" in title:
        return result("Systematic review / meta-analysis", 0.90,
                      "Evidence synthesis; verify included studies and target-specific conclusions.")
    randomized_title = re.search(r"(?<!non-)(?<!non )\brandomi[sz]ed\b", title)
    if "randomized controlled trial" in pub_types or (randomized_title and "trial" in title):
        return result("Randomized controlled trial", 1.00,
                      "Randomized trial classification; verify completed results and target-specific relevance.")
    if any(t in pub_types for t in ("clinical trial", "phase i", "phase ii", "phase iii", "phase iv")):
        return result("Clinical trial", 0.90,
                      "Clinical trial metadata detected; verify phase, completion status, and reported outcomes.")
    if "case reports" in pub_types or "case report" in title:
        return result("Case report", 0.45, "Single/few-patient report; limited generalizability.")
    if any(t in pub_types for t in ("review", "editorial", "comment", "letter")):
        return result("Review / commentary", 0.60,
                      "Secondary or commentary publication; not direct experimental evidence.")
    if re.search(r"\b(?:cell lines?|in[ -]vitro|xenografts?|animal models?|mice|mouse models?)\b", text):
        return result("Preclinical study", 0.65, "Preclinical evidence; clinical translation is not established.")
    if any(t in text for t in (
        "retrospective", "cohort study", "observational study", "case-control", "population-based",
    )):
        return result("Observational study", 0.75,
                      "Observational evidence; assess confounding and target-specificity.")
    return result("Unclassified", 0.60,
                  "Study design could not be reliably classified from available metadata.")


def _score_cap_for_design(study_design):
    """Caps avoid overclaiming from low-generalisability publication types."""
    return {
        "Study protocol": 3,
        "Case report": 5,
        "Review / commentary": 7,
        "Preclinical study": 7,
        "Observational study": 8,
        "Systematic review / meta-analysis": 9,
        "Randomized controlled trial": 10,
        "Clinical trial": 9,
        "Unclassified": 8,
    }.get(study_design, 8)


# ============================================================
# TARGET-SPECIFIC BIOMARKERS
# ============================================================

def _target_specific_biomarkers(finding, target):
    if not isinstance(finding, dict):
        return []

    target = str(target or "").strip()
    targets = _unique_strings(finding.get("targets", []))
    biomarkers = _unique_strings(finding.get("biomarkers", []))

    if not target or target not in targets:
        return []

    associated = []

    for biomarker in biomarkers:
        text = biomarker.strip()
        lower = text.casefold()
        target_lower = target.casefold()

        # Explicitly target-qualified biomarker, e.g. "EGFR L858R".
        if lower == target_lower or lower.startswith(target_lower + " "):
            associated.append(text)

        # Generic biomarkers are only assigned when one target exists.
        elif len(targets) == 1:
            associated.append(text)

    return _unique_strings(associated)


# ============================================================
# TARGET-SPECIFIC THERAPEUTIC EVIDENCE
# ============================================================

def _target_specific_therapies(finding, target):
    """
    Only use relationships explicitly supplied by the extractor.
    Mere co-occurrence of a drug and target is not enough.
    """
    target_lower = str(target or "").strip().casefold()
    relationships = _as_list(
        finding.get("drug_target_relationships", [])
    )

    therapies = []

    for relationship in relationships:
        if not isinstance(relationship, dict):
            continue

        relationship_target = str(
            relationship.get("target", "")
        ).strip().casefold()

        therapy = str(
            relationship.get("therapy", "")
        ).strip()

        if relationship_target == target_lower and therapy:
            # requires_manual_review means the relationship needs
            # human validation; it does not mean the extracted
            # literature evidence should be discarded from the
            # research score. The score remains a heuristic and the
            # recommendation output retains the review warning.
            therapies.append(therapy)

    return _unique_strings(therapies)


# ============================================================
# SCORE ONE FINDING
# ============================================================

def score_finding(finding, target=None):
    """
    Score a research finding from 0 to 10.

    When target is supplied, biomarker and therapeutic evidence
    are restricted to that target.
    """
    if not isinstance(finding, dict):
        return {
            "evidence_score": 0,
            "evidence_level": "Weak",
            "evidence_reasons": [],
            "evidence_breakdown": {},
            "evidence_strength_percent": 0,
            "evidence_strengths": [],
            "evidence_gaps": [
                "No structured research finding available."
            ],
        }

    targets = _unique_strings(finding.get("targets", []))

    if target is not None:
        targets = [
            item for item in targets
            if item.casefold() == str(target).casefold()
        ]
        biomarkers = _target_specific_biomarkers(finding, target)
        therapeutic_evidence = _target_specific_therapies(
            finding, target
        )
    else:
        biomarkers = _unique_strings(finding.get("biomarkers", []))
        therapeutic_evidence = _unique_strings(
            finding.get("therapeutic_evidence", [])
        )

    clinical_evidence = _unique_strings(
        finding.get("clinical_evidence", [])
    )
    mechanistic_evidence = _unique_strings(
        finding.get("mechanistic_evidence", [])
    )
    resistance_evidence = _unique_strings(
        finding.get("resistance_evidence", [])
    )

    title = str(finding.get("title", "")).strip()
    title_lower = title.casefold()

    score = 0
    reasons = []
    strengths = []
    gaps = []

    # Molecular target: maximum 2 points.
    molecular_target_score = 2 if targets else 0

    if targets:
        score += molecular_target_score
        reasons.append("Molecular target identified: " + ", ".join(targets))
        strengths.append("Molecular target identified.")
    else:
        gaps.append("No molecular target was confidently extracted.")

    # Biomarker: maximum 2 points.
    biomarker_score = 2 if biomarkers else 0

    if biomarkers:
        score += biomarker_score
        reasons.append("Biomarker evidence identified: " + ", ".join(biomarkers))
        strengths.append("Biomarker evidence identified.")
    else:
        gaps.append("No target-associated biomarker evidence was detected.")

    # Therapeutic evidence: maximum 2 points.
    therapeutic_score = 2 if therapeutic_evidence else 0

    if therapeutic_evidence:
        score += therapeutic_score
        reasons.append(
            "Therapeutic evidence identified: "
            + ", ".join(therapeutic_evidence)
        )
        strengths.append("Therapeutic evidence detected.")
    else:
        gaps.append(
            "No qualifying therapeutic evidence was detected "
            "for this target."
        )

    # Clinical evidence: maximum 1 point.
    clinical_score = 1 if clinical_evidence else 0

    if clinical_evidence:
        score += clinical_score
        reasons.append(
            "Clinical evidence identified: " + ", ".join(clinical_evidence)
        )
        strengths.append("Clinical evidence detected.")
    else:
        gaps.append("Limited or no explicit clinical evidence signal.")

    # Mechanistic evidence: maximum 1 point.
    mechanistic_score = 1 if mechanistic_evidence else 0

    if mechanistic_evidence:
        score += mechanistic_score
        reasons.append(
            "Mechanistic evidence identified: "
            + ", ".join(mechanistic_evidence)
        )
        strengths.append("Mechanistic evidence detected.")
    else:
        gaps.append("No explicit mechanistic evidence signal.")

    # Resistance evidence: maximum 1 point.
    resistance_score = 1 if resistance_evidence else 0

    if resistance_evidence:
        score += resistance_score
        reasons.append(
            "Resistance evidence identified: "
            + ", ".join(resistance_evidence)
        )
        strengths.append("Resistance evidence detected.")
    else:
        gaps.append("No explicit resistance evidence signal.")

    # Title relevance: maximum 1 point.
    title_terms = [
        "mutation", "mutant", "therapy", "treatment", "clinical",
        "response", "resistance", "biomarker", "target", "survival",
        "inhibitor", "amplification", "fusion", "rearrangement",
    ]
    matched_title_terms = [
        term for term in title_terms if term in title_lower
    ]
    title_score = 1 if matched_title_terms else 0

    if title_score:
        score += title_score
        reasons.append(
            "Relevant title terminology: " + ", ".join(matched_title_terms)
        )
        strengths.append("Research title contains relevant terminology.")
    else:
        gaps.append("Title lacks strong evidence-specific terminology.")

    # Study-design context prevents protocols and case reports from receiving
    # inflated scores solely because multiple evidence keywords were detected.
    design = classify_study_design(finding)
    unadjusted_score = min(score, 10)
    design_cap = _score_cap_for_design(design["study_design"])
    score = min(unadjusted_score, design_cap)
    if score < unadjusted_score:
        reasons.append(
            f"Score capped at {design_cap}/10 for study design: "
            f"{design['study_design']}."
        )
        gaps.append(
            f"Study-design ceiling applied ({design['study_design']}); "
            "interpret evidence cautiously."
        )

    breakdown = {
        "molecular_target": {
            "score": molecular_target_score,
            "maximum": 2,
            "present": bool(molecular_target_score),
        },
        "biomarker": {
            "score": biomarker_score,
            "maximum": 2,
            "present": bool(biomarker_score),
        },
        "therapeutic": {
            "score": therapeutic_score,
            "maximum": 2,
            "present": bool(therapeutic_score),
        },
        "clinical": {
            "score": clinical_score,
            "maximum": 1,
            "present": bool(clinical_score),
        },
        "mechanistic": {
            "score": mechanistic_score,
            "maximum": 1,
            "present": bool(mechanistic_score),
        },
        "resistance": {
            "score": resistance_score,
            "maximum": 1,
            "present": bool(resistance_score),
        },
        "title_relevance": {
            "score": title_score,
            "maximum": 1,
            "present": bool(title_score),
        },
    }

    scored = dict(finding)
    scored["evidence_score"] = score
    scored["evidence_level"] = classify_evidence_level(score)
    scored["evidence_reasons"] = reasons
    scored["evidence_breakdown"] = breakdown
    scored["evidence_strength_percent"] = round(score * 10, 1)
    scored["evidence_strengths"] = _unique_strings(strengths)
    scored["evidence_gaps"] = _unique_strings(gaps)
    scored["study_design"] = design["study_design"]
    scored["design_weight"] = design["design_weight"]
    scored["design_note"] = design["design_note"]
    scored["evidence_interpretation"] = (
        "Literature signal score only; not clinical validity or treatment guidance."
    )

    return scored


# ============================================================
# AGGREGATION HELPERS
# ============================================================

def _aggregate_evidence_gaps(findings):
    counts = {}

    for finding in findings:
        for gap in _unique_strings(finding.get("evidence_gaps", [])):
            counts[gap] = counts.get(gap, 0) + 1

    return [
        {"gap": gap, "frequency": count}
        for gap, count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0])
        )
    ]


def _aggregate_evidence_strengths(findings):
    counts = {}

    for finding in findings:
        for strength in _unique_strings(
            finding.get("evidence_strengths", [])
        ):
            counts[strength] = counts.get(strength, 0) + 1

    return [
        {"strength": strength, "frequency": count}
        for strength, count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0])
        )
    ]


def _build_target_evidence_profile(findings):
    dimensions = [
        "molecular_target", "biomarker", "therapeutic",
        "clinical", "mechanistic", "resistance",
    ]
    profile = {dimension: 0.0 for dimension in dimensions}

    for finding in findings:
        breakdown = finding.get("evidence_breakdown", {})

        if not isinstance(breakdown, dict):
            continue

        for dimension in dimensions:
            detail = breakdown.get(dimension, {})
            if isinstance(detail, dict):
                profile[dimension] += _safe_score(detail.get("score", 0))

    return {key: round(value, 2) for key, value in profile.items()}


def _calculate_research_priority_score(paper_count, average_score):
    """
    Simple prioritization heuristic, not a clinical validity score.
    """
    paper_component = min(max(paper_count, 0), 10) * 5
    evidence_component = min(max(average_score, 0), 10) * 5
    return round((paper_component + evidence_component) / 2, 2)


def _calculate_evidence_confidence(paper_count, average_score):
    if paper_count >= 5 and average_score >= 7:
        return "High"
    if paper_count >= 2 and average_score >= 5:
        return "Moderate"
    return "Low"


# ============================================================
# RANK TARGETS
# ============================================================

# Ranking treats every target as if it also had RANKING_PRIOR_PAPERS papers
# scoring RANKING_PRIOR_SCORE. One lucky paper is pulled down, repeated strong
# evidence rises toward its true average, and volume alone cannot lift weak evidence.
RANKING_PRIOR_SCORE = 2.0
RANKING_PRIOR_PAPERS = 2


def _ranking_score(scores):
    return round(
        (sum(scores) + RANKING_PRIOR_SCORE * RANKING_PRIOR_PAPERS)
        / (len(scores) + RANKING_PRIOR_PAPERS), 2)


def rank_targets(findings):
    """
    Rank targets using target-specific scoring for every finding.
    """
    target_data = {}

    for finding in findings:
        if not isinstance(finding, dict):
            continue

        for target in _unique_strings(finding.get("targets", [])):
            target_score = score_finding(finding, target=target)
            data = target_data.setdefault(
                target,
                {
                    "findings": [],
                    "paper_ids": [],
                    "evidence_reasons": [],
                    "biomarkers": [],
                },
            )

            data["findings"].append(target_score)

            pmid = str(finding.get("pmid", "")).strip()
            if pmid and pmid not in data["paper_ids"]:
                data["paper_ids"].append(pmid)

            for reason in target_score.get("evidence_reasons", []):
                if reason not in data["evidence_reasons"]:
                    data["evidence_reasons"].append(reason)

            for biomarker in _target_specific_biomarkers(finding, target):
                if biomarker not in data["biomarkers"]:
                    data["biomarkers"].append(biomarker)

    aggregated = []

    for target, data in target_data.items():
        scored = data["findings"]
        scores = [
            _safe_score(item.get("evidence_score", 0))
            for item in scored
        ]

        average_score = round(mean(scores), 2) if scores else 0.0
        total_score = round(sum(scores), 2) if scores else 0.0
        max_score = max(scores) if scores else 0.0
        paper_count = len(data["paper_ids"])

        aggregated.append({
            "target": target,
            "supporting_papers": paper_count,
            "paper_ids": data["paper_ids"],
            "total_evidence_score": total_score,
            "ranking_score": _ranking_score(scores),
            "average_evidence_score": average_score,
            "max_evidence_score": max_score,
            "evidence_level": classify_evidence_level(average_score),
            "evidence_reasons": data["evidence_reasons"],
            "evidence_profile": _build_target_evidence_profile(scored),
            "evidence_gaps": _aggregate_evidence_gaps(scored),
            "evidence_strengths": _aggregate_evidence_strengths(scored),
            "biomarkers": data["biomarkers"],
            "research_priority_score": _calculate_research_priority_score(
                paper_count, average_score
            ),
            "evidence_confidence": _calculate_evidence_confidence(
                paper_count, average_score
            ),
        })

    aggregated.sort(
        key=lambda item: (
            item["ranking_score"],
            item["supporting_papers"],
            item["average_evidence_score"],
        ),
        reverse=True,
    )

    for index, item in enumerate(aggregated, start=1):
        item["rank"] = index

    return aggregated


# ============================================================
# COMPLETE SCORING PIPELINE
# ============================================================

def run_scoring_pipeline(findings):
    """
    Score findings, rank molecular targets, and return a summary.
    """
    if not isinstance(findings, list):
        findings = []

    scored_findings = [
        score_finding(finding)
        for finding in findings
        if isinstance(finding, dict)
    ]

    target_ranking = rank_targets(scored_findings)

    total = len(scored_findings)
    strong = sum(
        1 for item in scored_findings
        if item.get("evidence_level") == "Strong"
    )
    moderate = sum(
        1 for item in scored_findings
        if item.get("evidence_level") == "Moderate"
    )
    weak = sum(
        1 for item in scored_findings
        if item.get("evidence_level") == "Weak"
    )

    scores = [
        _safe_score(item.get("evidence_score", 0))
        for item in scored_findings
    ]
    overall_score = round(mean(scores), 2) if scores else 0.0
    overall_level = classify_evidence_level(overall_score)

    summary = {
        "total_findings": total,
        "strong_findings": strong,
        "moderate_findings": moderate,
        "weak_findings": weak,
        "overall_evidence_score": overall_score,
        "overall_evidence_level": overall_level,
        "evidence_gaps": _aggregate_evidence_gaps(scored_findings),
        "evidence_strengths": _aggregate_evidence_strengths(scored_findings),
    }

    return {
        "findings": scored_findings,
        "target_ranking": target_ranking,
        "overall_evidence_score": overall_score,
        "overall_evidence_level": overall_level,
        "evidence_summary": summary,
    }

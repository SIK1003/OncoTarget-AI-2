from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _get_findings(analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = analysis.get("findings", [])

    if not isinstance(findings, list):
        return []

    return [
        item for item in findings
        if isinstance(item, dict)
    ]


def build_evidence_intelligence(
    analysis: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build an evidence intelligence layer from the existing
    OncoTarget AI research analysis.

    This is a research-support analytics layer.
    It does not make clinical decisions.
    """

    findings = _get_findings(analysis)

    target_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "target": "",
            "papers": set(),
            "evidence_scores": [],
            "biomarkers": set(),
            "evidence_types": Counter(),
        }
    )

    biomarker_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "biomarker": "",
            "targets": set(),
            "papers": set(),
            "evidence_scores": [],
        }
    )

    evidence_type_counter = Counter()

    for finding in findings:
        pmid = str(
            finding.get("pmid")
            or finding.get("paper_id")
            or ""
        )

        score = _safe_float(
            finding.get("evidence_score"),
            0.0,
        )

        targets = finding.get("targets", [])
        if not isinstance(targets, list):
            targets = []

        biomarkers = finding.get("biomarkers", [])
        if not isinstance(biomarkers, list):
            biomarkers = []

        evidence_profile = finding.get(
            "evidence_profile",
            {},
        )

        if not isinstance(evidence_profile, dict):
            evidence_profile = {}

        for target in targets:
            target_name = str(target).strip()

            if not target_name:
                continue

            target_stats[target_name]["target"] = target_name

            if pmid:
                target_stats[target_name]["papers"].add(pmid)

            target_stats[target_name]["evidence_scores"].append(score)

            for biomarker in biomarkers:
                biomarker_name = str(
                    biomarker
                ).strip()

                if not biomarker_name:
                    continue

                target_stats[target_name]["biomarkers"].add(
                    biomarker_name
                )

            for evidence_type, evidence_value in evidence_profile.items():
                evidence_value_float = _safe_float(
                    evidence_value,
                    0.0,
                )

                if evidence_value_float > 0:
                    target_stats[target_name][
                        "evidence_types"
                    ][evidence_type] += 1

                    evidence_type_counter[
                        evidence_type
                    ] += 1

        for biomarker in biomarkers:
            biomarker_name = str(
                biomarker
            ).strip()

            if not biomarker_name:
                continue

            biomarker_stats[biomarker_name][
                "biomarker"
            ] = biomarker_name

            if pmid:
                biomarker_stats[biomarker_name][
                    "papers"
                ].add(pmid)

            biomarker_stats[biomarker_name][
                "evidence_scores"
            ].append(score)

            for target in targets:
                target_name = str(target).strip()

                if target_name:
                    biomarker_stats[biomarker_name][
                        "targets"
                    ].add(target_name)

    target_intelligence = []

    for data in target_stats.values():
        scores = data["evidence_scores"]

        total_score = sum(scores)

        average_score = (
            total_score / len(scores)
            if scores
            else 0.0
        )

        target_intelligence.append(
            {
                "target": data["target"],
                "supporting_papers": len(data["papers"]),
                "evidence_items": len(scores),
                "total_evidence_score": round(
                    total_score,
                    2,
                ),
                "average_evidence_score": round(
                    average_score,
                    2,
                ),
                "biomarkers": sorted(
                    data["biomarkers"]
                ),
                "evidence_types": dict(
                    data["evidence_types"]
                ),
            }
        )

    target_intelligence.sort(
        key=lambda item: (
            item["total_evidence_score"],
            item["supporting_papers"],
        ),
        reverse=True,
    )

    biomarker_intelligence = []

    for data in biomarker_stats.values():
        scores = data["evidence_scores"]

        total_score = sum(scores)

        average_score = (
            total_score / len(scores)
            if scores
            else 0.0
        )

        biomarker_intelligence.append(
            {
                "biomarker": data["biomarker"],
                "targets": sorted(
                    data["targets"]
                ),
                "supporting_papers": len(
                    data["papers"]
                ),
                "evidence_items": len(scores),
                "total_evidence_score": round(
                    total_score,
                    2,
                ),
                "average_evidence_score": round(
                    average_score,
                    2,
                ),
            }
        )

    biomarker_intelligence.sort(
        key=lambda item: (
            item["total_evidence_score"],
            item["supporting_papers"],
        ),
        reverse=True,
    )

    relationships = []

    for biomarker in biomarker_intelligence:
        for target in biomarker["targets"]:
            relationships.append(
                {
                    "target": target,
                    "biomarker": biomarker["biomarker"],
                    "supporting_papers": biomarker[
                        "supporting_papers"
                    ],
                    "evidence_items": biomarker[
                        "evidence_items"
                    ],
                }
            )

    total_evidence = len(findings)

    high_confidence = sum(
        1
        for finding in findings
        if _safe_float(
            finding.get("evidence_score"),
            0,
        ) >= 8
    )

    moderate_confidence = sum(
        1
        for finding in findings
        if 5 <= _safe_float(
            finding.get("evidence_score"),
            0,
        ) < 8
    )

    low_confidence = sum(
        1
        for finding in findings
        if _safe_float(
            finding.get("evidence_score"),
            0,
        ) < 5
    )

    return {
        "summary": {
            "targets": len(target_intelligence),
            "biomarkers": len(biomarker_intelligence),
            "relationships": len(relationships),
            "evidence_items": total_evidence,
            "high_confidence_items": high_confidence,
            "moderate_confidence_items": moderate_confidence,
            "low_confidence_items": low_confidence,
        },
        "target_intelligence": target_intelligence,
        "biomarker_intelligence": biomarker_intelligence,
        "target_biomarker_relationships": relationships,
        "evidence_type_distribution": dict(
            evidence_type_counter
        ),
    }


def identify_evidence_gaps(
    analysis: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Identify missing evidence dimensions.

    These are research gaps, not clinical conclusions.
    """

    findings = _get_findings(analysis)

    gaps = []

    dimensions = {
        "biomarker": 0,
        "therapeutic": 0,
        "clinical": 0,
        "mechanistic": 0,
        "resistance": 0,
    }

    for finding in findings:
        profile = finding.get(
            "evidence_profile",
            {},
        )

        if not isinstance(profile, dict):
            profile = {}

        for dimension in dimensions:
            value = _safe_float(
                profile.get(dimension),
                0,
            )

            if value > 0:
                dimensions[dimension] += 1

    total = len(findings)

    if total == 0:
        return [
            {
                "gap": "No evidence items available.",
                "frequency": 0,
                "severity": "high",
            }
        ]

    for dimension, count in dimensions.items():
        if count == 0:
            severity = "high"
        elif count < max(2, total * 0.25):
            severity = "moderate"
        else:
            continue

        gaps.append(
            {
                "gap": (
                    f"Limited explicit {dimension} "
                    "evidence in the retrieved literature."
                ),
                "frequency": total - count,
                "severity": severity,
            }
        )

    return gaps
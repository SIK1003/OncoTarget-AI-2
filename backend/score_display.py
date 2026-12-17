"""
Present evidence scores without collapsing missing values to zero.

The numeric scoring engine is unchanged. This module only describes
fields that already exist on a record.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from backend.evidence_tier import target_tier


FIELD_NOTES = {
    "evidence_score": (
        "Literature heuristic from the existing scoring engine. "
        "Not a clinical validity or treatment-effect measure."
    ),
    "average_evidence_score": (
        "Mean of per-paper literature heuristic scores for this target. "
        "Not a drug-efficacy score and not a clinical validity measure."
    ),
    "ranking_score": (
        "Average per-paper heuristic score shrunk toward a low prior; used only to order targets."
    ),
    "total_evidence_score": (
        "Sum of per-paper literature heuristic scores. "
        "A larger total can reflect more papers rather than stronger evidence."
    ),
    "max_evidence_score": (
        "Highest per-paper literature heuristic score in the group."
    ),
    "maximum_evidence_score": (
        "Highest per-paper literature heuristic score in the group."
    ),
}


def _unavailable(note: str = "No score field was present on this record.") -> Dict[str, Any]:
    return {
        "state": "unavailable",
        "value": None,
        "field": None,
        "display": "Evidence score unavailable",
        "note": note,
    }


def resolve_score(record: Any, fields: Iterable[str]) -> Dict[str, Any]:
    """
    Resolve one score from the first present field.

    States:
    - available: a non-zero numeric score was present
    - zero: the chosen field was present and numerically zero
    - unavailable: every requested field was missing or non-numeric
    """
    if not isinstance(record, dict):
        return _unavailable("Score record was not an object.")

    for field in fields:
        if field not in record:
            continue
        raw = record[field]
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return {
                "state": "unavailable",
                "value": None,
                "field": field,
                "display": "Evidence score unavailable",
                "note": f"{field} was present but was not numeric.",
            }
        if value == 0.0:
            return {
                "state": "zero",
                "value": 0.0,
                "field": field,
                "display": "0 — No qualifying evidence identified",
                "note": FIELD_NOTES.get(field, field),
            }
        return {
            "state": "available",
            "value": value,
            "field": field,
            "display": f"{value:.2f}",
            "note": FIELD_NOTES.get(field, field),
        }

    return _unavailable()


def annotate_pipeline_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """Attach score_presentation objects. Does not alter numeric scores."""
    if not isinstance(result, dict):
        return result

    for finding in result.get("scored_findings") or []:
        if isinstance(finding, dict):
            finding["score_presentation"] = resolve_score(
                finding, ("evidence_score",)
            )

    for target in result.get("target_ranking") or []:
        if isinstance(target, dict):
            target["score_presentation"] = resolve_score(
                target, ("average_evidence_score",)
            )
            target["total_score_presentation"] = resolve_score(
                target, ("total_evidence_score",)
            )
            target["evidence_tier"] = target_tier(
                target,
                result.get("scored_findings") or [],
                result.get("contradictory_evidence") or [],
            )

    for recommendation in result.get("recommendations") or []:
        if isinstance(recommendation, dict):
            recommendation["score_presentation"] = resolve_score(
                recommendation,
                ("evidence_score", "average_evidence_score"),
            )

    return result

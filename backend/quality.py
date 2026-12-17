"""Measured checks against the labeled fixture. No placeholder percentages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from backend.citations import citation_validity_rate, validate_citation
from backend.contradictions import contradictory_passages
from backend.extractor import extract_targets
from backend.scoring import score_finding
from backend.structures import entry_matches_gene, validate_best_structures


FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "labeled_evidence.json"


def load_fixture() -> Dict[str, Any]:
    if not FIXTURE.exists():
        return {}
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def measure() -> Dict[str, Any]:
    fixture = load_fixture()
    if not fixture:
        return {
            "measured": False,
            "message": "Validation metrics have not been measured because the labeled fixture is missing.",
        }

    papers = fixture.get("papers") or []
    target_hits = 0
    target_total = 0
    for paper in papers:
        expected = paper.get("expected_targets") or []
        if not expected:
            continue
        found = {item.upper() for item in extract_targets(paper.get("title", ""), paper.get("abstract", ""), [])}
        for target in expected:
            target_total += 1
            if str(target).upper() in found:
                target_hits += 1

    citations = citation_validity_rate(fixture.get("citation_cases") or [], papers)
    score_pairs = []
    for paper in papers:
        finding = {
            "title": paper.get("title"),
            "abstract": paper.get("abstract"),
            "targets": paper.get("expected_targets") or [],
            "biomarkers": paper.get("biomarkers") or [],
            "publication_types": paper.get("publication_types") or [],
            "therapeutic_evidence": paper.get("therapeutic_evidence") or [],
            "clinical_evidence": paper.get("clinical_evidence") or [],
            "mechanistic_evidence": paper.get("mechanistic_evidence") or [],
            "resistance_evidence": paper.get("resistance_evidence") or [],
        }
        first = score_finding(finding)
        second = score_finding(finding)
        score_pairs.append(first.get("evidence_score") == second.get("evidence_score"))

    structure_cases = fixture.get("structure_cases") or []
    structure_ok = 0
    for case in structure_cases:
        if case.get("kind") == "match":
            passed = entry_matches_gene(case.get("entry") or {}, case.get("symbol") or "") and bool(
                validate_best_structures(case.get("payload") or {}, case.get("accession") or "")
            )
        else:
            passed = not validate_best_structures(case.get("payload") or {}, case.get("accession") or "")
        structure_ok += int(bool(passed) == bool(case.get("expect_pass", True)))

    negative = contradictory_passages(fixture.get("negative_abstract") or "", "1")
    neutral = contradictory_passages(fixture.get("neutral_abstract") or "", "2")
    unsupported = fixture.get("unsupported_claims") or []
    unsupported_kept = 0
    for claim in unsupported:
        check = validate_citation(claim, papers)
        if check["valid"]:
            unsupported_kept += 1

    def rate(numerator: int, denominator: int):
        if denominator == 0:
            return {"measured": False, "reason": "Denominator was zero."}
        return {"measured": True, "numerator": numerator, "denominator": denominator, "rate": round(numerator / denominator, 4)}

    return {
        "measured": True,
        "fixture_records": len(papers),
        "target_identifier_mapping": rate(target_hits, target_total),
        "citation_validity_on_fixture": citations,
        "score_reproducibility": rate(sum(score_pairs), len(score_pairs)),
        "structure_mapping_cases": rate(structure_ok, len(structure_cases)),
        "negative_wording_detected": len(negative),
        "neutral_wording_flagged": len(neutral),
        "unsupported_claims_that_validated": unsupported_kept,
        "unsupported_claim_count": len(unsupported),
        "evidence_extraction_precision": {
            "measured": False,
            "reason": "A blinded precision set has not been labeled beyond the target-mapping fixture.",
        },
        "evidence_extraction_recall": {
            "measured": False,
            "reason": "A blinded recall set has not been labeled beyond the target-mapping fixture.",
        },
        "notes": [
            "Rates are computed from tests/fixtures/labeled_evidence.json when this endpoint runs.",
            "They are not an estimate of clinical accuracy.",
            "The citation check includes two deliberately fake citations. One valid out of three is the expected result: the real citation is accepted and both fake ones are rejected.",
            "The unsupported-claim count of 1 is also expected: the fixture contains one claim built to have no support, and it is caught.",
        ],
    }

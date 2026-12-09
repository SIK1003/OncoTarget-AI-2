from backend.scoring import score_finding, classify_study_design


def test_case_report_has_lower_score_ceiling():
    finding = {
        "title": "EGFR L858R lung cancer case report",
        "abstract": "Clinical treatment response and EGFR mechanism reported.",
        "targets": ["EGFR"],
        "biomarkers": ["EGFR L858R"],
        "therapeutic_evidence": ["treatment"],
        "clinical_evidence": ["response"],
        "mechanistic_evidence": ["mechanism"],
        "resistance_evidence": ["resistance"],
        "publication_types": ["Case Reports"],
    }
    scored = score_finding(finding, target="EGFR")
    assert scored["study_design"] == "Case report"
    assert scored["evidence_score"] <= 5


def test_protocol_is_not_classified_as_completed_trial():
    finding = {
        "title": "Study protocol for a randomized trial",
        "abstract": "This protocol describes planned treatment evaluation.",
        "publication_types": ["Clinical Trial Protocol"],
    }
    result = classify_study_design(finding)
    assert result["study_design"] == "Study protocol"
    assert result["design_weight"] == 0.35

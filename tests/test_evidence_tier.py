import json

from backend import evidence_tier
from backend.evidence_tier import target_tier
from backend.score_display import annotate_pipeline_result


def paper(pmid, design, year="2022", targets=("EGFR",)):
    return {"pmid": pmid, "study_design": design, "publication_year": year, "targets": list(targets),
            "title": f"Paper {pmid}", "journal": "J"}


ROW = {"target": "EGFR", "average_evidence_score": 7.0}


def test_strong_needs_three_papers_and_a_clinical_study():
    tier = target_tier(ROW, [paper("1", "Randomized controlled trial"), paper("2", "Observational study"), paper("3", "Preclinical study")], [])
    assert tier["tier"] == "strong" and tier["label"] == "Strong literature support"
    assert "3 independent papers" in tier["reasons"][0]
    assert any("not clinical validity" in c for c in tier["caveats"])


def test_many_preclinical_papers_never_reach_strong():
    tier = target_tier({**ROW, "average_evidence_score": 9.0}, [paper(str(i), "Preclinical study") for i in range(6)], [])
    assert tier["tier"] == "limited"
    assert any("No clinical trial" in c for c in tier["caveats"])


def test_one_paper_is_preliminary_and_says_so():
    tier = target_tier(ROW, [paper("1", "Case report")], [])
    assert tier["tier"] == "preliminary"
    assert any("Only one paper" in c for c in tier["caveats"])


def test_no_papers_is_stated_not_hidden():
    tier = target_tier(ROW, [paper("1", "Clinical trial", targets=("KRAS",))], [])
    assert tier["tier"] == "none" and tier["label"] == "No evidence found" and tier["sources"] == []
    assert "Absence here does not mean" in tier["meaning"]


def test_negative_wording_lowers_a_strong_tier_one_step():
    findings = [paper("1", "Randomized controlled trial"), paper("2", "Clinical trial"), paper("3", "Observational study")]
    flagged = [{"pmid": "2", "passage": "EGFR inhibition did not improve survival", "targets": ["EGFR"]}]
    tier = target_tier(ROW, findings, flagged)
    assert tier["tier"] == "moderate"
    assert any("lowered one step" in c for c in tier["caveats"])


def test_other_targets_negative_wording_is_not_counted():
    findings = [paper("1", "Randomized controlled trial"), paper("2", "Clinical trial"), paper("3", "Observational study")]
    assert target_tier(ROW, findings, [{"pmid": "9", "passage": "x", "targets": ["KRAS"]}])["tier"] == "strong"


def test_sources_are_listed_strongest_design_first_with_links_and_capped():
    findings = [paper("10", "Preclinical study", "2024"), paper("11", "Randomized controlled trial", "2019")] + [paper(str(20 + i), "Observational study") for i in range(10)]
    tier = target_tier(ROW, findings, [])
    assert tier["sources"][0]["pmid"] == "11" and tier["sources"][0]["url"] == "https://pubmed.ncbi.nlm.nih.gov/11/"
    assert len(tier["sources"]) == evidence_tier.MAX_SOURCES and tier["sources_total"] == 12


def test_nobody_is_called_an_expert_unless_a_record_exists(tmp_path, monkeypatch):
    assert target_tier(ROW, [], [])["review"] == {"status": "not_reviewed", "text": "Not reviewed by an independent expert."}
    file = tmp_path / "expert_reviews.json"
    file.write_text(json.dumps({"EGFR": {"reviewer": "Dr A. Rao", "date": "2026-12-01", "note": "Checked against CIViC."}, "KRAS": {"note": "no name"}}))
    monkeypatch.setattr(evidence_tier, "REVIEWS_FILE", file)
    reviewed = target_tier(ROW, [], [])["review"]
    assert reviewed["status"] == "reviewed" and "Dr A. Rao" in reviewed["text"]
    assert target_tier({"target": "KRAS"}, [], [])["review"]["status"] == "not_reviewed"


def test_pipeline_result_gets_a_tier_on_every_target():
    result = {"scored_findings": [paper("1", "Clinical trial")], "contradictory_evidence": [],
              "target_ranking": [{"target": "EGFR", "average_evidence_score": 6.0}, {"target": "TP53", "average_evidence_score": 0}]}
    annotate_pipeline_result(result)
    assert result["target_ranking"][0]["evidence_tier"]["tier"] == "limited"
    assert result["target_ranking"][1]["evidence_tier"]["tier"] == "none"


def test_negative_wording_about_another_gene_in_the_same_paper_is_not_held_against_the_target():
    findings = [paper("1", "Randomized controlled trial"), paper("2", "Clinical trial"), paper("3", "Observational study", targets=("EGFR", "SRPK1"))]
    about_other = [{"pmid": "3", "passage": "SRPK1 failed to phosphorylate beta-catenin in vitro.", "targets": ["EGFR", "SRPK1"]}]
    tier = target_tier(ROW, findings, about_other)
    assert tier["tier"] == "strong"
    assert not any("no effect" in c for c in tier["caveats"])
    own = target_tier({"target": "SRPK1", "average_evidence_score": 7.0}, findings, about_other)
    assert any("no effect" in c for c in own["caveats"])

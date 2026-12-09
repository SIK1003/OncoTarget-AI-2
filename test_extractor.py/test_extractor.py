from backend.extractor import (
    extract_biomarkers,
    extract_drug_target_relationships,
    extract_therapeutic_candidates,
    extract_targets,
)


def test_egfr_mutation_is_target_specific():
    targets = extract_targets(
        "EGFR L858R in lung cancer",
        "EGFR L858R was identified in the tumour.",
    )

    biomarkers = extract_biomarkers(
        "EGFR L858R in lung cancer",
        "EGFR L858R was identified in the tumour.",
        targets,
    )

    assert "EGFR L858R" in biomarkers


def test_met_exon14_skipping_is_detected():
    biomarkers = extract_biomarkers(
        "MET exon 14 skipping in lung cancer",
        "MET exon 14 skipping was observed.",
        ["MET"],
    )

    assert "MET exon 14 skipping" in biomarkers


def test_unrelated_target_does_not_inherit_amplification():
    # HER2 is amplified; EGFR is merely mentioned.
    biomarkers = extract_biomarkers(
        "EGFR and HER2 in cancer",
        "EGFR was evaluated, while HER2 amplification was detected.",
        ["EGFR", "HER2"],
    )

    assert "HER2 amplification" in biomarkers
    assert "EGFR amplification" not in biomarkers


def test_drug_candidates_are_detected():
    candidates = extract_therapeutic_candidates(
        "Osimertinib in EGFR-mutated lung cancer",
        "Osimertinib is a tyrosine kinase inhibitor.",
    )

    assert "osimertinib" in candidates


def test_explicit_osimertinib_egfr_relationship():
    relationships = extract_drug_target_relationships(
        "Osimertinib targets EGFR",
        "Osimertinib is a tyrosine kinase inhibitor targeting EGFR.",
        ["osimertinib"],
        ["EGFR"],
    )

    assert any(
        item["therapy"].casefold() == "osimertinib"
        and item["target"].upper() == "EGFR"
        for item in relationships
    )


def test_unrelated_drug_and_target_are_not_linked():
    relationships = extract_drug_target_relationships(
        "Cisplatin and EGFR in lung cancer",
        "Cisplatin was administered. EGFR mutations were evaluated.",
        ["cisplatin"],
        ["EGFR"],
    )

    assert relationships == []
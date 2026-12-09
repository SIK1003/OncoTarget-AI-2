"""Fix 1: negated alterations and event-before-gene wording."""
import pytest

from backend.extractor import extract_biomarkers, extract_finding, extract_targets


def markers(sentence):
    return extract_biomarkers("", sentence, extract_targets("", sentence))


@pytest.mark.parametrize("sentence", [
    "No MET amplification was detected.",
    "MET amplification was not detected.",
    "Tumours without EGFR L858R were enrolled.",
    "The cohort was negative for ALK fusion.",
    "All samples were ALK fusion-negative.",
    "EGFR T790M was not found.",
    "There was no evidence of amplification of MET.",
    "MET showed no amplification.",
    "Patients had no EGFR L858R or T790M.",
    "No MSI-high tumours were seen.",
])
def test_absent_alterations_are_not_reported(sentence):
    assert markers(sentence) == []


@pytest.mark.parametrize("sentence,expected", [
    ("Amplification of MET drove resistance.", ["MET amplification"]),
    ("We observed fusions involving ALK.", ["ALK fusion"]),
    ("Deletion of PTEN was common.", ["PTEN deletion"]),
    ("Amplification of EGFR and MET was seen.", ["EGFR amplification", "MET amplification"]),
    ("EGFR amplification and MET fusion coexisted.", ["EGFR amplification", "MET fusion"]),
    ("EGFR-mutant tumours with amplification of MET progressed.", ["MET amplification"]),
    ("EGFR exon 19 deletion predicted response.", ["EGFR exon 19 deletion"]),
])
def test_event_forms(sentence, expected):
    assert markers(sentence) == expected


@pytest.mark.parametrize("sentence,expected", [
    ("No response was seen in patients with MET amplification.", "MET amplification"),
    ("Patients with or without EGFR L858R were enrolled.", "EGFR L858R"),
    ("MET amplification was not associated with survival.", "MET amplification"),
    ("Not only MET amplification but also fusions occur.", "MET amplification"),
    ("EGFR L858R was present, but T790M was not detected.", "EGFR L858R"),
])
def test_unrelated_negation_does_not_hide_a_finding(sentence, expected):
    assert expected in markers(sentence)


def test_amplification_in_a_mutant_population_is_not_assigned():
    assert "EGFR amplification" not in markers("We saw amplification in EGFR-mutant disease.")


def test_raw_term_lists_also_skip_absent_alterations():
    finding = extract_finding({"title": "", "abstract": "EGFR T790M was not detected. No fusions were found."})
    assert finding["mutations"] == [] and finding["genomic_events"] == []

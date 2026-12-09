"""Unit tests for the defects fixed by apply_fixes.py. No network access."""
import ast
import hashlib
import hmac
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from backend import citations, extractor, pathways, pubmed, query_parse, recommender, reports, scoring, security

ROOT = Path(security.__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("ONCOTARGET_TOKEN_SECRET", raising=False)


# ---- gene recognition -------------------------------------------------------
@pytest.mark.parametrize("sentence", [
    "The primary endpoint was met.",
    "DNA was isolated with a commercial kit.",
    "Samples were treated with tert-butyl alcohol.",
])
def test_ordinary_words_are_not_genes(sentence):
    assert extractor.extract_targets("", sentence) == []


@pytest.mark.parametrize("sentence,gene", [
    ("MET amplification was detected.", "MET"),
    ("c-Met signalling was active.", "MET"),
    ("KIT mutations occur in GIST.", "KIT"),
    ("egfr was measured.", "EGFR"),
    ("EGFRdel19 tumours responded.", "EGFR"),
])
def test_real_gene_mentions_still_found(sentence, gene):
    assert gene in extractor.extract_targets("", sentence)


@pytest.mark.parametrize("name", [
    "human epidermal growth factor receptor 2", "Human epidermal growth factor receptor-2", "HER-2",
])
def test_her2_long_name_is_not_egfr(name):
    assert extractor.extract_targets("", f"Overexpression of {name} was seen.") == ["HER2"]


def test_egfr_long_name_still_egfr():
    assert extractor.extract_targets("", "The epidermal growth factor receptor was mutated.") == ["EGFR"]


# ---- drugs and relationships ------------------------------------------------
def test_adc_is_not_also_reported_as_its_antibody():
    assert extractor.extract_therapeutic_candidates("", "Trastuzumab deruxtecan was given.") == [
        "trastuzumab deruxtecan"]


def test_adc_relationship_is_extracted():
    rows = extractor.extract_drug_target_relationships(
        "", "Trastuzumab deruxtecan targets HER2.", ["trastuzumab", "trastuzumab deruxtecan"], ["HER2"])
    assert [(r["therapy"], r["target"]) for r in rows] == [("trastuzumab deruxtecan", "HER2")]


@pytest.mark.parametrize("sentence", [
    "Osimertinib does not inhibit KRAS.",
    "Osimertinib failed to block KRAS.",
])
def test_negated_mechanism_creates_no_link(sentence):
    assert extractor.extract_drug_target_relationships("", sentence, ["osimertinib"], ["KRAS"]) == []
    assert recommender._extract_relationships({"abstract": sentence, "targets": ["KRAS"]}) == []


def test_positive_mechanism_still_links():
    sentence = "Osimertinib is a kinase inhibitor targeting EGFR."
    assert extractor.extract_drug_target_relationships("", sentence, ["osimertinib"], ["EGFR"])
    assert recommender._extract_relationships({"abstract": sentence, "targets": ["EGFR"]})


def test_recommender_does_not_add_met_from_verb():
    assert "MET" not in recommender._find_targets({"abstract": "The endpoint was met.", "targets": []})


# ---- study design -----------------------------------------------------------
def design(**finding):
    return scoring.classify_study_design(finding)["study_design"]


def test_lab_protocol_in_abstract_is_not_study_protocol():
    assert design(title="EGFR in tumours", abstract="We followed a protocol for DNA extraction.") != "Study protocol"


def test_study_protocol_title():
    assert design(title="Study protocol for a randomized trial") == "Study protocol"


@pytest.mark.parametrize("title", ["A non-randomized trial", "A nonrandomised trial"])
def test_non_randomized_is_not_rct(title):
    assert design(title=title) != "Randomized controlled trial"


def test_randomised_trial_title():
    assert design(title="A randomised phase III trial") == "Randomized controlled trial"


# ---- citations and query parsing -------------------------------------------
def test_wrong_doi_is_not_reported_as_matching():
    out = citations.validate_citation({"pmid": "1", "doi": "10.1000/forged"},
                                      [{"pmid": "1", "title": "t", "doi": "10.1000/real"}])
    assert "does not match" in out["reason"] and out["doi"] == "10.1000/real"


def test_non_small_cell_not_also_small_cell():
    out = query_parse.parse_research_question("EGFR in non-small-cell lung cancer")
    assert out["cancer_terms_in_question"] == ["non-small-cell lung cancer"]
    assert out["gene_like_tokens_in_question"] == ["EGFR"]


# ---- security ---------------------------------------------------------------
def test_token_signed_with_public_default_is_rejected():
    import base64, json, time
    body = json.dumps({"sub": "attacker", "exp": int(time.time()) + 60},
                      separators=(",", ":"), sort_keys=True).encode()
    forged = base64.urlsafe_b64encode(body).decode() + "." + hmac.new(
        b"dev-only-change-me", body, hashlib.sha256).hexdigest()
    assert security.read_token(forged) is None


def test_token_roundtrip():
    assert security.read_token(security.issue_token("u1", "a@b.co"))["sub"] == "u1"


def test_non_ascii_signature_rejected_without_crash():
    token = security.issue_token("u1", "a@b.co").split(".")[0] + ".é"
    assert security.read_token(token) is None
    assert security.verify_razorpay_signature(b"{}", "é", "s") is False


def test_login_does_not_reveal_existing_accounts():
    security.register_user("a@b.co", "long-password-1")
    codes = []
    for email in ("a@b.co", "nobody@b.co"):
        with pytest.raises(security.HTTPException) as err:
            security.authenticate(email, "short")
        codes.append(err.value.status_code)
    assert codes == [401, 401]


@pytest.mark.sqlite_only
def test_database_connection_closed_after_with():
    import sqlite3
    with security.connect() as conn:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("select 1")


# ---- reports, PubMed, Reactome ---------------------------------------------
def test_report_survives_malformed_analysis():
    assert "OncoTarget" in reports.render_report_text({"query": "q", "analysis": "oops"})


def test_pdf_keeps_dash_character():
    pdf = reports.render_report_pdf({"query": "a — b"})
    assert b"WinAnsiEncoding" in pdf and b"a \x97 b" in pdf


XML = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
<ArticleTitle>T</ArticleTitle></Article></MedlineCitation><PubmedData>
<ArticleIdList><ArticleId IdType="pubmed">1</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1000/cited</ArticleId></ArticleIdList>
</Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_doi_of_a_cited_paper_is_not_borrowed(monkeypatch):
    monkeypatch.setattr(pubmed, "_get_with_retry", lambda *a, **k: type("R", (), {"content": XML})())
    assert pubmed._fetch_pubmed_articles(None, ["1"])[0]["doi"] is None


def test_single_retry_layer():
    assert pubmed._create_session().get_adapter("https://x.org").max_retries.total == 0


def test_reactome_grouped_search_results(monkeypatch):
    pathways._CACHE.clear()
    grouped = {"results": [{"typeName": "Pathway", "entries": [
        {"stId": "R-HSA-1", "name": '<span class="highlighting" >EGFR</span> signaling'}]}]}
    monkeypatch.setattr(pathways, "_get", lambda url, params=None: grouped if "search" in url else [])
    out = pathways.resolve_pathways("EGFR")
    assert out["status"] == "ok" and out["pathways"][0]["name"] == "EGFR signaling"


# ---- Streamlit client (function loaded without starting Streamlit) ----------
def test_streamlit_biomarker_records_are_returned():
    path = ROOT / "frote" / "app.py"
    if not path.exists():
        pytest.skip("frote/app.py not present")
    # Load only the function under test and the top-level functions it calls.
    functions = {n.name: n for n in ast.parse(path.read_text(encoding="utf-8-sig")).body
                 if isinstance(n, ast.FunctionDef)}
    wanted, queue = {}, ["extract_biomarker_records"]
    while queue:
        name = queue.pop()
        if name in functions and name not in wanted:
            wanted[name] = functions[name]
            queue += [n.id for n in ast.walk(functions[name]) if isinstance(n, ast.Name)]
    module = ast.Module(body=list(wanted.values()), type_ignores=[])
    scope = {"re": re, "json": __import__("json"), "html": __import__("html"),
             "Any": Any, "Dict": Dict, "List": List, "Optional": Optional}
    exec(compile(module, "app", "exec"), scope)
    rows = scope["extract_biomarker_records"](
        {"biomarkers": [{"biomarker": "EGFR L858R", "targets": ["EGFR"], "supporting_papers": 2}]})
    assert rows and rows[0]["biomarker"] == "EGFR L858R"


def test_oversized_project_is_rejected_not_truncated():
    user = security.register_user("big@b.co", "long-password-1")["user_id"]
    with pytest.raises(security.HTTPException) as err:
        security.save_project(user, "n", "q", {"blob": "x" * 1_600_000})
    assert err.value.status_code == 413

"""Enrichment sources: open licences, parsing and corroboration, against recorded-shape fake replies.

The reply shapes follow each service's documentation. No live service was called.
"""
import json
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

from backend import sources
from backend.sources import base, open_sources
from scripts import build_depmap_summary, civic_benchmark

@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("DEPMAP_SUMMARY_PATH", raising=False)
    base.clear_cache()

    def refuse(*args, **kwargs):
        raise requests.ConnectionError("network disabled in tests")
    monkeypatch.setattr(requests, "get", refuse)
    monkeypatch.setattr(requests, "post", refuse)
    yield
    base.clear_cache()


def reply(body=None, text=""):
    return SimpleNamespace(json=lambda: body, text=text or json.dumps(body), raise_for_status=lambda: None)


def test_only_open_databases_are_listed():
    assert {s["id"] for s in sources.catalogue()} == {"reactome", "civic", "signor", "chembl", "dgidb", "depmap"}


def test_depmap_is_off_until_its_file_exists():
    result = sources.REGISTRY["depmap"].lookup("EGFR")
    assert result["status"] == "disabled" and result["message"] and result["records"] == []


def civic_node(i, profile, therapy, significance="SENSITIVITYRESPONSE", direction="SUPPORTS"):
    return {"id": i, "molecularProfile": {"name": profile}, "therapies": [{"name": therapy}], "disease": {"name": "NSCLC"},
            "evidenceType": "PREDICTIVE", "evidenceLevel": "A", "evidenceDirection": direction,
            "significance": significance, "source": {"citationId": "123", "sourceType": "PUBMED"}}


def graph(nodes):
    return reply({"data": {"evidenceItems": {"nodes": nodes}}})


def test_civic_keeps_only_the_exact_gene(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda url, **k: graph(
        [civic_node(1, "MET Amplification", "Capmatinib"), civic_node(2, "METTL3 Expression", "X")]))
    records = sources.REGISTRY["civic"].lookup("MET")["records"]
    assert [r["id"] for r in records] == ["EID1"] and records[0]["pmid"] == "123"


@pytest.mark.parametrize("significance,direction,drug,status", [
    ("SENSITIVITYRESPONSE", "SUPPORTS", "osimertinib", "corroborated"),
    ("RESISTANCE", "SUPPORTS", "osimertinib", "not_found_in_checked_sources"),
    ("SENSITIVITYRESPONSE", "DOES_NOT_SUPPORT", "osimertinib", "not_found_in_checked_sources"),
    ("SENSITIVITYRESPONSE", "SUPPORTS", "gefitinib", "not_found_in_checked_sources"),
])
def test_resistance_never_corroborates(monkeypatch, significance, direction, drug, status):
    def post(url, **k):
        if "civic" in url:
            return graph([civic_node(1, "EGFR T790M", "Osimertinib", significance, direction)])
        raise requests.ConnectionError()
    monkeypatch.setattr(requests, "post", post)
    result = sources.corroborate("EGFR", drug)
    assert result["status"] == status and result["checked"] == ["civic"]


def test_nothing_reachable_means_not_checked():
    assert sources.corroborate("EGFR", "osimertinib")["status"] == "not_checked"


def test_salt_forms_match_but_conjugates_do_not():
    assert sources._same_drug("OSIMERTINIB MESYLATE", "osimertinib")
    assert not sources._same_drug("TRASTUZUMAB DERUXTECAN", "trastuzumab")


@pytest.mark.parametrize("upstream", [
    "OncoKB", "My Cancer Genome", "DrugBank", "Therapeutic Target Database", "Drug Target Commons", "COSMIC", "Unknown list"])
def test_dgidb_drops_anything_not_known_to_be_open(monkeypatch, upstream):
    interactions = [{"drug": {"name": "A", "conceptId": "1"}, "interactionTypes": [], "sources": [{"fullName": upstream}]},
                    {"drug": {"name": "B", "conceptId": "2"}, "interactionTypes": [{"type": "inhibitor"}],
                     "sources": [{"fullName": "ChEMBL"}, {"fullName": upstream}]}]
    monkeypatch.setattr(requests, "post", lambda url, **k: reply(
        {"data": {"genes": {"nodes": [{"name": "EGFR", "interactions": interactions}]}}}))
    records = sources.REGISTRY["dgidb"].lookup("EGFR")["records"]
    assert [(r["drug"], r["reported_by"], r["interaction_types"]) for r in records] == [("B", ["ChEMBL"], [])]


@pytest.mark.parametrize("upstream", ["CIViC", "ChEMBL", "Guide to Pharmacology", "PharmGKB", "FDA"])
def test_dgidb_keeps_open_upstreams(monkeypatch, upstream):
    interactions = [{"drug": {"name": "A", "conceptId": "1"}, "interactionTypes": [{"type": "inhibitor"}],
                     "sources": [{"fullName": upstream}]}]
    monkeypatch.setattr(requests, "post", lambda url, **k: reply(
        {"data": {"genes": {"nodes": [{"name": "EGFR", "interactions": interactions}]}}}))
    assert sources.REGISTRY["dgidb"].lookup("EGFR")["records"][0]["interaction_types"] == ["inhibitor"]


def test_graphql_error_is_reported_not_raised(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda url, **k: reply({"errors": [{"message": "no"}]}))
    assert sources.REGISTRY["civic"].lookup("EGFR")["status"] == "unavailable"


def test_chembl_mechanisms(monkeypatch):
    def get(url, **k):
        if url.endswith("target.json"):
            return reply({"targets": [{"target_chembl_id": "CHEMBL203", "target_components": [
                {"target_component_synonyms": [{"component_synonym": "EGFR", "syn_type": "GENE_SYMBOL"}]}]}]})
        if url.endswith("mechanism.json"):
            return reply({"mechanisms": [{"molecule_chembl_id": "CHEMBL1", "mechanism_of_action": "EGFR inhibitor",
                                          "action_type": "INHIBITOR", "max_phase": 4}]})
        return reply({"molecules": [{"molecule_chembl_id": "CHEMBL1", "pref_name": "OSIMERTINIB"}]})
    monkeypatch.setattr(requests, "get", get)
    assert sources.REGISTRY["chembl"].lookup("EGFR")["records"][0]["drug"] == "OSIMERTINIB"


def signor_line(accession):
    row = {c: "x" for c in open_sources.SIGNOR_COLUMNS}
    row.update(entitya="EGFR", ida=accession, entityb="SHC1", idb="P29353", effect="up-regulates",
               pmid="999", score="0.8")
    return "\t".join(row[c] for c in open_sources.SIGNOR_COLUMNS)


def test_signor_rows_and_unexpected_layout(monkeypatch):
    monkeypatch.setattr(open_sources, "lookup_uniprot", lambda gene: {"accession": "P00533"})
    monkeypatch.setattr(requests, "get", lambda url, **k: reply(text=signor_line("P00533")))
    assert sources.REGISTRY["signor"].lookup("EGFR")["records"][0]["target"] == "SHC1"
    base.clear_cache()
    monkeypatch.setattr(requests, "get", lambda url, **k: reply(text=signor_line("WRONG")))
    assert sources.REGISTRY["signor"].lookup("EGFR")["status"] == "unavailable"


def test_depmap_uses_the_bundled_summary_when_no_path_is_set(tmp_path, monkeypatch):
    bundled = tmp_path / "depmap_summary.json"
    bundled.write_text(json.dumps({"release": "test", "threshold": -0.5, "genes": {"EGFR": {"cell_lines": 10, "dependent": 2}}}))
    from backend.sources import depmap as depmap_module
    monkeypatch.setattr(depmap_module, "BUNDLED", bundled)
    record = sources.REGISTRY["depmap"].lookup("EGFR")["records"][0]
    assert record["release"] == "test" and record["dependent"] == 2


def test_depmap_summary_end_to_end(tmp_path, monkeypatch):
    effects = tmp_path / "effect.csv"
    effects.write_text("ModelID,EGFR (1956),KRAS (3845)\nA,-1.0,0.1\nB,0.0,\n", encoding="utf-8")
    output = tmp_path / "depmap.json"
    build_depmap_summary.main([str(effects), str(output), "--release", "test"])
    monkeypatch.setenv("DEPMAP_SUMMARY_PATH", str(output))
    record = sources.REGISTRY["depmap"].lookup("EGFR")["records"][0]
    assert (record["cell_lines"], record["fraction_dependent"], record["mean_effect"]) == (2, 0.5, -0.5)


def test_civic_benchmark_scoring():
    gold = civic_benchmark.labels([civic_node(1, "EGFR L858R", "Gefitinib")])
    article = {"pmid": "123", "title": "", "abstract": "Gefitinib is an EGFR inhibitor."}
    result = civic_benchmark.recall(gold, [article])
    assert result["genes"]["recall"] == result["links"]["recall"] == 1.0


def test_enrichment_api_requires_sign_in_and_validates(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "s" * 40)
    from backend.main import app
    client = TestClient(app)
    assert len(client.get("/sources").json()["sources"]) == 6
    assert client.get("/research/enrichment", params={"genes": "EGFR"}).status_code == 401
    token = client.post("/auth/register", json={"email": "e@lab.org", "password": "long-password-1"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    for bad in ({"genes": "A,B,C,D"}, {"genes": "bad gene!"}, {"genes": "EGFR", "sources": "kegg"}):
        assert client.get("/research/enrichment", params=bad, headers=auth).status_code == 400
    body = client.get("/research/enrichment", params={"genes": "EGFR", "sources": "depmap,civic"}, headers=auth).json()
    assert [r["status"] for r in body["genes"]["EGFR"]] == ["disabled", "unavailable"]


def test_benchmark_files_hold():
    from benchmark.evaluate import evaluate, load
    result = evaluate(load("benchmark/held_out.jsonl"))
    assert result["links"]["precision"] >= 0.9 and result["targets"]["recall"] >= 0.9

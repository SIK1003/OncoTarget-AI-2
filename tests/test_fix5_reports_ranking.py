"""Fix 5: only unchanged server output is branded. Fix 6: ranking is not driven by volume."""
import json

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.authenticity import is_authentic
from backend.scoring import _ranking_score, rank_targets

PAPER = {"pmid": "1", "title": "Osimertinib targets EGFR in a randomized trial",
         "abstract": "EGFR L858R patients showed a response.", "publication_types": ["Randomized Controlled Trial"]}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "s" * 40)
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setattr(main, "search_pubmed", lambda query, max_results=5: [dict(PAPER)])
    return TestClient(main.app)


def browser_round_trip(value):
    """What JSON.parse + JSON.stringify do: 4.0 comes back as 4."""
    if isinstance(value, dict):
        return {key: browser_round_trip(item) for key, item in value.items()}
    if isinstance(value, list):
        return [browser_round_trip(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def analyse(client):
    return client.get("/research/intelligence", params={"query": "EGFR"}).json()


def report(client, result):
    return client.post("/research/report", json={"report_format": "text", "result": result})


def test_server_result_verifies_after_browser_round_trip(client):
    result = browser_round_trip(analyse(client))
    assert is_authentic(result)
    text = report(client, json.loads(json.dumps(result))).text
    assert text.startswith("OncoTarget AI research report") and "UNVERIFIED" not in text


@pytest.mark.parametrize("tamper", [
    lambda r: r["recommendations"].append({"target": "EGFR", "therapy": "invented"}),
    lambda r: r.update(query="something else"),
    lambda r: r.pop("report_signature"),
    lambda r: r.update(report_signature="é"),
])
def test_changed_content_is_marked_unverified(client, tamper):
    result = analyse(client)
    tamper(result)
    text = report(client, result).text
    assert text.startswith("UNVERIFIED CONTENT") and "OncoTarget AI research report" not in text


def test_production_refuses_unverified_content_without_billing(client, monkeypatch):
    result = analyse(client)
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    monkeypatch.setenv("ONCOTARGET_REQUIRE_LOGIN", "false")  # this test is about report integrity, not sign-in
    assert report(client, result).status_code == 200
    result["query"] = "invented"
    assert report(client, result).status_code == 409
    assert client.get("/billing/entitlements").json()["usage"]["reports"] == 1


def finding(pmid, target, strong):
    base = {"pmid": pmid, "targets": [target], "title": f"{target} study", "abstract": f"{target} was studied."}
    if strong:
        base.update(title=f"Randomized phase III trial of {target}", publication_types=["Randomized Controlled Trial"],
                    biomarkers=[f"{target} amplification"], therapeutic_evidence=["treatment"],
                    clinical_evidence=["response", "survival"], mechanistic_evidence=["pathway"])
    return base


def test_many_weak_papers_do_not_outrank_strong_evidence():
    findings = [finding(f"w{i}", "TP53", False) for i in range(40)]
    findings += [finding(f"s{i}", "ALK", True) for i in range(3)]
    ranked = rank_targets(findings)
    assert [row["target"] for row in ranked] == ["ALK", "TP53"]
    assert ranked[1]["total_evidence_score"] > ranked[0]["total_evidence_score"]  # old order


def test_repeated_evidence_beats_a_single_paper_of_equal_quality():
    assert _ranking_score([8.0] * 5) > _ranking_score([8.0])


def test_ranking_prior():
    assert _ranking_score([9.0]) == 4.33
    assert _ranking_score([6.0] * 10) == 5.33
    assert _ranking_score([2.0] * 100) == 2.0

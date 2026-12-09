import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.citations import validate_citation
from backend.contradictions import contradictory_passages
from backend.quality import measure
from backend.reports import render_report_pdf, render_report_text
from backend.score_display import resolve_score
from backend.scoring import rank_targets, score_finding
from backend.security import verify_razorpay_signature, verify_stripe_signature
from backend.structures import entry_matches_gene, normalize_gene_symbol, validate_best_structures


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "oncotarget.db"))
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "test-secret")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "razor_test")
    from backend.main import app
    return TestClient(app)


def test_missing_score_is_not_zero():
    presented = resolve_score({"average_evidence_score": 4.5}, ("evidence_score", "average_evidence_score"))
    assert presented["state"] == "available"
    assert presented["field"] == "average_evidence_score"
    missing = resolve_score({}, ("evidence_score", "score"))
    assert missing["state"] == "unavailable"
    assert missing["display"] == "Evidence score unavailable"
    assert missing["value"] is None


def test_genuine_zero_is_labeled():
    presented = resolve_score({"evidence_score": 0}, ("evidence_score",))
    assert presented["state"] == "zero"
    assert presented["display"] == "0 — No qualifying evidence identified"


def test_score_reproducible_and_rank_uses_average():
    finding = {
        "title": "EGFR mutation and treatment response",
        "abstract": "EGFR biomarker and resistance were reported.",
        "targets": ["EGFR"],
        "biomarkers": ["EGFR L858R"],
        "therapeutic_evidence": ["treatment"],
        "clinical_evidence": ["response"],
        "mechanistic_evidence": [],
        "resistance_evidence": ["resistance"],
        "publication_types": ["Journal Article"],
        "pmid": "10000001",
    }
    assert score_finding(finding)["evidence_score"] == score_finding(finding)["evidence_score"]
    ranked = rank_targets([finding])
    assert ranked[0]["target"] == "EGFR"
    assert "average_evidence_score" in ranked[0]
    assert "score" not in ranked[0]


def test_citation_requires_source_record():
    sources = [{"pmid": "10000001", "title": "EGFR mutations", "doi": "10.1000/example.1"}]
    assert validate_citation({"pmid": "10000001"}, sources)["valid"] is True
    assert validate_citation({"pmid": "42"}, sources)["valid"] is False
    forged = validate_citation({"doi": "10.1000/forged"}, sources)
    assert forged["valid"] is False


def test_structure_mapping_rejects_other_accession():
    assert entry_matches_gene(
        {"genes": [{"geneName": {"value": "EGFR"}}]},
        "EGFR",
    )
    rows = validate_best_structures(
        {"P00533": [{"pdb_id": "1m17", "chain_id": "A"}]},
        "P00533",
    )
    assert rows[0]["pdb_id"] == "1M17"
    assert validate_best_structures({"P00533": [{"pdb_id": "1m17"}]}, "Q9UM73") == []
    with pytest.raises(ValueError):
        normalize_gene_symbol("not a gene")


def test_contradictory_wording_is_preserved_without_invention():
    hits = contradictory_passages("MET was not associated with response.", "100")
    assert hits and hits[0]["pmid"] == "100"
    assert contradictory_passages("EGFR signaling was observed.", "100") == []


def test_report_contains_query_and_pdf_header():
    result = {
        "query": "EGFR lung cancer",
        "papers_found": 0,
        "findings_extracted": 0,
        "target_ranking": [],
        "recommendations": [],
        "scored_findings": [],
        "contradictory_evidence": [],
        "analysis": {},
    }
    text = render_report_text(result)
    assert "EGFR lung cancer" in text
    assert "not a clinical decision" in text
    pdf = render_report_pdf(result)
    assert pdf.startswith(b"%PDF")
    assert b"EGFR lung cancer" in pdf


def test_webhook_signatures_and_quota(client: TestClient):
    import hashlib
    import hmac
    import json
    import time

    payload = json.dumps({"type": "checkout.session.completed", "data": {"object": {}}}).encode()
    stamp = str(int(time.time()))
    signed = f"{stamp}.".encode() + payload
    signature = hmac.new(b"whsec_test", signed, hashlib.sha256).hexdigest()
    bad = client.post(
        "/billing/webhook/stripe",
        content=payload,
        headers={"stripe-signature": f"t={stamp},v1=deadbeef"},
    )
    assert bad.status_code == 400
    good = client.post(
        "/billing/webhook/stripe",
        content=payload,
        headers={"stripe-signature": f"t={stamp},v1={signature}"},
    )
    assert good.status_code == 200

    razor_payload = b'{"event":"payment.failed","payload":{}}'
    razor_sig = hmac.new(b"razor_test", razor_payload, hashlib.sha256).hexdigest()
    assert verify_razorpay_signature(razor_payload, "nope", "razor_test") is False
    assert verify_stripe_signature(payload, f"t={stamp},v1={signature}", "whsec_test") is True
    rejected = client.post(
        "/billing/webhook/razorpay",
        content=razor_payload,
        headers={"x-razorpay-signature": "nope"},
    )
    assert rejected.status_code == 400
    accepted = client.post(
        "/billing/webhook/razorpay",
        content=razor_payload,
        headers={"x-razorpay-signature": razor_sig},
    )
    assert accepted.status_code == 200

    checkout = client.post("/billing/checkout", json={"plan": "pro", "provider": "stripe"})
    assert checkout.status_code == 401
    metrics = client.get("/quality/metrics")
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["measured"] is True
    assert body["unsupported_claims_that_validated"] == 0
    assert body["neutral_wording_flagged"] == 0
    assert body["negative_wording_detected"] >= 1


def test_quality_module_matches_endpoint_rules():
    report = measure()
    mapping = report["target_identifier_mapping"]
    assert mapping["measured"] is True
    assert mapping["denominator"] >= 1
    assert report["evidence_extraction_precision"]["measured"] is False


def test_saved_report_uses_the_submitted_result(client: TestClient):
    saved = client.post(
        "/research/report",
        json={
            "report_format": "text",
            "result": {
                "query": "EGFR lung cancer",
                "papers_found": 1,
                "findings_extracted": 1,
                "target_ranking": [],
                "recommendations": [],
                "scored_findings": [{
                    "pmid": "10000001",
                    "title": "EGFR mutations in lung adenocarcinoma",
                    "pubmed_url": "https://pubmed.ncbi.nlm.nih.gov/10000001/",
                }],
                "contradictory_evidence": [],
                "analysis": {},
            },
        },
    )
    assert saved.status_code == 200
    assert "EGFR lung cancer" in saved.text
    assert "10000001" in saved.text
    missing = client.post("/research/report", json={"report_format": "text", "result": {}})
    assert missing.status_code == 400


def test_invalid_gene_does_not_invent_a_pathway(client: TestClient):
    response = client.get("/pathways/resolve", params={"gene": "not a gene"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "invalid_target"
    assert body["edges"] == []


def test_register_and_project_roundtrip(client: TestClient):
    created = client.post(
        "/auth/register",
        json={"email": "lab@example.com", "password": "research-pass-1"},
    )
    assert created.status_code == 200
    token = created.json()["token"]
    saved = client.post(
        "/projects",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "EGFR session", "query": "EGFR lung cancer", "payload": {"papers_found": 0}},
    )
    assert saved.status_code == 200
    listed = client.get("/projects", headers={"Authorization": f"Bearer {token}"})
    assert listed.json()["projects"][0]["query"] == "EGFR lung cancer"
    billing = client.post(
        "/billing/checkout",
        headers={"Authorization": f"Bearer {token}"},
        json={"plan": "pro", "provider": "stripe"},
    )
    assert billing.status_code == 503

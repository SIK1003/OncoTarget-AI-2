"""System integration tests: real FastAPI app, real pipeline, PubMed faked at the HTTP layer.

Requires fastapi and httpx (both in requirements.txt). No network access.
"""
import hashlib
import hmac
import json
import time

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from backend import pubmed

XML = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>10000001</PMID><Article>
<ArticleTitle>EGFR L858R mutation and treatment response</ArticleTitle>
<Abstract><AbstractText>Osimertinib is a tyrosine kinase inhibitor targeting EGFR. Patients showed clinical response. The primary endpoint was met.</AbstractText></Abstract>
<PublicationTypeList><PublicationType>Clinical Trial</PublicationType></PublicationTypeList>
</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.1000/own</ArticleId></ArticleIdList></PubmedData>
</PubmedArticle></PubmedArticleSet>"""


class Reply:
    content = XML

    def json(self):
        return {"esearchresult": {"idlist": ["10000001"]}}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec")
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setattr(pubmed, "_get_with_retry", lambda *a, **k: Reply())
    from backend import security
    from backend.main import app
    return TestClient(app)


def register(client, email="a@lab.org"):
    body = client.post("/auth/register", json={"email": email, "password": "long-password-1"}).json()
    return body["user_id"], {"Authorization": f"Bearer {body['token']}"}


def stripe(client, event):
    payload = json.dumps(event).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(b"whsec", stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/stripe", content=payload,
                       headers={"stripe-signature": f"t={stamp},v1={sig}"})


def plan_of(client, auth):
    return client.get("/billing/entitlements", headers=auth).json()["plan"]["id"]


def test_health(client):
    assert client.get("/health").json()["status"] == "healthy"


def test_full_pipeline(client):
    response = client.get("/research/intelligence", params={"query": "EGFR lung cancer"})
    assert response.status_code == 200
    body = response.json()
    assert [t["target"] for t in body["target_ranking"]] == ["EGFR"]
    assert body["recommendations"][0]["therapy"] == "osimertinib"
    assert body["recommendations"][0]["clinical_efficacy_established"] is False
    assert body["scored_findings"][0]["doi"] == "10.1000/own"
    assert "scored_findings" not in body["analysis"]


@pytest.mark.parametrize("path", ["search", "analyze", "targets", "evidence", "recommendations"])
def test_research_routes(client, path):
    assert client.get(f"/research/{path}", params={"query": "EGFR"}).status_code == 200


def test_empty_query_rejected(client):
    assert client.get("/research/intelligence", params={"query": "  "}).status_code == 400


def test_upstream_error_does_not_leak(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret-internal-detail")
    monkeypatch.setattr(pubmed, "_get_with_retry", boom)
    response = client.get("/research/intelligence", params={"query": "EGFR"})
    assert response.status_code == 500 and "secret-internal-detail" not in response.text


def test_free_web_quota(client):
    web = {"X-OncoTarget-Client": "web"}
    codes = [client.get("/research/intelligence", params={"query": "EGFR"}, headers=web).status_code
             for _ in range(9)]
    assert codes == [200] * 8 + [429]


@pytest.mark.parametrize("fmt,start", [("html", b"<!DOCTYPE"), ("pdf", b"%PDF"), ("text", b"OncoTarget")])
def test_report_formats(client, fmt, start):
    response = client.get("/research/report", params={"query": "EGFR", "report_format": fmt})
    assert response.status_code == 200 and response.content.startswith(start)


def test_subscription_lifecycle(client):
    user, auth = register(client)
    session = {"id": "cs_1", "metadata": {"user_id": user, "plan": "pro"}, "payment_status": "unpaid"}
    stripe(client, {"type": "checkout.session.completed", "data": {"object": session}})
    assert plan_of(client, auth) == "free"
    session["payment_status"] = "paid"
    stripe(client, {"type": "checkout.session.completed", "data": {"object": session}})
    assert plan_of(client, auth) == "pro"
    stripe(client, {"type": "customer.subscription.deleted",
                    "data": {"object": {"metadata": {"user_id": user}}}})
    assert plan_of(client, auth) == "free"


def test_projects_are_private(client):
    _, first = register(client, "one@lab.org")
    _, second = register(client, "two@lab.org")
    client.post("/projects", headers=first, json={"name": "n", "query": "q"})
    assert client.get("/projects", headers=second).json()["projects"] == []
    assert client.get("/projects").status_code == 401


def test_team_requires_plan(client):
    _, auth = register(client)
    assert client.get("/team", headers=auth).status_code == 403

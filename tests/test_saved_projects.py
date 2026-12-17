"""Saving, reopening and deleting saved research, one account at a time."""
import pytest
from fastapi.testclient import TestClient

from backend import passwords, security

SUMMARY = {"version": 1, "papers_found": 5, "targets": [{"target": "EGFR", "tier": "limited", "tier_label": "Limited literature support", "pmids": ["1", "2"]}]}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    monkeypatch.setattr(passwords, "ITERATIONS", 2_000)
    monkeypatch.setattr(passwords, "LEGACY_ITERATIONS", 1_000)
    from backend.main import app
    return TestClient(app)


def sign_up(client, email):
    token = client.post("/auth/register", json={"email": email, "password": "long-password-1"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def save(client, headers, query="EGFR NSCLC"):
    return client.post("/projects", headers=headers, json={"name": query, "query": query, "payload": SUMMARY})


def test_a_saved_item_can_be_listed_reopened_and_deleted(client):
    mine = sign_up(client, "a@lab.org")
    saved = save(client, mine)
    assert saved.status_code == 200
    project_id = saved.json()["id"]
    listing = client.get("/projects", headers=mine).json()["projects"]
    assert [p["id"] for p in listing] == [project_id]
    opened = client.get(f"/projects/{project_id}", headers=mine).json()
    assert opened["query"] == "EGFR NSCLC" and opened["payload"]["targets"][0]["tier_label"] == "Limited literature support"
    assert "payload_json" not in opened
    assert client.delete(f"/projects/{project_id}", headers=mine).json() == {"deleted": True}
    assert client.get("/projects", headers=mine).json()["projects"] == []
    assert client.get(f"/projects/{project_id}", headers=mine).status_code == 404


def test_nobody_can_open_or_delete_someone_elses_saved_item(client):
    owner = sign_up(client, "a@lab.org")
    other = sign_up(client, "b@lab.org")
    project_id = save(client, owner).json()["id"]
    assert client.get(f"/projects/{project_id}", headers=other).status_code == 404
    assert client.delete(f"/projects/{project_id}", headers=other).status_code == 404
    assert client.get("/projects", headers=other).json()["projects"] == []
    assert client.get(f"/projects/{project_id}", headers=owner).status_code == 200


def test_saved_items_need_a_sign_in(client):
    assert client.get("/projects").status_code == 401
    assert client.get("/projects/abc").status_code == 401
    assert client.delete("/projects/abc").status_code == 401
    assert client.post("/projects", json={"name": "x", "query": "x", "payload": {}}).status_code == 401


def test_the_hundred_item_limit_is_stated_plainly(client, monkeypatch):
    monkeypatch.setattr(security, "MAX_PROJECTS_PER_USER", 2)
    mine = sign_up(client, "a@lab.org")
    assert save(client, mine, "one").status_code == 200 and save(client, mine, "two").status_code == 200
    full = save(client, mine, "three")
    assert full.status_code == 409 and "Delete one before saving another" in full.json()["detail"]
    other = sign_up(client, "b@lab.org")
    assert save(client, other).status_code == 200


def test_the_browser_may_send_delete(client):
    reply = client.options("/projects/abc", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "DELETE"})
    assert "DELETE" in reply.headers.get("access-control-allow-methods", "")

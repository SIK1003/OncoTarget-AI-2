"""Team invites are emailed when email is configured, and stored either way."""
import pytest
from fastapi.testclient import TestClient

from backend import mailer, security
from backend.security import connect
from backend import accounts


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setenv("ONCOTARGET_OWNER_EMAILS", "boss@lab.org")
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    from backend.main import app
    return TestClient(app)


def owner_headers(client):
    body = client.post("/auth/register", json={"email": "boss@lab.org", "password": "long-password-1"}).json()
    with connect() as conn:
        accounts._ensure_state(conn, body["user_id"])
        conn.execute("UPDATE account_state SET verified_at = ? WHERE user_id = ?", ("2026-01-01T00:00:00+00:00", body["user_id"]))
    return {"Authorization": "Bearer " + body["token"], "x-oncotarget-client": "web"}


def test_invite_is_emailed_when_mail_is_configured(client, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "web_url", lambda: "https://app.example")
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append((to, subject, body)) or True)
    reply = client.post("/team/invites", json={"email": "Friend@Lab.org"}, headers=owner_headers(client))
    assert reply.status_code == 200
    assert reply.json()["email_delivery"] == "sent"
    assert sent[-1][0] == "friend@lab.org" and "https://app.example/account" in sent[-1][2]


def test_invite_is_stored_when_mail_is_not_configured(client, monkeypatch):
    monkeypatch.setattr(mailer, "configured", lambda: False)
    reply = client.post("/team/invites", json={"email": "friend@lab.org"}, headers=owner_headers(client))
    assert reply.status_code == 200
    assert "not sent" in reply.json()["note"]


def test_failed_send_is_reported(client, monkeypatch):
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "web_url", lambda: "https://app.example")
    monkeypatch.setattr(mailer, "send", lambda *a: False)
    reply = client.post("/team/invites", json={"email": "friend@lab.org"}, headers=owner_headers(client))
    assert reply.json()["email_delivery"] == "failed"

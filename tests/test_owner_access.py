"""Lifetime free access for the developer, only for a confirmed address."""
import pytest
from fastapi.testclient import TestClient

from backend import accounts, security
from backend.security import connect

OWNER = "owner@lab.org"
PASSWORD = "long-password-1"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setenv("ONCOTARGET_OWNER_EMAILS", f" {OWNER.upper()} , other@lab.org ")
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    from backend.main import app
    return TestClient(app)


def register(client, email):
    body = client.post("/auth/register", json={"email": email, "password": PASSWORD}).json()
    return body["user_id"], {"Authorization": "Bearer " + body["token"], "x-oncotarget-client": "web"}


def confirm(user_id):
    with connect() as conn:
        accounts._ensure_state(conn, user_id)
        conn.execute("UPDATE account_state SET verified_at = ? WHERE user_id = ?", ("2026-01-01T00:00:00+00:00", user_id))


def plan_of(client, headers):
    return client.get("/billing/entitlements", headers=headers).json()["plan"]


def test_confirmed_owner_gets_the_owner_plan(client):
    user_id, headers = register(client, OWNER)
    confirm(user_id)
    plan = plan_of(client, headers)
    assert plan["id"] == "owner" and plan["team"] is True and plan["status"] == "active"
    assert plan["monthly_searches"] > 1_000_000 and plan["expires_at"] is None


def test_unconfirmed_owner_address_stays_on_free(client):
    _, headers = register(client, OWNER)
    assert plan_of(client, headers)["id"] == "free"


def test_other_users_are_not_affected(client):
    user_id, headers = register(client, "someone@lab.org")
    confirm(user_id)
    assert plan_of(client, headers)["id"] == "free"


def test_no_setting_means_no_owner(client, monkeypatch):
    user_id, headers = register(client, OWNER)
    confirm(user_id)
    monkeypatch.delenv("ONCOTARGET_OWNER_EMAILS")
    assert plan_of(client, headers)["id"] == "free"


def test_owner_is_never_blocked_by_monthly_limits(client, monkeypatch):
    user_id, headers = register(client, OWNER)
    confirm(user_id)
    fake = type("R", (), {"headers": {key.lower(): value for key, value in headers.items()},
                          "client": type("C", (), {"host": "1.1.1.1"})()})()
    for _ in range(12):  # the free plan stops at 8
        with security.metered(fake, 5, "search"):
            pass
    assert plan_of(client, headers)["id"] == "owner"


def test_owner_plan_is_not_listed_publicly_or_purchasable(client):
    assert "owner" not in client.get("/billing/plans").json()["plans"]
    user_id, headers = register(client, OWNER)
    confirm(user_id)
    response = client.post("/billing/checkout", json={"plan": "pro", "provider": "stripe"}, headers=headers)
    assert response.status_code == 400 and "owner access" in response.json()["detail"]

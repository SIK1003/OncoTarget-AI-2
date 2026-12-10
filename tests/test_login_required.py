"""Research and the other metered routes need an account on a public deployment."""
import pytest
from fastapi.testclient import TestClient

from backend import security

PASSWORD = "long-password-1"
WEB = {"x-oncotarget-client": "web"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_REQUIRE_LOGIN", raising=False)
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    from backend.main import app
    return TestClient(app)


def sign_in(client):
    token = client.post("/auth/register", json={"email": "r@lab.org", "password": PASSWORD}).json()["token"]
    return {**WEB, "Authorization": "Bearer " + token}


def test_anonymous_research_is_refused_in_production(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    for path in ("/research/search", "/research/intelligence"):
        response = client.get(path, params={"query": "EGFR lung cancer"}, headers=WEB)
        assert response.status_code == 401, path
        assert "Sign in" in response.json()["detail"]
    # Refused before any quota or rate-limit row is written.
    assert security._usage("ip:testclient")["searches"] == 0


def test_anonymous_paid_routes_are_refused_in_production(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    assert client.get("/pathways/EGFR", headers=WEB).status_code in (401, 404)
    assert client.get("/team/members", headers=WEB).status_code in (401, 404)


def test_signed_in_user_passes_the_login_check(client, monkeypatch):
    headers = sign_in(client)
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    # A bad query is rejected by validation (400/422), which proves the login check was passed.
    response = client.get("/research/search", params={"query": ""}, headers=headers)
    assert response.status_code != 401


def test_a_bad_token_is_treated_as_anonymous(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    response = client.get("/research/search", params={"query": "EGFR"}, headers={**WEB, "Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_setting_overrides_the_default(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    monkeypatch.setenv("ONCOTARGET_REQUIRE_LOGIN", "false")
    assert security.login_required() is False
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setenv("ONCOTARGET_REQUIRE_LOGIN", "true")
    assert security.login_required() is True


def test_local_development_stays_open_by_default(client, monkeypatch):
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    assert security.login_required() is False


def test_public_pages_stay_open(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_ENV", "production")
    for path in ("/health", "/billing/plans", "/sources"):
        assert client.get(path, headers=WEB).status_code == 200, path

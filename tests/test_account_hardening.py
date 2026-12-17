"""Password storage, sign-in lockout, error replies and browser headers."""
import hashlib
import secrets
import time

import pytest
from fastapi.testclient import TestClient

from backend import passwords, security
from backend.security import connect

PASSWORD = "long-password-1"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    monkeypatch.setattr(passwords, "ITERATIONS", 2_000)  # keep the suite fast; the format is what is tested
    monkeypatch.setattr(passwords, "LEGACY_ITERATIONS", 1_000)
    from backend.main import app
    return TestClient(app)


def register(client, email="a@lab.org", password=PASSWORD):
    return client.post("/auth/register", json={"email": email, "password": password})


def stored_hash(email):
    with connect() as conn:
        return conn.execute("SELECT password_hash FROM users WHERE email = ?", (email,)).fetchone()["password_hash"]


def test_new_passwords_are_stored_with_algorithm_and_cost(client):
    assert register(client).status_code == 200
    value = stored_hash("a@lab.org")
    assert value.startswith("pbkdf2_sha256$2000$")
    assert PASSWORD not in value


def test_an_older_hash_still_signs_in_and_is_upgraded(client):
    salt = secrets.token_hex(16)
    legacy = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt.encode(), passwords.LEGACY_ITERATIONS).hex()
    with connect() as conn:
        conn.execute("INSERT INTO users (id, email, password_hash, password_salt, created_at) VALUES (?, ?, ?, ?, ?)",
                     ("u-old", "old@lab.org", legacy, salt, "2026-01-01T00:00:00+00:00"))
    reply = client.post("/auth/login", json={"email": "old@lab.org", "password": PASSWORD})
    assert reply.status_code == 200
    assert stored_hash("old@lab.org").startswith("pbkdf2_sha256$")
    assert client.post("/auth/login", json={"email": "old@lab.org", "password": PASSWORD}).status_code == 200


def test_repeated_wrong_passwords_lock_the_account_for_a_while(client):
    register(client)
    codes = [client.post("/auth/login", json={"email": "a@lab.org", "password": "wrong-password-x"}).status_code
             for _ in range(passwords.FAIL_LIMIT + 2)]
    assert codes[:passwords.FAIL_LIMIT] == [401] * passwords.FAIL_LIMIT
    assert codes[-1] == 429
    # even the right password waits out the lockout
    assert client.post("/auth/login", json={"email": "a@lab.org", "password": PASSWORD}).status_code == 429


def test_unknown_addresses_are_throttled_the_same_way(client):
    codes = [client.post("/auth/login", json={"email": "nobody@lab.org", "password": "wrong-password-x"}).status_code
             for _ in range(passwords.FAIL_LIMIT + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {401}


def test_a_good_sign_in_clears_earlier_failures(client):
    register(client)
    for _ in range(3):
        client.post("/auth/login", json={"email": "a@lab.org", "password": "wrong-password-x"})
    assert client.post("/auth/login", json={"email": "a@lab.org", "password": PASSWORD}).status_code == 200
    for _ in range(passwords.FAIL_LIMIT - 1):
        assert client.post("/auth/login", json={"email": "a@lab.org", "password": "wrong-password-x"}).status_code == 401


def test_the_current_password_check_is_limited_too(client):
    body = register(client).json()
    headers = {"Authorization": "Bearer " + body["token"], "x-oncotarget-client": "web"}
    codes = [client.post("/auth/password/change", json={"current_password": "wrong-password-x", "new_password": "another-long-pass-9"},
                         headers=headers).status_code for _ in range(passwords.FAIL_LIMIT + 1)]
    assert codes[-1] == 429


@pytest.mark.parametrize("bad", ["short", "password123", "aaaaaaaaaaaa", "a" * 300, "a@lab.org"])
def test_weak_passwords_are_refused_at_sign_up(client, bad):
    assert register(client, password=bad).status_code == 400


def test_the_local_part_of_the_email_is_not_accepted_as_password(client):
    assert register(client, email="researcher1@lab.org", password="researcher1").status_code == 400


def test_a_malformed_request_does_not_echo_the_password(client):
    secret = 123456789012345
    reply = client.post("/auth/login", json={"email": "a@lab.org", "password": secret})
    assert reply.status_code == 422
    assert str(secret) not in reply.text


def test_replies_carry_safety_headers_and_account_replies_are_not_cached(client):
    health = client.get("/health")
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "no-referrer"
    login = register(client)
    assert login.headers["cache-control"] == "no-store"


def test_sign_in_lifetime_is_configurable_and_bounded(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.delenv("ONCOTARGET_SESSION_HOURS", raising=False)
    assert security.session_hours() == 72
    monkeypatch.setenv("ONCOTARGET_SESSION_HOURS", "5000")
    assert security.session_hours() == 720
    monkeypatch.setenv("ONCOTARGET_SESSION_HOURS", "junk")
    assert security.session_hours() == 72


def test_me_reports_who_is_signed_in_and_rejects_everyone_else(client):
    token = register(client).json()["token"]
    mine = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert mine.status_code == 200 and mine.json() == {"email": "a@lab.org", "verified": False, "name": None}
    assert "no-store" in mine.headers["cache-control"]
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    client.post("/auth/logout-all", headers={"Authorization": f"Bearer {token}"})
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

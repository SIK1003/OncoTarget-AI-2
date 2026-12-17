from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app

PASSWORD = "correct-horse-battery-9"
client = TestClient(app)


def _register(email: str, **extra):
    return client.post("/auth/register", json={"email": email, "password": PASSWORD, "accept_terms": True, **extra})


def _auth(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_name_is_saved_at_sign_up_and_shown_by_me(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB_PATH", str(tmp_path / "t.db"))
    reply = _register("ada@lab.org", name="  Ada   Lovelace ")
    assert reply.status_code == 200, reply.text
    assert reply.json()["name"] == "Ada Lovelace"
    me = client.get("/auth/me", headers=_auth(reply.json()["token"])).json()
    assert me["name"] == "Ada Lovelace" and me["email"] == "ada@lab.org"


def test_name_is_optional(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB_PATH", str(tmp_path / "t.db"))
    token = _register("nobody@lab.org").json()["token"]
    assert client.get("/auth/me", headers=_auth(token)).json()["name"] is None
    token = _register("blank@lab.org", name="   ").json()["token"]
    assert client.get("/auth/me", headers=_auth(token)).json()["name"] is None


@pytest.mark.parametrize("bad", ["<script>alert(1)</script>", "x" * 61, "line\x00break"])
def test_bad_names_are_refused_and_no_account_is_created(tmp_path, monkeypatch, bad):
    monkeypatch.setenv("ONCOTARGET_DB_PATH", str(tmp_path / "t.db"))
    assert _register("bad@lab.org", name=bad).status_code == 400
    # The email is still free, so the person can try again with a good name.
    assert _register("bad@lab.org", name="Fine Name").status_code == 200


def test_change_and_clear_name_needs_sign_in(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB_PATH", str(tmp_path / "t.db"))
    token = _register("edit@lab.org", name="Old").json()["token"]
    assert client.put("/auth/profile", json={"name": "New Name"}).status_code == 401
    assert client.put("/auth/profile", json={"name": "New Name"}, headers=_auth(token)).json() == {"name": "New Name"}
    assert client.get("/auth/me", headers=_auth(token)).json()["name"] == "New Name"
    assert client.put("/auth/profile", json={"name": ""}, headers=_auth(token)).json() == {"name": None}
    assert client.put("/auth/profile", json={"name": "<b>"}, headers=_auth(token)).status_code == 400


def test_names_are_per_account_and_deleted_with_the_account(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB_PATH", str(tmp_path / "t.db"))
    a = _register("a@lab.org", name="Alice").json()["token"]
    b = _register("b@lab.org", name="Bob").json()["token"]
    assert client.get("/auth/me", headers=_auth(a)).json()["name"] == "Alice"
    assert client.get("/auth/me", headers=_auth(b)).json()["name"] == "Bob"
    export = client.get("/account/export", headers=_auth(a)).json()
    assert export["account"]["name"] == "Alice"
    from backend import accounts
    from backend.db import connect
    with connect() as conn:
        uid = dict(conn.execute("SELECT id FROM users WHERE email = ?", ("a@lab.org",)).fetchone())["id"]
    accounts.delete_account(uid, PASSWORD)
    assert accounts.get_name(uid) is None


def test_cors_allows_put():
    reply = client.options("/auth/profile", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "PUT"})
    assert "PUT" in reply.headers.get("access-control-allow-methods", "")

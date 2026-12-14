"""Fix 7: container and CI hardening. Fix 8: Streamlit sign-in."""
import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional

import pytest
import requests
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("name,user", [("Dockerfile", "app"), ("web/Dockerfile", "node")])
def test_containers_do_not_run_as_root(name, user):
    lines = read(name).splitlines()
    assert f"USER {user}" in lines
    assert lines.index(f"USER {user}") < next(i for i, line in enumerate(lines) if line.startswith("CMD"))


def test_requirements_are_pinned_or_bounded():
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in read(name).splitlines():
            if line and not line.startswith(("#", "-r")):
                assert "==" in line or "<" in line, line


def streamlit_functions(state, fake_requests):
    tree = ast.parse(read("frote/app.py"))
    wanted = [n for n in tree.body if isinstance(n, ast.FunctionDef)
              and n.name in {"auth_headers", "account_request", "api_get"}]
    scope = {"st": SimpleNamespace(session_state=state), "requests": fake_requests,
             "BACKEND_URL": "http://api", "REQUEST_TIMEOUT": 5,
             "Any": Any, "Dict": Dict, "Optional": Optional}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), "app", "exec"), scope)
    return scope


def fake(status, body, calls):
    def send(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(status_code=status, json=lambda: body, text=str(body))
    return SimpleNamespace(get=send, post=send, exceptions=requests.exceptions)


def test_streamlit_sends_the_token_only_when_signed_in():
    calls, state = [], {}
    scope = streamlit_functions(state, fake(200, {"ok": 1}, calls))
    scope["api_get"]("/research/intelligence")
    state["token"] = "abc"
    scope["api_get"]("/research/intelligence")
    assert [c[1]["headers"] for c in calls] == [{}, {"Authorization": "Bearer abc"}]


@pytest.mark.parametrize("create,path", [(False, "/auth/login"), (True, "/auth/register")])
def test_streamlit_sign_in_and_register(create, path):
    calls = []
    scope = streamlit_functions({}, fake(200, {"token": "t", "email": "a@b.c"}, calls))
    account, error = scope["account_request"]("a@b.c", "long-password-1", create)
    assert account["token"] == "t" and error is None and calls[0][0] == "http://api" + path


def test_streamlit_shows_the_server_message_on_failure():
    scope = streamlit_functions({}, fake(401, {"detail": "Email or password is incorrect."}, []))
    assert scope["account_request"]("a@b.c", "x") == (None, "Email or password is incorrect.")


def test_sign_in_attempts_are_rate_limited(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    from backend.main import app
    client = TestClient(app)
    # A different address each time, so this exercises the per-network limit, not the per-account lockout.
    codes = [client.post("/auth/login", json={"email": f"a{i}@b.co", "password": "wrong-password"}).status_code
             for i in range(41)]
    assert codes == [401] * 40 + [429]


def test_signed_in_users_do_not_share_a_rate_bucket(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "s" * 40)
    from backend import security
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1)
    def request(user):
        return SimpleNamespace(headers={"authorization": "Bearer " + security.issue_token(user, "e@x.org")},
                               client=SimpleNamespace(host="10.0.0.1"))
    security.enforce_quota(request("u1"), 1, "pathway", always=True)
    security.enforce_quota(request("u2"), 1, "pathway", always=True)

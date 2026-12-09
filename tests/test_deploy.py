"""Database selection, hosting behaviour and deployment files."""
import json
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import db, security

ROOT = Path(__file__).resolve().parents[1]


def request(host="10.0.0.1", **headers):
    return SimpleNamespace(headers={k.replace("_", "-"): v for k, v in headers.items()},
                           client=SimpleNamespace(host=host))


@pytest.mark.sqlite_only
def test_sqlite_is_the_default():
    with security.connect() as conn:
        assert isinstance(conn, sqlite3.Connection)


@pytest.mark.parametrize("name", ["DATABASE_URL", "POSTGRES_URL"])
def test_postgres_url_is_read_from_either_variable(name, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv(name, "postgresql://u:p@host/db")
    assert db.database_url() == "postgresql://u:p@host/db"


def test_other_url_schemes_are_refused(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://u:p@host/db")
    with pytest.raises(db.ConfigurationError, match="postgresql://"):
        db.database_url()


def test_placeholders_are_translated():
    assert db._translate("a = ? AND b LIKE '%x' AND c = ?") == "a = %s AND b LIKE '%%x' AND c = %s"


def test_rows_read_by_name_or_position():
    row = db.Row([("id", "1"), ("plan", "pro")])
    assert row["plan"] == row[1] == "pro" and dict(row) == {"id": "1", "plan": "pro"}


@pytest.mark.parametrize("variables,expected", [
    ({}, False), ({"VERCEL": "1"}, True), ({"VERCEL_ENV": "production"}, True),
    ({"VERCEL_ENV": "preview"}, True), ({"VERCEL": "1", "VERCEL_ENV": "development"}, False),
])
def test_deployed_vercel_functions_are_detected(variables, expected, monkeypatch):
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    assert db.serverless() is expected and security.is_production() is expected


@pytest.mark.sqlite_only
def test_vercel_without_a_database_fails_clearly(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    for action in (security.assert_production_config, security.connect):
        with pytest.raises(db.ConfigurationError, match="DATABASE_URL"):
            action()


def test_vercel_requires_a_real_token_secret(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db")
    monkeypatch.delenv("ONCOTARGET_TOKEN_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="ONCOTARGET_TOKEN_SECRET"):
        security.assert_production_config()
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "k" * 40)
    security.assert_production_config()


def test_vercel_reads_the_forwarded_address(monkeypatch):
    monkeypatch.delenv("ONCOTARGET_TRUSTED_PROXY_HOPS", raising=False)
    caller = request(x_forwarded_for="203.0.113.7")
    assert security.client_address(caller) == "10.0.0.1"
    monkeypatch.setenv("VERCEL", "1")
    assert security.client_address(caller) == "203.0.113.7"


def test_stale_rate_rows_are_purged():
    with security.connect() as conn:
        conn.execute("INSERT INTO rate_hits (client, stamp) VALUES (?, ?)", ("gone", 1.0))
    security._purge_rate_hits(1_800_000_000.0)
    with security.connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM rate_hits").fetchone()["n"] == 0


def test_releasing_never_goes_below_zero():
    period = security._usage("s")["period"]
    security._release("s", "search", period)
    assert security._usage("s")["searches"] == 0


def test_nul_character_in_stored_text_does_not_crash():
    account = security.register_user("nul@lab.org", "long-password-1")
    saved = security.save_project(account["user_id"], "a\x00b", "EGFR", {})
    assert security.list_projects(account["user_id"])[0]["id"] == saved["id"]


def test_cors_origin_trailing_slash_is_ignored(monkeypatch):
    from backend.platform_api import _origins
    monkeypatch.setenv("ONCOTARGET_CORS_ORIGINS", "https://web.example.app/, http://localhost:3000")
    assert _origins() == ["https://web.example.app", "http://localhost:3000"]


# ---- deployment files -------------------------------------------------------
def read(name):
    return (ROOT / name).read_text(encoding="utf-8-sig")


def test_vercel_entrypoint_exposes_the_app():
    import main
    from backend.main import app
    assert main.app is app


def test_runtime_requirements_hold_no_development_packages():
    names = {re.split(r"[\[<>=]", line)[0] for line in read("requirements.txt").splitlines()
             if line and not line.startswith(("#", "-"))}
    assert names == {"fastapi", "uvicorn", "requests", "pydantic", "psycopg"}


def test_vercel_bundle_keeps_what_the_api_reads():
    excluded = json.loads(read("vercel.json"))["functions"]["main.py"]["excludeFiles"]
    patterns = excluded.strip("{}").split(",")
    assert not any(p.startswith(("backend", "main.py", "requirements", "tests/fixtures", "tests/**")) for p in patterns)


def test_render_blueprint_uses_a_database_that_survives_deploys():
    text = read("render.yaml")
    assert "databases:" in text and "key: DATABASE_URL" in text and "requirements.txt" in text

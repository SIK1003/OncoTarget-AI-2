"""
Tests use a throwaway SQLite file by default, and never the DATABASE_URL of the shell.

To run the same tests on PostgreSQL, set TEST_DATABASE_URL to a database whose
name contains "test". Its "public" schema is DROPPED before every test.
"""
import os
from urllib.parse import urlsplit

import pytest

from backend import db

TEST_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
_HOST_VARIABLES = ("DATABASE_URL", "POSTGRES_URL", "VERCEL", "VERCEL_ENV")


def pytest_configure(config):
    config.addinivalue_line("markers", "sqlite_only: exercises behaviour specific to SQLite")
    if TEST_URL and "test" not in urlsplit(TEST_URL).path:
        raise pytest.UsageError("TEST_DATABASE_URL must name a database containing 'test'; its data is erased.")


@pytest.fixture(autouse=True)
def isolated_database(request, tmp_path, monkeypatch):
    for name in _HOST_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "isolated.db"))
    if not TEST_URL or request.node.get_closest_marker("sqlite_only"):
        return
    monkeypatch.setenv("DATABASE_URL", TEST_URL)
    with db.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    db._ready_urls.discard(TEST_URL)

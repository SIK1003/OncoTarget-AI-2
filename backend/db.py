"""
Database connections. SQLite by default; PostgreSQL when DATABASE_URL is set.

Callers write SQL with "?" placeholders and use the connection in a "with"
block, which commits or rolls back and then closes it, on either database.

Serverless hosts such as Vercel have a read-only filesystem that is not shared
between instances, so they need PostgreSQL.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable, Sequence, Tuple, Type

_URL_VARIABLES = ("DATABASE_URL", "POSTGRES_URL")
_SCHEMA_LOCK = threading.Lock()
_ready_urls: set = set()

# {serial} and {double} differ between the two databases.
_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        password_salt TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS subscriptions (
        user_id TEXT PRIMARY KEY,
        plan TEXT NOT NULL,
        status TEXT NOT NULL,
        provider TEXT,
        provider_ref TEXT,
        updated_at TEXT NOT NULL,
        expires_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS rate_hits (
        client TEXT NOT NULL,
        stamp {double} NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS rate_hits_client ON rate_hits (client, stamp)",
    """CREATE TABLE IF NOT EXISTS webhook_events (
        provider TEXT NOT NULL,
        event_key TEXT NOT NULL,
        received_at TEXT NOT NULL,
        PRIMARY KEY (provider, event_key)
    )""",
    """CREATE TABLE IF NOT EXISTS usage_counters (
        subject TEXT NOT NULL,
        period TEXT NOT NULL,
        searches INTEGER NOT NULL DEFAULT 0,
        structures INTEGER NOT NULL DEFAULT 0,
        reports INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (subject, period)
    )""",
    """CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        query TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS audit_log (
        id {serial},
        created_at TEXT NOT NULL,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS team_members (
        team_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        role TEXT NOT NULL,
        PRIMARY KEY (team_id, user_id)
    )""",
    """CREATE TABLE IF NOT EXISTS account_state (
        user_id TEXT PRIMARY KEY,
        session_version INTEGER NOT NULL DEFAULT 0,
        verified_at TEXT,
        terms_version TEXT,
        terms_accepted_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS account_profile (
        user_id TEXT PRIMARY KEY,
        display_name TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS account_tokens (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        purpose TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS billing_refs (
        provider TEXT NOT NULL,
        kind TEXT NOT NULL,
        ref TEXT NOT NULL,
        user_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (provider, kind, ref)
    )""",
    """CREATE TABLE IF NOT EXISTS team_invites (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        email TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
)


class ConfigurationError(RuntimeError):
    """The database settings cannot work on this host."""


def database_url() -> str:
    """The PostgreSQL URL, or an empty string to use SQLite."""
    for name in _URL_VARIABLES:
        value = os.environ.get(name, "").strip()
        if value:
            if not value.startswith(("postgres://", "postgresql://")):
                raise ConfigurationError(f"{name} must start with postgresql:// (or postgres://).")
            return value
    return ""


def serverless() -> bool:
    """True on a deployed Vercel function ('vercel dev' reports 'development')."""
    environment = os.environ.get("VERCEL_ENV", "").lower()
    if environment:
        return environment != "development"
    return bool(os.environ.get("VERCEL"))


def check_configuration() -> None:
    if not database_url() and serverless():
        raise ConfigurationError(
            "Set DATABASE_URL to a PostgreSQL database. SQLite cannot store data on Vercel."
        )


# ---- SQLite -----------------------------------------------------------------
class _SqliteConnection(sqlite3.Connection):
    """'with' commits or rolls back, then closes (sqlite3 alone leaves it open)."""

    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


def db_path() -> Path:
    path = Path(os.environ.get("ONCOTARGET_DB", "data/oncotarget.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect_sqlite() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), factory=_SqliteConnection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    for statement in _SCHEMA:
        conn.execute(statement.format(serial="INTEGER PRIMARY KEY AUTOINCREMENT", double="REAL"))
    return conn


# ---- PostgreSQL -------------------------------------------------------------
class Row(dict):
    """A row read by column name, or by position like sqlite3.Row."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _row_factory(cursor):
    names = [column.name for column in cursor.description or []]
    return lambda values: Row(zip(names, values))


def _translate(sql: str) -> str:
    """Turn "?" placeholders into psycopg's "%s". No SQL here has a literal "?"."""
    return sql.replace("%", "%%").replace("?", "%s")


def _clean(params: Sequence[Any]) -> Tuple[Any, ...]:
    # PostgreSQL text cannot hold NUL; without this a stray one becomes a server error.
    return tuple(value.replace("\x00", "") if isinstance(value, str) else value for value in params)


class PostgresConnection:
    """The part of the sqlite3.Connection interface the application uses."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params: Sequence[Any] = ()):
        if not params:
            return self.raw.execute(sql)
        return self.raw.execute(_translate(sql), _clean(params))

    def executemany(self, sql: str, rows: Iterable[Sequence[Any]]):
        cursor = self.raw.cursor()
        cursor.executemany(_translate(sql), [_clean(row) for row in rows])
        return cursor

    def commit(self) -> None:
        self.raw.commit()

    def close(self) -> None:
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        try:
            if exc_type is None:
                self.raw.commit()
            else:
                self.raw.rollback()
        finally:
            self.raw.close()
        return False


def _driver():
    try:
        import psycopg
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise ConfigurationError(
            "DATABASE_URL is set but psycopg is not installed. Run pip install -r requirements.txt."
        ) from exc
    return psycopg


def _connect_postgres(url: str) -> PostgresConnection:
    # prepare_threshold=None: transaction-mode poolers reject server-side prepared statements.
    raw = _driver().connect(url, row_factory=_row_factory, prepare_threshold=None, connect_timeout=10)
    conn = PostgresConnection(raw)
    if url not in _ready_urls:
        with _SCHEMA_LOCK:
            if url not in _ready_urls:
                try:
                    _create_postgres_schema(conn)
                except BaseException:
                    raw.close()
                    raise
                _ready_urls.add(url)
    return conn


def _create_postgres_schema(conn: PostgresConnection) -> None:
    # Instances that start together would otherwise race on CREATE TABLE IF NOT EXISTS.
    lock(conn, "oncotarget-schema")
    for statement in _SCHEMA:
        conn.execute(statement.format(serial="BIGSERIAL PRIMARY KEY", double="DOUBLE PRECISION"))
    conn.commit()


# ---- shared -----------------------------------------------------------------
def connect():
    url = database_url()
    if url:
        return _connect_postgres(url)
    check_configuration()
    return _connect_sqlite()


def lock(conn, name: str) -> None:
    """Serialise writers until this transaction ends. Call before reading what you will change."""
    if isinstance(conn, sqlite3.Connection):
        conn.execute("BEGIN IMMEDIATE")  # SQLite has one writer lock for the whole file.
    else:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (name,))


def integrity_errors() -> Tuple[Type[BaseException], ...]:
    """Exception types raised for a duplicate key, for use in 'except'."""
    if database_url():
        return (sqlite3.IntegrityError, _driver().IntegrityError)
    return (sqlite3.IntegrityError,)

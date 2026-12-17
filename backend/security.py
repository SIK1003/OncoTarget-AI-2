"""
Local accounts, server-side plan limits, and payment-provider checks.

Card data is never stored. A paid plan becomes active only after a
verified provider webhook. Missing provider credentials leave checkout
unavailable rather than granting access.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Optional

from fastapi import HTTPException, Request

from backend import db, passwords


PLANS: Dict[str, Dict[str, Any]] = {
    "free": {
        "name": "Free Researcher",
        "monthly_searches": 8,
        "monthly_structures": 6,
        "monthly_reports": 20,
        "max_results": 5,
        "molecular": True,
        "pathways": True,
        "team": False,
        "price_inr": 0,
        "price_usd": 0,
    },
    "pro": {
        "name": "Pro Researcher",
        "monthly_searches": 120,
        "monthly_structures": 80,
        "monthly_reports": 40,
        "max_results": 25,
        "molecular": True,
        "pathways": True,
        "team": False,
        "price_inr": 249900,
        "price_usd": 2900,
    },
    "team": {
        "name": "Laboratory / Team",
        "monthly_searches": 400,
        "monthly_structures": 200,
        "monthly_reports": 120,
        "max_results": 40,
        "molecular": True,
        "pathways": True,
        "team": True,
        "price_inr": 999900,
        "price_usd": 12000,
    },
    "enterprise": {
        "name": "Enterprise",
        "monthly_searches": 2000,
        "monthly_structures": 1000,
        "monthly_reports": 500,
        "max_results": 50,
        "molecular": True,
        "pathways": True,
        "team": True,
        "price_inr": None,
        "price_usd": None,
    },
}

RATE_LIMIT_PER_MINUTE = 40
_PURGE_CHANCE = 0.01
_COLUMNS = {"search": "searches", "structure": "structures", "report": "reports"}

_SAMPLE_SECRETS = {"", "dev-only-change-me", "replace-with-a-long-random-string"}
_EPHEMERAL_SECRET = secrets.token_hex(32)


def _token_secret() -> str:
    """Never sign with a publicly known default; fall back to a per-process secret."""
    value = os.environ.get("ONCOTARGET_TOKEN_SECRET", "")
    return _EPHEMERAL_SECRET if value in _SAMPLE_SECRETS else value


def connect():
    """A connection to SQLite or PostgreSQL (see backend.db), with the schema in place."""
    conn = db.connect()
    if isinstance(conn, sqlite3.Connection):
        _migrate(conn)  # PostgreSQL support is newer than every schema change.
    return conn


# A Razorpay order is a single payment, so it buys a fixed period.
ONE_TIME_PERIOD_DAYS = 30


def _migrate(conn: sqlite3.Connection) -> None:
    """Upgrade databases created by earlier versions. Safe to run repeatedly."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(subscriptions)")}
    if "expires_at" in columns:
        return
    try:
        conn.execute("ALTER TABLE subscriptions ADD COLUMN expires_at TEXT")
    except sqlite3.OperationalError as exc:  # another worker migrated first
        if "duplicate column" not in str(exc).lower():
            raise
    rows = conn.execute(
        "SELECT user_id, updated_at FROM subscriptions WHERE provider = 'razorpay'").fetchall()
    for row in rows:
        conn.execute(
            "UPDATE subscriptions SET expires_at = ? WHERE user_id = ? AND expires_at IS NULL",
            (_add_days(row["updated_at"], ONE_TIME_PERIOD_DAYS), row["user_id"]),
        )
    conn.commit()


def _parse_time(value: Optional[str]) -> Optional[datetime]:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _add_days(start: Optional[str], days: int) -> str:
    base = _parse_time(start) or datetime.now(timezone.utc)
    return (base + timedelta(days=days)).isoformat()


def _expired(expires_at: Optional[str]) -> bool:
    if not expires_at:
        return False
    parsed = _parse_time(expires_at)
    return parsed is None or parsed <= datetime.now(timezone.utc)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _period() -> str:
    now = datetime.now(timezone.utc)
    return f"{now.year:04d}-{now.month:02d}"


def hash_password(password: str, salt: Optional[str] = None, email: Optional[str] = None) -> tuple[str, str]:
    passwords.check_strength(password, email)
    return passwords.hash_new(password, salt)


def assert_production_config() -> None:
    """Refuse to boot a public deployment with the sample sign-in secret."""
    db.check_configuration()
    if not _production():
        return
    secret = os.environ.get("ONCOTARGET_TOKEN_SECRET", "")
    if len(secret) < 32 or secret in {"dev-only-change-me", "replace-with-a-long-random-string"}:
        raise RuntimeError(
            "Set ONCOTARGET_TOKEN_SECRET to your own string of at least 32 characters."
        )


def _production() -> bool:
    """A public deployment: declared with ONCOTARGET_ENV, or any deployed Vercel function."""
    return os.environ.get("ONCOTARGET_ENV", "").lower() == "production" or db.serverless()


def is_production() -> bool:
    return _production()


def _sign(payload: Dict[str, Any]) -> str:
    import base64
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(_token_secret().encode("utf-8"), body, hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(body).decode("ascii") + "." + signature


def read_token(token: str) -> Optional[Dict[str, Any]]:
    import base64
    try:
        body_b64, signature = token.split(".", 1)
        body = base64.urlsafe_b64decode(body_b64.encode("ascii"))
    except (ValueError, TypeError):
        return None
    expected = hmac.new(_token_secret().encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode("ascii"), signature.encode("utf-8")):
        return None
    try:
        payload = json.loads(body.decode("utf-8"))
    except ValueError:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def user_from_request(request: Optional[Request]) -> Optional[Dict[str, Any]]:
    if request is None:
        return None
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    payload = read_token(header.split(" ", 1)[1].strip())
    if not payload or not payload.get("sub"):
        return None
    # A password change, "sign out everywhere" or deletion retires earlier tokens.
    if payload.get("sv", 0) != session_version(str(payload["sub"])):
        return None
    return payload


def audit(actor: str, action: str, detail: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (created_at, actor, action, detail) VALUES (?, ?, ?, ?)",
            (_now(), actor[:120], action[:80], detail[:300]),
        )


def register_user(email: str, password: str) -> Dict[str, Any]:
    email = str(email or "").strip().lower()
    if "@" not in email or len(email) > 200:
        raise HTTPException(status_code=400, detail="A valid email is required.")
    digest, salt = hash_password(password, email=email)
    user_id = secrets.token_hex(16)
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, password_salt, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, email, digest, salt, _now()),
            )
            conn.execute(
                "INSERT INTO subscriptions (user_id, plan, status, provider, provider_ref, updated_at) VALUES (?, 'free', 'active', 'none', NULL, ?)",
                (user_id, _now()),
            )
    except db.integrity_errors() as exc:
        raise HTTPException(status_code=409, detail="An account with that email already exists.") from exc
    audit(user_id, "register", "account created")
    return {"user_id": user_id, "email": email, "token": issue_token(user_id, email)}


def authenticate(email: str, password: str) -> Dict[str, Any]:
    email = str(email or "").strip().lower()
    passwords.throttle_check("signin", email)
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    # Take the same time for unknown users, and never apply registration rules here:
    # both would reveal which emails have accounts.
    if row is None:
        passwords.spend_time_like_a_real_check(password)
        ok = False
    else:
        ok = passwords.verify(password, row["password_salt"], row["password_hash"])
    if not ok:
        passwords.throttle_fail("signin", email)
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    passwords.throttle_clear("signin", email)
    if passwords.needs_rehash(row["password_hash"]):
        # Upgrade an older hash now that the password is in hand.
        upgraded, _ = passwords.hash_new(password, row["password_salt"])
        with connect() as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ?",
                         (upgraded, row["id"], row["password_hash"]))
    audit(row["id"], "login", "login succeeded")
    return {"user_id": row["id"], "email": row["email"], "token": issue_token(row["id"], row["email"])}


def session_version(user_id: str) -> int:
    with connect() as conn:
        row = conn.execute("SELECT session_version FROM account_state WHERE user_id = ?", (user_id,)).fetchone()
    return int(row["session_version"]) if row else 0


def issue_token(user_id: str, email: str) -> str:
    return _sign({"sub": user_id, "email": email, "sv": session_version(user_id),
                  "exp": int(time.time()) + session_hours() * 3600})


def session_hours() -> int:
    """How long a sign-in lasts. ONCOTARGET_SESSION_HOURS overrides the 72-hour default (1 to 720)."""
    try:
        return min(720, max(1, int(os.environ.get("ONCOTARGET_SESSION_HOURS", "72"))))
    except ValueError:
        return 72


OWNER_PLAN: Dict[str, Any] = {
    "name": "Owner (developer)",
    "monthly_searches": 10_000_000,
    "monthly_structures": 10_000_000,
    "monthly_reports": 10_000_000,
    "max_results": 50,
    "molecular": True,
    "pathways": True,
    "team": True,
    "price_inr": 0,
    "price_usd": 0,
}


def owner_emails() -> set:
    """Addresses with lifetime free access, from ONCOTARGET_OWNER_EMAILS (comma separated)."""
    raw = os.environ.get("ONCOTARGET_OWNER_EMAILS", "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def is_owner(user_id: Optional[str]) -> bool:
    """True for a listed address whose email has been confirmed.

    Confirmation matters: without it, anyone could register a listed address first and take the access.
    """
    owners = owner_emails()
    if not user_id or not owners:
        return False
    with connect() as conn:
        row = conn.execute(
            "SELECT u.email AS email, s.verified_at AS verified_at FROM users u "
            "LEFT JOIN account_state s ON s.user_id = u.id WHERE u.id = ?", (user_id,)).fetchone()
    return bool(row and row["verified_at"] and str(row["email"]).strip().lower() in owners)


def current_plan(user_id: Optional[str]) -> Dict[str, Any]:
    if is_owner(user_id):
        plan = dict(OWNER_PLAN)
        plan.update(id="owner", status="active", expires_at=None)
        return plan
    plan_id = "free"
    status = "active"
    expires_at = None
    if user_id:
        with connect() as conn:
            row = conn.execute(
                "SELECT plan, status, expires_at FROM subscriptions WHERE user_id = ?", (user_id,)).fetchone()
        if row and row["status"] == "active" and _expired(row["expires_at"]):
            status = "expired"
        elif row and row["status"] == "active" and row["plan"] in PLANS:
            plan_id = row["plan"]
            status = row["status"]
            expires_at = row["expires_at"]
        elif row and row["status"] != "active":
            plan_id = "free"
            status = row["status"]
    plan = dict(PLANS[plan_id])
    plan["id"] = plan_id
    plan["status"] = status
    plan["expires_at"] = expires_at
    return plan


def client_address(request: Optional[Request]) -> str:
    """The caller's IP. Behind proxies, set ONCOTARGET_TRUSTED_PROXY_HOPS to their number.

    Only the entries appended by those proxies are trusted, counted from the
    right, so a caller cannot pick an address by sending its own header.
    """
    if request is None:
        return "unknown"
    # Vercel is itself the proxy, and it overwrites X-Forwarded-For with the caller's address.
    default = "1" if db.serverless() else "0"
    try:
        hops = int(os.environ.get("ONCOTARGET_TRUSTED_PROXY_HOPS", default))
    except ValueError:
        hops = int(default)
    if hops > 0:
        chain = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
        if len(chain) >= hops:
            return chain[-hops][:64]
    if request.client is not None:
        return request.client.host or "unknown"
    return "unknown"


def subject_for(request: Optional[Request], user: Optional[Dict[str, Any]]) -> str:
    if user and user.get("sub"):
        return "user:" + str(user["sub"])
    return "ip:" + client_address(request)


_NEW_COUNTER = (
    "INSERT INTO usage_counters (subject, period, searches, structures, reports) "
    "VALUES (?, ?, 0, 0, 0) ON CONFLICT (subject, period) DO NOTHING"
)


def _usage(subject: str):
    period = _period()
    with connect() as conn:
        conn.execute(
            _NEW_COUNTER,
            (subject, period),
        )
        row = conn.execute(
            "SELECT * FROM usage_counters WHERE subject = ? AND period = ?",
            (subject, period),
        ).fetchone()
    return row


def _metered_applies(request: Optional[Request], always: bool) -> bool:
    """Legacy research routes (always=False) only meter the web client outside production."""
    if request is None:
        return False
    return always or _production() or request.headers.get("x-oncotarget-client") == "web"


def login_required() -> bool:
    """Research needs an account on a public deployment. ONCOTARGET_REQUIRE_LOGIN=false turns it off."""
    setting = os.environ.get("ONCOTARGET_REQUIRE_LOGIN", "").strip().lower()
    if setting in {"false", "0", "no", "off"}:
        return False
    if setting in {"true", "1", "yes", "on"}:
        return True
    return _production()


def enforce_quota(request: Optional[Request], max_results: int, kind: str, always: bool = False) -> int:
    """Rate limit and plan feature checks. Monthly counters are handled by metered().

    Paid routes pass always=True and cannot be bypassed by omitting a header.
    """
    if not _metered_applies(request, always):
        return max_results
    user = user_from_request(request)
    if user is None and login_required():
        # Rejected before any database or PubMed work, so anonymous traffic costs almost nothing.
        raise HTTPException(status_code=401, detail="Sign in or create a free account to run research.")
    # Signed-in callers get their own bucket, so users behind one server or NAT do not share it.
    rate_limit(request, subject_for(request, user))
    plan = current_plan(user["sub"] if user else None)
    if kind == "pathway" and not plan["pathways"]:
        raise HTTPException(status_code=403, detail="Pathway explorer is not included in the current plan.")
    if kind == "team" and not plan["team"]:
        raise HTTPException(status_code=403, detail="Team workspace is not included in the current plan.")
    if kind == "search":
        return max(1, min(int(max_results), int(plan["max_results"])))
    return max_results


class Charge:
    """One unit of quota held while the work runs."""

    def __init__(self, limit: int):
        self.limit = limit
        self.cancelled = False

    def cancel(self) -> None:
        """Do not bill this request, for example when the input was rejected."""
        self.cancelled = True


def _reserve(subject: str, kind: str, plan: Dict[str, Any]) -> str:
    column, period = _COLUMNS[kind], _period()
    with connect() as conn:
        conn.execute(
            _NEW_COUNTER,
            (subject, period),
        )
        # Check and increment in one statement, so parallel requests cannot both take the last unit.
        taken = conn.execute(
            f"UPDATE usage_counters SET {column} = {column} + 1 "
            f"WHERE subject = ? AND period = ? AND {column} < ?",
            (subject, period, int(plan[f"monthly_{column}"])),
        ).rowcount
    if not taken:
        raise HTTPException(
            status_code=429, detail=f"Monthly {kind} limit for the {plan['name']} plan has been reached.")
    return period


def _release(subject: str, kind: str, period: str) -> None:
    column = _COLUMNS[kind]
    with connect() as conn:
        conn.execute(
            f"UPDATE usage_counters SET {column} = CASE WHEN {column} > 0 THEN {column} - 1 ELSE 0 END "
            "WHERE subject = ? AND period = ?",
            (subject, period),
        )


@contextmanager
def metered(request: Optional[Request], max_results: int, kind: str, always: bool = False):
    """Reserve one unit of quota; keep it only if the block succeeds.

    Yields a Charge whose .limit is max_results clamped to the plan.
    """
    charge = Charge(enforce_quota(request, max_results, kind, always=always))
    if not _metered_applies(request, always):
        yield charge
        return
    user = user_from_request(request)
    subject = subject_for(request, user)
    period = _reserve(subject, kind, current_plan(user["sub"] if user else None))
    try:
        yield charge
    except BaseException:
        _release(subject, kind, period)
        raise
    if charge.cancelled:
        _release(subject, kind, period)
    else:
        audit(subject, kind, "usage incremented")


def rate_limit(request: Request, key: Optional[str] = None) -> None:
    """Sliding one-minute window, shared by every worker that uses the same database."""
    host = key or "ip:" + client_address(request)
    now = time.time()
    with connect() as conn:
        db.lock(conn, "rate:" + host)
        conn.execute("DELETE FROM rate_hits WHERE client = ? AND stamp <= ?", (host, now - 60))
        count = conn.execute("SELECT COUNT(*) AS n FROM rate_hits WHERE client = ?", (host,)).fetchone()["n"]
        if count < RATE_LIMIT_PER_MINUTE:
            conn.execute("INSERT INTO rate_hits (client, stamp) VALUES (?, ?)", (host, now))
    if random.random() < _PURGE_CHANCE:
        _purge_rate_hits(now)
    if count >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many requests from this client. Wait a minute and retry.")


def _purge_rate_hits(now: float) -> None:
    """Drop rows left by clients that never came back."""
    with connect() as conn:
        db.lock(conn, "rate-purge")
        conn.execute("DELETE FROM rate_hits WHERE stamp <= ?", (now - 3600,))


def entitlement_view(request: Request) -> Dict[str, Any]:
    user = user_from_request(request)
    plan = current_plan(user["sub"] if user else None)
    row = _usage(subject_for(request, user))
    return {
        "authenticated": bool(user),
        "email": user.get("email") if user else None,
        "plan": plan,
        "usage": {
            "period": row["period"],
            "searches": row["searches"],
            "structures": row["structures"],
            "reports": row["reports"],
        },
        "enforcement": "Server-side. Browser state cannot change this plan.",
    }


def verify_stripe_signature(payload: bytes, header: str, secret: str, tolerance: int = 300) -> bool:
    parts = {}
    for piece in (header or "").split(","):
        if "=" in piece:
            key, value = piece.split("=", 1)
            parts.setdefault(key.strip(), []).append(value.strip())
    timestamps = parts.get("t") or []
    signatures = parts.get("v1") or []
    if not timestamps or not signatures or not secret:
        return False
    try:
        timestamp = int(timestamps[0])
    except ValueError:
        return False
    if abs(int(time.time()) - timestamp) > tolerance:
        return False
    signed = f"{timestamp}.".encode("utf-8") + payload
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected.encode("ascii"), signature.encode("utf-8")) for signature in signatures)


def verify_razorpay_signature(payload: bytes, signature: str, secret: str) -> bool:
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode("ascii"), signature.strip().encode("utf-8"))


def activate_plan(
    user_id: str, plan: str, provider: str, provider_ref: str, period_days: Optional[int] = None
) -> None:
    """Grant a plan. period_days sets an expiry; None means the provider ends it by webhook."""
    if plan not in PLANS:
        raise HTTPException(status_code=400, detail="Unknown plan.")
    with connect() as conn:
        db.lock(conn, "subscription:" + user_id)
        existing = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="User for this payment was not found.")
        expires_at = None
        if period_days:
            row = conn.execute(
                "SELECT plan, status, expires_at FROM subscriptions WHERE user_id = ?", (user_id,)).fetchone()
            start = _now()
            # Renewing the same plan early keeps the days already paid for.
            if (row and row["plan"] == plan and row["status"] == "active"
                    and row["expires_at"] and not _expired(row["expires_at"])):
                start = row["expires_at"]
            expires_at = _add_days(start, period_days)
        conn.execute(
            """
            INSERT INTO subscriptions (user_id, plan, status, provider, provider_ref, updated_at, expires_at)
            VALUES (?, ?, 'active', ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                plan = excluded.plan,
                status = 'active',
                provider = excluded.provider,
                provider_ref = excluded.provider_ref,
                updated_at = excluded.updated_at,
                expires_at = excluded.expires_at
            """,
            (user_id, plan, provider, provider_ref, _now(), expires_at),
        )
    audit(user_id, "subscription", f"{provider} activated {plan}")


def mark_payment_failed(user_id: str, only_ref: Optional[str] = None) -> None:
    """Lock paid features. With only_ref, only if that payment is the one granting access."""
    clause, values = "", [_now(), user_id]
    if only_ref is not None:
        clause, values = " AND provider_ref = ?", values + [only_ref]
    with connect() as conn:
        changed = conn.execute(
            "UPDATE subscriptions SET status = 'past_due', updated_at = ? WHERE user_id = ?" + clause,
            values,
        ).rowcount
    if changed:
        audit(user_id, "subscription", "payment failed; paid features locked")


def restore_plan(user_id: str, provider: str) -> None:
    """A later successful charge unlocks a plan that was past due."""
    with connect() as conn:
        changed = conn.execute(
            "UPDATE subscriptions SET status = 'active', updated_at = ? "
            "WHERE user_id = ? AND provider = ? AND status = 'past_due'",
            (_now(), user_id, provider),
        ).rowcount
    if changed:
        audit(user_id, "subscription", "payment recovered; plan restored")


@contextmanager
def webhook_once(provider: str, keys: Iterable[str]):
    """Yield True the first time an event is seen, False for a repeat.

    Keys must come from the signed body. If handling raises, the claim is
    released so the provider's retry is processed.
    """
    keys = [key for key in keys if key]
    claimed = True
    try:
        with connect() as conn:
            for key in keys:
                conn.execute(
                    "INSERT INTO webhook_events (provider, event_key, received_at) VALUES (?, ?, ?)",
                    (provider, key, _now()),
                )
    except db.integrity_errors():
        claimed = False
    try:
        yield claimed
    except BaseException:
        if claimed:
            with connect() as conn:
                conn.executemany(
                    "DELETE FROM webhook_events WHERE provider = ? AND event_key = ?",
                    [(provider, key) for key in keys],
                )
        raise


MAX_PROJECTS_PER_USER = 100


def save_project(user_id: str, name: str, query: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    encoded = json.dumps(payload)
    if len(encoded) > 1_500_000:
        raise HTTPException(status_code=413, detail="Project payload is too large to store.")
    project_id = secrets.token_hex(12)
    with connect() as conn:
        held = conn.execute("SELECT COUNT(*) AS n FROM projects WHERE user_id = ?", (user_id,)).fetchone()["n"]
        if held >= MAX_PROJECTS_PER_USER:
            raise HTTPException(status_code=409, detail=f"You have {MAX_PROJECTS_PER_USER} saved items. Delete one before saving another.")
        conn.execute(
            "INSERT INTO projects (id, user_id, name, query, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (project_id, user_id, name[:180], query[:500], encoded, _now()),
        )
    audit(user_id, "project_save", "project stored")
    return {"id": project_id, "name": name[:180], "query": query[:500]}


def get_project(user_id: str, project_id: str) -> Dict[str, Any]:
    """One saved item. The user id is part of the query, so nobody can open another person's."""
    with connect() as conn:
        row = conn.execute(
            "SELECT id, name, query, payload_json, created_at FROM projects WHERE id = ? AND user_id = ?",
            (project_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Saved item not found.")
    item = dict(row)
    try:
        item["payload"] = json.loads(item.pop("payload_json") or "{}")
    except ValueError:
        item["payload"] = {}
    return item


def delete_project(user_id: str, project_id: str) -> Dict[str, Any]:
    with connect() as conn:
        gone = conn.execute("DELETE FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)).rowcount
    if not gone:
        raise HTTPException(status_code=404, detail="Saved item not found.")
    audit(user_id, "project_delete", "project deleted")
    return {"deleted": True}


def list_projects(user_id: str) -> list:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, name, query, created_at FROM projects WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def record_invite(team_id: str, email: str) -> Dict[str, Any]:
    email = email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Invite email is invalid.")
    invite_id = secrets.token_hex(8)
    with connect() as conn:
        conn.execute(
            "INSERT INTO team_invites (id, team_id, email, created_at) VALUES (?, ?, ?, ?)",
            (invite_id, team_id, email, _now()),
        )
        rows = conn.execute(
            "SELECT id, email, created_at FROM team_invites WHERE team_id = ? ORDER BY created_at DESC",
            (team_id,),
        ).fetchall()
    audit(team_id, "team_invite", "invite stored; email delivery is not configured")
    return {"id": invite_id, "email": email, "invites": [dict(row) for row in rows], "email_delivery": "not_configured"}


def require_user(request: Request) -> Dict[str, Any]:
    user = user_from_request(request)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in is required.")
    return user

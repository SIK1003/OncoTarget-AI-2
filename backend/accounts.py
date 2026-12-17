"""Account lifecycle: email verification, password reset, export, deletion and billing references."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests
from fastapi import HTTPException

from backend import db, mailer, passwords
from backend.security import (
    _expired, _now, audit, connect, current_plan, hash_password, issue_token, list_projects, session_version)

_LIFETIME = {"verify": timedelta(hours=48), "reset": timedelta(minutes=45)}
TERMS_VERSION = "2026-12-draft"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _need_mail() -> None:
    if not mailer.configured():
        raise HTTPException(status_code=503, detail="Email is not configured on this server.")


def _new_token(user_id: str, purpose: str) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + _LIFETIME[purpose]).isoformat()
    with connect() as conn:
        # One live link per purpose: asking again retires the earlier one.
        conn.execute("DELETE FROM account_tokens WHERE user_id = ? AND purpose = ?", (user_id, purpose))
        conn.execute(
            "INSERT INTO account_tokens (token_hash, user_id, purpose, expires_at) VALUES (?, ?, ?, ?)",
            (_digest(token), user_id, purpose, expires))
    return token


def _redeem(conn, token: str, purpose: str) -> str:
    """Consume a link inside the caller's transaction and return its user."""
    key = _digest(str(token))
    db.lock(conn, "token:" + key)
    row = conn.execute(
        "SELECT user_id, expires_at FROM account_tokens WHERE token_hash = ? AND purpose = ?",
        (key, purpose)).fetchone()
    if row is None or _expired(row["expires_at"]):
        raise HTTPException(status_code=400, detail="This link is invalid or has expired.")
    conn.execute("DELETE FROM account_tokens WHERE token_hash = ?", (key,))
    return row["user_id"]


def _ensure_state(conn, user_id: str) -> None:
    conn.execute(
        "INSERT INTO account_state (user_id, session_version) VALUES (?, 0) ON CONFLICT (user_id) DO NOTHING",
        (user_id,))


def _user(user_id: str) -> Dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Sign in is required.")
    return dict(row)


def _check_password(user: Dict[str, Any], password: str) -> None:
    # Limit guesses here too: a stolen sign-in must not be enough to try passwords all day.
    passwords.throttle_check("pwcheck", user["id"])
    if not passwords.verify(password, user["password_salt"], user["password_hash"]):
        passwords.throttle_fail("pwcheck", user["id"])
        raise HTTPException(status_code=401, detail="Password is incorrect.")
    passwords.throttle_clear("pwcheck", user["id"])


MAX_NAME_LENGTH = 60


def clean_name(value: Optional[str]) -> Optional[str]:
    """Tidy a display name. Empty means "no name". Raises 400 for text that cannot be a name."""
    if value is None:
        return None
    text = " ".join(str(value).split())  # trims and collapses every kind of whitespace
    if not text:
        return None
    if len(text) > MAX_NAME_LENGTH:
        raise HTTPException(status_code=400, detail=f"Use a name of {MAX_NAME_LENGTH} characters or fewer.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text) or any(ch in text for ch in "<>"):
        raise HTTPException(status_code=400, detail="The name cannot contain < or > or control characters.")
    return text


def set_name(user_id: str, name: Optional[str]) -> Optional[str]:
    cleaned = clean_name(name)
    with connect() as conn:
        conn.execute(
            "INSERT INTO account_profile (user_id, display_name) VALUES (?, ?) "
            "ON CONFLICT (user_id) DO UPDATE SET display_name = excluded.display_name",
            (user_id, cleaned))
    return cleaned


def get_name(user_id: str) -> Optional[str]:
    with connect() as conn:
        row = conn.execute("SELECT display_name FROM account_profile WHERE user_id = ?", (user_id,)).fetchone()
    return (dict(row)["display_name"] if row else None) or None


def record_terms(user_id: str) -> None:
    with connect() as conn:
        _ensure_state(conn, user_id)
        conn.execute("UPDATE account_state SET terms_version = ?, terms_accepted_at = ? WHERE user_id = ?",
                     (TERMS_VERSION, _now(), user_id))


def is_verified(user_id: str) -> bool:
    with connect() as conn:
        row = conn.execute("SELECT verified_at FROM account_state WHERE user_id = ?", (user_id,)).fetchone()
    return bool(row and row["verified_at"])


def send_verification(user_id: str) -> bool:
    _need_mail()
    user = _user(user_id)
    link = f"{mailer.web_url()}/account/verify?token={_new_token(user_id, 'verify')}"
    return mailer.send(user["email"], "Confirm your email for OncoTarget AI",
                       f"Open this link within 48 hours to confirm your email:\n\n{link}\n")


def confirm_email(token: str) -> None:
    with connect() as conn:
        user_id = _redeem(conn, token, "verify")
        _ensure_state(conn, user_id)
        conn.execute("UPDATE account_state SET verified_at = ? WHERE user_id = ?", (_now(), user_id))
    audit(user_id, "email_verified", "")


def forgot_password(email: str) -> None:
    """Silent for unknown addresses, so the reply does not list accounts."""
    _need_mail()
    with connect() as conn:
        row = conn.execute("SELECT id, email FROM users WHERE email = ?",
                           (str(email or "").strip().lower(),)).fetchone()
    if row is None:
        return
    link = f"{mailer.web_url()}/account/reset?token={_new_token(row['id'], 'reset')}"
    mailer.send(row["email"], "Reset your OncoTarget AI password",
                f"Open this link within 45 minutes to set a new password:\n\n{link}\n\n"
                "If you did not ask for this, ignore this message.\n")
    audit(row["id"], "password_reset_requested", "")


def _set_password(conn, user_id: str, password: str) -> None:
    row = conn.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
    digest, salt = hash_password(password, email=row["email"] if row else None)
    conn.execute("UPDATE users SET password_hash = ?, password_salt = ? WHERE id = ?", (digest, salt, user_id))
    _end_sessions(conn, user_id)
    conn.execute("DELETE FROM account_tokens WHERE user_id = ? AND purpose = 'reset'", (user_id,))


def _end_sessions(conn, user_id: str) -> None:
    _ensure_state(conn, user_id)
    conn.execute("UPDATE account_state SET session_version = session_version + 1 WHERE user_id = ?", (user_id,))


def reset_password(token: str, password: str) -> None:
    with connect() as conn:
        user_id = _redeem(conn, token, "reset")
        _set_password(conn, user_id, password)  # a rejected password rolls the link back
        # Receiving the link proves control of the address.
        conn.execute("UPDATE account_state SET verified_at = COALESCE(verified_at, ?) WHERE user_id = ?",
                     (_now(), user_id))
    audit(user_id, "password_reset", "")


def change_password(user_id: str, current: str, new: str) -> Dict[str, Any]:
    user = _user(user_id)
    _check_password(user, current)
    with connect() as conn:
        _set_password(conn, user_id, new)
    audit(user_id, "password_changed", "")
    return {"token": issue_token(user_id, user["email"])}


def end_all_sessions(user_id: str) -> None:
    with connect() as conn:
        _end_sessions(conn, user_id)


def export_account(user_id: str) -> Dict[str, Any]:
    user = _user(user_id)
    with connect() as conn:
        projects = conn.execute("SELECT * FROM projects WHERE user_id = ?", (user_id,)).fetchall()
        usage = conn.execute("SELECT * FROM usage_counters WHERE subject = ?", ("user:" + user_id,)).fetchall()
        invites = conn.execute("SELECT email, created_at FROM team_invites WHERE team_id = ?", (user_id,)).fetchall()
        activity = conn.execute(
            "SELECT created_at, action, detail FROM audit_log WHERE actor IN (?, ?)",
            (user_id, "user:" + user_id)).fetchall()
    return {
        "account": {"email": user["email"], "name": get_name(user_id), "created_at": user["created_at"], "email_verified": is_verified(user_id)},
        "plan": current_plan(user_id), "projects": [dict(r) for r in projects],
        "usage": [dict(r) for r in usage], "invites": [dict(r) for r in invites],
        "activity": [dict(r) for r in activity],
    }


# ---- billing references ------------------------------------------------------
def remember_ref(user_id: str, provider: str, kind: str, ref: Optional[str]) -> None:
    if not ref:
        return
    with connect() as conn:
        conn.execute(
            "INSERT INTO billing_refs (provider, kind, ref, user_id, created_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (provider, kind, ref) DO NOTHING", (provider, kind, str(ref), user_id, _now()))


def user_for_ref(provider: str, kind: str, ref: Optional[str]) -> Optional[str]:
    if not ref:
        return None
    with connect() as conn:
        row = conn.execute("SELECT user_id FROM billing_refs WHERE provider = ? AND kind = ? AND ref = ?",
                           (provider, kind, str(ref))).fetchone()
    return row["user_id"] if row else None


def refund(user_id: str, provider: str, only_ref: Optional[str] = None) -> None:
    """A full refund ends the access that payment bought."""
    clause, values = "", [_now(), user_id, provider]
    if only_ref:
        clause, values = " AND provider_ref = ?", values + [only_ref]
    with connect() as conn:
        changed = conn.execute(
            "UPDATE subscriptions SET status = 'refunded', updated_at = ? WHERE user_id = ? AND provider = ?" + clause,
            values).rowcount
    if changed:
        audit(user_id, "subscription", f"{provider} payment refunded; paid features ended")
    if changed and provider == "stripe":
        # Without access there must be no further charges.
        try:
            stopped = all([_stripe("delete", s) for s in _stripe_subscriptions(user_id)])
        except HTTPException:
            stopped = False
        if not stopped:
            audit(user_id, "subscription", "ACTION NEEDED: cancel the refunded subscription in Stripe")
            logging.getLogger("oncotarget").error("refunded Stripe subscription not cancelled for %s", user_id)


def _stripe_subscriptions(user_id: str) -> list:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ref FROM billing_refs WHERE user_id = ? AND provider = 'stripe' AND kind = 'subscription'",
            (user_id,)).fetchall()
    return [r["ref"] for r in rows]


def _stripe(method: str, subscription: str, **data) -> bool:
    """True when Stripe confirms, or no longer knows the subscription."""
    secret = os.environ.get("STRIPE_SECRET_KEY")
    if not secret:
        raise HTTPException(status_code=503, detail="Stripe is not configured; the subscription cannot be cancelled here.")
    url = "https://api.stripe.com/v1/subscriptions/" + quote(subscription, safe="")
    try:
        response = getattr(requests, method)(url, auth=(secret, ""), timeout=(10, 30), **({"data": data} if data else {}))
    except requests.RequestException:
        return False
    if response.status_code < 400 or response.status_code == 404:
        return True
    try:  # cancelling twice is not a failure
        return response.json()["error"]["message"].lower().find("canceled subscription") >= 0
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def cancel_subscription(user_id: str) -> Dict[str, Any]:
    plan = current_plan(user_id)
    subscriptions = _stripe_subscriptions(user_id)
    if subscriptions:
        if not all(_stripe("post", s, cancel_at_period_end="true") for s in subscriptions):
            raise HTTPException(status_code=502, detail="Stripe did not confirm the cancellation. Try again.")
        audit(user_id, "subscription", "stripe cancellation requested")
        return {"cancelled": True, "message": "Renewal is cancelled. Access continues to the end of the paid period."}
    if plan["id"] != "free" and plan.get("expires_at"):
        return {"cancelled": True, "message": f"This was a one-time payment. Nothing renews; access ends {plan['expires_at'][:10]}."}
    if plan["id"] != "free":
        raise HTTPException(status_code=409, detail="This subscription cannot be cancelled here. Contact support.")
    return {"cancelled": False, "message": "There is no paid subscription to cancel."}


def _unlinked_stripe_plan(user_id: str) -> bool:
    """A Stripe plan bought before subscription references were stored."""
    with connect() as conn:
        row = conn.execute("SELECT provider, status, expires_at FROM subscriptions WHERE user_id = ?",
                           (user_id,)).fetchone()
    return bool(row and row["provider"] == "stripe" and row["expires_at"] is None
                and row["status"] not in ("cancelled", "canceled", "refunded"))


def delete_account(user_id: str, password: str) -> None:
    user = _user(user_id)
    _check_password(user, password)
    # Never delete the account while a card could still be charged.
    subscriptions = _stripe_subscriptions(user_id)
    if not subscriptions and _unlinked_stripe_plan(user_id):
        raise HTTPException(
            status_code=409,
            detail="Your subscription must be cancelled by support before the account can be deleted.")
    if not all([_stripe("delete", s) for s in subscriptions]):
        raise HTTPException(status_code=502, detail="Stripe did not confirm the cancellation, so nothing was deleted.")
    with connect() as conn:
        _end_sessions(conn, user_id)  # the state row stays, so old tokens stay dead
        conn.execute("UPDATE account_state SET verified_at = NULL WHERE user_id = ?", (user_id,))
        for statement in (
                "DELETE FROM users WHERE id = ?", "DELETE FROM subscriptions WHERE user_id = ?",
                "DELETE FROM projects WHERE user_id = ?", "DELETE FROM team_invites WHERE team_id = ?",
                "DELETE FROM team_members WHERE user_id = ?", "DELETE FROM account_tokens WHERE user_id = ?",
                "DELETE FROM billing_refs WHERE user_id = ?", "DELETE FROM account_profile WHERE user_id = ?"):
            conn.execute(statement, (user_id,))
        conn.execute("DELETE FROM usage_counters WHERE subject = ?", ("user:" + user_id,))
    audit(user_id, "account_deleted", "")

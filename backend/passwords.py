"""Password hashing, password rules and sign-in throttling.

Stored format: ``pbkdf2_sha256$<iterations>$<hex>``. Older accounts hold a bare hex
digest made with 200,000 iterations; they still sign in and are upgraded on their
next successful sign-in.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional, Tuple

from fastapi import HTTPException

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000          # OWASP guidance for PBKDF2-HMAC-SHA256
LEGACY_ITERATIONS = 200_000
MIN_LENGTH = 10
MAX_LENGTH = 256

FAIL_LIMIT = 10               # failed attempts allowed per account ...
FAIL_WINDOW_SECONDS = 15 * 60  # ... within this window

_COMMON = {
    "password12", "password123", "password1234", "password12345", "passw0rd123", "1234567890",
    "12345678910", "123456789012", "qwertyuiop", "qwerty12345", "qwertyuiop1", "1q2w3e4r5t",
    "iloveyou123", "welcome123", "welcome1234", "admin12345", "administrator", "letmein1234",
    "abcdefghij", "abcd123456", "0123456789", "9876543210", "changeme123", "trustno1234",
    "monkey12345", "dragon12345", "football123", "baseball123", "superman123", "internet123",
}


def _derive(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()


def hash_new(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    return f"{ALGORITHM}${ITERATIONS}${_derive(password, salt, ITERATIONS)}", salt


def _parse(stored: str) -> Tuple[int, str]:
    if stored.startswith(ALGORITHM + "$"):
        try:
            _, iterations, digest = stored.split("$", 2)
            return int(iterations), digest
        except ValueError:
            return ITERATIONS, ""
    return LEGACY_ITERATIONS, stored


def verify(password: str, salt: str, stored: str) -> bool:
    iterations, expected = _parse(str(stored or ""))
    actual = _derive(str(password), str(salt), iterations)
    return hmac.compare_digest(actual.encode("ascii"), expected.encode("ascii", "ignore"))


def needs_rehash(stored: str) -> bool:
    return _parse(str(stored or ""))[0] < ITERATIONS


def spend_time_like_a_real_check(password: str) -> None:
    """For unknown emails: take as long as a real check so timing does not reveal accounts."""
    _derive(str(password), "0" * 32, ITERATIONS)


def check_strength(password: str, email: Optional[str] = None) -> None:
    password = str(password or "")
    if len(password) < MIN_LENGTH:
        raise HTTPException(status_code=400, detail=f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"Password must be at most {MAX_LENGTH} characters.")
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) <= 2:
        raise HTTPException(status_code=400, detail="That password is too easy to guess. Choose a different one.")
    if email:
        address = str(email).strip().lower()
        if lowered in {address, address.split("@")[0]}:
            raise HTTPException(status_code=400, detail="The password must not be your email address.")


# --- failed sign-in throttle -------------------------------------------------
# Stored in the shared rate_hits table, keyed by a hash so no address is kept there.

def _key(kind: str, subject: str) -> str:
    return kind + ":" + hashlib.sha256(str(subject).strip().lower().encode("utf-8")).hexdigest()[:32]


def throttle_check(kind: str, subject: str) -> None:
    from backend.security import connect
    now = time.time()
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM rate_hits WHERE client = ? AND stamp > ?",
            (_key(kind, subject), now - FAIL_WINDOW_SECONDS)).fetchone()
    if int(row["n"]) >= FAIL_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Wait 15 minutes, or reset your password by email.")


def throttle_fail(kind: str, subject: str) -> None:
    from backend.security import connect
    with connect() as conn:
        conn.execute("INSERT INTO rate_hits (client, stamp) VALUES (?, ?)", (_key(kind, subject), time.time()))


def throttle_clear(kind: str, subject: str) -> None:
    from backend.security import connect
    with connect() as conn:
        conn.execute("DELETE FROM rate_hits WHERE client = ?", (_key(kind, subject),))

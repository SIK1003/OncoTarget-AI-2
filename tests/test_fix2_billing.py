"""Fix 2: plan expiry, webhook replay protection and database migration."""
import hashlib
import hmac
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend import security


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "test-secret")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "razor_test")
    from backend.main import app
    return TestClient(app)


def new_user(client, email="pay@example.org"):
    return client.post("/auth/register", json={"email": email, "password": "long-password-1"}).json()["user_id"]


def stripe(client, event):
    payload = json.dumps(event).encode()
    stamp = int(time.time())
    sig = hmac.new(b"whsec_test", f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/stripe", content=payload,
                       headers={"stripe-signature": f"t={stamp},v1={sig}"})


def razorpay(client, user, event="payment.captured", pay="pay_1", order="order_1", amount=249900, currency="INR"):
    payload = json.dumps({"event": event, "payload": {"payment": {"entity": {
        "id": pay, "order_id": order, "amount": amount, "currency": currency,
        "notes": {"user_id": user, "plan": "pro"}}}}}).encode()
    sig = hmac.new(b"razor_test", payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/razorpay", content=payload, headers={"x-razorpay-signature": sig})


def set_expiry(user, days):
    with security.connect() as conn:
        conn.execute("UPDATE subscriptions SET expires_at = ? WHERE user_id = ?",
                     ((datetime.now(timezone.utc) + timedelta(days=days)).isoformat(), user))


def days_left(user):
    end = datetime.fromisoformat(security.current_plan(user)["expires_at"])
    return (end - datetime.now(timezone.utc)).total_seconds() / 86400


def test_razorpay_purchase_expires(client):
    user = new_user(client)
    razorpay(client, user)
    assert security.current_plan(user)["id"] == "pro"
    assert 29.9 < days_left(user) <= 30
    set_expiry(user, -1)
    plan = security.current_plan(user)
    assert (plan["id"], plan["status"]) == ("free", "expired")


def test_replayed_event_cannot_restore_or_extend(client):
    user = new_user(client)
    razorpay(client, user)
    set_expiry(user, -1)
    assert razorpay(client, user).json()["duplicate"] is True
    assert security.current_plan(user)["status"] == "expired"


def test_early_renewal_adds_days(client):
    user = new_user(client)
    razorpay(client, user)
    razorpay(client, user, pay="pay_2", order="order_2")
    assert 59.9 < days_left(user) <= 60


@pytest.mark.parametrize("amount,currency", [(100, "INR"), (249900, "USD")])
def test_wrong_amount_does_not_activate(client, amount, currency):
    user = new_user(client)
    razorpay(client, user, amount=amount, currency=currency)
    assert security.current_plan(user)["id"] == "free"


def test_failed_new_order_keeps_paid_access(client):
    user = new_user(client)
    razorpay(client, user)
    razorpay(client, user, event="payment.failed", pay="pay_9", order="order_9")
    assert security.current_plan(user)["id"] == "pro"


def test_stripe_replay_after_cancel_is_ignored(client):
    user = new_user(client)
    done = {"id": "evt_1", "type": "checkout.session.completed",
            "data": {"object": {"id": "cs_1", "payment_status": "paid",
                                "metadata": {"user_id": user, "plan": "pro"}}}}
    stripe(client, done)
    stripe(client, {"id": "evt_2", "type": "customer.subscription.deleted",
                    "data": {"object": {"metadata": {"user_id": user}}}})
    assert stripe(client, done).json()["duplicate"] is True
    assert security.current_plan(user)["id"] == "free"


def test_stripe_recovered_payment_restores_plan(client):
    user = new_user(client)
    security.activate_plan(user, "pro", "stripe", "cs_1")
    obj = {"subscription_details": {"metadata": {"user_id": user}}}
    stripe(client, {"id": "e1", "type": "invoice.payment_failed", "data": {"object": obj}})
    assert security.current_plan(user)["id"] == "free"
    stripe(client, {"id": "e2", "type": "invoice.paid", "data": {"object": obj}})
    assert security.current_plan(user)["id"] == "pro"


def test_failed_handling_can_be_retried(client):
    event = {"id": "evt_x", "type": "checkout.session.completed",
             "data": {"object": {"id": "cs", "metadata": {"user_id": "missing", "plan": "pro"}}}}
    assert stripe(client, event).status_code == 404
    assert stripe(client, event).status_code == 404  # not swallowed as a duplicate


@pytest.mark.sqlite_only
def test_old_database_is_migrated(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE subscriptions (user_id TEXT PRIMARY KEY, plan TEXT NOT NULL, status TEXT NOT NULL,"
                " provider TEXT, provider_ref TEXT, updated_at TEXT NOT NULL)")
    recent = datetime.now(timezone.utc).isoformat()
    old.executemany("INSERT INTO subscriptions VALUES (?, 'pro', 'active', ?, 'r', ?)", [
        ("stale", "razorpay", "2020-01-01T00:00:00+00:00"),
        ("fresh", "razorpay", recent), ("card", "stripe", "2020-01-01T00:00:00+00:00")])
    old.commit()
    old.close()
    monkeypatch.setenv("ONCOTARGET_DB", str(path))
    assert security.current_plan("stale")["status"] == "expired"
    assert security.current_plan("fresh")["id"] == "pro"
    assert security.current_plan("card")["id"] == "pro"

"""Account lifecycle and billing events a paying customer depends on."""
import hashlib
import hmac
import json
import re
import time
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

from backend import accounts, mailer, security
from scripts import launch_check

PASSWORD = "long-password-1"


@pytest.fixture()
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "web_url", lambda: "https://web.example")
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append((to, body)) or True)
    return sent


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "rzsec")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.delenv("ONCOTARGET_ENV", raising=False)
    monkeypatch.delenv("ONCOTARGET_REQUIRE_TERMS", raising=False)
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    from backend.main import app
    return TestClient(app)


def register(client, email="p@lab.org"):
    body = client.post("/auth/register", json={"email": email, "password": PASSWORD}).json()
    return body["user_id"], {"Authorization": "Bearer " + body["token"]}


def signed_in(client, auth):
    return client.get("/projects", headers=auth).status_code == 200


def link_token(message):
    return re.search(r"token=([\w-]+)", message).group(1)


def stripe(client, event):
    payload = json.dumps(event).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(b"whsec", stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/stripe", content=payload,
                       headers={"stripe-signature": f"t={stamp},v1={sig}"})


def razorpay(client, event):
    payload = json.dumps(event).encode()
    sig = hmac.new(b"rzsec", payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/razorpay", content=payload, headers={"x-razorpay-signature": sig})


def buy(client, user, event_id="evt1"):
    stripe(client, {"id": event_id, "type": "checkout.session.completed", "data": {"object": {
        "id": "cs_1", "payment_status": "paid", "customer": "cus_1", "subscription": "sub_1",
        "metadata": {"user_id": user, "plan": "pro"}}}})


def plan(client, auth):
    return client.get("/billing/entitlements", headers=auth).json()["plan"]["id"]


def test_email_verification_gates_checkout(client, outbox):
    _, auth = register(client)
    buying = {"plan": "pro", "provider": "stripe"}
    assert client.post("/billing/checkout", json=buying, headers=auth).status_code == 403
    token = link_token(outbox[-1][1])
    assert client.post("/auth/verify/confirm", json={"token": token}).status_code == 200
    assert client.post("/auth/verify/confirm", json={"token": token}).status_code == 400  # single use
    assert accounts.export_account(security.read_token(auth["Authorization"][7:])["sub"])["account"]["email_verified"]


def test_password_reset_retires_old_sessions_and_is_single_use(client, outbox):
    _, auth = register(client)
    reply = client.post("/auth/password/forgot", json={"email": "p@lab.org"}).json()
    unknown = client.post("/auth/password/forgot", json={"email": "nobody@lab.org"}).json()
    assert reply == unknown and len(outbox) == 2  # verification and one reset
    token = link_token(outbox[-1][1])
    assert client.post("/auth/password/reset", json={"token": token, "password": "short"}).status_code == 400
    assert signed_in(client, auth)
    assert client.post("/auth/password/reset", json={"token": token, "password": "another-password"}).status_code == 200
    assert not signed_in(client, auth)
    assert client.post("/auth/password/reset", json={"token": token, "password": "third-password-x"}).status_code == 400
    assert client.post("/auth/login", json={"email": "p@lab.org", "password": "another-password"}).status_code == 200


def test_expired_link_is_refused(client, outbox, monkeypatch):
    register(client)
    monkeypatch.setitem(accounts._LIFETIME, "reset", -accounts._LIFETIME["reset"])
    client.post("/auth/password/forgot", json={"email": "p@lab.org"})
    token = link_token(outbox[-1][1])
    assert client.post("/auth/password/reset", json={"token": token, "password": "another-password"}).status_code == 400


def test_without_email_reset_says_so(client, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert client.post("/auth/password/forgot", json={"email": "p@lab.org"}).status_code == 503


def test_change_password_and_sign_out_everywhere(client):
    _, auth = register(client)
    wrong = {"current_password": "nope-nope-nope", "new_password": "another-password"}
    assert client.post("/auth/password/change", json=wrong, headers=auth).status_code == 401
    right = {"current_password": PASSWORD, "new_password": "another-password"}
    token = client.post("/auth/password/change", json=right, headers=auth).json()["token"]
    fresh = {"Authorization": "Bearer " + token}
    assert not signed_in(client, auth) and signed_in(client, fresh)
    client.post("/auth/logout-all", headers=fresh)
    assert not signed_in(client, fresh)


def test_terms_can_be_required(client, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_REQUIRE_TERMS", "true")
    body = {"email": "t@lab.org", "password": PASSWORD}
    assert client.post("/auth/register", json=body).status_code == 400
    assert client.post("/auth/register", json={**body, "accept_terms": True}).status_code == 200


def test_full_refund_ends_access_partial_does_not(client, monkeypatch):
    calls = fake_stripe(monkeypatch, 200)
    user, auth = register(client)
    buy(client, user)
    charge = {"customer": "cus_1", "refunded": False}
    stripe(client, {"id": "r1", "type": "charge.refunded", "data": {"object": charge}})
    assert plan(client, auth) == "pro"
    stripe(client, {"id": "r2", "type": "charge.refunded", "data": {"object": {**charge, "refunded": True}}})
    assert plan(client, auth) == "free"
    assert [url for url, _ in calls] == ["https://api.stripe.com/v1/subscriptions/sub_1"]
    stripe(client, {"id": "i1", "type": "invoice.paid", "data": {"object": {"metadata": {"user_id": user}}}})
    assert plan(client, auth) == "free"


def test_razorpay_two_partial_refunds_then_full(client):
    user, auth = register(client)
    base = {"id": "pay_1", "order_id": "order_1", "currency": "INR", "amount": security.PLANS["pro"]["price_inr"],
            "notes": {"user_id": user, "plan": "pro"}}
    razorpay(client, {"event": "payment.captured", "payload": {"payment": {"entity": base}}})
    for refund_id, amount, expected in (("rf1", 100, "pro"), ("rf2", base["amount"], "free")):
        razorpay(client, {"event": "refund.processed", "payload": {
            "payment": {"entity": {**base, "amount_refunded": amount}}, "refund": {"entity": {"id": refund_id}}}})
        assert plan(client, auth) == expected


def fake_stripe(monkeypatch, status):
    calls = []
    def call(url, **kwargs):
        calls.append((url, kwargs.get("data")))
        return SimpleNamespace(status_code=status, json=lambda: {})
    monkeypatch.setattr(requests, "post", call)
    monkeypatch.setattr(requests, "delete", call)
    return calls


def test_cancel_stops_renewal(client, monkeypatch):
    user, auth = register(client)
    buy(client, user)
    calls = fake_stripe(monkeypatch, 200)
    assert client.post("/billing/cancel", headers=auth).json()["cancelled"]
    assert calls == [("https://api.stripe.com/v1/subscriptions/sub_1", {"cancel_at_period_end": "true"})]
    second = client.post("/billing/checkout", json={"plan": "team", "provider": "stripe"}, headers=auth)
    assert second.status_code == 409


def test_account_is_not_deleted_while_billing_could_continue(client, monkeypatch):
    user, auth = register(client)
    buy(client, user)
    fake_stripe(monkeypatch, 500)
    assert client.post("/account/delete", json={"password": PASSWORD}, headers=auth).status_code == 502
    assert signed_in(client, auth)
    fake_stripe(monkeypatch, 200)
    assert client.post("/account/delete", json={"password": PASSWORD}, headers=auth).status_code == 200
    assert not signed_in(client, auth)
    assert client.post("/auth/login", json={"email": "p@lab.org", "password": PASSWORD}).status_code == 401


def test_older_stripe_subscriber_cannot_delete_into_continued_billing(client):
    user, auth = register(client)
    security.activate_plan(user, "pro", "stripe", "cs_old")  # no stored subscription reference
    assert client.post("/account/delete", json={"password": PASSWORD}, headers=auth).status_code == 409
    assert signed_in(client, auth)


def test_export_holds_no_password_material(client):
    _, auth = register(client)
    client.post("/projects", json={"name": "n", "query": "EGFR", "payload": {}}, headers=auth)
    text = json.dumps(client.get("/account/export", headers=auth).json())
    assert "EGFR" in text and "password_hash" not in text and "password_salt" not in text


def test_launch_check_reports_gaps(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    results = dict(launch_check.checks({}))
    assert not results["PostgreSQL database (DATABASE_URL)"] and launch_check.main() == 1

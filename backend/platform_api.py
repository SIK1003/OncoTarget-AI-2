"""Additional API routes. Scientific scoring stays in the existing pipeline."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict, Optional

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from backend import accounts, mailer
from backend.authenticity import is_authentic, sign_result
from backend.contradictions import collect_contradictions
from backend.headers import SecurityHeadersMiddleware, validation_error
from backend.limits import BodyLimitMiddleware
from backend.pathways import resolve_pathways
from backend.quality import measure
from backend.query_parse import parse_research_question
from backend.reports import METHODOLOGY, render_report_html, render_report_pdf, render_report_text
from backend.score_display import annotate_pipeline_result
from backend.sources import REGISTRY, catalogue, corroborate, enrich
from backend.security import (
    ONE_TIME_PERIOD_DAYS,
    PLANS,
    activate_plan,
    audit,
    client_address,
    rate_limit,
    restore_plan,
    webhook_once,
    authenticate,
    entitlement_view,
    delete_project,
    get_project,
    list_projects,
    mark_payment_failed,
    record_invite,
    metered,
    register_user,
    require_user,
    save_project,
    verify_razorpay_signature,
    verify_stripe_signature,
    enforce_quota,
    is_production,
)
from backend.structures import normalize_gene_symbol, resolve_structures


class AuthBody(BaseModel):
    email: str
    password: str


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    query: str = Field(min_length=1, max_length=500)
    payload: Dict[str, Any] = Field(default_factory=dict)


class RegisterBody(BaseModel):
    email: str
    password: str
    accept_terms: bool = False
    name: Optional[str] = Field(default=None, max_length=200)


class ProfileBody(BaseModel):
    name: Optional[str] = Field(default=None, max_length=200)


class EmailBody(BaseModel):
    email: str


class TokenBody(BaseModel):
    token: str


class ResetBody(BaseModel):
    token: str
    password: str


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str


class PasswordBody(BaseModel):
    password: str


class CheckoutBody(BaseModel):
    plan: str
    provider: str


class TeamInvite(BaseModel):
    email: str


class StoredReportBody(BaseModel):
    report_format: str = "html"
    result: Dict[str, Any]


def _origins() -> list:
    raw = os.environ.get("ONCOTARGET_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    # Browsers send an origin without a trailing slash.
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


def _symbol(gene: str) -> str:
    try:
        return normalize_gene_symbol(gene)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def prepare_result(result: Dict[str, Any]) -> Dict[str, Any]:
    from datetime import datetime, timezone

    result["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    result["methodology"] = METHODOLOGY
    result["query_interpretation"] = parse_research_question(result.get("query") or "")
    result["contradictory_evidence"] = collect_contradictions(result.get("scored_findings") or [])
    result["evidence_scope"] = (
        "Abstract-level unless a source record includes full text. "
        "Computational hypotheses are labeled separately from extracted findings."
    )
    annotate_pipeline_result(result)
    return sign_result(result)


def _apply_stripe_event(event: Dict[str, Any]) -> None:
    event_type = event.get("type")
    data = ((event.get("data") or {}).get("object") or {})
    metadata = data.get("metadata") or (data.get("subscription_details") or {}).get("metadata") or {}
    user_id = metadata.get("user_id") or data.get("client_reference_id")
    plan = metadata.get("plan")
    paid = event_type == "checkout.session.async_payment_succeeded" or (
        event_type == "checkout.session.completed" and data.get("payment_status") != "unpaid")
    if paid and user_id and plan:
        activate_plan(user_id, plan, "stripe", str(data.get("id")))
        for kind in ("customer", "subscription", "payment_intent"):
            accounts.remember_ref(user_id, "stripe", kind, data.get(kind))
    elif event_type == "charge.refunded":
        owner = (accounts.user_for_ref("stripe", "payment_intent", data.get("payment_intent"))
                 or accounts.user_for_ref("stripe", "customer", data.get("customer")))
        if owner and data.get("refunded") is True:  # partial refunds keep access
            accounts.refund(owner, "stripe")
        elif owner:
            audit(owner, "refund", "stripe partial refund")
    elif event_type == "invoice.paid" and user_id:
        restore_plan(user_id, "stripe")
    elif event_type in {"invoice.payment_failed", "checkout.session.async_payment_failed", "customer.subscription.deleted"} and user_id:
        mark_payment_failed(user_id)


def _apply_razorpay_event(event_type: str, payment: Dict[str, Any]) -> None:
    notes = payment.get("notes") or {}
    user_id, plan = notes.get("user_id"), notes.get("plan")
    reference = str(payment.get("order_id") or payment.get("id"))
    if event_type == "payment.captured" and user_id and plan in PLANS:
        # Notes can be set by the payer, so the amount must cover the plan.
        price = PLANS[plan]["price_inr"]
        if not price or payment.get("currency") != "INR" or int(payment.get("amount") or 0) < price:
            audit(user_id, "payment_rejected", "razorpay amount or currency does not match the plan")
            return
        activate_plan(user_id, plan, "razorpay", reference, period_days=ONE_TIME_PERIOD_DAYS)
    elif event_type == "refund.processed" and user_id:
        if int(payment.get("amount_refunded") or 0) >= int(payment.get("amount") or 0) > 0:
            accounts.refund(user_id, "razorpay", only_ref=reference)
        else:
            audit(user_id, "refund", "razorpay partial refund")
    elif event_type == "payment.failed" and user_id:
        # A failed new order must not remove access already paid for.
        mark_payment_failed(user_id, only_ref=reference)


def _render(result: Dict[str, Any], report_format: str, verified: bool = True) -> Response:
    if report_format == "pdf":
        return Response(render_report_pdf(result, verified), media_type="application/pdf")
    if report_format == "text":
        return Response(render_report_text(result, verified), media_type="text/plain")
    return HTMLResponse(render_report_html(result, verified))


def register_platform(app: FastAPI) -> None:
    # Added first so CORS wraps it and browsers can read a 413.
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-OncoTarget-Client"],
    )
    # Added last so it is outermost and covers every reply, including preflights and 413s.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_exception_handler(RequestValidationError, validation_error)

    @app.post("/auth/register")
    def auth_register(body: RegisterBody, request: Request) -> Dict[str, Any]:
        rate_limit(request, "auth:" + client_address(request))
        required = os.environ.get("ONCOTARGET_REQUIRE_TERMS", "").lower() == "true"
        if required and not body.accept_terms:
            raise HTTPException(status_code=400, detail="Accept the terms of use to create an account.")
        name = accounts.clean_name(body.name)  # check before the account exists
        account = register_user(body.email, body.password)
        if name:
            accounts.set_name(account["user_id"], name)
            account["name"] = name
        if body.accept_terms:
            accounts.record_terms(account["user_id"])
        if mailer.configured():
            account["verification_sent"] = accounts.send_verification(account["user_id"])
        return account

    @app.post("/auth/login")
    def auth_login(body: AuthBody, request: Request) -> Dict[str, Any]:
        rate_limit(request, "auth:" + client_address(request))
        return authenticate(body.email, body.password)

    @app.post("/auth/verify/request")
    def auth_verify_request(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "mail:" + user["sub"])
        if not accounts.send_verification(user["sub"]):
            raise HTTPException(status_code=502, detail="The email could not be sent.")
        return {"sent": True}

    @app.post("/auth/verify/confirm")
    def auth_verify_confirm(body: TokenBody, request: Request) -> Dict[str, Any]:
        rate_limit(request, "auth:" + client_address(request))
        accounts.confirm_email(body.token)
        return {"verified": True}

    @app.post("/auth/password/forgot")
    def auth_forgot(body: EmailBody, request: Request) -> Dict[str, Any]:
        rate_limit(request, "auth:" + client_address(request))
        rate_limit(request, "mail:" + hashlib.sha256(body.email.strip().lower().encode()).hexdigest())
        accounts.forgot_password(body.email)
        return {"message": "If that address has an account, a reset link has been sent."}

    @app.post("/auth/password/reset")
    def auth_reset(body: ResetBody, request: Request) -> Dict[str, Any]:
        rate_limit(request, "auth:" + client_address(request))
        accounts.reset_password(body.token, body.password)
        return {"reset": True}

    @app.post("/auth/password/change")
    def auth_change(body: ChangePasswordBody, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "auth:" + user["sub"])
        return accounts.change_password(user["sub"], body.current_password, body.new_password)

    @app.get("/auth/me")
    def auth_me(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        return {"email": user.get("email"), "verified": accounts.is_verified(user["sub"]), "name": accounts.get_name(user["sub"])}

    @app.put("/auth/profile")
    def auth_profile(body: ProfileBody, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "auth:" + user["sub"])
        return {"name": accounts.set_name(user["sub"], body.name)}

    @app.post("/auth/logout-all")
    def auth_logout_all(request: Request) -> Dict[str, Any]:
        accounts.end_all_sessions(require_user(request)["sub"])
        return {"signed_out": True}

    @app.get("/account/export")
    def account_export(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "auth:" + user["sub"])
        return accounts.export_account(user["sub"])

    @app.post("/account/delete")
    def account_delete(body: PasswordBody, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "auth:" + user["sub"])
        accounts.delete_account(user["sub"], body.password)
        return {"deleted": True}

    @app.post("/billing/cancel")
    def billing_cancel(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "auth:" + user["sub"])
        return accounts.cancel_subscription(user["sub"])

    @app.get("/billing/plans")
    def billing_plans() -> Dict[str, Any]:
        return {
            "plans": PLANS,
            "payment_card_storage": "Card details are never stored by OncoTarget AI.",
            "providers": {
                "stripe_configured": bool(os.environ.get("STRIPE_SECRET_KEY")),
                "razorpay_configured": bool(os.environ.get("RAZORPAY_KEY_ID") and os.environ.get("RAZORPAY_KEY_SECRET")),
            },
        }

    @app.get("/billing/entitlements")
    def billing_entitlements(request: Request) -> Dict[str, Any]:
        return entitlement_view(request)

    @app.post("/billing/checkout")
    def billing_checkout(body: CheckoutBody, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        if body.plan not in PLANS or body.plan == "free":
            raise HTTPException(status_code=400, detail="Choose a paid plan.")
        if mailer.configured() and not accounts.is_verified(user["sub"]):
            raise HTTPException(status_code=403, detail="Confirm your email address before buying a plan.")
        current = entitlement_view(request)["plan"]
        if current["id"] == "owner":
            raise HTTPException(status_code=400, detail="This account has owner access. No purchase is needed.")
        if body.provider == "stripe" and current["id"] != "free" and not current.get("expires_at"):
            raise HTTPException(status_code=409, detail="A subscription is already active. Cancel it before buying another.")
        plan = PLANS[body.plan]
        if body.provider == "stripe":
            secret = os.environ.get("STRIPE_SECRET_KEY")
            if not secret or plan["price_usd"] is None:
                raise HTTPException(status_code=503, detail="Stripe is not configured. Paid plans cannot be activated from the browser.")
            response = requests.post(
                "https://api.stripe.com/v1/checkout/sessions",
                auth=(secret, ""),
                data={
                    "mode": "subscription",
                    "success_url": os.environ.get("STRIPE_SUCCESS_URL", "http://localhost:3000/billing?status=return"),
                    "cancel_url": os.environ.get("STRIPE_CANCEL_URL", "http://localhost:3000/billing?status=cancel"),
                    "client_reference_id": user["sub"],
                    "metadata[user_id]": user["sub"],
                    "metadata[plan]": body.plan,
                    "subscription_data[metadata][user_id]": user["sub"],
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][product_data][name]": plan["name"],
                    "line_items[0][price_data][unit_amount]": str(plan["price_usd"]),
                    "line_items[0][price_data][recurring][interval]": "month",
                    "line_items[0][quantity]": "1",
                },
                timeout=(10, 30),
            )
            if response.status_code >= 400:
                raise HTTPException(status_code=502, detail="Stripe did not create a checkout session.")
            payload = response.json()
            return {"provider": "stripe", "url": payload.get("url"), "activated": False}

        if body.provider == "razorpay":
            key_id = os.environ.get("RAZORPAY_KEY_ID")
            key_secret = os.environ.get("RAZORPAY_KEY_SECRET")
            if not key_id or not key_secret or plan["price_inr"] is None:
                raise HTTPException(status_code=503, detail="Razorpay is not configured. Paid plans cannot be activated from the browser.")
            response = requests.post(
                "https://api.razorpay.com/v1/orders",
                auth=(key_id, key_secret),
                json={
                    "amount": plan["price_inr"],
                    "currency": "INR",
                    "notes": {"user_id": user["sub"], "plan": body.plan},
                },
                timeout=(10, 30),
            )
            if response.status_code >= 400:
                raise HTTPException(status_code=502, detail="Razorpay did not create an order.")
            order = response.json()
            return {
                "provider": "razorpay",
                "order_id": order.get("id"),
                "amount": order.get("amount"),
                "currency": order.get("currency"),
                "key_id": key_id,
                "plan_name": plan["name"],
                "activated": False,
            }
        raise HTTPException(status_code=400, detail="Provider must be stripe or razorpay.")

    @app.post("/billing/webhook/stripe")
    async def stripe_webhook(request: Request) -> Dict[str, Any]:
        secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
        payload = await request.body()
        header = request.headers.get("stripe-signature", "")
        if not verify_stripe_signature(payload, header, secret):
            raise HTTPException(status_code=400, detail="Stripe signature was rejected.")
        event = json.loads(payload.decode("utf-8"))
        keys = ["body:" + hashlib.sha256(payload).hexdigest()]
        if event.get("id"):
            keys.append("id:" + str(event["id"]))
        with webhook_once("stripe", keys) as first:
            if not first:
                return {"received": True, "duplicate": True}
            _apply_stripe_event(event)
        return {"received": True}

    @app.post("/billing/webhook/razorpay")
    async def razorpay_webhook(request: Request) -> Dict[str, Any]:
        secret = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "")
        payload = await request.body()
        signature = request.headers.get("x-razorpay-signature", "")
        if not verify_razorpay_signature(payload, signature, secret):
            raise HTTPException(status_code=400, detail="Razorpay signature was rejected.")
        event = json.loads(payload.decode("utf-8"))
        payment = event.get("payload", {}).get("payment", {}).get("entity", {})
        keys = ["body:" + hashlib.sha256(payload).hexdigest()]
        refund_id = (event.get("payload", {}).get("refund", {}).get("entity", {}) or {}).get("id")
        if payment.get("id"):
            # One payment can be refunded in several parts, each its own event.
            keys.append(f"id:{event.get('event')}:{refund_id or payment['id']}")
        with webhook_once("razorpay", keys) as first:
            if not first:
                return {"received": True, "duplicate": True}
            _apply_razorpay_event(event.get("event"), payment)
        return {"received": True}

    @app.get("/structures/resolve")
    def structures_resolve(gene: str, request: Request, limit: int = 6) -> Dict[str, Any]:
        with metered(request, limit, "structure", always=True) as charge:
            result = resolve_structures(gene, limit=limit)
            if result.get("status") == "invalid_target":
                charge.cancel()
        return result

    @app.get("/pathways/resolve")
    def pathways_resolve(gene: str, request: Request) -> Dict[str, Any]:
        enforce_quota(request, 1, "pathway", always=True)
        return resolve_pathways(gene)

    @app.get("/sources")
    def sources_list() -> Dict[str, Any]:
        return {"sources": catalogue()}

    @app.get("/research/enrichment")
    def research_enrichment(genes: str, request: Request, sources: str = "") -> Dict[str, Any]:
        require_user(request)
        symbols = list(dict.fromkeys(_symbol(g) for g in genes.split(",") if g.strip()))
        if not 1 <= len(symbols) <= 3:
            raise HTTPException(status_code=400, detail="Give between one and three gene symbols.")
        keys = [k.strip().lower() for k in sources.split(",") if k.strip()]
        unknown = [k for k in keys if k not in REGISTRY]
        if unknown:
            raise HTTPException(status_code=400, detail="Unknown source: " + ", ".join(unknown)[:80])
        with metered(request, 1, "search", always=True):
            return enrich(symbols, keys or None)

    @app.get("/research/corroborate")
    def research_corroborate(gene: str, drug: str, request: Request) -> Dict[str, Any]:
        require_user(request)
        enforce_quota(request, 1, "pathway", always=True)
        name = drug.strip()
        if not 2 <= len(name) <= 80:
            raise HTTPException(status_code=400, detail="Drug name is not valid.")
        return corroborate(_symbol(gene), name)

    @app.get("/quality/metrics")
    def quality_metrics() -> Dict[str, Any]:
        return measure()

    @app.get("/projects")
    def projects_list(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        return {"projects": list_projects(user["sub"])}

    @app.post("/projects")
    def projects_save(body: ProjectBody, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "proj:" + user["sub"])
        return save_project(user["sub"], body.name, body.query, body.payload)

    @app.get("/projects/{project_id}")
    def projects_get(project_id: str, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        return get_project(user["sub"], project_id)

    @app.delete("/projects/{project_id}")
    def projects_delete(project_id: str, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        rate_limit(request, "proj:" + user["sub"])
        return delete_project(user["sub"], project_id)

    @app.get("/team")
    def team_status(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        enforce_quota(request, 1, "team", always=True)
        return {
            "team_id": user["sub"],
            "role": "owner",
            "members": [{"user_id": user["sub"], "email": user.get("email"), "role": "owner"}],
            "note": "Enterprise single sign-on is not configured in this deployment.",
        }

    @app.post("/team/invites")
    def team_invite(body: TeamInvite, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        enforce_quota(request, 1, "team", always=True)
        rate_limit(request, "mail:" + user["sub"])
        saved = record_invite(user["sub"], body.email)
        if not mailer.configured():
            saved["note"] = "The invite is stored. Email is not sent until an email provider is configured."
            return saved
        inviter = str(user.get("email") or "A colleague")
        sent = mailer.send(
            saved["email"], "You are invited to OncoTarget AI",
            f"{inviter} invited you to the OncoTarget AI research workspace.\n\n"
            f"Create a free account with this email address:\n\n{mailer.web_url()}/account\n\n"
            "If you were not expecting this, ignore this message.\n")
        saved["email_delivery"] = "sent" if sent else "failed"
        saved["note"] = ("The invite is stored and an email was sent."
                         if sent else "The invite is stored, but the email could not be sent.")
        return saved

    @app.post("/research/report")
    def research_report_saved(body: StoredReportBody, request: Request):
        """Render a report from a pipeline result the client already received."""
        with metered(request, 1, "report", always=True):
            result = body.result if isinstance(body.result, dict) else {}
            query = result.get("query")
            findings = result.get("scored_findings", result.get("findings", []))
            if not isinstance(query, str) or not query.strip():
                raise HTTPException(status_code=400, detail="The saved research result has no query.")
            if findings is not None and not isinstance(findings, list):
                raise HTTPException(status_code=400, detail="Findings in the saved result are not a list.")
            verified = is_authentic(result)
            if not verified and is_production():
                raise HTTPException(
                    status_code=409,
                    detail="This saved result could not be verified as unchanged server output. Run the search again.",
                )
            return _render(result, body.report_format, verified=verified)

    @app.get("/research/report")
    def research_report(query: str, request: Request, max_results: int = 5, report_format: str = "html"):
        from backend.main import _run_pipeline

        with metered(request, max_results, "report", always=True):
            with metered(request, max_results, "search", always=True) as search:
                result = _run_pipeline(query, search.limit)
                return _render(result, report_format)

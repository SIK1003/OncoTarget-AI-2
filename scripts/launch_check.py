"""List what is still missing before charging customers. Exit status 1 while anything is.

    python scripts/launch_check.py        (run with the production environment variables set)
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import db, mailer


def checks(env=os.environ):
    get = lambda name: env.get(name, "").strip()
    secret = get("ONCOTARGET_TOKEN_SECRET")
    stripe = bool(get("STRIPE_SECRET_KEY") and get("STRIPE_WEBHOOK_SECRET"))
    razorpay = bool(get("RAZORPAY_KEY_ID") and get("RAZORPAY_KEY_SECRET") and get("RAZORPAY_WEBHOOK_SECRET"))
    yield "Production mode (ONCOTARGET_ENV=production)", get("ONCOTARGET_ENV").lower() == "production"
    yield "Private token secret of 32+ characters", len(secret) >= 32 and "replace-with" not in secret
    yield "PostgreSQL database (DATABASE_URL)", bool(db.database_url())
    yield "Email delivery (SMTP_HOST, SMTP_FROM, ONCOTARGET_WEB_URL)", mailer.configured()
    yield "Payment provider with its webhook secret", stripe or razorpay
    yield "Live (not test) Stripe key", not stripe or not get("STRIPE_SECRET_KEY").startswith("sk_test")
    yield "Terms acceptance required (ONCOTARGET_REQUIRE_TERMS=true)", get("ONCOTARGET_REQUIRE_TERMS") == "true"
    yield "Lawyer-reviewed terms, privacy and refund pages (LEGAL_PAGES_REVIEWED=true)", get("LEGAL_PAGES_REVIEWED") == "true"
    yield "Support contact (SUPPORT_EMAIL)", bool(get("SUPPORT_EMAIL"))
    yield "Accuracy measured on independent labels (ACCURACY_REPORT=path)", Path(get("ACCURACY_REPORT") or "-").is_file()
    yield "Database backups confirmed (BACKUPS_CONFIRMED=true)", get("BACKUPS_CONFIRMED") == "true"


def main():
    missing = 0
    for name, passed in checks():
        print(("ok       " if passed else "MISSING  ") + name)
        missing += not passed
    print(f"{missing} item(s) missing." if missing else "All listed items are in place.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

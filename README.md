# OncoTarget AI

Literature-backed cancer target and biomarker research. Scores come from `backend/scoring.py`. The application does not provide clinical decisions.

## Architecture

- `backend/main.py` — FastAPI pipeline: PubMed, extraction, scoring, ranking, recommendations.
- `frote/app.py` — existing Streamlit client.
- `web/` — Next.js research workspace. It calls the API and does not recalculate scores.
- `backend/structures.py` — UniProt gene match plus PDBe accession mapping. No title-based substitute.
- `backend/pathways.py` — Reactome event inputs and outputs.
- `backend/security.py` — accounts, server-side plans and quotas, rate limit, webhook checks and replay protection.
- `backend/vocabulary.py` — the one list of gene aliases and drug names.
- `backend/textmatch.py` — gene, drug and negation matching rules.
- `backend/authenticity.py` — signs results so saved reports can be verified.
- `backend/db.py` — SQLite at `ONCOTARGET_DB` (default `data/oncotarget.db`), or PostgreSQL when `DATABASE_URL` is set. PostgreSQL is not required for local use.

Paid routes (structures, pathways, reports, team) enforce the plan even if the client omits headers. Legacy research routes stay open for the Streamlit client unless the request identifies itself as the web client.

## Tidying old copies

`python scripts/cleanup.py` lists the backup files and the duplicate source tree. `--apply` moves them into `_to_delete/`; nothing is deleted.

## Install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
cd web
npm install
```

## Environment

Copy `.env.example` to `.env`. Set `ONCOTARGET_TOKEN_SECRET` before any shared deployment. Leave Stripe and Razorpay blank until those accounts exist. Card data is never stored.

PubMed, UniProt, PDBe, and Reactome are public HTTP APIs. No key is required for the calls this repository makes. Set `NCBI_EMAIL` if you raise request volume; the current client sends a descriptive user agent.

## Local development

Backend:

```bash
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd web
npm run dev
```

Streamlit client:

```bash
streamlit run frote/app.py
```

## Tests

```bash
pytest
cd web && npm test && npx tsc --noEmit -p tsconfig.json
```

To run the Python tests on PostgreSQL, set `TEST_DATABASE_URL` to a scratch database whose name contains `test`. Its `public` schema is erased before every test.

CI (`.github/workflows/ci.yml`) runs the same steps on SQLite and PostgreSQL, builds the API image and the web client, and uploads a `requirements.lock`.

The quality page reads `GET /quality/metrics`, which measures the labeled fixture in `tests/fixtures/labeled_evidence.json`. Precision and recall stay unmeasured until a larger labeled set exists.

## Database

With `DATABASE_URL` (or `POSTGRES_URL`) set, the API creates its tables in that PostgreSQL database on first use. Existing SQLite accounts are not copied across.

The SQLite file is created on first account, project, or webhook call. Older files are upgraded automatically (subscription expiry, webhook history, rate limit tables); Razorpay subscriptions already in the file expire 30 days after their last update. Back the file up before the first run of a new version. Delete the file to reset local accounts. Do not commit it.

## Subscriptions

1. Create a Stripe or Razorpay account.
2. Put the secret key and webhook secret in `.env`.
3. Point the webhook to `/billing/webhook/stripe` or `/billing/webhook/razorpay`.
4. A plan becomes active only after the signature check succeeds and the event refers to an existing user.
5. A Razorpay order is one payment and grants 30 days. The amount and currency must cover the plan.
6. Stripe plans end by webhook: send `checkout.session.completed`, `invoice.paid`, `invoice.payment_failed` and `customer.subscription.deleted`.
7. A repeated webhook is acknowledged and ignored.

Checkout returns HTTP 503 when the provider is not configured.

## Enrichment databases

Only openly licensed databases are used. `GET /sources` lists them. `GET /research/enrichment?genes=EGFR` (signed in, up to three genes) returns records. `GET /research/corroborate?gene=EGFR&drug=osimertinib` says whether CIViC, ChEMBL or DGIdb also connect the two. The web page is `/enrichment`. The request formats are tested against simulated replies only; check each source against the live service before selling it.

| Database | Licence | What you must do |
| --- | --- | --- |
| Reactome | CC0 / CC BY 4.0 | Keep the attribution. |
| CIViC | CC0 | Nothing beyond citing it as good practice. |
| SIGNOR | CC BY 4.0 | Keep the attribution. |
| ChEMBL | CC BY-SA 3.0 | Keep the attribution. Share-alike applies to redistributed data. |
| DGIdb | Per upstream source | Only claims from CIViC, ChEMBL, Guide to Pharmacology (ODbL, CC BY-SA 4.0), PharmGKB/ClinPGx (CC BY-SA 4.0) and FDA are shown. |
| DepMap | CC BY 4.0 (Broad releases) | Build the summary file from a Broad public release and check the licence shown beside it. Do not use Sanger files. |

KEGG, BioCyc/MetaCyc, OncoKB and PathBank are not used.

DGIdb upstream names are matched by text. An upstream that is not recognised is dropped, so after the first live lookup check that `reported_by` lists the ones you expect.

DepMap is off until you build its file:

```bash
python scripts/build_depmap_summary.py --help
```

On Vercel, `data/` is not deployed. Put the built file in a `reference/` folder and point `DEPMAP_SUMMARY_PATH` at it.

## Accounts and email

With SMTP configured, new users get a confirmation email, confirmation is required before checkout, and `/account/forgot` sends reset links. Without it those requests return 503. Users can change their password, sign out everywhere, download their data, delete their account and cancel Stripe renewal. A full refund reported by `charge.refunded` (Stripe) or `refund.processed` (Razorpay) ends paid access, and for Stripe cancels the subscription: add those events to your webhooks. To refund without ending the subscription, make it a partial refund. A subscriber changing plan must wait until a cancelled subscription ends. Payment disputes are not handled automatically.

Existing Stripe subscribers from an earlier version have no stored subscription reference; cancel or refund them in the Stripe dashboard.

The pages under `/legal` are drafts for a lawyer to complete.

## Before charging customers

```bash
python scripts/launch_check.py
```

It lists missing settings and sign-offs. The sign-off variables (`LEGAL_PAGES_REVIEWED`, `BACKUPS_CONFIRMED`, `ACCURACY_REPORT`, `SUPPORT_EMAIL`) record your own confirmation; the script cannot check the work behind them.

## Accuracy

```bash
python -m benchmark.evaluate benchmark/held_out.jsonl --errors
python scripts/civic_benchmark.py --help
```

The sentences in `benchmark/` were written by the same author as the extraction rules. They guard against regressions and are not an independent accuracy estimate. `scripts/civic_benchmark.py` measures recall against expert-curated CIViC evidence and needs internet access. Do not publish an accuracy figure until you have measured it on independent labels.

## Deploy on Vercel

Use two Vercel projects from the same Git repository: one for the API and one for the web client. Streamlit does not run on Vercel.

### 1. Database

Create a PostgreSQL database (for example from the Vercel Marketplace) and copy its pooled connection string. Put it in the same region as the API function.

### 2. API project

Import the repository and keep the Root Directory at the repository root. Vercel finds `main.py`; `vercel.json`, `requirements.txt` and `.python-version` are already set up. Add these environment variables:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | The PostgreSQL connection string. `POSTGRES_URL` is also read. |
| `ONCOTARGET_TOKEN_SECRET` | Your own random string of at least 32 characters. |
| `ONCOTARGET_ENV` | `production` |
| `ONCOTARGET_CORS_ORIGINS` | The web project's URL, such as `https://your-web.vercel.app`. |
| `NCBI_EMAIL` | A contact email for PubMed. |

Do not set `ONCOTARGET_TRUSTED_PROXY_HOPS` or `ONCOTARGET_DB` on Vercel. Payment variables are the ones in `.env.example`; set `STRIPE_SUCCESS_URL` and `STRIPE_CANCEL_URL` to the web URL.

The API refuses to start on Vercel without a database URL and a real token secret. Deploy, then open `/health`, and register a test account to confirm the database works.

### 3. Web project

Import the same repository again and set the Root Directory to `web`. Add `NEXT_PUBLIC_API_URL` with the API project's URL, then deploy. The build stops if it is missing. Changing it needs a new deployment.

Put the web URL into the API's `ONCOTARGET_CORS_ORIGINS` and redeploy the API.

### Notes

- Preview deployments are treated as public. Give them their own database. Their web addresses must be listed in `ONCOTARGET_CORS_ORIGINS` to call the API.
- For webhooks, point Stripe or Razorpay at `https://<api-url>/billing/webhook/stripe` or `/razorpay`.
- Commit `web/lib/viewer-integrity.json` after one local `npm run build`, so every deployment checks the same 3D viewer hash.
- To use the Streamlit client against this API, run it elsewhere with `BACKEND_URL` in `.streamlit/secrets.toml`.

## Deploy on Render

`render.yaml` creates the API and a PostgreSQL database. Enter `ONCOTARGET_CORS_ORIGINS` when asked, and host `web/` separately. The database starts on the free plan, which is for trials only.

## Deploy with Docker

One server with SQLite on a volume, or PostgreSQL if you set `DATABASE_URL` in `.env`. It does not include enterprise sign-in.

1. Install Docker and Docker Compose on the server.
2. Copy this project to the server.
3. Copy `.env.example` to `.env`.
4. Set `ONCOTARGET_ENV=production`.
5. Set `ONCOTARGET_TOKEN_SECRET` to your own random string of at least 32 characters. The server refuses to start in production with the sample secret.
6. Set `ONCOTARGET_CORS_ORIGINS` to the public site origin, such as `https://your-domain`.
7. Set `NEXT_PUBLIC_API_URL` to the public API origin, such as `https://api.your-domain`.
8. For India payments, set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`. Point the Razorpay webhook to `https://api.your-domain/billing/webhook/razorpay`.
9. For Stripe, set `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`, and point Stripe to `https://api.your-domain/billing/webhook/stripe`.
10. Set `NCBI_EMAIL` to a contact email for PubMed.

11. Set `ONCOTARGET_TRUSTED_PROXY_HOPS` to the number of reverse proxies in front of the API (0 if none). With the wrong value, clients either share one rate limit or can choose their own address.

The containers run without root. If the `oncotarget-data` volume was created by an earlier version, give it to the new user once:

```bash
docker compose run --rm --no-deps --user root --cap-add CHOWN api chown -R 10001 /data
```

The 3D viewer script is checked against a SHA-384 hash. `npm run build` records it in `web/lib/viewer-integrity.json` if it is empty; commit that file so later builds keep the same hash. Run `npm run viewer:hash` only after changing the viewer version.

Then build and start:

```bash
docker compose up -d --build
```

The site is on port 3000 and the API is on port 8000. Put both behind HTTPS. Accounts live in the `oncotarget-data` volume. In production, research requests are counted even when a client omits the web header.

A paid plan still activates only after the provider webhook is verified. Card numbers are not stored.

## Known limitations

- Not production-ready. Authentication is a local password hash and HMAC token, not enterprise SSO. Team invites are stored and not emailed.
- Only abstracts are retrieved. Study design is inferred from PubMed metadata and wording.
- The extractor recognizes a maintained alias list. Genes outside that list can be missed.
- In production mode, research routes are usage-limited for every client. Anonymous callers share the free limit of their IP address; the Streamlit sidebar has sign-in so a user's own plan applies. Local development still leaves the legacy Streamlit routes unmetered unless the web client header is present.
- Negation handling is rule based and narrow. It catches wording next to the alteration, not every way of saying something is absent.
- In production, reports are produced only from unchanged server results. Results saved before a change of `ONCOTARGET_TOKEN_SECRET` must be run again.
- With SQLite, rate limits and quotas are shared by workers on one server only. Use PostgreSQL for more than one server or for serverless hosting.
- With PostgreSQL, each request opens its own database connections. Use the provider's pooled connection string.
- Pathway diagrams show returned Reactome participants, not a complete cancer pathway.
- No claim is made about clinical accuracy. Fixture metrics are the only measured rates.

## Scientific validation

Every displayed score is a field already produced by `score_finding` or `rank_targets`. A missing field is shown as “Evidence score unavailable”. A stored zero is shown as “0 — No qualifying evidence identified”. Citations are accepted only when the identifier is on a retrieved record that has a title. Structures are accepted only when the PDBe payload key matches the UniProt accession for a gene-name match. Contradictory wording is a passage copied from an abstract that contains a negative cue, not a judgment that the claim is false.

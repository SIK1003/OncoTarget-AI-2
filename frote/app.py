"""
OncoTarget AI
AI-Powered Cancer Target & Biomarker Discovery

Streamlit frontend for the OncoTarget AI research backend.

Backend expected at:
    Local: http://127.0.0.1:8000
    Cloud: configured through Streamlit secrets

Run:
    python -m streamlit run frote/app.py
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List, Optional

import requests
import streamlit as st


# ============================================================
# CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="OncoTarget AI | Research Intelligence",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)


BACKEND_URL = "http://127.0.0.1:8000"

try:
    BACKEND_URL = st.secrets["BACKEND_URL"]
except (KeyError, FileNotFoundError):
    pass

REQUEST_TIMEOUT = 120



# ============================================================
# GLOBAL CSS
# ============================================================

st.markdown(
    """
<style>

@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background:
        radial-gradient(
            circle at 85% 5%,
            rgba(255, 76, 80, 0.10),
            transparent 28%
        ),
        radial-gradient(
            circle at 5% 20%,
            rgba(0, 220, 180, 0.07),
            transparent 25%
        ),
        #0b0e14;
    color: #f5f7fa;
}

/* Main content */
.block-container {
    max-width: 1500px;
    padding-top: 2rem;
    padding-bottom: 4rem;
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background:
        linear-gradient(
            180deg,
            #171a23 0%,
            #11141b 100%
        );
    border-right: 1px solid rgba(255,255,255,0.08);
}

section[data-testid="stSidebar"] > div {
    padding-top: 1.5rem;
}

/* Sidebar labels */
section[data-testid="stSidebar"] label {
    color: #d9dde7 !important;
}

/* Buttons */
.stButton > button {
    border-radius: 12px;
    min-height: 44px;
    font-weight: 700;
    border: 1px solid rgba(255,255,255,0.10);
    transition: all .2s ease;
}

.stButton > button:hover {
    transform: translateY(-1px);
    border-color: rgba(255, 76, 80, 0.55);
}

/* Primary button */
button[kind="primary"] {
    background: linear-gradient(
        135deg,
        #ff4f56,
        #ff6b5e
    ) !important;
    color: white !important;
}

/* Text input */
.stTextArea textarea,
.stTextInput input,
.stSelectbox div[data-baseweb="select"] > div {
    background: #11141b !important;
    color: #f5f7fa !important;
    border-color: rgba(255,255,255,0.10) !important;
    border-radius: 12px !important;
}

/* Metric cards */
[data-testid="stMetric"] {
    background: linear-gradient(
        145deg,
        rgba(255,255,255,0.045),
        rgba(255,255,255,0.018)
    );
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 16px;
    padding: 18px;
}

/* Expander */
[data-testid="stExpander"] {
    background: rgba(255,255,255,0.025);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
}

/* Divider */
hr {
    border-color: rgba(255,255,255,0.10) !important;
}

/* Links */
a {
    color: #ff7478 !important;
}

/* Hide Streamlit branding */
#MainMenu {
    visibility: hidden;
}

footer {
    visibility: hidden;
}

header[data-testid="stHeader"] {
    background: transparent;
}

/* Code blocks */
pre {
    border-radius: 12px !important;
}

/* Success */
div[data-testid="stAlert"] {
    border-radius: 12px;
}

/* Cards */
.ot-card {
    background:
        linear-gradient(
            145deg,
            rgba(255,255,255,0.055),
            rgba(255,255,255,0.018)
        );
    border: 1px solid rgba(255,255,255,0.09);
    border-radius: 18px;
    padding: 22px;
    margin: 10px 0 18px 0;
    box-shadow: 0 12px 40px rgba(0,0,0,.18);
}

.ot-card:hover {
    border-color: rgba(255,255,255,.16);
}

.ot-kicker {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 2px;
    color: #89919f;
    font-weight: 700;
    margin-bottom: 9px;
}

.ot-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 25px;
    font-weight: 700;
    color: #ffffff;
    margin-bottom: 9px;
}

.ot-body {
    color: #aeb5c1;
    font-size: 14px;
    line-height: 1.7;
}

.ot-pill {
    display: inline-block;
    padding: 5px 10px;
    margin: 3px 5px 3px 0;
    border-radius: 999px;
    background: rgba(255,255,255,.055);
    border: 1px solid rgba(255,255,255,.09);
    color: #dfe4ec;
    font-size: 12px;
    font-weight: 600;
}

.ot-score {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 42px;
    font-weight: 700;
    color: #ffffff;
}

.ot-score-label {
    color: #8e96a4;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1.5px;
}

.ot-rank {
    width: 44px;
    height: 44px;
    border-radius: 14px;
    background: linear-gradient(135deg,#ff4f56,#ff7868);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    color: white;
    font-size: 18px;
}

.ot-recommendation {
    background:
        linear-gradient(
            135deg,
            rgba(255,76,80,.11),
            rgba(40,45,60,.35)
        );
    border: 1px solid rgba(255,76,80,.22);
    border-radius: 20px;
    padding: 26px;
    margin: 12px 0 22px 0;
}

.ot-recommendation-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 25px;
    font-weight: 700;
    color: white;
}

.ot-arrow {
    color: #ff7075;
    padding: 0 10px;
}

.ot-reason {
    margin-top: 12px;
    color: #b7beca;
    line-height: 1.7;
}

.ot-tag {
    display: inline-block;
    padding: 6px 10px;
    margin-top: 14px;
    margin-right: 7px;
    border-radius: 8px;
    background: rgba(0,220,180,.08);
    border: 1px solid rgba(0,220,180,.18);
    color: #7ce8d3;
    font-size: 12px;
    font-weight: 600;
}

.ot-hero {
    position: relative;
    overflow: hidden;
    border-radius: 28px;
    padding: 54px 52px;
    margin-bottom: 30px;
    border: 1px solid rgba(255,255,255,.10);
    background:
        radial-gradient(
            circle at 92% 5%,
            rgba(255,75,80,.18),
            transparent 25%
        ),
        radial-gradient(
            circle at 8% 100%,
            rgba(0,220,180,.08),
            transparent 28%
        ),
        linear-gradient(
            135deg,
            #151a24,
            #0e1118
        );
}

.ot-hero-kicker {
    color: #9ba3b1;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 3px;
    text-transform: uppercase;
}

.ot-hero-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: clamp(42px, 5vw, 76px);
    line-height: .98;
    font-weight: 700;
    margin-top: 18px;
    max-width: 850px;
    letter-spacing: -3px;
}

.ot-hero-sub {
    color: #abb3c0;
    font-size: 16px;
    line-height: 1.7;
    max-width: 850px;
    margin-top: 24px;
}

.ot-status {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin-top: 25px;
    padding: 9px 14px;
    border-radius: 999px;
    border: 1px solid rgba(0,220,180,.22);
    background: rgba(0,220,180,.07);
    color: #83e7d6;
    font-size: 12px;
    font-weight: 700;
}

.ot-dot {
    width: 8px;
    height: 8px;
    background: #27e0b7;
    border-radius: 50%;
    box-shadow: 0 0 12px rgba(39,224,183,.7);
}

.ot-section {
    margin-top: 42px;
    margin-bottom: 18px;
}

.ot-section-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 700;
}

.ot-section-sub {
    color: #89919f;
    margin-top: 5px;
    font-size: 14px;
}

.ot-mini {
    color: #8f97a5;
    font-size: 12px;
}

.ot-empty {
    padding: 40px;
    text-align: center;
    color: #858d9a;
    border: 1px dashed rgba(255,255,255,.12);
    border-radius: 16px;
}


/* Evidence Explorer */
.ot-explorer {
    background: linear-gradient(145deg, rgba(255,255,255,.045), rgba(255,255,255,.015));
    border: 1px solid rgba(255,255,255,.09);
    border-radius: 20px;
    padding: 22px;
    margin: 12px 0 22px 0;
}

.ot-explorer-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 16px;
}

.ot-explorer-stat {
    padding: 15px;
    border-radius: 14px;
    background: rgba(255,255,255,.035);
    border: 1px solid rgba(255,255,255,.07);
}

.ot-explorer-value {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 25px;
    font-weight: 700;
    color: #ffffff;
}

.ot-explorer-label {
    color: #89919f;
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 1.4px;
    margin-top: 4px;
}

.ot-confidence {
    display: inline-block;
    padding: 6px 10px;
    border-radius: 999px;
    background: rgba(0,220,180,.08);
    border: 1px solid rgba(0,220,180,.18);
    color: #7ce8d3;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: .7px;
    text-transform: uppercase;
}

.ot-gap {
    padding: 10px 12px;
    margin: 6px 0;
    border-radius: 10px;
    background: rgba(255,180,80,.055);
    border: 1px solid rgba(255,180,80,.12);
    color: #d8c4a5;
    font-size: 12px;
}

.ot-strength {
    padding: 10px 12px;
    margin: 6px 0;
    border-radius: 10px;
    background: rgba(0,220,180,.045);
    border: 1px solid rgba(0,220,180,.10);
    color: #a9ddd4;
    font-size: 12px;
}

.ot-paper {
    padding: 15px;
    border-radius: 14px;
    background: rgba(255,255,255,.028);
    border: 1px solid rgba(255,255,255,.075);
    margin: 8px 0;
}

.ot-paper-title {
    color: #ffffff;
    font-weight: 700;
    line-height: 1.45;
}

.ot-paper-meta {
    color: #858e9d;
    font-size: 11px;
    margin-top: 6px;
}

@media (max-width: 900px) {
    .ot-explorer-grid {
        grid-template-columns: 1fr;
    }
}

/* Evidence Intelligence UI */
/* Keep the supplied recording's dark visual style; increase paper-card readability. */
.ot-evidence-card {
    padding: 28px;
    margin: 14px 0 18px;
    border-radius: 20px;
}
.ot-evidence-title {
    font-size: 22px;
    line-height: 1.55;
    max-width: 1040px;
}
.ot-evidence-score {
    font-size: 36px;
}
.ot-evidence-badges {
    gap: 9px;
    margin-top: 16px;
}
.ot-evidence-badge {
    font-size: 11px;
    padding: 7px 11px;
}
.ot-evidence-meta {
    font-size: 12px;
    line-height: 1.75;
    margin-top: 15px;
}
.ot-evidence-card,.ot-intelligence-panel,.ot-literature-row,.ot-relationship-card{background:linear-gradient(145deg,rgba(255,255,255,.055),rgba(255,255,255,.018));border:1px solid rgba(255,255,255,.09);border-radius:18px;box-shadow:0 12px 40px rgba(0,0,0,.16)}.ot-evidence-card{padding:20px;margin:10px 0 12px}.ot-evidence-top,.ot-intelligence-head{display:flex;justify-content:space-between;align-items:flex-start;gap:18px}.ot-evidence-title,.ot-literature-title{color:#fff;font-family:'Space Grotesk',sans-serif;font-weight:700;line-height:1.45}.ot-evidence-title{font-size:19px;max-width:900px}.ot-evidence-score{font-family:'Space Grotesk',sans-serif;font-size:31px;font-weight:700;color:#fff;white-space:nowrap}.ot-evidence-score span{color:#727b89;font-size:12px;margin-left:3px}.ot-evidence-badges,.ot-chip-row{display:flex;flex-wrap:wrap;gap:7px;margin-top:13px}.ot-evidence-badge{display:inline-flex;align-items:center;gap:5px;padding:6px 9px;border-radius:999px;background:rgba(0,220,180,.065);border:1px solid rgba(0,220,180,.16);color:#9be9dc;font-size:10px;font-weight:800;letter-spacing:.4px;text-transform:uppercase}.ot-evidence-badge.muted{background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.08);color:#8f97a5}.ot-evidence-meta,.ot-paper-meta{color:#818a99;font-size:11px;margin-top:12px;line-height:1.6}.ot-intelligence-panel{padding:24px;margin:10px 0 20px}.ot-intelligence-title{font-family:'Space Grotesk',sans-serif;font-size:30px;font-weight:700;color:#fff}.ot-intelligence-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin-top:20px}.ot-intelligence-stat{padding:14px;border-radius:14px;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.07)}.ot-intelligence-value{font-family:'Space Grotesk',sans-serif;font-size:24px;font-weight:700;color:#fff}.ot-molecule-chip{display:inline-flex;align-items:center;padding:8px 11px;border-radius:10px;background:rgba(255,255,255,.045);border:1px solid rgba(255,255,255,.09);color:#dfe5ee;font-size:12px;font-weight:700}.ot-molecule-chip.muted{color:#8d95a2;border-style:dashed}.ot-literature-row{display:flex;justify-content:space-between;gap:20px;padding:18px;margin:8px 0}.ot-literature-main{min-width:0;flex:1}.ot-literature-title{font-size:16px}.ot-literature-score{min-width:80px;text-align:right}.ot-literature-score-number{font-family:'Space Grotesk',sans-serif;font-size:27px;font-weight:700;color:#fff}.ot-relationship-card{padding:20px;margin:9px 0;position:relative;overflow:hidden}.ot-relationship-card:before{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;background:linear-gradient(180deg,#27e0b7,#ff5960)}.ot-relationship-target{font-family:'Space Grotesk',sans-serif;font-size:22px;font-weight:700;color:#fff}.ot-relationship-arrow{color:#6f7785;font-size:18px;margin:5px 0}.ot-relationship-meta{color:#7f8795;font-size:11px;margin-top:12px}@media(max-width:1050px){.ot-intelligence-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:700px){.ot-intelligence-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.ot-literature-row{flex-direction:column}.ot-literature-score{text-align:left}}

.ot-footer {
    margin-top: 60px;
    padding-top: 22px;
    border-top: 1px solid rgba(255,255,255,.09);
    color: #747c8a;
    font-size: 12px;
}

</style>
""",
    unsafe_allow_html=True,
)


# ============================================================
# HELPERS
# ============================================================

def safe_text(value: Any, default: str = "") -> str:
    """Convert arbitrary JSON values into safe display text."""
    if value is None:
        return default

    if isinstance(value, (dict, list)):
        try:
            return json.dumps(value, ensure_ascii=False)
        except Exception:
            return str(value)

    return str(value)


def escape(value: Any) -> str:
    return html.escape(safe_text(value))


def render_html(content: str) -> None:
    """
    Safe HTML renderer.

    IMPORTANT:
    Do NOT use unsafe_allow_html=True here.
    Streamlit's st.html() is used directly.
    """
    try:
        st.html(content)
    except AttributeError:
        # Compatibility fallback for older Streamlit versions.
        st.markdown(content, unsafe_allow_html=True)


def first_value(data: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return default


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, tuple):
        return list(value)

    if isinstance(value, dict):
        return [value]

    return [value]


def numeric(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def resolve_displayed_score(item: Any, keys: tuple) -> Dict[str, Any]:
    """Map a real backend field to a display state. Missing is not zero."""
    labels = {
        "evidence_score": "Evidence score",
        "average_evidence_score": "Target average evidence score",
        "total_evidence_score": "Total evidence score",
        "max_evidence_score": "Maximum evidence score",
        "maximum_evidence_score": "Maximum evidence score",
        "score": "Evidence score",
    }
    if not isinstance(item, dict):
        return {
            "state": "unavailable",
            "value": None,
            "display": "Evidence score unavailable",
            "field": None,
            "name": "Evidence score",
        }
    for key in keys:
        if key not in item or item[key] in (None, ""):
            continue
        try:
            value = float(item[key])
        except (TypeError, ValueError):
            return {
                "state": "unavailable",
                "value": None,
                "display": "Evidence score unavailable",
                "field": key,
                "name": labels.get(key, "Evidence score"),
            }
        if value == 0:
            return {
                "state": "zero",
                "value": 0.0,
                "display": "0 — No qualifying evidence identified",
                "field": key,
                "name": labels.get(key, "Evidence score"),
            }
        return {
            "state": "available",
            "value": value,
            "display": f"{value:.1f}",
            "field": key,
            "name": labels.get(key, "Evidence score"),
        }
    return {
        "state": "unavailable",
        "value": None,
        "display": "Evidence score unavailable",
        "field": None,
        "name": "Evidence score",
    }


def clean_html_text(value: Any) -> str:
    """
    Handles cases where backend text accidentally contains HTML.
    This prevents raw HTML from being displayed to the user.
    """
    text = safe_text(value)

    if "<" in text and ">" in text:
        text = re.sub(r"<[^>]+>", " ", text)

    text = re.sub(r"\s+", " ", text).strip()

    return text


# ============================================================
# BACKEND API
# ============================================================

def auth_headers() -> Dict[str, str]:
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def account_request(email: str, password: str, create: bool = False) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Sign in, or create an account. The password is sent to the API and never stored here."""
    endpoint = "/auth/register" if create else "/auth/login"
    try:
        response = requests.post(
            f"{BACKEND_URL.rstrip('/')}{endpoint}",
            json={"email": email.strip(), "password": password},
            timeout=30,
        )
        body = response.json()
    except requests.exceptions.RequestException:
        return None, f"Cannot connect to backend at {BACKEND_URL}."
    except ValueError:
        return None, "Backend returned invalid JSON."
    if response.status_code != 200 or not isinstance(body, dict) or not body.get("token"):
        detail = body.get("detail") if isinstance(body, dict) else None
        return None, detail if isinstance(detail, str) else "Sign-in failed."
    return body, None


def render_account() -> None:
    st.markdown("### Account")
    if st.session_state.get("token"):
        st.caption(f"Signed in as {st.session_state.get('email')}")
        data, error = api_get("/billing/entitlements", timeout=30)
        if data and data.get("authenticated"):
            st.caption(f"Plan: {data.get('plan', {}).get('name')} · "
                       f"searches this month: {data.get('usage', {}).get('searches')}")
        elif data:
            st.warning("The session has expired. Sign in again.")
        if st.button("Sign out", use_container_width=True):
            st.session_state.pop("token", None)
            st.session_state.pop("email", None)
            st.rerun()
        return
    with st.expander("Sign in to use your plan"):
        with st.form("account"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password", help="At least 10 characters.")
            create = st.checkbox("Create a new account")
            submitted = st.form_submit_button("Continue", use_container_width=True)
        if submitted:
            account, error = account_request(email, password, create)
            if error:
                st.error(error)
            else:
                st.session_state.token = account["token"]
                st.session_state.email = account["email"]
                st.rerun()


def api_get(
    endpoint: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: int = REQUEST_TIMEOUT,
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:

    url = f"{BACKEND_URL.rstrip('/')}/{endpoint.lstrip('/')}"

    try:
        response = requests.get(
            url,
            params=params or {},
            headers=auth_headers(),
            timeout=timeout,
        )

        if response.status_code != 200:
            return (
                None,
                f"Backend returned HTTP {response.status_code}: "
                f"{response.text[:500]}",
            )

        try:
            data = response.json()
        except Exception:
            return None, "Backend returned invalid JSON."

        if isinstance(data, dict):
            return data, None

        return {"data": data}, None

    except requests.exceptions.ConnectionError:
        return (
            None,
            f"Cannot connect to backend at {BACKEND_URL}. "
            f"Make sure Uvicorn is running.",
        )

    except requests.exceptions.Timeout:
        return (
            None,
            "The backend request timed out. "
            "Try a smaller literature depth.",
        )

    except Exception as exc:
        return None, f"Backend request failed: {exc}"


# ============================================================
# BACKEND DATA NORMALIZATION
# ============================================================

def extract_targets(data: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not data:
        return []

    raw = first_value(
        data,
        "target_ranking",
        "targets",
        "target_rankings",
        "ranked_targets",
        default=[],
    )

    targets = []

    for index, item in enumerate(as_list(raw), start=1):

        if isinstance(item, str):
            targets.append(
                {
                    "rank": index,
                    "target": item,
                    "supporting_papers": 0,
                    "total_evidence_score": 0,
                    "average_evidence_score": 0,
                    "maximum_evidence_score": 0,
                    "paper_ids": [],
                    "evidence_reasons": [],
                }
            )
            continue

        if not isinstance(item, dict):
            continue

        target = first_value(
            item,
            "target",
            "name",
            "gene",
            "molecular_target",
            default="Unknown target",
        )

        papers = first_value(
            item,
            "supporting_papers",
            "papers",
            "paper_count",
            default=0,
        )

        total = first_value(
            item,
            "total_evidence_score",
            "evidence_score",
            "total_score",
            "score",
            default=0,
        )

        average = first_value(
            item,
            "average_evidence_score",
            "average_score",
            "avg_evidence_score",
            default=0,
        )

        maximum = first_value(
            item,
            "max_evidence_score",
            "maximum_evidence_score",
            "max_score",
            default=0,
        )

        paper_ids = first_value(
            item,
            "paper_ids",
            "pmids",
            "pubmed_ids",
            default=[],
        )

        reasons = first_value(
            item,
            "evidence_reasons",
            "evidence",
            "reasons",
            default=[],
        )

        evidence_profile = first_value(
            item,
            "evidence_profile",
            "score_profile",
            default={},
        )

        evidence_gaps = first_value(
            item,
            "evidence_gaps",
            "gaps",
            default=[],
        )

        evidence_strengths = first_value(
            item,
            "evidence_strengths",
            "strengths",
            default=[],
        )

        target_biomarkers = first_value(
            item,
            "biomarkers",
            "biomarker_signals",
            default=[],
        )

        priority = first_value(
            item,
            "research_priority_score",
            "priority_score",
            default=0,
        )

        confidence = first_value(
            item,
            "evidence_confidence",
            "confidence",
            default="Unknown",
        )

        targets.append(
            {
                "rank": first_value(item, "rank", default=index),
                "target": clean_html_text(target),
                "supporting_papers": int(numeric(papers)),
                "total_evidence_score": numeric(total),
                "ranking_score": numeric(first_value(item, "ranking_score", default=0)),
                "average_evidence_score": numeric(average),
                "maximum_evidence_score": numeric(maximum),
                "paper_ids": as_list(paper_ids),
                "evidence_reasons": as_list(reasons),
                "evidence_profile": evidence_profile if isinstance(evidence_profile, dict) else {},
                "evidence_gaps": as_list(evidence_gaps),
                "evidence_strengths": as_list(evidence_strengths),
                "biomarkers": as_list(target_biomarkers),
                "research_priority_score": numeric(priority),
                "evidence_confidence": clean_html_text(confidence) or "Unknown",
            }
        )

    return targets


def extract_recommendations(
    data: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:

    if not data:
        return []

    raw = first_value(
        data,
        "recommendations",
        "therapeutic_recommendations",
        "recommendation",
        "hypotheses",
        "therapeutic_hypotheses",
        default=[],
    )

    recommendations = []

    for index, item in enumerate(as_list(raw), start=1):

        if isinstance(item, str):
            recommendations.append(
                {
                    "rank": index,
                    "target": "Research target",
                    "therapy": clean_html_text(item),
                    "reason": "Evidence-linked therapeutic research candidate.",
                    "evidence_type": "Research evidence",
                    "supporting_papers": 0,
                    "evidence_score": 0,
                    "pubmed_url": "",
                }
            )
            continue

        if not isinstance(item, dict):
            continue

        target = first_value(
            item,
            "target",
            "molecular_target",
            "gene",
            default="Research target",
        )

        therapy = first_value(
            item,
            "therapy",
            "therapeutic_candidate",
            "drug",
            "candidate",
            "treatment",
            "recommendation",
            "name",
            default="Candidate",
        )

        reason = first_value(
            item,
            "reason",
            "recommendation_reason",
            "rationale",
            "evidence_reason",
            "description",
            default="Evidence-linked therapeutic research candidate.",
        )

        evidence_type = first_value(
            item,
            "evidence_type",
            "type",
            "category",
            default="Research evidence",
        )

        supporting_papers = first_value(
            item,
            "supporting_papers",
            "papers",
            "paper_count",
            default=0,
        )

        presented = resolve_displayed_score(
            item,
            ("evidence_score", "average_evidence_score"),
        )

        pubmed_url = first_value(
            item,
            "pubmed_url",
            "url",
            "source_url",
            default="",
        )

        recommendations.append(
            {
                "rank": first_value(item, "rank", default=index),
                "target": clean_html_text(target),
                "therapy": clean_html_text(therapy),
                "reason": clean_html_text(reason),
                "evidence_type": clean_html_text(evidence_type),
                "supporting_papers": int(numeric(supporting_papers)),
                "evidence_score": item.get("evidence_score") if "evidence_score" in item else None,
                "average_evidence_score": item.get("average_evidence_score") if "average_evidence_score" in item else None,
                "score_state": presented["state"],
                "score_display": presented["display"],
                "pubmed_url": clean_html_text(pubmed_url),
            }
        )

    return recommendations


def extract_biomarkers(
    data: Optional[Dict[str, Any]],
) -> List[str]:
    """
    Extract biomarker signals from both top-level API fields and nested
    finding/evidence records.

    The backend may expose biomarkers in:
      - biomarkers
      - biomarker_signals
      - identified_biomarkers
      - biomarker
      - nested findings/evidence/papers

    Duplicates are removed case-insensitively while preserving order.
    """
    if not data or not isinstance(data, dict):
        return []

    result: List[str] = []
    seen = set()

    def add(value: Any) -> None:
        value = clean_html_text(value).strip()
        if not value:
            return

        # Reject numeric/statistical values, not molecular names.
        if re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)%?", value):
            return
        if re.fullmatch(
            r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)\s*(?:x|fold|fold-change)",
            value,
            flags=re.IGNORECASE,
        ):
            return

        # Reject identifiers and generic placeholders.
        if value.casefold() in {
            "biomarker", "biomarkers", "unknown", "unknown biomarker",
            "none", "n/a", "na", "null", "undefined", "mutation",
            "mutations", "alteration", "alterations",
        }:
            return
        if value.isdigit() or re.fullmatch(r"[A-Za-z_-]*\d{6,}", value):
            return
        if value.casefold().startswith(("pmid:", "pmid ")):
            return

        key = value.casefold()
        if key not in seen:
            seen.add(key)
            result.append(value)

    biomarker_keys = {
        "biomarkers",
        "biomarker_signals",
        "identified_biomarkers",
        "biomarker",
        "markers",
        "mutations",
        "alterations",
    }

    def walk(value: Any, inside_biomarker_field: bool = False) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                key_lower = str(key).casefold()
                is_biomarker_field = key_lower in biomarker_keys

                if is_biomarker_field:
                    collect_biomarker_value(child)
                elif isinstance(child, (dict, list)):
                    walk(child, inside_biomarker_field=False)

        elif isinstance(value, list):
            for child in value:
                if inside_biomarker_field:
                    collect_biomarker_value(child)
                elif isinstance(child, (dict, list)):
                    walk(child, inside_biomarker_field=False)

    def collect_biomarker_value(value: Any) -> None:
        if value is None:
            return

        if isinstance(value, dict):
            value = first_value(
                value,
                "name",
                "biomarker",
                "marker",
                "mutation",
                "alteration",
                "variant",
                "signal",
                default="",
            )
            add(value)
            return

        if isinstance(value, (list, tuple, set)):
            for item in value:
                collect_biomarker_value(item)
            return

        if isinstance(value, str):
            # Backend strings can contain comma/semicolon/newline-separated
            # values. Preserve molecular names such as "EGFR L858R".
            for piece in re.split(r"[,;\n|]", value):
                add(piece)
            return

        add(value)

    walk(data)

    return result



def extract_evidence(data: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize paper-level evidence. Scores come only from backend fields."""
    if not data: return []
    raw=first_value(data,"evidence_items","evidence","findings","papers","results",default=[])
    evidence=[]
    for index,item in enumerate(as_list(raw),1):
        if not isinstance(item,dict): continue
        def sl(*keys):
            values=first_value(item,*keys,default=[]); out=[]; seen=set()
            for v in as_list(values):
                text=clean_html_text(v).strip()
                if text and text.casefold() not in seen: seen.add(text.casefold()); out.append(text)
            return out
        targets=sl("targets","target","molecular_target","gene"); biomarkers=sl("biomarkers","biomarker_signals","identified_biomarkers")
        presented = resolve_displayed_score(item, ("evidence_score", "score"))
        breakdown=first_value(item,"evidence_breakdown","score_breakdown",default={}); breakdown=breakdown if isinstance(breakdown,dict) else {}
        score = presented["value"]
        score_available = presented["state"] != "unavailable"
        profile=first_value(item,"evidence_profile",default={}); profile=profile if isinstance(profile,dict) else {}
        evidence.append({"title":clean_html_text(first_value(item,"title","paper_title","research_title",default=f"Evidence item {index}")),"summary":clean_html_text(first_value(item,"summary","abstract","finding","description",default="")),"score":score,"score_available":score_available,"score_state":presented["state"],"score_display":presented["display"],"score_breakdown":breakdown,"pmid":clean_html_text(first_value(item,"pmid","pubmed_id","paper_id",default="")),"url":clean_html_text(first_value(item,"pubmed_url","url","source_url",default="")),"target":clean_html_text(first_value(item,"target",default=(targets[0] if targets else ""))),"biomarker":clean_html_text(first_value(item,"biomarker",default=(biomarkers[0] if biomarkers else ""))),"targets":targets,"biomarkers":biomarkers,"evidence_types":sl("evidence_types","evidence_type","types"),"therapeutic_signals":sl("therapeutic_signals","therapeutic_evidence"),"clinical_signals":sl("clinical_signals","clinical_evidence"),"mechanistic_signals":sl("mechanistic_signals","mechanistic_evidence"),"resistance_signals":sl("resistance_signals","resistance_evidence"),"evidence_profile":profile,"evidence_reasons":sl("evidence_reasons","reasons"),"research_priority_score":numeric(first_value(item,"research_priority_score","priority_score",default=0)),"evidence_confidence":clean_html_text(first_value(item,"evidence_confidence","confidence",default="Unknown")) or "Unknown","raw_finding":item})
    return evidence

def extract_biomarker_records(
    data: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalize the backend's structured biomarker records."""
    if not data or not isinstance(data, dict):
        return []
    raw = first_value(data, "biomarkers", "biomarker_signals", "identified_biomarkers", default=[])
    placeholders = {"biomarker", "biomarkers", "unknown", "unknown biomarker", "none", "n/a", "na",
                    "null", "undefined", "target", "targets", "mutation", "mutations",
                    "alteration", "alterations"}
    records: Dict[str, Dict[str, Any]] = {}
    for item in as_list(raw):
        if not isinstance(item, dict):
            continue
        name = clean_html_text(item.get("biomarker") or item.get("name")).strip()
        if (not name or name.casefold() in placeholders or len(name) > 160
                or re.fullmatch(r"[-+]?[\d.]+\s*(?:%|x|fold)?", name, re.IGNORECASE)):
            continue
        records.setdefault(name.casefold(), {
            "biomarker": name,
            "supporting_papers": int(numeric(item.get("supporting_papers"))),
            "evidence_items": int(numeric(item.get("evidence_items"))),
            "targets": [clean_html_text(t) for t in as_list(item.get("targets")) if t],
            "pmids": [clean_html_text(p) for p in as_list(item.get("pmids")) if p],
        })
    return list(records.values())
# ============================================================
# SIDEBAR / RESEARCH WORKSPACE
# ============================================================

if "query" not in st.session_state:
    st.session_state.query = "lung adenocarcinoma EGFR"

if "analysis" not in st.session_state:
    st.session_state.analysis = None

if "targets" not in st.session_state:
    st.session_state.targets = []

if "recommendations" not in st.session_state:
    st.session_state.recommendations = []

if "biomarkers" not in st.session_state:
    st.session_state.biomarkers = []

if "biomarker_records" not in st.session_state:
    st.session_state.biomarker_records = []

if "evidence" not in st.session_state:
    st.session_state.evidence = []

if "last_error" not in st.session_state:
    st.session_state.last_error = None


with st.sidebar:

    render_html(
        """
<div style="padding:8px 0 20px 0;">
    <div style="display:flex;align-items:center;gap:12px;">
        <div style="
            width:52px;height:52px;border-radius:15px;
            display:flex;align-items:center;justify-content:center;
            background:linear-gradient(135deg,#262b42,#171a29);
            border:1px solid rgba(255,255,255,.10);
            font-size:28px;
        ">🧬</div>
        <div>
            <div style="font-family:'Space Grotesk';font-size:23px;font-weight:700;color:white;">
                OncoTarget
            </div>
            <div style="color:#89919f;font-size:10px;letter-spacing:1.8px;font-weight:700;">
                RESEARCH INTELLIGENCE
            </div>
        </div>
    </div>
</div>
"""
    )

    st.divider()

    render_account()

    st.divider()

    st.markdown("### Research Workspace")

    query = st.text_area(
        "Research question",
        value=st.session_state.query,
        height=100,
        help=(
            "Describe the cancer type, molecular target, "
            "biomarker or research question."
        ),
    )

    depth = st.selectbox(
        "Literature depth",
        options=[3, 5, 10, 15, 20],
        index=1,
    )

    run_button = st.button(
        "🚀 Run Discovery",
        type="primary",
        use_container_width=True,
    )

    st.divider()

    st.markdown("### Discovery Pipeline")

    st.markdown(
        """
**01 · PubMed Literature**

**02 · Evidence Extraction**

**03 · Evidence Scoring**

**04 · Target Ranking**

**05 · Research Hypotheses**
"""
    )

    st.divider()

    st.caption("OncoTarget AI · Research support only")


# ============================================================

def hero() -> None:

    render_html(
        """
<div class="ot-hero">

    <div class="ot-hero-kicker">
        AI BIOMEDICAL RESEARCH INTELLIGENCE
    </div>

    <div class="ot-hero-title">
        Turn literature<br>
        into intelligence.
    </div>

    <div class="ot-hero-sub">
        OncoTarget AI transforms biomedical literature into
        structured evidence, ranked molecular targets,
        biomarker signals and evidence-linked therapeutic
        research hypotheses.
    </div>

    <div class="ot-status">
        <span class="ot-dot"></span>
        Research engine ready
    </div>

</div>
"""
    )


def section_header(title: str, subtitle: str = "") -> None:

    render_html(
        f"""
<div class="ot-section">
    <div class="ot-section-title">{escape(title)}</div>
    <div class="ot-section-sub">{escape(subtitle)}</div>
</div>
"""
    )


def metric_row(
    targets: List[Dict[str, Any]],
    recommendations: List[Dict[str, Any]],
    biomarkers: List[str],
    evidence: List[Dict[str, Any]],
) -> None:
    """
    Render the command-center metrics.

    Supporting papers are counted uniquely when PMIDs are available, so the
    same paper supporting multiple targets is not counted multiple times.
    """
    paper_ids = set()

    for item in evidence:
        pmid = clean_html_text(item.get("pmid", ""))
        if pmid:
            paper_ids.add(pmid)

    if not paper_ids:
        for target in targets:
            for pmid in as_list(target.get("paper_ids", [])):
                pmid_text = clean_html_text(pmid)
                if pmid_text:
                    paper_ids.add(pmid_text)

    total_papers = len(paper_ids)

    if not total_papers:
        total_papers = sum(
            int(t.get("supporting_papers", 0))
            for t in targets
        )

    total_score = sum(
        numeric(t.get("total_evidence_score", 0))
        for t in targets
    )

    top_target = (
        targets[0].get("target", "—")
        if targets
        else "—"
    )

    cols = st.columns(5)

    with cols[0]:
        st.metric(
            "Targets",
            len(targets),
        )

    with cols[1]:
        st.metric(
            "Evidence Items",
            len(evidence),
        )

    with cols[2]:
        st.metric(
            "Supporting Papers",
            total_papers,
        )

    with cols[3]:
        st.metric(
            "Biomarkers",
            len(biomarkers),
        )

    with cols[4]:
        st.metric(
            "Recommendations",
            len(recommendations),
        )

    if top_target != "—":
        st.caption(
            f"Top ranked target: **{top_target}** · "
            f"total evidence: **{total_score:.1f}** across **{total_papers} supporting papers**"
        )

def target_card(target: Dict[str, Any]) -> None:

    rank = target.get("rank", "")
    name = target.get("target", "Unknown target")

    supporting = target.get("supporting_papers", 0)
    total = resolve_displayed_score(target, ("total_evidence_score",))
    average = resolve_displayed_score(target, ("average_evidence_score",))
    maximum = resolve_displayed_score(target, ("maximum_evidence_score", "max_evidence_score"))

    render_html(
        f"""
<div class="ot-card">

    <div style="display:flex;align-items:center;gap:14px;">
        <div class="ot-rank">
            #{escape(rank)}
        </div>

        <div>
            <div class="ot-kicker">MOLECULAR TARGET</div>
            <div class="ot-title">
                {escape(name)}
            </div>
        </div>
    </div>

    <div style="height:16px;"></div>

    <div class="ot-body">

        <span class="ot-pill">
            Supporting papers: {escape(supporting)}
        </span>

        <span class="ot-pill">
            Ranking score: {escape(target.get("ranking_score") or "unavailable")}
        </span>

        <span class="ot-pill">
            Total evidence: {escape(total["display"])}
        </span>

        <span class="ot-pill">
            Average: {escape(average["display"])}
        </span>

        <span class="ot-pill">
            Maximum: {escape(maximum["display"])}
        </span>

    </div>

</div>
"""
    )

    paper_ids = target.get("paper_ids", [])
    reasons = target.get("evidence_reasons", [])

    if paper_ids or reasons:

        with st.expander(
            f"Evidence supporting {name}"
        ):

            if paper_ids:

                st.markdown("**Supporting PubMed IDs**")

                for pmid in paper_ids:

                    pmid_text = clean_html_text(pmid)

                    if pmid_text:
                        st.markdown(
                            f"- `{pmid_text}`"
                        )

            if reasons:

                st.markdown("**Evidence signals**")

                for reason in reasons:

                    reason_text = clean_html_text(reason)

                    if reason_text:
                        st.markdown(
                            f"- {reason_text}"
                        )


def biomarker_panel(
    biomarkers: List[str],
) -> None:
    """
    Display biomarker intelligence as structured molecular signal cards.
    """
    if not biomarkers:
        render_html(
            """
<div class="ot-empty">
    No biomarker signals were returned for this discovery run.
</div>
"""
        )
        return

    # Remove duplicates again at presentation time for safety.
    unique: List[str] = []
    seen = set()

    for marker in biomarkers:
        marker = clean_html_text(marker)
        if not marker:
            continue

        key = marker.casefold()
        if key in seen:
            continue

        seen.add(key)
        unique.append(marker)

    cards = ""

    for index, biomarker in enumerate(unique, start=1):
        cards += f"""
<div style="
    flex:1 1 220px;
    min-width:220px;
    padding:18px;
    border:1px solid rgba(0,220,180,.16);
    border-radius:16px;
    background:linear-gradient(
        145deg,
        rgba(0,220,180,.07),
        rgba(255,255,255,.018)
    );
">
    <div style="
        color:#6fe4cf;
        font-size:10px;
        letter-spacing:1.5px;
        font-weight:800;
        text-transform:uppercase;
        margin-bottom:8px;
    ">
        SIGNAL {index:02d}
    </div>
    <div style="
        color:#ffffff;
        font-family:'Space Grotesk',sans-serif;
        font-size:18px;
        font-weight:700;
        line-height:1.35;
    ">
        {escape(biomarker)}
    </div>
    <div style="
        color:#89919f;
        font-size:11px;
        margin-top:7px;
    ">
        Literature-derived molecular signal
    </div>
</div>
"""

    render_html(
        f"""
<div class="ot-card">

    <div class="ot-kicker">
        BIOMARKER INTELLIGENCE
    </div>

    <div class="ot-title">
        Molecular signals detected
    </div>

    <div class="ot-body">
        Biomarkers, variants and molecular alterations surfaced
        from the analyzed literature. These are research signals,
        not clinical diagnostic determinations.
    </div>

    <div style="
        display:flex;
        flex-wrap:wrap;
        gap:12px;
        margin-top:20px;
    ">
        {cards}
    </div>

</div>
"""
    )

def recommendation_card(
    recommendation: Dict[str, Any],
) -> None:

    rank = recommendation.get("rank", 1)

    target = recommendation.get(
        "target",
        "Research target",
    )

    therapy = recommendation.get(
        "therapy",
        "Candidate",
    )

    reason = recommendation.get(
        "reason",
        "Evidence-linked therapeutic research candidate.",
    )

    evidence_type = recommendation.get(
        "evidence_type",
        "Research evidence",
    )

    papers = recommendation.get(
        "supporting_papers",
        0,
    )

    presented = resolve_displayed_score(
        recommendation,
        ("evidence_score", "average_evidence_score"),
    )
    score_label = presented["display"]
    score_name = presented["name"]
    score_note = ""
    if presented.get("field") == "average_evidence_score":
        score_note = (
            "This is the target average from the literature heuristic, "
            "not a drug-efficacy score."
        )

    pubmed_url = recommendation.get(
        "pubmed_url",
        "",
    )

    # IMPORTANT:
    # We construct the HTML ourselves and render it with st.html().
    # No unsafe_allow_html argument is passed.
    render_html(
        f"""
<div class="ot-recommendation">

    <div class="ot-kicker">
        THERAPEUTIC RESEARCH HYPOTHESIS #{escape(rank)}
    </div>

    <div class="ot-recommendation-title">
        {escape(target)}
        <span class="ot-arrow">→</span>
        {escape(therapy)}
    </div>

    <div class="ot-reason">
        {escape(reason)}
    </div>

    <div>
        <span class="ot-tag">
            {escape(evidence_type)}
        </span>

        <span class="ot-tag">
            {escape(papers)} supporting papers
        </span>

        <span class="ot-tag">
            {escape(score_name)}: {escape(score_label)}
        </span>
    </div>
    <div class="ot-reason">
        {escape(score_note)}
    </div>

</div>
"""
    )

    if pubmed_url:

        if pubmed_url.startswith("http://") or pubmed_url.startswith(
            "https://"
        ):

            st.link_button(
                "Open supporting source",
                pubmed_url,
            )


def evidence_signal_groups(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    groups=[("🧬","Biomarker",item.get("biomarkers",[])),("💊","Therapeutic",item.get("therapeutic_signals",[])),("🏥","Clinical",item.get("clinical_signals",[])),("⚙️","Mechanistic",item.get("mechanistic_signals",[])),("⚠️","Resistance",item.get("resistance_signals",[]))]
    out=[]
    for icon,label,values in groups:
        vals=[]; seen=set()
        for v in as_list(values):
            s=clean_html_text(v).strip()
            if s and s.casefold() not in seen: seen.add(s.casefold()); vals.append(s)
        if vals: out.append({"icon":icon,"label":label,"values":vals[:6]})
    if not out:
        for v in as_list(item.get("evidence_types",[])):
            s=clean_html_text(v).strip()
            if s: out.append({"icon":"•","label":s,"values":[]})
    return out

def evidence_badge_html(item: Dict[str, Any]) -> str:
    groups=evidence_signal_groups(item)
    if not groups: return "<span class='ot-evidence-badge muted'>Evidence profile available</span>"
    return "".join(f"<span class='ot-evidence-badge'><span class='ot-evidence-icon'>{escape(g['icon'])}</span>{escape(g['label'])}</span>" for g in groups)

def evidence_card(item: Dict[str, Any]) -> None:
    title=clean_html_text(item.get("title","Research evidence")); summary=clean_html_text(item.get("summary","")); score=item.get("score"); score_state=item.get("score_state"); score_display=item.get("score_display"); pmid=clean_html_text(item.get("pmid","")); url=clean_html_text(item.get("url","")); target=clean_html_text(item.get("target","")); biomarker=clean_html_text(item.get("biomarker","")); confidence=clean_html_text(item.get("evidence_confidence","Unknown"))
    if score_state == "unavailable" or score is None:
        score_html = '<span class="ot-score-label">Evidence score unavailable</span>'
    elif score_state == "zero":
        score_html = '<span class="ot-score-label">0 — No qualifying evidence identified</span>'
    else:
        score_html = f"{float(score):.1f}<span>/10</span>"
    render_html(f"""<div class="ot-evidence-card"><div class="ot-evidence-top"><div><div class="ot-kicker">LITERATURE EVIDENCE</div><div class="ot-evidence-title">{escape(title)}</div></div><div class="ot-evidence-score">{score_html}</div></div><div class="ot-evidence-badges">{evidence_badge_html(item)}</div><div class="ot-evidence-meta">{('<strong>Target:</strong> '+escape(target)) if target else ''}{(' · <strong>Biomarker:</strong> '+escape(biomarker)) if biomarker else ''}{(' · <strong>PMID:</strong> '+escape(pmid)) if pmid else ''}{(' · <strong>Confidence:</strong> '+escape(confidence)) if confidence and confidence.casefold()!='unknown' else ''}</div></div>""")
    with st.expander("Inspect evidence",expanded=False):
        if summary: st.write(summary)
        groups=evidence_signal_groups(item)
        if groups:
            st.markdown("**Evidence profile**")
            for g in groups: st.markdown(f"**{g['icon']} {escape(g['label'])}:** {escape(' · '.join(g['values']) if g['values'] else 'Detected')}",unsafe_allow_html=True)
        profile=item.get("evidence_profile",{})
        if isinstance(profile,dict) and profile:
            cols=st.columns(min(3,len(profile)))
            for col,(key,value) in zip(cols,list(profile.items())[:3]):
                with col: st.metric(str(key).replace("_"," ").title(),f"{numeric(value):.1f}")
        if url.startswith(("http://","https://")): st.link_button("Open PubMed source",url)

def evidence_explorer(
    targets: List[Dict[str, Any]],
    evidence: List[Dict[str, Any]],
    biomarker_records: List[Dict[str, Any]],
) -> None:
    """
    Interactive target/evidence drill-down.

    Important:
    Biomarkers are shown for a selected target only when the
    relationship is explicitly supported by the evidence data.

    This prevents cross-target contamination such as:

        HER2 -> PIK3CA mutation

    when PIK3CA is mentioned in a paper but is not explicitly
    associated with HER2.
    """

    if not targets and not evidence:
        return

    # --------------------------------------------------------
    # SECTION HEADER
    # --------------------------------------------------------

    section_header(
        "🔎 Evidence Intelligence",
        "Trace a research target from evidence score → biomarker → literature source.",
    )

    # --------------------------------------------------------
    # TARGET SELECTOR
    # --------------------------------------------------------

    target_names = [
        clean_html_text(
            target.get("target", "")
        )
        for target in targets
        if clean_html_text(
            target.get("target", "")
        )
    ]

    selected_target = st.selectbox(
        "Explore target",
        ["All targets"] + target_names,
        key="evidence_explorer_target",
    )

    # --------------------------------------------------------
    # FIND SELECTED TARGET OBJECT
    # --------------------------------------------------------

    selected = None

    if selected_target != "All targets":

        for target in targets:

            target_name = clean_html_text(
                target.get("target", "")
            )

            if (
                target_name.casefold()
                == selected_target.casefold()
            ):
                selected = target
                break

    # --------------------------------------------------------
    # TARGET INTELLIGENCE
    # --------------------------------------------------------

    if selected is not None:

        profile = selected.get(
            "evidence_profile",
            {},
        )

        gaps = selected.get(
            "evidence_gaps",
            [],
        )

        strengths = selected.get(
            "evidence_strengths",
            [],
        )

        confidence = selected.get(
            "evidence_confidence",
            "Unknown",
        )

        priority = numeric(
            selected.get(
                "research_priority_score",
                0,
            )
        )

        # ----------------------------------------------------
        # TARGET HEADER CARD
        # ----------------------------------------------------

        render_html(
            f"""
<div class="ot-explorer">

    <div style="
        display:flex;
        justify-content:space-between;
        align-items:center;
        gap:15px;
        flex-wrap:wrap;
    ">

        <div>

            <div class="ot-kicker">
                TARGET INTELLIGENCE
            </div>

            <div
                class="ot-title"
                style="margin-bottom:4px;"
            >
                {escape(selected_target)}
            </div>

            <div class="ot-body">
                Research-level evidence profile generated
                from the current literature run.
            </div>

        </div>

        <div class="ot-confidence">
            {escape(str(confidence))} confidence
        </div>

    </div>

    <div class="ot-explorer-grid">

        <div class="ot-explorer-stat">

            <div class="ot-explorer-value">
                {priority:.0f}
            </div>

            <div class="ot-explorer-label">
                Research priority
            </div>

        </div>

        <div class="ot-explorer-stat">

            <div class="ot-explorer-value">
                {int(
                    numeric(
                        selected.get(
                            "supporting_papers",
                            0,
                        )
                    )
                )}
            </div>

            <div class="ot-explorer-label">
                Supporting papers
            </div>

        </div>

        <div class="ot-explorer-stat">

            <div class="ot-explorer-value">
                {escape(resolve_displayed_score(selected, ("total_evidence_score",))["display"])}
            </div>

            <div class="ot-explorer-label">
                Cumulative evidence
            </div>

        </div>

    </div>

</div>
"""
        )

        # ----------------------------------------------------
        # EVIDENCE PROFILE / STRENGTHS / GAPS
        # ----------------------------------------------------

        left, middle, right = st.columns(3)

        # ----------------------------------------------------
        # EVIDENCE PROFILE
        # ----------------------------------------------------

        with left:

            st.markdown(
                "**Evidence profile**"
            )

            if profile:

                for key, value in profile.items():

                    label = (
                        str(key)
                        .replace(
                            "_",
                            " ",
                        )
                        .title()
                    )

                    st.progress(
                        min(
                            max(
                                numeric(value)
                                / 10.0,
                                0.0,
                            ),
                            1.0,
                        ),
                        text=(
                            f"{label}: "
                            f"{numeric(value):.1f}"
                        ),
                    )

            else:

                st.caption(
                    "No detailed profile returned."
                )

        # ----------------------------------------------------
        # EVIDENCE STRENGTHS
        # ----------------------------------------------------

        with middle:

            st.markdown(
                "**Evidence strengths**"
            )

            if strengths:

                for item in strengths[:8]:

                    if isinstance(
                        item,
                        dict,
                    ):

                        text = item.get(
                            "strength",
                            "",
                        )

                        freq = item.get(
                            "frequency",
                            "",
                        )

                        st.markdown(
                            f"""
<div class='ot-strength'>
✓ {escape(str(text))}
{
    f" · {escape(str(freq))}×"
    if freq != ""
    else ""
}
</div>
""",
                            unsafe_allow_html=True,
                        )

                    else:

                        st.markdown(
                            f"""
<div class='ot-strength'>
✓ {escape(str(item))}
</div>
""",
                            unsafe_allow_html=True,
                        )

            else:

                st.caption(
                    "No explicit strength signals returned."
                )

        # ----------------------------------------------------
        # EVIDENCE GAPS
        # ----------------------------------------------------

        with right:

            st.markdown(
                "**Evidence gaps**"
            )

            if gaps:

                for item in gaps[:8]:

                    if isinstance(
                        item,
                        dict,
                    ):

                        text = item.get(
                            "gap",
                            "",
                        )

                        freq = item.get(
                            "frequency",
                            "",
                        )

                        st.markdown(
                            f"""
<div class='ot-gap'>
⚠ {escape(str(text))}
{
    f" · {escape(str(freq))}×"
    if freq != ""
    else ""
}
</div>
""",
                            unsafe_allow_html=True,
                        )

                    else:

                        st.markdown(
                            f"""
<div class='ot-gap'>
⚠ {escape(str(item))}
</div>
""",
                            unsafe_allow_html=True,
                        )

            else:

                st.caption(
                    "No explicit evidence gaps returned."
                )

        # ----------------------------------------------------
        # TARGET-SPECIFIC BIOMARKER FILTERING
        # ----------------------------------------------------
        #
        # IMPORTANT:
        #
        # We do NOT simply use:
        #
        #     selected.get("biomarkers", [])
        #
        # because the target-level aggregation may contain
        # biomarkers mentioned elsewhere in the literature.
        #
        # Example of an incorrect association:
        #
        #     HER2 -> PIK3CA mutation
        #
        # A paper can mention both HER2 and PIK3CA without
        # establishing that PIK3CA mutation is a biomarker
        # specifically for HER2.
        #
        # We therefore require an explicit target relationship.
        # --------------------------------------------------------

        target_markers = []

        selected_target_lower = (
            selected_target
            .casefold()
            .strip()
        )

        # ----------------------------------------------------
        # PASS 1:
        # Inspect evidence-level target/biomarker relationships.
        # ----------------------------------------------------

        for evidence_item in evidence:

            item_targets = [
                clean_html_text(x).strip()
                for x in as_list(
                    evidence_item.get(
                        "targets",
                        [],
                    )
                )
                if clean_html_text(x).strip()
            ]

            item_biomarkers = as_list(
                evidence_item.get(
                    "biomarkers",
                    [],
                )
            )

            # The evidence item must explicitly identify the
            # selected target.
            target_is_explicit = any(
                selected_target_lower
                == target.casefold()
                for target in item_targets
            )

            if not target_is_explicit:
                continue

            # ------------------------------------------------
            # Inspect biomarkers belonging to this evidence item
            # ------------------------------------------------

            for marker in item_biomarkers:

                if isinstance(
                    marker,
                    dict,
                ):

                    marker_name = clean_html_text(
                        marker.get(
                            "biomarker",
                            marker.get(
                                "name",
                                "",
                            ),
                        )
                    )

                else:

                    marker_name = clean_html_text(
                        marker
                    )

                if not marker_name:
                    continue

                marker_lower = (
                    marker_name
                    .casefold()
                    .strip()
                )

                # ------------------------------------------------
                # Strong target-qualified biomarker relationship
                #
                # Examples:
                #
                # EGFR
                # EGFR L858R
                # EGFR exon 19 deletion
                #
                # KRAS
                # KRAS G12C
                # ------------------------------------------------

                if (
                    marker_lower
                    == selected_target_lower
                    or marker_lower.startswith(
                        selected_target_lower
                        + " "
                    )
                ):

                    already_exists = any(
                        str(existing)
                        .casefold()
                        .strip()
                        == marker_lower
                        for existing
                        in target_markers
                    )

                    if not already_exists:

                        target_markers.append(
                            marker_name
                        )

        # ----------------------------------------------------
        # PASS 2:
        # Fallback to the target-level biomarker aggregation,
        # but ONLY when the biomarker name itself is explicitly
        # qualified by the selected target.
        # ----------------------------------------------------

        if not target_markers:

            aggregated_markers = as_list(
                selected.get(
                    "biomarkers",
                    [],
                )
            )

            for marker in aggregated_markers:

                if isinstance(
                    marker,
                    dict,
                ):

                    marker_name = clean_html_text(
                        marker.get(
                            "biomarker",
                            marker.get(
                                "name",
                                "",
                            ),
                        )
                    )

                else:

                    marker_name = clean_html_text(
                        marker
                    )

                if not marker_name:
                    continue

                marker_lower = (
                    marker_name
                    .casefold()
                    .strip()
                )

                # Only allow target-qualified biomarkers.
                if (
                    marker_lower
                    == selected_target_lower
                    or marker_lower.startswith(
                        selected_target_lower
                        + " "
                    )
                ):

                    already_exists = any(
                        str(existing)
                        .casefold()
                        .strip()
                        == marker_lower
                        for existing
                        in target_markers
                    )

                    if not already_exists:

                        target_markers.append(
                            marker_name
                        )

        # ----------------------------------------------------
        # DISPLAY TARGET-ASSOCIATED BIOMARKERS
        # ----------------------------------------------------

        if target_markers:

            st.markdown(
                "**Target-associated biomarker signals**"
            )

            for marker in target_markers:

                marker_text = clean_html_text(
                    marker
                )

                if marker_text:

                    st.markdown(
                        f"`{escape(marker_text)}`"
                    )

        else:

            st.caption(
                "No biomarker signal was explicitly "
                "linked to this target in the analyzed evidence."
            )

    # --------------------------------------------------------
    # EVIDENCE RECORDS
    # --------------------------------------------------------

    filtered = evidence

    if selected_target != "All targets":

        filtered = []

        for item in evidence:

            item_targets = [
                clean_html_text(x)
                for x in as_list(
                    item.get(
                        "targets",
                        [],
                    )
                )
            ]

            # Evidence without explicit target metadata is not
            # automatically treated as target-specific.
            #
            # We keep it visible for research transparency,
            # but do not use it for biomarker association above.
            if not item_targets:

                filtered.append(item)

            elif any(
                selected_target.casefold()
                == x.casefold()
                for x in item_targets
            ):

                filtered.append(item)

    # --------------------------------------------------------
    # DISPLAY SUPPORTING LITERATURE
    # --------------------------------------------------------

    if filtered:

        st.markdown(
            "**Supporting literature**"
        )

        for item in filtered:

            title = clean_html_text(
                item.get(
                    "title",
                    "Research evidence",
                )
            )

            summary = clean_html_text(
                item.get(
                    "summary",
                    "",
                )
            )

            pmid = clean_html_text(
                item.get(
                    "pmid",
                    "",
                )
            )

            presented = resolve_displayed_score(item, ("score", "evidence_score"))

            url = clean_html_text(
                item.get(
                    "url",
                    "",
                )
            )

            # ------------------------------------------------
            # PAPER CARD
            # ------------------------------------------------

            render_html(
                f"""
<div class="ot-paper">

    <div class="ot-paper-title">
        {escape(title)}
    </div>

    <div class="ot-paper-meta">

        Evidence score:
        <strong>
            {escape(presented["display"])}
        </strong>

        {
            " · PMID: "
            + escape(pmid)
            if pmid
            else ""
        }

    </div>

</div>
"""
            )

            # ------------------------------------------------
            # PAPER SUMMARY
            # ------------------------------------------------

            if summary:

                with st.expander(
                    "Read evidence summary",
                    expanded=False,
                ):

                    st.write(
                        summary
                    )

                    # ----------------------------------------
                    # Biomarkers mentioned by this paper
                    # ----------------------------------------

                    item_biomarkers = as_list(
                        item.get(
                            "biomarkers",
                            [],
                        )
                    )

                    if item_biomarkers:

                        valid_item_biomarkers = []

                        for marker in item_biomarkers:

                            if isinstance(
                                marker,
                                dict,
                            ):

                                marker_name = clean_html_text(
                                    marker.get(
                                        "biomarker",
                                        marker.get(
                                            "name",
                                            "",
                                        ),
                                    )
                                )

                            else:

                                marker_name = clean_html_text(
                                    marker
                                )

                            if marker_name:

                                valid_item_biomarkers.append(
                                    marker_name
                                )

                        if valid_item_biomarkers:

                            st.markdown(
                                "**Biomarkers:** "
                                + " · ".join(
                                    f"`{escape(x)}`"
                                    for x in valid_item_biomarkers
                                )
                            )

                    # ----------------------------------------
                    # PubMed source
                    # ----------------------------------------

                    if (
                        url.startswith(
                            "http://"
                        )
                        or url.startswith(
                            "https://"
                        )
                    ):

                        st.link_button(
                            "Open PubMed",
                            url,
                        )

    else:

        render_html(
            """
<div class='ot-empty'>
    No evidence records match this target.
</div>
"""
        )

    # --------------------------------------------------------
    # TARGET × BIOMARKER MAP
    # --------------------------------------------------------

    if biomarker_records:

        st.markdown(
            "### 🔗 Target × Biomarker Map"
        )

        st.caption(
            "Only explicit or safely inferred target associations are shown."
        )

        relationship_map = {}

        unassigned = []

        for record in biomarker_records:

            marker = clean_html_text(
                record.get(
                    "biomarker",
                    "",
                )
            )

            record_targets = [
                clean_html_text(x)
                for x in as_list(
                    record.get(
                        "targets",
                        [],
                    )
                )
                if clean_html_text(x)
            ]

            if record_targets:

                for target_name in record_targets:

                    relationship_map.setdefault(
                        target_name,
                        [],
                    ).append(
                        record
                    )

            elif marker:

                unassigned.append(
                    record
                )

        # ----------------------------------------------------
        # Filter relationship map when a target is selected
        # ----------------------------------------------------

        if selected_target != "All targets":

            relationship_map = {
                key: value
                for key, value
                in relationship_map.items()
                if (
                    key.casefold()
                    == selected_target.casefold()
                )
            }

        # ----------------------------------------------------
        # Render relationships
        # ----------------------------------------------------

        for target_name, records in relationship_map.items():

            names = []

            pmids = set()

            for record in records:

                biomarker_name = clean_html_text(
                    record.get(
                        "biomarker",
                        "",
                    )
                )

                if (
                    biomarker_name
                    and biomarker_name.casefold()
                    not in {
                        x.casefold()
                        for x in names
                    }
                ):

                    names.append(
                        biomarker_name
                    )

                for pmid_value in as_list(
                    record.get(
                        "pmids",
                        [],
                    )
                ):

                    pmid_value = clean_html_text(
                        pmid_value
                    )

                    if pmid_value:

                        pmids.add(
                            pmid_value
                        )

            if names:

                chips = "".join(
                    f"""
<span class="ot-molecule-chip">
    {escape(name)}
</span>
"""
                    for name in names
                )

                render_html(
                    f"""
<div class="ot-relationship-card">

    <div class="ot-relationship-target">
        {escape(target_name)}
    </div>

    <div class="ot-relationship-arrow">
        ↓
    </div>

    <div class="ot-chip-row">
        {chips}
    </div>

    <div class="ot-relationship-meta">
        {len(names)} biomarker signal(s)
        ·
        {len(pmids)} linked paper(s)
    </div>

</div>
"""
                )

        # ----------------------------------------------------
        # UNASSIGNED BIOMARKERS
        # ----------------------------------------------------
        #
        # Never guess their target relationship.
        # ----------------------------------------------------

        if (
            unassigned
            and selected_target == "All targets"
        ):

            names = []

            for record in unassigned:

                biomarker_name = clean_html_text(
                    record.get(
                        "biomarker",
                        "",
                    )
                )

                if (
                    biomarker_name
                    and biomarker_name.casefold()
                    not in {
                        x.casefold()
                        for x in names
                    }
                ):

                    names.append(
                        biomarker_name
                    )

            if names:

                st.caption(
                    "Unassigned signals are kept separate "
                    "rather than guessing a target relationship."
                )

                chips = "".join(
                    f"""
<span class="ot-molecule-chip muted">
    ? {escape(name)}
</span>
"""
                    for name in names
                )

                render_html(
                    f"""
<div class="ot-chip-row">
    {chips}
</div>
"""
                )

    # --------------------------------------------------------
    # BIOMARKER EVIDENCE INDEX
    # --------------------------------------------------------

    if biomarker_records:

        st.markdown(
            "### Biomarker evidence index"
        )

        rows = []

        for record in biomarker_records:

            rows.append(
                {
                    "Biomarker": record.get(
                        "biomarker",
                        "",
                    ),

                    "Target(s)": (
                        ", ".join(
                            record.get(
                                "targets",
                                [],
                            )
                        )
                        or "Unassigned"
                    ),

                    "Papers": int(
                        numeric(
                            record.get(
                                "supporting_papers",
                                0,
                            )
                        )
                    ),

                    "Evidence": int(
                        numeric(
                            record.get(
                                "evidence_items",
                                0,
                            )
                        )
                    ),
                }
            )

        st.dataframe(
            rows,
            use_container_width=True,
            hide_index=True,
        )


# ============================================================
# APPLICATION RENDER / EXECUTION
# ============================================================

# Render the main page on every Streamlit rerun.
hero()

# ------------------------------------------------------------
# RUN DISCOVERY
# ------------------------------------------------------------

if run_button:
    clean_query = query.strip()

    if not clean_query:
        st.error("Please enter a research question.")
    else:
        st.session_state.query = clean_query
        st.session_state.last_error = None

        # Clear stale results before a new run so the dashboard never mixes
        # two different research questions.
        st.session_state.analysis = None
        st.session_state.targets = []
        st.session_state.recommendations = []
        st.session_state.biomarkers = []
        st.session_state.biomarker_records = []
        st.session_state.evidence = []

        with st.status(
            "Running OncoTarget discovery pipeline...",
            expanded=True,
        ) as status:
            st.write("🔎 Searching biomedical literature...")

            data, error = api_get(
                "/research/intelligence",
                {"query": clean_query, "max_results": depth},
                timeout=180,
            )

            # Current backend compatibility path.
            if error:
                st.write("↩️ Running compatibility analysis endpoint...")
                data, error = api_get(
                    "/research/analyze",
                    {"query": clean_query, "max_results": depth},
                    timeout=180,
                )

            if error or not data:
                status.update(
                    label="Discovery failed",
                    state="error",
                )
                st.session_state.last_error = error or "Backend returned no data."
            else:
                st.write("🧬 Structuring targets, biomarkers and evidence...")

                st.session_state.analysis = data
                st.session_state.targets = extract_targets(data)
                st.session_state.recommendations = extract_recommendations(data)
                st.session_state.biomarkers = extract_biomarkers(data)
                st.session_state.biomarker_records = extract_biomarker_records(data)
                st.session_state.evidence = extract_evidence(data)

                status.update(
                    label=(
                        f"Discovery complete · "
                        f"{len(st.session_state.targets)} targets · "
                        f"{len(st.session_state.biomarkers)} biomarkers · "
                        f"{len(st.session_state.evidence)} evidence items"
                    ),
                    state="complete",
                )

# ------------------------------------------------------------
# RESULTS
# ------------------------------------------------------------

if st.session_state.last_error:
    render_html(
        f"""
        <div class="ot-empty" style="border-color:rgba(255,76,80,.30);">
            <div class="ot-kicker" style="color:#ff777d;">BACKEND STATUS</div>
            <div class="ot-title">Discovery could not be completed.</div>
            <div class="ot-body">{escape(st.session_state.last_error)}</div>
        </div>
        """
    )

analysis = st.session_state.analysis
current_targets = st.session_state.targets
current_recommendations = st.session_state.recommendations
current_biomarkers = st.session_state.biomarkers
current_biomarker_records = st.session_state.biomarker_records
current_evidence = st.session_state.evidence

if analysis or current_targets or current_evidence or current_recommendations:
    section_header(
        "Research Command Center",
        f"Live literature intelligence for: {st.session_state.query}",
    )

    metric_row(
        current_targets,
        current_recommendations,
        current_biomarkers,
        current_evidence,
    )

    # --------------------------------------------------------
    # TARGET LANDSCAPE
    # --------------------------------------------------------
    section_header(
        "Target Landscape",
        "Ranked molecular targets with transparent literature support.",
    )

    if current_targets:
        for target in current_targets:
            target_card(target)
    else:
        render_html(
            "<div class='ot-empty'>No ranked molecular targets were returned for this query.</div>"
        )

    # --------------------------------------------------------
    # BIOMARKER INTELLIGENCE
    # --------------------------------------------------------
    section_header(
        "Biomarker Intelligence",
        "Molecular variants and alteration signals surfaced from the analyzed literature.",
    )
    biomarker_panel(current_biomarkers)

    # --------------------------------------------------------
    # THERAPEUTIC RESEARCH HYPOTHESES
    # --------------------------------------------------------
    section_header(
        "Therapeutic Research Hypotheses",
        "Evidence-linked research hypotheses generated from the current target landscape.",
    )

    therapeutic_hypotheses = current_recommendations
    if therapeutic_hypotheses:
        for recommendation in therapeutic_hypotheses:
            recommendation_card(recommendation)
    else:
        render_html(
            "<div class='ot-empty'>No explicit therapeutic candidate was detected in the analyzed literature. The system will not infer one.</div>"
        )

    # --------------------------------------------------------
    # EVIDENCE EXPLORER
    # --------------------------------------------------------
    evidence_explorer(
        current_targets,
        current_evidence,
        current_biomarker_records,
    )

    # --------------------------------------------------------
    # RAW DATA / DEBUG VIEW
    # --------------------------------------------------------
    if analysis:
        st.divider()
        with st.expander("Developer view · raw API response"):
            st.json(analysis)

else:
    # Initial landing state before the first discovery run.
    render_html(
        """
        <div class="ot-empty">
            <div class="ot-kicker">READY FOR DISCOVERY</div>
            <div class="ot-title">Start with a biomedical question.</div>
            <div class="ot-body">
                Enter a cancer type, molecular target, biomarker or research
                question in the workspace on the left, then run Discovery.
                OncoTarget will search the literature and structure the result
                into targets, biomarkers, evidence and research hypotheses.
            </div>
        </div>
        """
    )

# ------------------------------------------------------------
# FOOTER
# ------------------------------------------------------------

st.markdown(
    """
    <div style="
        margin-top:48px;
        padding-top:18px;
        border-top:1px solid rgba(255,255,255,.08);
        color:#68717f;
        font-size:11px;
        line-height:1.7;
    ">
        <strong style="color:#8b94a3;">OncoTarget AI</strong>
        · Literature-to-intelligence research platform
        · Research support only · Not a clinical decision system
    </div>
    """,
    unsafe_allow_html=True,
)

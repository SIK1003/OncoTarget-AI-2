"""One check per row of the 15-defect table. Copy into tests/ and run: pytest tests/test_table_rows.py"""
import ast, base64, hashlib, hmac, json, os, re, sqlite3, time
from pathlib import Path
from typing import Any, Dict, List, Optional
import pytest
from fastapi.testclient import TestClient
from backend import citations, extractor, pathways, pubmed, query_parse, recommender, reports, scoring, security

ROOT = Path(security.__file__).resolve().parents[1]

@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    for name in ("ONCOTARGET_ENV", "ONCOTARGET_TOKEN_SECRET", "DATABASE_URL", "POSTGRES_URL", "VERCEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec")

def app_client():
    from backend.main import app
    return TestClient(app)

def test_row01_ordinary_words():
    for s in ("The primary endpoint was met.", "DNA was isolated with a commercial kit.", "Treated with tert-butyl alcohol."):
        assert extractor.extract_targets("", s) == []
    assert "MET" not in recommender._find_targets({"abstract": "The endpoint was met.", "targets": []})
    assert {"MET", "KIT", "TERT"} <= set(extractor.extract_targets("", "MET, KIT and TERT were altered."))

def test_row02_her2_long_name():
    for name in ("human epidermal growth factor receptor 2", "human epidermal growth factor receptor-2"):
        assert extractor.extract_targets("", f"Overexpression of {name} was seen.") == ["HER2"]
    assert extractor.extract_targets("", "The epidermal growth factor receptor was mutated.") == ["EGFR"]

def test_row03_default_secret():
    body = json.dumps({"sub": "attacker", "exp": int(time.time()) + 60}, separators=(",", ":"), sort_keys=True).encode()
    for secret in (b"dev-only-change-me", b"replace-with-a-long-random-string"):
        forged = base64.urlsafe_b64encode(body).decode() + "." + hmac.new(secret, body, hashlib.sha256).hexdigest()
        assert security.read_token(forged) is None
    yaml = (ROOT / "render.yaml").read_text()
    assert "ONCOTARGET_TOKEN_SECRET" in yaml and "ONCOTARGET_ENV" in yaml

def test_row04_negation():
    for s in ("Osimertinib does not inhibit KRAS.", "Osimertinib did not target KRAS."):
        assert extractor.extract_drug_target_relationships("", s, ["osimertinib"], ["KRAS"]) == []
        assert recommender._extract_relationships({"abstract": s, "targets": ["KRAS"]}) == []
    assert extractor.extract_drug_target_relationships("", "Osimertinib is an inhibitor targeting EGFR.", ["osimertinib"], ["EGFR"])

def test_row05_adc():
    s = "Trastuzumab deruxtecan targets HER2."
    assert extractor.extract_therapeutic_candidates("", s) == ["trastuzumab deruxtecan"]
    rows = extractor.extract_drug_target_relationships("", s, ["trastuzumab", "trastuzumab deruxtecan"], ["HER2"])
    assert [(r["therapy"], r["target"]) for r in rows] == [("trastuzumab deruxtecan", "HER2")]

XML = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
<ArticleTitle>T</ArticleTitle></Article></MedlineCitation><PubmedData>
<ArticleIdList><ArticleId IdType="pubmed">1</ArticleId></ArticleIdList>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1000/cited</ArticleId></ArticleIdList>
</Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""

def test_row06_cited_doi(monkeypatch):
    reply = type("R", (), {"content": XML, "raise_for_status": lambda self: None})()
    if hasattr(pubmed, "_get_with_retry"):
        monkeypatch.setattr(pubmed, "_get_with_retry", lambda *a, **k: reply)
    session = type("S", (), {"get": lambda *a, **k: reply})()
    assert pubmed._fetch_pubmed_articles(session, ["1"])[0]["doi"] is None

def design(**f):
    return scoring.classify_study_design(f)["study_design"]

def test_row07_study_design():
    for t in ("A non-randomized trial", "A nonrandomised trial", "A non randomized trial"):
        assert design(title=t) != "Randomized controlled trial"
    assert design(title="EGFR in tumours", abstract="We followed a protocol for DNA extraction.") != "Study protocol"
    assert design(title="A randomised phase III trial") == "Randomized controlled trial"
    assert design(title="Study protocol for a randomized trial") == "Study protocol"

def stripe(client, event):
    payload = json.dumps(event).encode(); stamp = str(int(time.time()))
    sig = hmac.new(b"whsec", stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    return client.post("/billing/webhook/stripe", content=payload, headers={"stripe-signature": f"t={stamp},v1={sig}"})

def test_row08_billing(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    client = app_client()
    body = client.post("/auth/register", json={"email": "r8@lab.org", "password": "long-password-1"}).json()
    user, auth = body["user_id"], {"Authorization": "Bearer " + body["token"]}
    plan = lambda: client.get("/billing/entitlements", headers=auth).json()["plan"]["id"]
    obj = {"id": "cs_1", "metadata": {"user_id": user, "plan": "pro"}, "payment_status": "unpaid"}
    stripe(client, {"id": "e1", "type": "checkout.session.completed", "data": {"object": obj}})
    assert plan() == "free", "unpaid checkout activated"
    stripe(client, {"id": "e2", "type": "checkout.session.completed", "data": {"object": {**obj, "payment_status": "paid"}}})
    assert plan() == "pro"
    stripe(client, {"id": "e3", "type": "customer.subscription.deleted", "data": {"object": {"metadata": {"user_id": user}}}})
    assert plan() == "free", "cancelled subscriber stayed paid"

def test_row09_reactome_groups(monkeypatch):
    getattr(pathways, "_CACHE", {}).clear()
    grouped = {"results": [{"typeName": "Pathway", "entries": [{"stId": "R-HSA-1", "name": '<span class="highlighting" >EGFR</span> signaling'}]}]}
    monkeypatch.setattr(pathways, "_get", lambda url, params=None: grouped if "search" in url else [])
    out = pathways.resolve_pathways("EGFR")
    assert out["status"] == "ok" and out["pathways"][0]["name"] == "EGFR signaling"

def test_row10_streamlit_biomarkers():
    functions = {n.name: n for n in ast.parse((ROOT / "frote" / "app.py").read_text(encoding="utf-8-sig")).body if isinstance(n, ast.FunctionDef)}
    wanted, queue = {}, ["extract_biomarker_records"]
    while queue:
        name = queue.pop()
        if name in functions and name not in wanted:
            wanted[name] = functions[name]
            queue += [n.id for n in ast.walk(functions[name]) if isinstance(n, ast.Name)]
    scope = {"re": re, "json": json, "html": __import__("html"), "Any": Any, "Dict": Dict, "List": List, "Optional": Optional}
    exec(compile(ast.Module(body=list(wanted.values()), type_ignores=[]), "app", "exec"), scope)
    rows = scope["extract_biomarker_records"]({"biomarkers": [{"biomarker": "EGFR L858R", "targets": ["EGFR"], "supporting_papers": 2}]})
    assert rows and rows[0]["biomarker"] == "EGFR L858R"

def test_row11_login_and_signature(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TOKEN_SECRET", "x" * 40)
    security.register_user("a@b.co", "long-password-1")
    seen = []
    for email in ("a@b.co", "nobody@b.co"):
        with pytest.raises(security.HTTPException) as err:
            security.authenticate(email, "wrong-password-1")
        seen.append((err.value.status_code, err.value.detail))
    assert seen[0] == seen[1] and seen[0][0] == 401
    token = security.issue_token("u1", "a@b.co").split(".")[0] + ".é"
    assert security.read_token(token) is None
    assert security.verify_razorpay_signature(b"{}", "é", "s") is False

def test_row12_connections_and_size():
    with security.connect() as conn:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    user = security.register_user("big@b.co", "long-password-1")["user_id"]
    with pytest.raises(security.HTTPException) as err:
        security.save_project(user, "n", "q", {"blob": "x" * 1_600_000})
    assert err.value.status_code == 413

def test_row13_errors(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret-internal-detail")
    import backend.main as main
    for name in ("_get_with_retry",):
        if hasattr(pubmed, name):
            monkeypatch.setattr(pubmed, name, boom)
    for name in ("search_pubmed",):
        if hasattr(main, name):
            monkeypatch.setattr(main, name, boom)
    from backend import platform_api
    if hasattr(platform_api, "search_pubmed"):
        monkeypatch.setattr(platform_api, "search_pubmed", boom)
    client = TestClient(main.app)
    for path in ("/research/intelligence", "/search", "/analyze"):
        assert "secret-internal-detail" not in client.get(path, params={"query": "EGFR"}).text, path
    assert "OncoTarget" in reports.render_report_text({"query": "q", "analysis": "oops"})

def test_row14_doi_cancer_pdf():
    out = citations.validate_citation({"pmid": "1", "doi": "10.1000/forged"}, [{"pmid": "1", "title": "t", "doi": "10.1000/real"}])
    assert "does not match" in out["reason"] and out["doi"] == "10.1000/real"
    assert query_parse.parse_research_question("EGFR in non-small-cell lung cancer")["cancer_terms_in_question"] == ["non-small-cell lung cancer"]
    assert b"a \x97 b" in reports.render_report_pdf({"query": "a \u2014 b"})

def test_row15_root_entry_point():
    import importlib.util
    spec = importlib.util.spec_from_file_location("root_main", ROOT / "main.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    from backend.main import app
    assert module.app is app
    assert len([l for l in (ROOT / "main.py").read_text().splitlines() if l.startswith(("from", "import"))]) == 1

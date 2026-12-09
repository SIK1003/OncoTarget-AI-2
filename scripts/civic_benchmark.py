"""Measure extraction recall against CIViC's expert-curated, PubMed-backed evidence.

    python scripts/civic_benchmark.py --limit 300 --out benchmark/civic.jsonl

Needs internet access. CIViC curators chose which gene, variant and therapy each
paper supports, so these labels are independent of this project. Only recall is
meaningful: CIViC does not list every gene or drug an abstract mentions. Many
curated facts come from the full text, so recall from abstracts is a lower bound.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests

from backend.extractor import extract_finding
from backend.pubmed import _create_session, _fetch_pubmed_articles
from backend.recommender import _extract_relationships
from backend.vocabulary import DRUGS, TARGET_ALIASES

QUERY = """
query Page($after: String) {
  evidenceItems(status: ACCEPTED, evidenceType: PREDICTIVE, evidenceDirection: SUPPORTS, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { significance molecularProfile { name } therapies { name } source { citationId sourceType } }
  }
}
"""
_GENE = re.compile(r"^[A-Z][A-Z0-9-]{1,11}$")


def labels(nodes):
    """Group CIViC evidence by PubMed ID."""
    papers = {}
    for node in nodes:
        source = node.get("source") or {}
        profile = ((node.get("molecularProfile") or {}).get("name") or "").split()
        if source.get("sourceType") != "PUBMED" or not profile:
            continue
        gene = profile[0].split("::")[-1]
        if not _GENE.match(gene):
            continue
        paper = papers.setdefault(str(source["citationId"]), {"genes": set(), "drugs": set(), "links": set()})
        paper["genes"].add(gene)
        for therapy in node.get("therapies") or []:
            drug = therapy["name"].lower()
            paper["drugs"].add(drug)
            if node.get("significance") == "SENSITIVITYRESPONSE":
                paper["links"].add((drug, gene))
    return papers


def fetch_labels(limit):
    nodes, after = [], None
    while True:
        response = requests.post("https://civicdb.org/api/graphql", timeout=60,
                                 json={"query": QUERY, "variables": {"after": after}})
        response.raise_for_status()
        page = response.json()["data"]["evidenceItems"]
        nodes += page["nodes"]
        if len(labels(nodes)) >= limit or not page["pageInfo"]["hasNextPage"]:
            return dict(list(labels(nodes).items())[:limit])
        after = page["pageInfo"]["endCursor"]
        time.sleep(0.4)  # CIViC asks for at most three requests a second


def recall(gold, articles):
    totals = {name: [0, 0] for name in ("genes", "drugs", "links", "genes_in_vocabulary", "drugs_in_vocabulary")}
    known_drugs = {d.lower() for d in DRUGS}
    for article in articles:
        expected = gold.get(str(article.get("pmid")))
        if not expected:
            continue
        finding = extract_finding(article)
        genes = {t.upper() for t in finding["targets"]}
        drugs = {d.lower() for d in finding["therapeutic_candidates"]}
        links = {(r["therapy"].lower(), r["target"].upper()) for r in _extract_relationships(finding)}
        for name, want, got in (
                ("genes", expected["genes"], genes), ("drugs", expected["drugs"], drugs),
                ("links", expected["links"], links),
                ("genes_in_vocabulary", expected["genes"] & set(TARGET_ALIASES), genes),
                ("drugs_in_vocabulary", expected["drugs"] & known_drugs, drugs)):
            totals[name][0] += len(want & got)
            totals[name][1] += len(want)
    return {name: {"found": f, "expected": n, "recall": round(f / n, 3) if n else None}
            for name, (f, n) in totals.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=300, help="number of papers")
    parser.add_argument("--out", help="also save the labelled abstracts")
    args = parser.parse_args(argv)
    gold = fetch_labels(args.limit)
    ids, articles, session = list(gold), [], _create_session()
    for start in range(0, len(ids), 100):
        articles += _fetch_pubmed_articles(session, ids[start:start + 100])
        time.sleep(0.4)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            for article in articles:
                expected = gold.get(str(article.get("pmid")))
                if expected:
                    handle.write(json.dumps({"pmid": article["pmid"], "title": article.get("title"),
                                             "abstract": article.get("abstract"),
                                             **{k: sorted(v) for k, v in expected.items()}}) + "\n")
    print(json.dumps({"papers": len(articles), **recall(gold, articles)}, indent=2))


if __name__ == "__main__":
    main()

"""Precision, recall and F1 of target and drug-target extraction on a labelled JSONL file.

Each line: {"id", "text", "targets": [SYMBOL], "links": [[drug, SYMBOL]]}
Run:  python -m benchmark.evaluate benchmark/held_out.jsonl [--errors]
"""
import argparse
import json
from pathlib import Path

from backend.extractor import extract_finding
from backend.recommender import _extract_relationships


def load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def predict(case):
    finding = extract_finding({"title": "", "abstract": case.get("text") or case.get("abstract", "")})
    links = {(r["therapy"].lower(), r["target"].upper()) for r in _extract_relationships(finding)}
    return {t.upper() for t in finding["targets"]}, links


def scores(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = None
    if precision is not None and recall is not None and precision + recall:
        f1 = 2 * precision * recall / (precision + recall)
    return {"true_positive": tp, "false_positive": fp, "false_negative": fn,
            "precision": precision and round(precision, 3), "recall": recall and round(recall, 3),
            "f1": f1 and round(f1, 3)}


def evaluate(cases, predictor=predict):
    counts = {"targets": [0, 0, 0], "links": [0, 0, 0]}
    errors = []
    for case in cases:
        targets, links = predictor(case)
        gold = {"targets": {t.upper() for t in case["targets"]},
                "links": {(d.lower(), g.upper()) for d, g in case["links"]}}
        for kind, found in (("targets", targets), ("links", links)):
            extra, missed = found - gold[kind], gold[kind] - found
            counts[kind][0] += len(found & gold[kind])
            counts[kind][1] += len(extra)
            counts[kind][2] += len(missed)
            if extra or missed:
                errors.append({"id": case.get("id"), "kind": kind,
                               "extra": sorted(map(str, extra)), "missed": sorted(map(str, missed))})
    return {"cases": len(cases), **{k: scores(*v) for k, v in counts.items()}, "errors": errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file")
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args(argv)
    result = evaluate(load(args.file))
    if not args.errors:
        result.pop("errors")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

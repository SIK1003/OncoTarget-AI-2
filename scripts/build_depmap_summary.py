"""Summarise a DepMap CRISPRGeneEffect.csv into the small JSON file the API reads.

    python scripts/build_depmap_summary.py CRISPRGeneEffect.csv depmap.json --release 26Q3 [--models Model.csv]
"""
import argparse
import csv
import json
import math
import re
import sys
from collections import defaultdict

THRESHOLD = -0.5  # conventional cut-off for calling a cell line dependent
_HEADER = re.compile(r"^(\S+) \(\d+\)$")


def build(effects, release, models=None):
    lineage = {}
    if models:
        with open(models, newline="", encoding="utf-8") as handle:
            lineage = {r["ModelID"]: r.get("OncotreeLineage") or "Unknown" for r in csv.DictReader(handle)}
    with open(effects, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        columns = {i: m.group(1).upper() for i, name in enumerate(header) if (m := _HEADER.match(name))}
        if not columns:
            raise SystemExit("No columns named like 'EGFR (1956)'. Is this CRISPRGeneEffect.csv?")
        totals = defaultdict(lambda: [0, 0.0, 0])
        by_lineage = defaultdict(lambda: [0, 0])
        for row in reader:
            group = lineage.get(row[0])
            for index, gene in columns.items():
                try:
                    value = float(row[index])
                except (ValueError, IndexError):
                    continue
                if math.isnan(value):
                    continue
                dependent = value < THRESHOLD
                totals[gene][0] += 1
                totals[gene][1] += value
                totals[gene][2] += dependent
                if group:
                    by_lineage[gene, group][0] += 1
                    by_lineage[gene, group][1] += dependent
    genes = {}
    for gene, (count, total, dependent) in totals.items():
        top = sorted(((g, d / n, n) for (name, g), (n, d) in by_lineage.items() if name == gene and n >= 5),
                     key=lambda item: -item[1])[:5]
        genes[gene] = {"cell_lines": count, "mean_effect": round(total / count, 4),
                       "fraction_dependent": round(dependent / count, 4),
                       "top_lineages": [{"lineage": g, "fraction_dependent": round(f, 4), "cell_lines": n}
                                        for g, f, n in top]}
    return {"release": release, "threshold": THRESHOLD, "genes": genes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("effects")
    parser.add_argument("output")
    parser.add_argument("--release", required=True)
    parser.add_argument("--models")
    args = parser.parse_args(argv)
    data = build(args.effects, args.release, args.models)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(data, handle, separators=(",", ":"))
    print(f"{len(data['genes'])} genes written to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()

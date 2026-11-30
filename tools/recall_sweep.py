"""How many correct techniques does the candidate list contain at different list sizes?
FREE: embeddings only, no API calls.  Planner queries are re-used from stored System 2 runs.

Usage (from the project root):
    python tools/recall_sweep.py --split dev --era annoctr --ks 60 80 100 120 --plan results/s2_dev_k60_era
Refuses --split test.
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np


def parent(i):
    return str(i).split(".")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--split", default="dev", choices=["train", "dev"])
    ap.add_argument("--era", default="annoctr", choices=["none", "annoctr"])
    ap.add_argument("--ks", type=int, nargs="+", default=[60, 80, 100, 120])
    ap.add_argument("--plan", default=None, help="stored System 2 run folder whose plan_queries are re-used")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    sys.path.insert(0, str(root / "src"))
    from retrieval.agentic_retrieval import first_round
    from retrieval.retriever import Retriever, chunks_of, clean_text, era_ids

    gold = json.loads((root / "data/processed/annoctr_truth.json").read_text())["splits"][a.split]
    queries = {}
    if a.plan:
        for f in sorted(glob.glob(str(Path(a.plan) / "results_run*.jsonl"))):
            for line in open(f, encoding="utf8"):
                if line.strip():
                    r = json.loads(line)
                    queries.setdefault(r["doc"], r.get("plan_queries", []))
    retr = Retriever(allowed_ids=era_ids() if a.era == "annoctr" else None)
    rec = {k: [] for k in a.ks}
    for d in sorted(gold):
        raw = (root / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        text = clean_text(raw); chunks = chunks_of(text); G = {parent(x) for x in gold[d]}
        for k in a.ks:
            ids, _ = first_round(retr, chunks, queries.get(d, []), k)
            rec[k].append(len(G & {parent(i) for i in ids}) / len(G) if G else 0.0)
    print(f"split {a.split} | era {a.era} | reports {len(gold)} | planner queries {'re-used from ' + a.plan if a.plan else 'not used (chunks only)'}")
    for k in a.ks:
        print(f"  list size {k:4}: mean candidate recall {np.mean(rec[k]):.3f}")


if __name__ == "__main__":
    main()

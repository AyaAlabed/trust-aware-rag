"""Does voting across repeated runs help?  FREE: reads stored runs only.

Usage:  python tools/ensemble_vote.py results/s2_dev_k60_era
Compares the average single run with the union, the majority vote and the unanimous vote
of the stored runs, with a paired bootstrap interval over reports.
"""
import argparse
import glob
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def parent(i):
    return str(i).split(".")[0]


def f1(P, G):
    tp = len(P & G)
    p = tp / len(P) if P else 0.0
    r = tp / len(G) if G else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if not a.allow_test and any("test" in Path(d).name.lower() for d in a.dirs):
        sys.exit("Refusing to read a test-run folder. Tune on train/dev only.")
    runs = defaultdict(list); gold = {}
    for d in a.dirs:
        files = sorted(glob.glob(str(Path(d) / "results_run*.jsonl")))
        if not files:
            sys.exit(f"No results_run*.jsonl in {d}")
        for f in files:
            for line in open(f, encoding="utf8"):
                if line.strip():
                    r = json.loads(line)
                    runs[r["doc"]].append({parent(m["technique_id"]) for m in r.get("mappings", [])})
                    gold[r["doc"]] = {parent(x) for x in r["gold"]}
    docs = sorted(runs); n = min(len(v) for v in runs.values())
    if n < 2:
        sys.exit("Need at least 2 runs per report.")
    def vote(doc, m):
        cnt = defaultdict(int)
        for s in runs[doc]:
            for x in s:
                cnt[x] += 1
        return {x for x, c in cnt.items() if c >= m}
    single = np.array([np.mean([f1(s, gold[d]) for s in runs[d]]) for d in docs])
    majority_m = math.ceil((n + 1) / 2) if n % 2 == 0 else (n + 1) // 2
    out = {"average single run": single, "union (1 vote)": np.array([f1(vote(d, 1), gold[d]) for d in docs]),
           f"majority ({majority_m} of {n})": np.array([f1(vote(d, majority_m), gold[d]) for d in docs]),
           f"unanimous ({n} of {n})": np.array([f1(vote(d, n), gold[d]) for d in docs])}
    rng = np.random.default_rng(0)
    print(f"reports: {len(docs)} | runs per report (minimum): {n}")
    for k, v in out.items():
        if k == "average single run":
            print(f"  {k:26} F1 {v.mean():.3f}")
            continue
        d = v - single
        b = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
        print(f"  {k:26} F1 {v.mean():.3f}   change vs single {d.mean():+.3f}  95% CI [{np.percentile(b, 2.5):+.3f}, {np.percentile(b, 97.5):+.3f}]")


if __name__ == "__main__":
    main()

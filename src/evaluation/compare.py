"""Paired comparison of two systems or settings.
Usage: python src/evaluation/compare.py DIR_A DIR_B
Each DIR holds results_run*.jsonl files (several files = repeated runs)."""
import glob
import json
import sys

import numpy as np


def per_report(dirpath):
    f1s, toks = {}, {}
    for f in sorted(glob.glob(dirpath + "/results_run*.jsonl")):
        for l in open(f):
            r = json.loads(l)
            pred = {m["technique_id"].split(".")[0] for m in r["mappings"]}
            gold = {g.split(".")[0] for g in r["gold"]}
            tp = len(pred & gold)
            p = tp / len(pred) if pred else 0.0
            rc = tp / len(gold) if gold else 0.0
            f1s.setdefault(r["doc"], []).append(2 * p * rc / (p + rc) if p + rc else 0.0)
            toks.setdefault(r["doc"], []).append(r["input_tokens"] + r["output_tokens"])
    return ({d: float(np.mean(v)) for d, v in f1s.items()},
            {d: float(np.mean(v)) for d, v in toks.items()})


def main(da, db):
    a, ta = per_report(da)
    b, tb = per_report(db)
    docs = sorted(set(a) & set(b))
    d = np.array([b[x] - a[x] for x in docs])
    rng = np.random.default_rng(0)
    boots = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
    print(f"A = {da}")
    print(f"B = {db}")
    print(f"reports: {len(d)}")
    print(f"mean parent F1: A {np.mean([a[x] for x in docs]):.3f} | B {np.mean([b[x] for x in docs]):.3f}")
    print(f"paired difference (B - A): {d.mean():+.3f}  "
          f"95% CI [{np.percentile(boots, 2.5):+.3f}, {np.percentile(boots, 97.5):+.3f}]")
    print("B better / equal / worse in", int((d > 0.005).sum()), "/",
          int((abs(d) <= 0.005).sum()), "/", int((d < -0.005).sum()), "reports")
    print(f"mean tokens per report: A {np.mean([ta[x] for x in docs]):.0f} | "
          f"B {np.mean([tb[x] for x in docs]):.0f}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])

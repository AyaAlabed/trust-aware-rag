"""Paired comparison of two stored runs (same reports).  FREE: reads stored runs only.

Usage:  python tools/paired_compare.py results/tune_train_s3_v2_k60 results/tune_train_s3_v3_k60
Prints mean F1, precision and recall of each, and the paired F1 difference B - A with a 95% bootstrap interval.
Decision rule (PROTOCOL_V2.md): adopt B only if the lower bound of the interval is above 0.
Refuses folders with "test" in the name.
"""
import argparse
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def parent(i):
    return str(i).split(".")[0]


def prf(P, G):
    tp = len(P & G)
    p = tp / len(P) if P else 0.0
    r = tp / len(G) if G else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def load(d):
    out = defaultdict(list)
    files = sorted(glob.glob(str(Path(d) / "results_run*.jsonl")))
    if not files:
        sys.exit(f"No results_run*.jsonl in {d}")
    for f in files:
        for line in open(f, encoding="utf8"):
            if line.strip():
                r = json.loads(line)
                out[r["doc"]].append(prf({parent(m["technique_id"]) for m in r.get("mappings", [])}, {parent(x) for x in r["gold"]}))
    return {k: np.mean(v, axis=0) for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--allow-test", action="store_true")
    x = ap.parse_args()
    if not x.allow_test and any("test" in Path(d).name.lower() for d in (x.a, x.b)):
        sys.exit("Refusing to read a test-run folder. Tune on train/dev only.")
    A, B = load(x.a), load(x.b)
    docs = sorted(set(A) & set(B))
    if not docs:
        sys.exit("The two folders share no reports.")
    a = np.array([A[d] for d in docs]); b = np.array([B[d] for d in docs]); d = b[:, 2] - a[:, 2]
    rng = np.random.default_rng(0)
    boots = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
    lo, hi = np.percentile(boots, 2.5), np.percentile(boots, 97.5)
    print(f"reports in common: {len(docs)}")
    print(f"A  {Path(x.a).name:34} P {a[:, 0].mean():.3f}  R {a[:, 1].mean():.3f}  F1 {a[:, 2].mean():.3f}")
    print(f"B  {Path(x.b).name:34} P {b[:, 0].mean():.3f}  R {b[:, 1].mean():.3f}  F1 {b[:, 2].mean():.3f}")
    print(f"paired F1 difference (B - A): {d.mean():+.3f}   95% CI [{lo:+.3f}, {hi:+.3f}]")
    print(f"B better / equal / worse in {int((d > 0.005).sum())} / {int((abs(d) <= 0.005).sum())} / {int((d < -0.005).sum())} reports")
    print("DECISION:", "adopt B (lower bound above 0)" if lo > 0 else "do NOT adopt B (lower bound not above 0)")


if __name__ == "__main__":
    main()

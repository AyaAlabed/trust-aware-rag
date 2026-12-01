"""Does a technique-frequency prior learned from the TRAIN reports raise precision?  FREE: no API calls.

Usage (from the project root):
    python tools/prior_filter.py --runs results/tune_train_s3_v2_k60 --loo
    python tools/prior_filter.py --runs results/s2_dev_k60_era
A predicted technique is dropped if fewer than m TRAIN reports have it in their answer key.
With --loo (leave one out), the report being scored is left out of the counts; use it when you score train reports.
Reads only the train answer keys and the stored run you name.  Refuses folders with "test" in the name.
"""
import argparse
import glob
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


def parent(i):
    return str(i).split(".")[0]


def prf(P, G):
    tp = len(P & G)
    p = tp / len(P) if P else 0.0
    r = tp / len(G) if G else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--truth", default="data/processed/annoctr_truth.json")
    ap.add_argument("--ms", type=int, nargs="+", default=[1, 2, 3, 5])
    ap.add_argument("--loo", action="store_true")
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if not a.allow_test and "test" in Path(a.runs).name.lower():
        sys.exit("Refusing to read a test-run folder. Tune on train/dev only.")
    truth = json.loads(Path(a.truth).read_text())["splits"]
    train = {d: {parent(x) for x in g} for d, g in truth["train"].items()}
    cnt = Counter(p for g in train.values() for p in g)
    runs = defaultdict(list)
    files = sorted(glob.glob(str(Path(a.runs) / "results_run*.jsonl")))
    if not files:
        sys.exit(f"No results_run*.jsonl in {a.runs}")
    for f in files:
        for line in open(f, encoding="utf8"):
            if line.strip():
                r = json.loads(line)
                runs[r["doc"]].append(r)
    docs = sorted(runs)

    def count(p, d):
        return cnt[p] - (1 if (a.loo and d in train and p in train[d]) else 0)

    def evaluate(m):
        out, removed = [], 0
        for d in docs:
            res = []
            for r in runs[d]:
                G = {parent(x) for x in r["gold"]}
                P = {parent(mp["technique_id"]) for mp in r.get("mappings", [])}
                if m > 0:
                    keep = {p for p in P if count(p, d) >= m}
                    removed += len(P) - len(keep); P = keep
                res.append(prf(P, G))
            out.append(np.mean(res, axis=0))
        return np.array(out), removed

    base, _ = evaluate(0)
    rng = np.random.default_rng(0)
    print(f"reports: {len(docs)} | train reports used for the prior: {len(train)} | leave-one-out: {a.loo}")
    print(f"no filter        P {base[:, 0].mean():.3f}  R {base[:, 1].mean():.3f}  F1 {base[:, 2].mean():.3f}")
    for m in a.ms:
        cur, removed = evaluate(m)
        d = cur[:, 2] - base[:, 2]
        b = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
        print(f"drop if seen in < {m} train reports   P {cur[:, 0].mean():.3f}  R {cur[:, 1].mean():.3f}  F1 {cur[:, 2].mean():.3f}   change {d.mean():+.3f}  95% CI [{np.percentile(b, 2.5):+.3f}, {np.percentile(b, 97.5):+.3f}]   (answers dropped: {removed})")


if __name__ == "__main__":
    main()

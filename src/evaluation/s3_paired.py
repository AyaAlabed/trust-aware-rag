"""Paired comparison of System 3's final answer with its own draft (same run, same reports).
Usage: python src/evaluation/s3_paired.py results/p3_dev_C1_era results/p3_dev_C2_era ..."""
import glob
import json
import sys

import numpy as np


def f1(pred, gold):
    pred, gold = set(pred), set(gold)
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def main(dirs):
    rng = np.random.default_rng(0)
    for d in dirs:
        diffs, dr, ac = [], [], []
        for f in sorted(glob.glob(d + "/results_run*.jsonl")):
            for line in open(f):
                r = json.loads(line)
                gold = {g.split(".")[0] for g in r["gold"]}
                a = f1({m["technique_id"].split(".")[0] for m in r["draft_mappings"]}, gold)
                b = f1({m["technique_id"].split(".")[0] for m in r["mappings"]}, gold)
                dr.append(a); ac.append(b); diffs.append(b - a)
        if not diffs:
            continue
        diffs = np.array(diffs)
        boots = [diffs[rng.integers(0, len(diffs), len(diffs))].mean() for _ in range(5000)]
        lo, hi = np.percentile(boots, [2.5, 97.5])
        name = d.rstrip("/").split("/")[-1]
        print(f"{name:22} parent F1 draft {np.mean(dr):.3f} -> final {np.mean(ac):.3f} | paired change {diffs.mean():+.3f} "
              f"(95% CI {lo:+.3f} to {hi:+.3f}) | better/same/worse in "
              f"{int((diffs > 0.005).sum())}/{int((abs(diffs) <= 0.005).sum())}/{int((diffs < -0.005).sum())} of {len(diffs)} reports")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

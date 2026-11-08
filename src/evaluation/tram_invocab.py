"""Exploratory TRAM check: score only predictions inside TRAM's label vocabulary (its 50 techniques).
Usage: python src/evaluation/tram_invocab.py C1 C2 C3S
A technique outside the vocabulary is neither right nor wrong here, because TRAM never labels it.
This is a post hoc, exploratory re-scoring and must be reported as such next to the pre-registered scores."""
import sys

import numpy as np

from tram_summary import DIRS, answer, f1, load

rng = np.random.default_rng(0)


def score(runs, policy, vocab):
    per_doc, tp, n, g = {}, 0, 0, 0
    for rows in runs:
        for r in rows:
            gold = {x.split(".")[0] for x in r["gold"]}
            pred = {m["technique_id"].split(".")[0] for m in answer(r, policy)} & vocab
            per_doc.setdefault(r["doc"], []).append(f1(pred, gold))
            tp += len(pred & gold); n += len(pred); g += len(gold)
    pd = {d: float(np.mean(v)) for d, v in per_doc.items()}
    return {"prec": tp / n if n else 0.0, "rec": tp / g, "f1": float(np.mean(list(pd.values()))), "per_doc": pd}


def paired(a, b):
    docs = sorted(set(a["per_doc"]) & set(b["per_doc"]))
    d = np.array([b["per_doc"][x] - a["per_doc"][x] for x in docs])
    boots = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return d.mean(), lo, hi


def main(conds):
    base = load(DIRS["S2"].format("C1"))
    vocab = {x.split(".")[0] for rows in base for r in rows for x in r["gold"]}
    for c in conds:
        res = {}
        for key, tmpl in DIRS.items():
            runs = load(tmpl.format(c))
            if not runs:
                continue
            if key == "S3":
                res["S3 strict"] = score(runs, "S3 strict", vocab)
                res["S3 lenient"] = score(runs, "S3 lenient", vocab)
            else:
                res[key] = score(runs, key, vocab)
        if not res:
            continue
        print(f"\n=== TRAM in-vocabulary scoring ({len(vocab)} techniques), condition {c} ===")
        print(f"{'system':11} {'prec':>6} {'recall':>7} {'F1':>6}")
        for k, s in res.items():
            print(f"{k:11} {s['prec']:6.3f} {s['rec']:7.3f} {s['f1']:6.3f}")
        for a, b in (("S1", "S2"), ("S2", "S3 strict"), ("S2", "S3 lenient")):
            if a in res and b in res:
                m, lo, hi = paired(res[a], res[b])
                print(f"  paired F1 change {a} -> {b}: {m:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

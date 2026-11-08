"""TRAM summary: parent-level and sub-technique-level F1, run SD, paired bootstrap CIs, grounding and withholding.
Usage: python src/evaluation/tram_summary.py C1 C2 C3S
Reads results/p1_tram_<C>_era, p2_tram_<C>_era and p3v2_tram_<C>_era (System 3 under strict and lenient policies)."""
import glob
import json
import sys

import numpy as np

DIRS = {"S1": "results/p1_tram_{}_era", "S2": "results/p2_tram_{}_era", "S3": "results/p3v2_tram_{}_era"}
rng = np.random.default_rng(0)


def f1(pred, gold):
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def load(d):
    return [[json.loads(l) for l in open(f)] for f in sorted(glob.glob(d + "/results_run*.jsonl"))]


def answer(r, policy):
    if policy in ("S1", "S2", "S3 strict"):
        return r["mappings"]
    contested = {x["technique_id"] for x in r["flagged"] if x["reason"] == "contradictory"}
    return r["mappings"] + [m for m in r["draft_mappings"] if m["technique_id"].split(".")[0] in contested]


def norm(tid, level):
    return tid.split(".")[0] if level == "parent" else tid


def summarise(runs, policy, level):
    run_means, per_doc, c = [], {}, [0, 0, 0, 0, 0]   # tp, answered, gold, ungrounded, draft
    withheld = contested = 0
    for rows in runs:
        fs = []
        for r in rows:
            gold = {norm(g, level) for g in r["gold"]}
            ans = answer(r, policy)
            pred = {norm(m["technique_id"], level) for m in ans}
            fs.append(f1(pred, gold))
            per_doc.setdefault(r["doc"], []).append(fs[-1])
            c[0] += len(pred & gold); c[1] += len(pred); c[2] += len(gold)
            c[3] += sum(1 for m in ans if not m.get("evidence_ids_on_topic"))
            c[4] += len(r.get("draft_mappings", r["mappings"]))
            if "flagged" in r:
                withheld += sum(1 for x in r["flagged"] if x["reason"] != "contradictory" or policy == "S3 strict")
                contested += sum(1 for x in r["flagged"] if x["reason"] == "contradictory") if policy == "S3 lenient" else 0
        run_means.append(float(np.mean(fs)))
    return {"runs": len(runs), "n": len(per_doc), "f1": float(np.mean(run_means)),
            "sd": float(np.std(run_means, ddof=1)) if len(runs) > 1 else float("nan"),
            "prec": c[0] / c[1] if c[1] else 0.0, "rec": c[0] / c[2], "ungr": c[3] / c[1] if c[1] else 0.0,
            "withheld": withheld / c[4], "contested": contested / c[4],
            "per_doc": {d: float(np.mean(v)) for d, v in per_doc.items()}}


def paired(a, b):
    docs = sorted(set(a["per_doc"]) & set(b["per_doc"]))
    d = np.array([b["per_doc"][x] - a["per_doc"][x] for x in docs])
    boots = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return d.mean(), lo, hi


def main(conds):
    for c in conds:
        res = {"parent": {}, "sub": {}}
        for key, tmpl in DIRS.items():
            runs = load(tmpl.format(c))
            if not runs:
                continue
            for level in ("parent", "sub"):
                if key == "S3":
                    res[level]["S3 strict"] = summarise(runs, "S3 strict", level)
                    res[level]["S3 lenient"] = summarise(runs, "S3 lenient", level)
                else:
                    res[level][key] = summarise(runs, key, level)
        if not res["parent"]:
            continue
        n = next(iter(res["parent"].values()))["n"]
        print(f"\n=== TRAM, condition {c} ({n} reports) ===")
        print(f"{'system':11} {'runs':>4} {'parent F1':>9} {'run SD':>7} {'sub F1':>7} {'prec':>6} {'recall':>7} {'ungrounded':>10} {'withheld':>9} {'contested':>9}")
        for k, s in res["parent"].items():
            print(f"{k:11} {s['runs']:4d} {s['f1']:9.3f} {s['sd']:7.3f} {res['sub'][k]['f1']:7.3f} {s['prec']:6.3f} {s['rec']:7.3f} "
                  f"{s['ungr']:10.1%} {s['withheld']:9.1%} {s['contested']:9.1%}")
        for level in ("parent", "sub"):
            for a, b in (("S1", "S2"), ("S2", "S3 strict"), ("S2", "S3 lenient")):
                if a in res[level] and b in res[level]:
                    m, lo, hi = paired(res[level][a], res[level][b])
                    print(f"  paired {level}-level F1 change {a} -> {b}: {m:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

"""Evaluation harness: scores any system's results file(s) identically.
Usage: python src/evaluation/evaluate.py results/<dir>/results_run0.jsonl [more run files]
Several files = repeated runs of the same system."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def parent(ids):
    return {i.split(".")[0] for i in ids}


def prf(pred, gold):
    pred, gold = set(pred), set(gold)
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def score_row(r):
    pred = [m["technique_id"] for m in r["mappings"]]
    gold = r["gold"]
    pe, re_, fe = prf(pred, gold)
    pp, rp, fp = prf(parent(pred), parent(gold))
    gp = parent(gold)
    retrievable = gp & parent(r["candidates"])
    hit_retrievable = parent(pred) & retrievable
    gold_p = parent(gold)
    good_conf = [m["confidence"] for m in r["mappings"] if m["technique_id"].split(".")[0] in gold_p]
    bad_conf = [m["confidence"] for m in r["mappings"] if m["technique_id"].split(".")[0] not in gold_p]
    return {
        "doc": r["doc"],
        "exact_p": pe, "exact_r": re_, "exact_f1": fe,
        "parent_p": pp, "parent_r": rp, "parent_f1": fp,
        "cand_recall": len(retrievable) / len(gp) if gp else 0.0,
        "n_retrievable": len(retrievable), "n_hit_retrievable": len(hit_retrievable),
        "n_pred": len(pred), "n_gold": len(gold),
        "n_outside": sum(1 for m in r["mappings"] if not m["in_candidates"]),
        "n_quote_missing": sum(1 for m in r["mappings"] if not m["quote_in_report"]),
        "n_unsupported": sum(1 for m in r["mappings"]
                             if (not m["in_candidates"]) or (not m["quote_in_report"])),
        "conf_correct": good_conf, "conf_incorrect": bad_conf,
        "in_tok": r["input_tokens"], "out_tok": r["output_tokens"],
        "parse_ok": r["parse_ok"],
    }


def bootstrap_ci(values, n=2000, seed=0):
    v = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main(paths):
    runs = []
    for p in paths:
        rows = [json.loads(l) for l in open(p) if l.strip()]
        runs.append([score_row(r) for r in rows])
    by_doc = defaultdict(list)
    for run in runs:
        for s in run:
            by_doc[s["doc"]].append(s)
    docs = sorted(by_doc)
    keys = ["exact_p", "exact_r", "exact_f1", "parent_p", "parent_r", "parent_f1", "cand_recall"]
    per_doc = {k: [float(np.mean([s[k] for s in by_doc[d]])) for d in docs] for k in keys}

    print(f"\nreports: {len(docs)} | runs: {len(runs)}")
    if len(docs) < 20:
        print("NOTE: fewer than 20 reports - confidence intervals are not meaningful yet.")
    print(f"\n{'metric (macro mean over reports)':36} {'mean':>6}   95% bootstrap CI")
    labels = {"exact_p": "exact precision", "exact_r": "exact recall", "exact_f1": "exact F1",
              "parent_p": "parent precision", "parent_r": "parent recall", "parent_f1": "parent F1",
              "cand_recall": "candidate recall (retrieval ceiling)"}
    for k in keys:
        lo, hi = bootstrap_ci(per_doc[k])
        print(f"{labels[k]:36} {np.mean(per_doc[k]):6.3f}   [{lo:.3f}, {hi:.3f}]")
    if len(runs) > 1:
        run_f1 = [np.mean([s["parent_f1"] for s in run]) for run in runs]
        print(f"\nrun-to-run parent F1: mean {np.mean(run_f1):.3f}, SD {np.std(run_f1, ddof=1):.3f}")

    flat = [s for run in runs for s in run]
    n_pred = sum(s["n_pred"] for s in flat)
    n_ret = sum(s["n_retrievable"] for s in flat)
    print("\nDiagnostics (pooled over all runs)")
    print(f"  predictions per report: {n_pred / len(flat):.1f} | gold per report: "
          f"{sum(s['n_gold'] for s in flat) / len(flat):.1f}")
    if n_ret:
        print(f"  recall among retrievable gold parents: "
              f"{sum(s['n_hit_retrievable'] for s in flat) / n_ret:.3f}")
    if n_pred:
        print(f"  unsupported mappings (outside candidates or quote not in report): "
              f"{sum(s['n_unsupported'] for s in flat) / n_pred:.3f}")
        print(f"  evidence traceability (quote found in report): "
              f"{1 - sum(s['n_quote_missing'] for s in flat) / n_pred:.3f}")
    cc = [c for s in flat for c in s["conf_correct"]]
    ci = [c for s in flat for c in s["conf_incorrect"]]
    if cc and ci:
        print(f"  mean confidence: correct parent {np.mean(cc):.2f} (n={len(cc)}) vs "
              f"incorrect {np.mean(ci):.2f} (n={len(ci)})")
    print(f"  parse failures: {sum(1 for s in flat if not s['parse_ok'])}")
    print(f"  tokens in/out: {sum(s['in_tok'] for s in flat)} / {sum(s['out_tok'] for s in flat)}")

    summary = {"files": [str(p) for p in paths], "n_reports": len(docs), "n_runs": len(runs),
               "macro": {k: float(np.mean(per_doc[k])) for k in keys}}
    out = Path(paths[0]).parent / "summary.json"
    out.write_text(json.dumps(summary, indent=2))
    print("\nsaved:", out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

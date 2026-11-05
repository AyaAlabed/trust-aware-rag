"""Two operating points of System 3, computed from existing results (no API calls).
Usage: python src/evaluation/policy_view.py results/p3v2_dev_C1_era results/p3v2_dev_C2_era ...

draft   : what the reasoner proposed before evidence evaluation
strict  : final answer = accepted mappings only; every flagged mapping is withheld
lenient : final answer = accepted + 'contested' mappings (flagged because the evidence CONFLICTS), which are
          kept but marked for review; mappings flagged for WEAK or missing evidence are still withheld"""
import glob
import json
import sys

import numpy as np


def f1(pred, gold):
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def main(dirs):
    print(f"{'folder':24} {'policy':8} {'answers':>8} {'precision':>9} {'recall':>7} {'F1 (mean)':>9} | notes")
    for d in dirs:
        rows = [json.loads(l) for f in sorted(glob.glob(d + "/results_run*.jsonl")) for l in open(f)]
        if not rows:
            continue
        name = d.rstrip("/").split("/")[-1]
        par = lambda ms: {m["technique_id"].split(".")[0] for m in ms}
        contested_ids = lambda r: {x["technique_id"] for x in r["flagged"] if x["reason"] == "contradictory"}
        sel = {"draft": lambda r: par(r["draft_mappings"]),
               "strict": lambda r: par(r["mappings"]),
               "lenient": lambda r: par(r["mappings"]) | contested_ids(r)}
        n_con = sum(len(contested_ids(r)) for r in rows)
        n_con_gold = sum(len(contested_ids(r) & {g.split('.')[0] for g in r["gold"]}) for r in rows)
        n_abs = sum(1 for r in rows for x in r["flagged"] if x["reason"] != "contradictory")
        notes = {"draft": "", "strict": f"{n_con + n_abs} withheld",
                 "lenient": f"{n_con} marked contested ({n_con_gold} of them gold), {n_abs} withheld for weak evidence"}
        for lab in ("draft", "strict", "lenient"):
            tp = n = g = 0
            fs = []
            for r in rows:
                gold = {x.split(".")[0] for x in r["gold"]}
                pred = sel[lab](r)
                tp += len(pred & gold); n += len(pred); g += len(gold); fs.append(f1(pred, gold))
            print(f"{name:24} {lab:8} {n:8d} {tp / n if n else 0:9.3f} {tp / g:7.3f} {np.mean(fs):9.3f} | {notes[lab]}")
        print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

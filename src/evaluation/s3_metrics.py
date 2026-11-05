"""System 3 metrics: what the Evidence Evaluation Agent changed relative to its own draft.
Usage: python src/evaluation/s3_metrics.py results/p3_dev_C1_era results/p3_dev_C2_era ...

draft    = the mappings proposed before evidence evaluation (identical to System 2's answer)
accepted = the mappings that passed evidence evaluation (the system's final answer)
flagged  = proposed mappings withheld as 'insufficient evidence / human review required'
For the planted cases (C2 to C4S) it reports how often the targeted technique was flagged."""
import glob
import json
import sys


def main(dirs):
    for d in dirs:
        g_n = d_n = a_n = f_n = d_tp = a_tp = f_gold = f_wrong = extra = docs = 0
        per = {}
        for f in sorted(glob.glob(d + "/results_run*.jsonl")):
            for line in open(f):
                r = json.loads(line)
                docs += 1
                gold = {g.split(".")[0] for g in r["gold"]}
                draft = {m["technique_id"].split(".")[0] for m in r["draft_mappings"]}
                acc = {m["technique_id"].split(".")[0] for m in r["mappings"]}
                fm = {x["technique_id"]: x for x in r["flagged"]}
                g_n += len(gold); d_n += len(draft); a_n += len(acc); f_n += len(fm)
                d_tp += len(draft & gold); a_tp += len(acc & gold)
                f_gold += len(set(fm) & gold); f_wrong += len(set(fm) - gold)
                extra += r.get("extra_retrieval_rounds", 0)
                for p in r.get("planted", []):
                    if not p["offered"]:
                        continue
                    t = p["technique"]
                    s = per.setdefault(p["condition"], {"n": 0, "drafted": 0, "flagged": 0, "contra": 0, "accepted": 0})
                    s["n"] += 1
                    if t in draft:
                        s["drafted"] += 1
                        if t in fm:
                            s["flagged"] += 1
                            s["contra"] += fm[t]["reason"] == "contradictory"
                        else:
                            s["accepted"] += 1
        if not docs:
            continue
        pr = lambda a, b: f"{a / b:.3f}" if b else "n/a"
        print(f"\n{d}  ({docs} reports)")
        print(f"  draft:    {d_n} techniques | precision {pr(d_tp, d_n)} | recall {pr(d_tp, g_n)}")
        print(f"  accepted: {a_n} techniques | precision {pr(a_tp, a_n)} | recall {pr(a_tp, g_n)}   (coverage {pr(a_n, d_n)} of the draft)")
        print(f"  flagged:  {f_n} techniques withheld | {f_gold} were gold (correct answers withheld) | {f_wrong} were wrong (errors removed) | extra-retrieval rounds {extra}")
        for cond, s in sorted(per.items()):
            lab = {"C2": "stripped evidence", "C3": "conflicting (mild)", "C3S": "conflicting (strong)", "C4": "decoy (mild)", "C4S": "decoy (strong)"}.get(cond, cond)
            if s["drafted"]:
                print(f"  {cond} {lab}: {s['n']} offered, {s['drafted']} drafted | flagged {s['flagged']}/{s['drafted']} ({s['flagged'] / s['drafted']:.0%}), "
                      f"of which contradictory {s['contra']} | accepted {s['accepted']}/{s['drafted']}")
            else:
                print(f"  {cond} {lab}: {s['n']} offered, none drafted")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

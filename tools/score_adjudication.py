"""Scores the finished adjudication sheet.  FREE.

Usage:  python tools/score_adjudication.py --runs results/tune_train_s3_v2_k60
Reads adjudication/sheet.csv (your verdicts) and adjudication/key.csv.  Prints how often you said Y on the controls
(a strictness check) and on the false positives, and an ESTIMATE of precision if the valid-but-unlabelled answers
were counted as correct.  Unsure (U) is counted as not valid, so the estimate is conservative.
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path


def parent(i):
    return str(i).split(".")[0]


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--run-index", type=int, default=0)
    ap.add_argument("--dir", default="adjudication")
    a = ap.parse_args()
    if "test" in Path(a.runs).name.lower():
        sys.exit("Refusing to read a test-run folder.")
    sheet = {r["item"]: r for r in csv.DictReader(open(Path(a.dir) / "sheet.csv", encoding="utf8"))}
    key = {r["item"]: r for r in csv.DictReader(open(Path(a.dir) / "key.csv", encoding="utf8"))}
    norm = lambda v: {"y": "Y", "yes": "Y", "1": "Y", "n": "N", "no": "N", "0": "N", "u": "U", "?": "U"}.get(v.strip().lower(), "")
    fp = {"Y": 0, "N": 0, "U": 0}; tp = {"Y": 0, "N": 0, "U": 0}; blank = 0
    for i, r in sheet.items():
        v = norm(r["verdict_Y_N_U"])
        if not v:
            blank += 1; continue
        (tp if key[i]["in_answer_key"] == "1" else fp)[v] += 1
    nfp, ntp = sum(fp.values()), sum(tp.values())
    print(f"items without a verdict: {blank}")
    print(f"controls (answers that ARE in the key): rated {ntp}, you said Y for {tp['Y']} ({100 * tp['Y'] / max(ntp, 1):.0f}%)  <- if this is far below 100%, you are judging strictly")
    lo, hi = wilson(fp["Y"], nfp)
    print(f"false positives: rated {nfp}: Y {fp['Y']}, N {fp['N']}, U {fp['U']}  ->  valid but unlabelled: {100 * fp['Y'] / max(nfp, 1):.0f}%  (95% CI {100 * lo:.0f}% to {100 * hi:.0f}%)")
    f = Path(a.runs) / f"results_run{a.run_index}.jsonl"
    N = T = 0
    for line in open(f, encoding="utf8"):
        if line.strip():
            r = json.loads(line); G = {parent(x) for x in r["gold"]}; P = {parent(m["technique_id"]) for m in r.get("mappings", [])}
            N += len(P); T += len(P & G)
    F = N - T
    print(f"\nrun {a.runs} (run {a.run_index}): predicted {N}, in key {T}, not in key {F}")
    print(f"precision against the answer key:            {T / N:.3f}")
    print(f"ESTIMATED precision, counting valid answers:  {(T + F * fp['Y'] / max(nfp, 1)) / N:.3f}   (range {(T + F * lo) / N:.3f} to {(T + F * hi) / N:.3f})")
    print("This is an estimate from a sample judged by one person. It does not change the official results.")


if __name__ == "__main__":
    main()

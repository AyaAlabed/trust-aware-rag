"""Where is accuracy lost?  FREE: reads stored runs only, no API calls.

Usage (from the project root):
    python tools/diag_errors.py results/s2_dev_k60_era
Splits every gold technique into: not in the candidate list (retrieval miss),
in the list but not chosen (reasoning miss), or found.  Also lists false positives.
Refuses test-run folders (the test split stays locked).
"""
import argparse
import glob
import json
import sys
from collections import Counter
from pathlib import Path


def parent(i):
    return str(i).split(".")[0]


def load(dirs):
    rows = []
    for d in dirs:
        files = sorted(glob.glob(str(Path(d) / "results_run*.jsonl")))
        if not files:
            sys.exit(f"No results_run*.jsonl in {d}")
        for f in files:
            for line in open(f, encoding="utf8"):
                if line.strip():
                    rows.append(json.loads(line))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if not a.allow_test and any("test" in Path(d).name.lower() for d in a.dirs):
        sys.exit("Refusing to read a test-run folder. Tune on train/dev only.")
    rows = load(a.dirs)
    t = Counter(); miss_ret = Counter(); miss_sel = Counter(); fp = Counter(); hit = Counter()
    for r in rows:
        G = {parent(x) for x in r["gold"]}
        C = {parent(x) for x in r.get("candidates", [])}
        P = {parent(m["technique_id"]) for m in r.get("mappings", [])}
        for g in G:
            t["gold"] += 1
            if g not in C:
                t["not_in_candidates"] += 1; miss_ret[g] += 1
            elif g not in P:
                t["in_candidates_not_chosen"] += 1; miss_sel[g] += 1
            else:
                t["found"] += 1; hit[g] += 1
        for p in P:
            t["predicted"] += 1
            if p not in G:
                t["false_positive"] += 1; fp[p] += 1
    g, pr = t["gold"], t["predicted"]
    pc = lambda x, n: f"{100 * x / n:5.1f}%" if n else "  n/a"
    print(f"reports x runs: {len(rows)} | gold techniques: {g} | predicted: {pr}")
    print("\nWhat happened to the gold techniques")
    print(f"  found                           {t['found']:5}  {pc(t['found'], g)}   (this is recall)")
    print(f"  in the list, but not chosen     {t['in_candidates_not_chosen']:5}  {pc(t['in_candidates_not_chosen'], g)}   <- reasoning misses")
    print(f"  never in the candidate list     {t['not_in_candidates']:5}  {pc(t['not_in_candidates'], g)}   <- retrieval misses")
    print(f"  best recall if reasoning were perfect: {pc(g - t['not_in_candidates'], g)}")
    print("\nWhat happened to the predictions")
    print(f"  correct                         {pr - t['false_positive']:5}  {pc(pr - t['false_positive'], pr)}   (this is precision)")
    print(f"  not in the answer key           {t['false_positive']:5}  {pc(t['false_positive'], pr)}   <- some may be valid but unlabelled")
    for title, cnt in (("Most often never in the candidate list", miss_ret), ("Most often in the list but not chosen", miss_sel), ("Most frequent false positives", fp)):
        print(f"\n{title}:")
        for k, v in cnt.most_common(a.top):
            print(f"  {k:8} x{v}")


if __name__ == "__main__":
    main()

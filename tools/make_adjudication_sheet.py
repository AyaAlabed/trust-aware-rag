"""Builds a BLIND sheet for judging whether 'false positives' are really wrong.  FREE: no API calls.

Usage (from the project root):
    python tools/make_adjudication_sheet.py --runs results/tune_train_s3_v2_k60 --split train --n-fp 60 --n-tp 20
Writes adjudication/sheet.csv (what you fill in) and adjudication/key.csv (keep it closed until you finish).
The sheet mixes answers that ARE in the answer key (controls) with answers that are NOT, in random order,
so you cannot tell which is which.  Refuses test splits and test-run folders.
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path


def parent(i):
    return str(i).split(".")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--split", default="train", choices=["train", "dev"])
    ap.add_argument("--run-index", type=int, default=0)
    ap.add_argument("--n-fp", type=int, default=60)
    ap.add_argument("--n-tp", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="adjudication")
    a = ap.parse_args()
    if "test" in Path(a.runs).name.lower():
        sys.exit("Refusing to read a test-run folder.")
    f = Path(a.runs) / f"results_run{a.run_index}.jsonl"
    if not f.exists():
        sys.exit(f"Not found: {f}")
    names = {t["id"]: t["name"] for t in json.loads(Path("data/processed/techniques.json").read_text())}
    fps, tps = [], []
    for line in open(f, encoding="utf8"):
        if not line.strip():
            continue
        r = json.loads(line); G = {parent(x) for x in r["gold"]}; seen = set()
        for m in r.get("mappings", []):
            p = parent(m["technique_id"])
            if p in seen:
                continue
            seen.add(p)
            item = (r["doc"], m["technique_id"], names.get(m["technique_id"], names.get(p, "?")), m.get("evidence_quote", "").replace("\n", " ")[:400])
            (tps if p in G else fps).append(item)
    rng = random.Random(a.seed)
    pick = [(x, 0) for x in rng.sample(fps, min(a.n_fp, len(fps)))] + [(x, 1) for x in rng.sample(tps, min(a.n_tp, len(tps)))]
    rng.shuffle(pick)
    out = Path(a.out); out.mkdir(exist_ok=True)
    with open(out / "sheet.csv", "w", newline="", encoding="utf8") as s, open(out / "key.csv", "w", newline="", encoding="utf8") as k:
        ws, wk = csv.writer(s), csv.writer(k)
        ws.writerow(["item", "report_file", "technique", "technique_name", "model_quote", "verdict_Y_N_U", "note"])
        wk.writerow(["item", "report", "technique", "in_answer_key"])
        for i, ((doc, tid, name, quote), labelled) in enumerate(pick, 1):
            ws.writerow([i, f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{doc}.txt", tid, name, quote, "", ""]); wk.writerow([i, doc, tid, labelled])
    print(f"false positives available: {len(fps)} | controls available: {len(tps)} | items written: {len(pick)}")
    print(f"sheet: {out / 'sheet.csv'}   key (do not open yet): {out / 'key.csv'}")
    print("Rule: Y = the report itself describes the attacker doing something that fits this technique. N = it does not. U = unsure.")


if __name__ == "__main__":
    main()

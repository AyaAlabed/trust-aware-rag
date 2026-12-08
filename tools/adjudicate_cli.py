"""Interactive judging of the blind sheet.  FREE.

Usage:  python tools/adjudicate_cli.py
Shows each unrated item with the passage of the report around the model's quote, asks for Y / N / U,
and saves after every answer.  s = skip for now, q = quit (progress is kept).
It never shows whether an answer is in the answer key.
"""
import argparse
import csv
import json
import re
from pathlib import Path


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


def context(path, quote, width=380):
    try:
        text = squash(Path(path).read_text(errors="ignore"))
    except Exception:
        return "(report file not found)"
    q = squash(quote)
    i = text.find(q[:80]) if q else -1
    if i < 0 and q:
        i = text.lower().find(q[:60].lower())
    if i < 0:
        return "(the quote was not found in the text: open the report file and look)"
    a, b = max(0, i - width), min(len(text), i + len(q) + width)
    return ("..." if a else "") + text[a:b] + ("..." if b < len(text) else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default="adjudication/sheet.csv")
    a = ap.parse_args()
    path = Path(a.sheet)
    rows = list(csv.DictReader(open(path, encoding="utf8")))
    fields = list(rows[0].keys())
    desc = {}
    try:
        for t in json.loads(Path("data/processed/techniques.json").read_text()):
            desc[t["id"]] = squash(str(t.get("description", t.get("desc", ""))))[:350]
    except Exception:
        pass
    todo = [r for r in rows if not r["verdict_Y_N_U"].strip()]
    print(f"{len(todo)} items still without a verdict (of {len(rows)}).  Y = report describes it, N = it does not, U = unsure, s = skip, q = quit\n")
    for n, r in enumerate(todo, 1):
        print("=" * 100)
        print(f"item {r['item']}   ({n} of {len(todo)} left)   report: {Path(r['report_file']).name}")
        print(f"TECHNIQUE: {r['technique']}  {r['technique_name']}")
        if desc.get(r["technique"]):
            print(f"MEANING:   {desc[r['technique']]}")
        print(f"MODEL QUOTE: {r['model_quote']}")
        print(f"\nIN THE REPORT: {context(r['report_file'], r['model_quote'])}\n")
        while True:
            v = input("Does the report describe the attacker doing this?  [y/n/u/s/q] ").strip().lower()
            if v in ("y", "n", "u", "s", "q"):
                break
        if v == "q":
            break
        if v != "s":
            r["verdict_Y_N_U"] = v.upper()
            with open(path, "w", newline="", encoding="utf8") as f:
                w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    done = sum(1 for r in rows if r["verdict_Y_N_U"].strip())
    print(f"\nsaved. {done} of {len(rows)} items have a verdict.")


if __name__ == "__main__":
    main()

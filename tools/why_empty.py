"""Why did some reports end with no answers?  FREE: reads the call log and the cached replies, no API calls.

Usage (from the project root):
    python tools/why_empty.py results/tune_train_s3_v2_k60_sonnet
For every first-round reasoner reply (tag "reason1") it checks whether the reply can be read as JSON with a
non-empty "mappings" list, and prints the reasons for failures with short examples.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path


def classify(text):
    m = re.search(r"\{.*\}", text, re.DOTALL)          # same rule as parse_v2 in pack_systems.py
    if not m:
        return "no JSON braces in the reply (prose only)", ""
    try:
        data = json.loads(m.group(0))
    except Exception as e:
        return "text found but it is not valid JSON", str(e)[:120]
    if not isinstance(data, dict) or "mappings" not in data:
        return 'valid JSON but no "mappings" key', ""
    if not isinstance(data["mappings"], list):
        return '"mappings" is not a list', ""
    if len(data["mappings"]) == 0:
        return 'valid JSON with an EMPTY "mappings" list', ""
    return "ok", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--show", type=int, default=2, help="examples to print per failure type")
    a = ap.parse_args()
    log = Path(a.folder) / "calls.jsonl"
    if not log.exists():
        sys.exit(f"No calls.jsonl in {a.folder}")
    sys.path.insert(0, "src")
    try:
        from systems.llm_client import CACHE_DIR
    except Exception as e:
        sys.exit(f"Could not import CACHE_DIR from src/systems/llm_client.py: {e}")
    rows = [json.loads(l) for l in open(log, encoding="utf8") if l.strip()]
    rows = [r for r in rows if "reason1" in r.get("tag", "")]
    kinds, stops, shown = Counter(), Counter(), Counter()
    missing = 0
    for r in rows:
        f = Path(CACHE_DIR) / f"{r['cache_key']}.json"
        if not f.exists():
            missing += 1
            continue
        rec = json.loads(f.read_text())
        kind, err = classify(rec.get("text", ""))
        kinds[kind] += 1; stops[rec.get("stop_reason")] += 1
        if kind != "ok" and shown[kind] < a.show:
            shown[kind] += 1
            t = rec.get("text", "")
            print(f"--- {r['tag']}  |  stop_reason: {rec.get('stop_reason')}  |  output tokens: {rec.get('output_tokens')}")
            if err:
                print(f"    JSON error: {err}")
            print(f"    starts: {t[:260]!r}")
            print(f"    ends:   {t[-160:]!r}")
    print(f"\nfirst-round reasoner replies checked: {sum(kinds.values())}  (cache files missing: {missing})")
    for k, v in kinds.most_common():
        print(f"  {v:4}  {k}")
    print("stop reasons:", dict(stops))


if __name__ == "__main__":
    main()

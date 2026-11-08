"""Build the TRAM evaluation set from the sentence-level source data.
Usage: python src/data/build_tram_eval.py
Writes data/processed/tram_eval.json (reports, gold labels, era list) and data/processed/tram_subsample.json.
Reports are reassembled from sentences; the 'title: ... url: ...' header is removed, so the identity of the
source report is not visible to the model (the same treatment as for AnnoCTR)."""
import json
import random
import re
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leak_guard  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data/raw/tram/data/tram2-data/multi_label.json"
ATT = ROOT / "data/raw/tram/data/attack/enterprise-attack.json"
MAP = {"T1562.001": "T1685", "T1574.002": "T1574.001"}   # same reconciliation as in tram_truth.json
HEADER = re.compile(r"^title:\s.*?\surl:\s\S+\s*")
SEED, SUB_N = 13, 40
EXPECTED = {"reports": 149, "pairs": 1653, "distinct labels": 50, "labelled sentences": 4070, "sentences": 19178}


def main():
    rows = json.loads(SRC.read_text())
    by = OrderedDict()
    for r in rows:
        by.setdefault(r["doc_title"], []).append(r)
    v20 = {t["id"] for t in json.loads((ROOT / "data/processed/techniques.json").read_text())}
    reports, unknown, header_removed = {}, set(), 0
    for title, rs in by.items():
        sents = [r["sentence"] for r in rs]
        labels = set()
        for r in rs:
            for l in r["labels"]:
                l = MAP.get(l, l)
                (labels if l in v20 else unknown).add(l)
        if not labels:
            continue
        text = " ".join(s.strip() for s in sents if s.strip())
        head = HEADER.match(text[:1500])          # the title may be split over several source sentences
        if head:
            text = text[head.end():]
            header_removed += 1
        reports[title] = {"text": text, "gold": sorted(labels), "n_sentences": len(rs), "n_words": len(text.split())}

    att = json.loads(ATT.read_text())["objects"]
    era = set()
    for o in att:
        if o.get("type") == "attack-pattern" and not o.get("revoked") and not o.get("x_mitre_deprecated"):
            for ref in o.get("external_references", []):
                if ref.get("source_name") == "mitre-attack":
                    era.add(ref["external_id"])
    era |= set(MAP.values())
    gold_all = {g for r in reports.values() for g in r["gold"]}

    ev = leak_guard.load_evidence()
    leaky = {t: len(ids) for t in reports for ids in [leak_guard.leaky_for_tram(t, ev)] if ids}
    sub = random.Random(SEED).sample(sorted(reports), SUB_N)

    out = {"source": "TRAM tram2-data multi_label.json (commit pinned in configs/datasets.json)", "era_ids": sorted(era),
           "label_map": MAP, "reports": reports, "leaky_reports": leaky}
    (ROOT / "data/processed/tram_eval.json").write_text(json.dumps(out))
    (ROOT / "data/processed/tram_subsample.json").write_text(json.dumps(sorted(sub)))

    got = {"reports": len(reports), "pairs": sum(len(r["gold"]) for r in reports.values()), "distinct labels": len(gold_all),
           "labelled sentences": sum(1 for r in rows if r["labels"]), "sentences": len(rows)}
    print("Check against the counts reported in the data chapter:")
    ok = True
    for k, v in EXPECTED.items():
        flag = "ok" if got[k] == v else "MISMATCH"
        ok &= got[k] == v
        print(f"  {k:20} expected {v:6} | built {got[k]:6} | {flag}")
    words = sorted(r["n_words"] for r in reports.values())
    leftover = sum(1 for r in reports.values() if "url:" in r["text"][:300].lower() or r["text"][:300].lower().startswith("title:"))
    print(f"Header removed from {header_removed} of {len(reports)} reports | reports still showing a header: {leftover}")
    print(f"Words per report: median {words[len(words) // 2]}, max {words[-1]}")
    print(f"Era (TRAM ATT&CK file): {len(era)} technique ids; gold labels outside the era: {sorted(gold_all - era)}")
    print(f"Labels dropped because they do not exist in ATT&CK v20: {sorted(unknown)}")
    print(f"Reports whose title appears in an ATT&CK citation (leakage, lower bound): {len(leaky)} of {len(reports)}")
    print(f"Subsample for the budget-limited conditions: {len(sub)} reports (seed {SEED})")
    print("ALL COUNTS MATCH" if ok else "WARNING: counts differ from the data chapter - send me this output")


if __name__ == "__main__":
    main()

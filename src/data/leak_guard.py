"""Find evidence snippets that cite the very report being analysed (answer leakage).
ATT&CK's procedure examples were written by analysts who read public reports and mapped them
to techniques. If a test report is one of those cited reports, its evidence holds the answer.
Usage: python src/data/leak_guard.py   (prints a report; no files are changed)"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def load_evidence():
    lines = (ROOT / "data/processed/evidence.jsonl").read_text().splitlines()
    return [json.loads(l) for l in lines if l.strip()]


def annoctr_key(doc_id):
    m = re.match(r"^[a-z0-9]+_[0-9]{4}-[0-9]{2}-[0-9]{2}_(.+)$", doc_id)
    return (m.group(1) if m else doc_id)[:28].lower()


def leaky_for_annoctr(doc_id, evidence):
    """ev_ids whose cited URL contains the start of this report's title slug."""
    key = annoctr_key(doc_id)
    return {e["ev_id"] for e in evidence for s in e["sources"]
            if s.get("url") and key in s["url"].lower()}


def leaky_for_tram(title, evidence):
    """ev_ids whose citation text contains the start of this report's title."""
    key = norm(title)[:45]
    if len(key) < 20:
        return set()
    return {e["ev_id"] for e in evidence for s in e["sources"] if key in norm(s.get("citation"))}


def main():
    ev = load_evidence()
    truth = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())["splits"]
    print("AnnoCTR reports whose own text is cited by ATT&CK evidence:")
    total = leaky = 0
    for split in ("train", "dev", "test"):
        for doc in sorted(truth[split]):
            total += 1
            ids = leaky_for_annoctr(doc, ev)
            if ids:
                leaky += 1
                print(f"  [{split}] {doc[:60]} -> {len(ids)} evidence snippets")
    print(f"  => {leaky} of {total} labelled AnnoCTR reports")
    tram = json.loads((ROOT / "data/processed/tram_truth.json").read_text())["report_labels"]
    t_leaky = 0
    print("TRAM reports whose title appears in an ATT&CK citation:")
    for title in sorted(tram):
        ids = leaky_for_tram(title, ev)
        if ids:
            t_leaky += 1
            print(f"  {title[:70]} -> {len(ids)} evidence snippets")
    print(f"  => {t_leaky} of {len(tram)} TRAM reports")
    print("(heuristic title/URL matching: it can miss some overlaps, so treat these as lower bounds)")


if __name__ == "__main__":
    main()

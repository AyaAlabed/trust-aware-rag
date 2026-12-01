"""Systems 1 and 2 run on evidence packs (condition C1: evidence left as it is).
  --system standard : retrieve candidates -> attach evidence packs -> Reasoner
  --system agentic  : Planner -> multi-query retrieval -> packs -> Reasoner -> (follow-ups -> Reasoner)"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import leak_guard  # noqa: E402
from retrieval.agentic_retrieval import add_followups, first_round, make_cands  # noqa: E402
from retrieval.evidence import EvidenceStore, attach_packs, pack_tags  # noqa: E402
from retrieval.retriever import Retriever, chunks_of, clean_text, era_ids  # noqa: E402
from systems.agentic_rag import PLAN_SYSTEM, REASON1_SYSTEM, parse_list  # noqa: E402
from systems.llm_client import call_llm  # noqa: E402
from systems.standard_rag import (MAX_CHARS, SYSTEM_PROMPT, all_ids,  # noqa: E402
                                  check_mappings, parent_prf)

ROOT = Path(__file__).resolve().parents[2]

# Shared prompt core, version 2: the System-1 core plus the evidence rule and an evidence_ids field.
_FMT_OLD = '{"mappings": [{"technique_id": "T1059", "evidence_quote": "...", "confidence": 0.8}]}'
_FMT_NEW = ('{"mappings": [{"technique_id": "T1059", "evidence_quote": "...", '
            '"evidence_ids": ["T1059#1"], "confidence": 0.8}]}')
_EXTRA = ("- Each candidate comes with reference evidence from ATT&CK: example statements tagged "
          "like T1059#1, each with the source it cites. Use the report together with this "
          "evidence to decide. In evidence_ids, list the tags of the evidence you relied on.\n")
assert SYSTEM_PROMPT.count(_FMT_OLD) == 1 and SYSTEM_PROMPT.count("- Respond with JSON only") == 1
SYSTEM_V2 = (SYSTEM_PROMPT.replace(_FMT_OLD, _FMT_NEW)
             .replace("- Respond with JSON only", _EXTRA + "- Respond with JSON only"))
REASON1_V2 = SYSTEM_V2 + REASON1_SYSTEM[len(SYSTEM_PROMPT):]   # + the follow-up-queries rule


def build_pack_prompt(report_text, cands):
    lines = []
    for c in cands:
        line = f"{c['id']} | {c['name']}: {c['description']}"
        if c.get("subs"):
            line += " | Sub-techniques: " + "; ".join(f"{s['id']} {s['name']}" for s in c["subs"])
        lines.append(line)
        for e in c.get("evidence", []):
            lines.append(f"    {e['tag']} [{e['actor']}; source: {e['source']}; "
                         f"technique {e['technique_id']}]: {e['text']}")
    return ("CANDIDATE TECHNIQUES WITH EVIDENCE:\n" + "\n".join(lines) +
            "\n\nREPORT:\n" + report_text)


def _parse_v2_strict(text):
    """Return (mappings, parse_ok). Keeps evidence_ids. Never raises."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return [], False
    try:
        items = json.loads(m.group(0))["mappings"]
        assert isinstance(items, list)
    except Exception:
        return [], False
    out = []
    for it in items:
        if not isinstance(it, dict) or "technique_id" not in it:
            continue
        try:
            conf = min(1.0, max(0.0, float(it.get("confidence", 0))))
        except (TypeError, ValueError):
            conf = 0.0
        ev = it.get("evidence_ids", [])
        ev = [str(x).strip() for x in ev] if isinstance(ev, list) else []
        out.append({"technique_id": str(it["technique_id"]).strip(),
                    "evidence_quote": str(it.get("evidence_quote", "")),
                    "evidence_ids": ev, "confidence": conf})
    return out, True


_LENIENT_ITEM = re.compile(r'\{\s*"technique_id"\s*:\s*"(?P<tid>[^"]+)"\s*,\s*"evidence_quote"\s*:\s*"(?P<q>.*?)"\s*,\s*"evidence_ids"\s*:\s*\[(?P<ids>[^\]]*)\]\s*,\s*"confidence"\s*:\s*(?P<c>[0-9.]+)\s*\}', re.DOTALL)


def parse_v2(text):
    """Strict reading first (unchanged). If the reply is not valid JSON, recover the mappings with a tolerant reader."""
    out, ok = _parse_v2_strict(text)
    if ok:
        return out, ok
    rec = []
    for m in _LENIENT_ITEM.finditer(text):
        try:
            conf = min(1.0, max(0.0, float(m.group("c"))))
        except ValueError:
            conf = 0.0
        rec.append({"technique_id": m.group("tid").strip(), "evidence_quote": m.group("q"),
                    "evidence_ids": re.findall(r'"([^"]+)"', m.group("ids")), "confidence": conf})
    return (rec, True) if rec else ([], False)


def check_evidence_ids(mappings, cands):
    tags = pack_tags(cands)
    for m in mappings:
        ids = m["evidence_ids"]
        parent = m["technique_id"].split(".")[0]
        m["evidence_ids_valid"] = bool(ids) and all(i in tags for i in ids)
        m["evidence_ids_on_topic"] = bool(ids) and all(i in tags and i.startswith(parent + "#")
                                                       for i in ids)
    return mappings


def run_pack_report(system, retr, store, ev_records, doc_id, raw_text, run_idx, k, model,
                    log_path, n_examples=2):
    text = clean_text(raw_text)
    truncated = len(text) > MAX_CHARS
    text = text[:MAX_CHARS]
    exclude = leak_guard.leaky_for_annoctr(doc_id, ev_records)   # evidence that cites this report
    chunks = chunks_of(text)
    ce = retr.model.encode(chunks, batch_size=32, normalize_embeddings=True,
                           show_progress_bar=False)
    calls, queries, follow, plan_ok, rounds = [], [], [], True, 1

    if system == "standard":
        cands = retr.candidates_parents(text, k=k)
        attach_packs(cands, ce, store, exclude, n_examples)
        rec = call_llm(SYSTEM_V2, build_pack_prompt(text, cands), model, 6000, run_idx,
                       log_path, f"pack_standard|{doc_id}")
        calls.append(rec)
        mappings, ok = parse_v2(rec["text"])
    else:
        rec = call_llm(PLAN_SYSTEM, "REPORT:\n" + text, model, 3000, run_idx, log_path,
                       f"pack_agentic|plan|{doc_id}")
        calls.append(rec)
        queries, plan_ok = parse_list(rec["text"], "behaviours", 12)
        cand_ids, scores = first_round(retr, chunks, queries, k)
        cands = attach_packs(make_cands(retr, cand_ids, scores), ce, store, exclude, n_examples)
        rec = call_llm(REASON1_V2, build_pack_prompt(text, cands), model, 8000, run_idx,
                       log_path, f"pack_agentic|reason1|{doc_id}")
        calls.append(rec)
        mappings, ok = parse_v2(rec["text"])
        follow, _ = parse_list(rec["text"], "follow_up_queries", 5)
        if ok and follow:
            new_ids, scores = add_followups(retr, cand_ids, follow, k, scores)
            if new_ids != cand_ids:
                cands = attach_packs(make_cands(retr, new_ids, scores), ce, store, exclude,
                                     n_examples)
                rec = call_llm(SYSTEM_V2, build_pack_prompt(text, cands), model, 8000,
                               run_idx, log_path, f"pack_agentic|reason2|{doc_id}")
                calls.append(rec)
                mappings, ok = parse_v2(rec["text"])
                rounds = 2

    mappings = check_mappings(mappings, text, set(all_ids(cands)))
    mappings = check_evidence_ids(mappings, cands)
    return {"system": f"pack_{system}", "condition": "C1", "doc": doc_id, "run_idx": run_idx,
            "k": k, "model": model, "plan_queries": queries, "plan_ok": plan_ok,
            "follow_up_queries": follow, "rounds": rounds, "leak_excluded": len(exclude),
            "candidates": all_ids(cands), "mappings": mappings, "parse_ok": ok,
            "truncated": truncated,
            "stop_reason": ("max_tokens" if any(c["stop_reason"] == "max_tokens" for c in calls)
                            else "end_turn"),
            "n_calls": len(calls), "input_tokens": sum(c["input_tokens"] for c in calls),
            "output_tokens": sum(c["output_tokens"] for c in calls),
            "cached": all(c["cached"] for c in calls)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=["standard", "agentic"])
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--era", default="none", choices=["none", "annoctr"])
    ap.add_argument("--out", default="results/pack_smoke")
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if a.split == "test" and not a.allow_test:
        sys.exit("The test split is locked. Tune on train/dev only. "
                 "Use --allow-test only for the final frozen run.")

    gold = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())["splits"][a.split]
    docs = sorted(gold)[: a.n]
    out_dir = ROOT / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "calls.jsonl"
    allowed = era_ids() if a.era == "annoctr" else None
    retr = Retriever(allowed_ids=allowed)
    store = EvidenceStore(allowed_ids=allowed)
    ev_records = store.records

    rows = []
    for d in docs:
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        r = run_pack_report(a.system, retr, store, ev_records, d, raw, a.run, a.k, a.model, log_path)
        r["gold"], r["era"] = gold[d], a.era
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold[d])
        gp = {g.split(".")[0] for g in gold[d]}
        r["cand_recall"] = len(gp & {i.split(".")[0] for i in r["candidates"]}) / len(gp)
        rows.append(r)
        print(f"{d[:42]:42} | gold {len(gp):2} pred {len(pred):2} | P {r['parent_p']:.2f} "
              f"R {r['parent_r']:.2f} F1 {r['parent_f1']:.2f} | cand.recall {r['cand_recall']:.2f} | "
              f"calls {r['n_calls']} | tok {r['input_tokens']}/{r['output_tokens']}"
              f"{' (cached)' if r['cached'] else ''}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    ms = [m for r in rows for m in r["mappings"]]
    print(f"\nmean parent F1 {sum(r['parent_f1'] for r in rows) / n:.3f} | "
          f"mean candidate recall {sum(r['cand_recall'] for r in rows) / n:.3f} | "
          f"tokens in/out {sum(r['input_tokens'] for r in rows)}/{sum(r['output_tokens'] for r in rows)}")
    print("parse failures:", sum(1 for r in rows if not r["parse_ok"]),
          "| quotes not exact:", sum(1 for m in ms if not m["quote_in_report"]),
          "| mappings citing valid evidence tags:", sum(1 for m in ms if m["evidence_ids_valid"]),
          "of", len(ms), "| cut-off calls:", sum(1 for r in rows if r["stop_reason"] == "max_tokens"))


if __name__ == "__main__":
    main()

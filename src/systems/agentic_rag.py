"""System 2: Agentic RAG.
report -> Planner -> multi-query retrieval -> Reasoner -> (follow-up retrieval -> Reasoner)."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.agentic_retrieval import add_followups, first_round, make_cands  # noqa: E402
from retrieval.retriever import Retriever, chunks_of, clean_text, era_ids  # noqa: E402
from systems.llm_client import call_llm  # noqa: E402
from systems.standard_rag import (MAX_CHARS, SYSTEM_PROMPT, all_ids,  # noqa: E402
                                  build_user_prompt, check_mappings, parent_prf,
                                  parse_output)

ROOT = Path(__file__).resolve().parents[2]

PLAN_SYSTEM = """You are a cyber threat intelligence analyst. Read the threat report and list the distinct attacker behaviours it describes (what the attackers or their malware do, for example delivery, execution, persistence, defence evasion, credential access, discovery, lateral movement, command and control, exfiltration, impact, resource development).
For each behaviour write one short search query (6 to 15 words) in plain technical language that could be matched against MITRE ATT&CK technique descriptions.
Respond with JSON only: {"behaviours": [{"query": "..."}]}
List at most 12 behaviours."""

# Round-1 reasoning prompt = the shared prompt core + one extra rule (follow-up queries).
REASON1_SYSTEM = SYSTEM_PROMPT + """
- In this step the JSON must ALSO contain a field "follow_up_queries": up to 5 short search queries (6 to 15 words) describing behaviours in the report that NONE of the candidates fits. Use an empty list if every behaviour is covered. Format: {"mappings": [...], "follow_up_queries": ["..."]}"""


def parse_list(text, key, limit):
    """Pull a list of query strings out of a JSON answer. Returns (queries, ok). Never raises."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return [], False
    try:
        items = json.loads(m.group(0))[key]
        assert isinstance(items, list)
    except Exception:
        return [], False
    out = []
    for it in items:
        q = it.get("query") if isinstance(it, dict) else it
        if isinstance(q, str) and q.strip():
            out.append(q.strip())
    return out[:limit], True


def run_report_agentic(retr, doc_id, raw_text, run_idx, k, model, log_path):
    text = clean_text(raw_text)
    truncated = len(text) > MAX_CHARS
    text = text[:MAX_CHARS]
    calls = []

    # 1. Planner: which behaviours does the report describe?
    rec = call_llm(PLAN_SYSTEM, "REPORT:\n" + text, model, 3000, run_idx, log_path,
                   f"agentic_rag|plan|{doc_id}")
    calls.append(rec)
    queries, plan_ok = parse_list(rec["text"], "behaviours", 12)

    # 2. Retrieval round 1: planner queries + report chunks, same candidate budget k as System 1
    cand_ids, scores = first_round(retr, chunks_of(text), queries, k)
    cands = make_cands(retr, cand_ids, scores)

    # 3. Reasoner, round 1
    rec = call_llm(REASON1_SYSTEM, build_user_prompt(text, cands), model, 8000, run_idx,
                   log_path, f"agentic_rag|reason1|{doc_id}")
    calls.append(rec)
    mappings, ok = parse_output(rec["text"])
    follow, _ = parse_list(rec["text"], "follow_up_queries", 5)
    rounds = 1

    # 4. Optional second round: retrieve for uncovered behaviours, then decide again
    if ok and follow:
        new_ids, scores = add_followups(retr, cand_ids, follow, k, scores)
        if new_ids != cand_ids:
            cand_ids = new_ids
            cands = make_cands(retr, cand_ids, scores)
            rec = call_llm(SYSTEM_PROMPT, build_user_prompt(text, cands), model, 8000,
                           run_idx, log_path, f"agentic_rag|reason2|{doc_id}")
            calls.append(rec)
            mappings, ok = parse_output(rec["text"])
            rounds = 2

    mappings = check_mappings(mappings, text, set(all_ids(cands)))
    return {"system": "agentic_rag", "doc": doc_id, "run_idx": run_idx, "k": k,
            "model": model, "plan_queries": queries, "plan_ok": plan_ok,
            "follow_up_queries": follow, "rounds": rounds,
            "candidates": all_ids(cands), "mappings": mappings, "parse_ok": ok,
            "truncated": truncated,
            "stop_reason": ("max_tokens" if any(c["stop_reason"] == "max_tokens" for c in calls)
                            else "end_turn"),
            "n_calls": len(calls),
            "input_tokens": sum(c["input_tokens"] for c in calls),
            "output_tokens": sum(c["output_tokens"] for c in calls),
            "cached": all(c["cached"] for c in calls)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--era", default="none", choices=["none", "annoctr"])
    ap.add_argument("--out", default="results/agentic_smoke")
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
    retr = Retriever(allowed_ids=era_ids() if a.era == "annoctr" else None)

    rows = []
    for d in docs:
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        r = run_report_agentic(retr, d, raw, a.run, a.k, a.model, log_path)
        r["gold"], r["era"] = gold[d], a.era
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold[d])
        gp = {g.split(".")[0] for g in gold[d]}
        r["cand_recall"] = len(gp & {i.split(".")[0] for i in r["candidates"]}) / len(gp)
        rows.append(r)
        print(f"{d[:42]:42} | gold {len(gp):2} pred {len(pred):2} | P {r['parent_p']:.2f} "
              f"R {r['parent_r']:.2f} F1 {r['parent_f1']:.2f} | cand.recall {r['cand_recall']:.2f} | "
              f"rounds {r['rounds']} calls {r['n_calls']} | tok {r['input_tokens']}/{r['output_tokens']}"
              f"{' (cached)' if r['cached'] else ''}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    print(f"\nmean parent F1 {sum(r['parent_f1'] for r in rows) / n:.3f} | "
          f"mean candidate recall {sum(r['cand_recall'] for r in rows) / n:.3f} | "
          f"2nd round used in {sum(1 for r in rows if r['rounds'] == 2)}/{n} reports | "
          f"tokens in/out {sum(r['input_tokens'] for r in rows)}/{sum(r['output_tokens'] for r in rows)}")
    print("parse failures:", sum(1 for r in rows if not r["parse_ok"]),
          "| planner parse failures:", sum(1 for r in rows if not r["plan_ok"]),
          "| quotes not exact:", sum(1 for r in rows for m in r["mappings"] if not m["quote_in_report"]))


if __name__ == "__main__":
    main()

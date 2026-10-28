"""System 1: Standard RAG.  report -> retrieval -> LLM -> ATT&CK mapping."""
import argparse
from difflib import SequenceMatcher
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.retriever import Retriever, clean_text, era_ids  # noqa: E402
from systems.llm_client import call_llm  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAX_CHARS = 80000

# Shared prompt core: all three systems will use this same wording.
SYSTEM_PROMPT = """You are a cyber threat intelligence analyst who maps threat reports to MITRE ATT&CK (Enterprise) techniques.
Rules:
- Choose ONLY from the candidate techniques provided. Each candidate may list its sub-techniques after it; use a sub-technique ID only if the report supports that specific sub-technique, otherwise use the technique ID.
- Only include techniques that the report supports.
- For each technique you choose, give one verbatim quote (copied exactly from the report) that supports it.
- confidence is a number from 0 to 1.
- Respond with JSON only, in exactly this format:
{"mappings": [{"technique_id": "T1059", "evidence_quote": "...", "confidence": 0.8}]}
- If no candidate is supported, respond with {"mappings": []}."""


def build_user_prompt(report_text, candidates):
    lines = []
    for c in candidates:
        line = f"{c['id']} | {c['name']}: {c['description']}"
        if c.get("subs"):
            line += " | Sub-techniques: " + "; ".join(f"{s['id']} {s['name']}" for s in c["subs"])
        lines.append(line)
    return ("CANDIDATE TECHNIQUES:\n" + "\n".join(lines) +
            "\n\nREPORT:\n" + report_text)


def parse_output(text):
    """Return (mappings, parse_ok). Never raises."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return [], False
    try:
        data = json.loads(m.group(0))
        items = data["mappings"]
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
        out.append({"technique_id": str(it["technique_id"]).strip(),
                    "evidence_quote": str(it.get("evidence_quote", "")),
                    "confidence": conf})
    return out, True


_TYPO = {0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-",
         ord("*"): None, ord("`"): None}


def _norm_old(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def _norm(s):
    """Ignore whitespace, case, curly quotes, dashes and markdown emphasis marks."""
    return _norm_old(s.translate(_TYPO))


def quote_match(quote, report_norm):
    """Share of the quote's characters found in the best-matching passage of the report
    (0 to 1). Used for quotes that are not an exact copy."""
    q = _norm(quote)
    if not q:
        return 0.0
    sm = SequenceMatcher(None, report_norm, q, autojunk=False)
    m = sm.find_longest_match(0, len(report_norm), 0, len(q))
    if m.size < 12:
        return 0.0
    start = max(0, m.a - m.b - 20)
    end = max(start, m.a - m.b + len(q) + 20)
    sm2 = SequenceMatcher(None, report_norm[start:end], q, autojunk=False)
    return round(min(1.0, sum(b.size for b in sm2.get_matching_blocks()) / len(q)), 3)


def check_mappings(mappings, report_text, candidate_ids):
    """Flag mappings that are outside the candidates or whose quote is not in the report."""
    rt = _norm(report_text)
    for m in mappings:
        m["in_candidates"] = m["technique_id"] in candidate_ids
        q = _norm(m["evidence_quote"])
        m["quote_in_report"] = bool(q) and q in rt
        m["quote_match"] = 1.0 if m["quote_in_report"] else quote_match(m["evidence_quote"], rt)
    return mappings


def get_candidates(retriever, text, k, mode):
    return (retriever.candidates_parents(text, k=k) if mode == "parents"
            else retriever.candidates(text, k=k))


def all_ids(cands):
    return [i for c in cands for i in [c["id"]] + [s["id"] for s in c.get("subs", [])]]


def run_report(retriever, doc_id, raw_text, run_idx, k, model, log_path, max_tokens=4000,
               mode="entries"):
    text = clean_text(raw_text)
    truncated = len(text) > MAX_CHARS
    text = text[:MAX_CHARS]
    cands = get_candidates(retriever, text, k, mode)
    ids = all_ids(cands)
    rec = call_llm(SYSTEM_PROMPT, build_user_prompt(text, cands), model,
                   max_tokens, run_idx, log_path, tag=f"standard_rag|{doc_id}")
    mappings, ok = parse_output(rec["text"])
    mappings = check_mappings(mappings, text, set(ids))
    return {"system": "standard_rag", "doc": doc_id, "run_idx": run_idx, "k": k, "mode": mode,
            "model": model, "model_returned": rec["model_returned"],
            "candidates": ids, "mappings": mappings,
            "parse_ok": ok, "truncated": truncated, "stop_reason": rec["stop_reason"],
            "input_tokens": rec["input_tokens"], "output_tokens": rec["output_tokens"],
            "cached": rec["cached"]}


def parent_prf(pred_ids, gold_ids):
    """Parent-technique precision / recall / F1 (AnnoCTR is labelled at parent level)."""
    p = {i.split(".")[0] for i in pred_ids}
    g = {i.split(".")[0] for i in gold_ids}
    tp = len(p & g)
    prec = tp / len(p) if p else 0.0
    rec = tp / len(g) if g else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return prec, rec, f1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--k", type=int, default=None)
    ap.add_argument("--mode", default="parents", choices=["parents", "entries"])
    ap.add_argument("--era", default="none", choices=["none", "annoctr"],
                    help="annoctr = only ATT&CK techniques that existed when AnnoCTR was annotated")
    ap.add_argument("--dry-run", action="store_true",
                    help="no API calls: show candidate recall and prompt size only")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--out", default="results/standard_rag_smoke")
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    a.k = a.k or (60 if a.mode == "parents" else 40)
    if a.split == "test" and not a.allow_test:
        sys.exit("The test split is locked. Tune on train/dev only. "
                 "Use --allow-test only for the final frozen run.")

    truth = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())
    gold = truth["splits"][a.split]
    docs = sorted(gold)[: a.n]
    out_dir = ROOT / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "calls.jsonl"

    retr = Retriever(allowed_ids=era_ids() if a.era == "annoctr" else None)
    rows = []
    if a.dry_run:
        recs, toks = [], []
        for d in docs:
            raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
            text = clean_text(raw)[:MAX_CHARS]
            cands = get_candidates(retr, text, a.k, a.mode)
            gp = {g.split(".")[0] for g in gold[d]}
            rc = len(gp & {i.split(".")[0] for i in all_ids(cands)}) / len(gp)
            approx = (len(SYSTEM_PROMPT) + len(build_user_prompt(text, cands))) // 4
            recs.append(rc)
            toks.append(approx)
            print(f"{d[:45]:45} | gold {len(gp):2} | candidate recall {rc:.2f} | ~{approx} input tokens")
        print(f"\nmode={a.mode} k={a.k} | mean candidate recall {sum(recs)/len(recs):.3f} | "
              f"mean ~input tokens {sum(toks)//len(toks)} | NO API CALLS MADE")
        return
    for d in docs:
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        r = run_report(retr, d, raw, a.run, a.k, a.model, log_path, mode=a.mode)
        r["gold"] = gold[d]
        r["era"] = a.era
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold[d])
        rows.append(r)
        print(f"{d[:45]:45} | gold {len(gold[d]):2} | pred {len(pred):2} | "
              f"P {r['parent_p']:.2f} R {r['parent_r']:.2f} F1 {r['parent_f1']:.2f} | "
              f"tok in/out {r['input_tokens']}/{r['output_tokens']}"
              f"{' (cached)' if r['cached'] else ''}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    print("\nmean parent F1:", round(sum(r["parent_f1"] for r in rows) / n, 3),
          "| total tokens in/out:", sum(r["input_tokens"] for r in rows),
          "/", sum(r["output_tokens"] for r in rows))
    bad = sum(1 for r in rows if not r["parse_ok"])
    print("parse failures:", bad, "| mappings outside candidates:",
          sum(1 for r in rows for m in r["mappings"] if not m["in_candidates"]),
          "| quotes not found in report:",
          sum(1 for r in rows for m in r["mappings"] if not m["quote_in_report"]))


if __name__ == "__main__":
    main()

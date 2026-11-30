"""System 3: Trust-Aware Agentic RAG.
Draft (System 2 pipeline) -> Evidence Evaluation Agent -> extra retrieval if weak -> accept or flag.

Usage: python src/systems/system3.py --condition C2 --n 16 --run 0 --era annoctr --out results/p3_dev_C2_era
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import systems.run_conditions as rc  # noqa: E402  (also patches attach_packs with the condition)
import systems.pack_systems as ps  # noqa: E402
from evaluation.conditions import ConditionGenerator  # noqa: E402
from retrieval.evidence import EvidenceStore, short, source_label  # noqa: E402
from retrieval.retriever import Retriever, era_ids  # noqa: E402
from systems.llm_client import call_llm  # noqa: E402
from systems.standard_rag import parent_prf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

# ---- configuration (assumptions: tune on the development set only) ----------------------------
CFG = {
    "max_rounds": 2,          # extra-retrieval rounds for weak evidence
    "extra_examples": 3,      # examples added per weak technique per round
    "min_reliability": 0.3,   # at least one source better than 'uncited / archive only'
}
GOV = ("cisa.gov", "us-cert", "ncsc.gov", "cert.", "nist.gov", "fbi.gov", "attack.mitre.org", "mitre.org", "europa.eu")
VENDOR = ("welivesecurity", "paloaltonetworks", "microsoft.com", "securelist", "talosintelligence", "trendmicro",
          "fireeye", "mandiant", "cloud.google.com", "crowdstrike", "symantec", "broadcom", "kaspersky",
          "proofpoint", "checkpoint", "sophos", "secureworks", "eset.com", "mcafee", "fortinet", "zscaler",
          "intezer", "malwarebytes", "recordedfuture", "sentinelone", "cybereason", "volexity", "unit42")


def tier_score(domain, name=None):
    d = (domain or "").lower()
    if not d:
        return 0.3
    if "web.archive.org" in d or "archive.org" in d:
        return 0.3
    if any(g in d for g in GOV):
        return 1.0
    if any(v in d for v in VENDOR):
        return 0.8
    return 0.5


def source_reliability(rec):
    if not rec or not rec.get("sources"):
        return 0.0
    return max(tier_score(s.get("domain"), s.get("name")) for s in rec["sources"])


def freshness(rec, report_year):
    years = [s["year"] for s in (rec or {}).get("sources", []) if s.get("year")]
    if not years or not report_year:
        return 0.5
    age = report_year - max(years)
    return 1.0 if age <= 3 else (0.7 if age <= 8 else 0.4)


def report_year_of(doc_id):
    m = re.search(r"_(\d{4})-\d{2}-\d{2}_", doc_id)
    return int(m.group(1)) if m else None


EVAL_SYSTEM = """You are an evidence auditor for mapping cyber threat reports to MITRE ATT&CK techniques.
For each item you receive a technique, the quotation from the report that motivated the mapping, and the evidence snippets (with tag, source and year) available for that technique.
Judge only whether the evidence snippets support mapping the reported behaviour to the technique.
- "sufficient": at least one snippet clearly describes behaviour of this technique that matches the quotation.
- "weak": snippets are absent, off-topic or too generic to support the mapping.
- "contradictory": snippets disagree with the technique definition or with each other, for example they describe a different technique.
Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "supporting_tags": ["T1059#1"], "reason": "at most 20 words"}]}
Include one entry per item."""


EVAL_SYSTEM_V2 = """You are an evidence auditor for mapping cyber threat reports to MITRE ATT&CK techniques.
For each item you receive a technique, the quotation from the report that motivated the mapping, and the evidence snippets (with tag, source and year) available for that technique.
Judge only whether the evidence snippets support mapping the reported behaviour to the technique.
- "sufficient": at least one snippet clearly describes behaviour of this technique that matches the quotation.
- "weak": snippets are absent, off-topic or too generic to support the mapping.
- "contradictory": snippets disagree with the technique definition or with each other, for example they describe a different technique.
Also check every snippet for conflict. List in "conflicting_tags" each snippet that says the reported behaviour belongs to a different technique, or that contradicts the definition of this technique, even when other snippets support the mapping. Use an empty list when there is no conflict.
Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "supporting_tags": ["T1059#1"], "conflicting_tags": [], "reason": "at most 20 words"}]}
Include one entry per item."""


_V2_FORMAT = 'Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "supporting_tags": ["T1059#1"], "conflicting_tags": [], "reason": "at most 20 words"}]}'
_V3_FORMAT = ('Also judge "report_support" from the report quotation alone: "yes" if the quotation states that the attacker actually did this; '
              '"no" if the quotation only says it is possible, suspected, likely, unconfirmed, unknown or under investigation, or if it does not describe this behaviour. '
              'Respond with JSON only: {"evaluations": [{"technique_id": "T1059", "verdict": "sufficient", "consistent": true, "report_support": "yes", "supporting_tags": ["T1059#1"], "conflicting_tags": [], "reason": "at most 20 words"}]}')
assert _V2_FORMAT in EVAL_SYSTEM_V2, "the v2 evaluator prompt changed; update _V2_FORMAT"
EVAL_SYSTEM_V3 = EVAL_SYSTEM_V2.replace(_V2_FORMAT, _V3_FORMAT)


def build_eval_prompt(items):
    lines = []
    for i, it in enumerate(items, 1):
        lines.append(f"ITEM {i} | {it['technique_id']} | {it['name']}")
        lines.append(f"Definition: {it['description']}")
        lines.append(f"Report quotation: \"{it['quote']}\"")
        if it["evidence"]:
            lines.append("Evidence:")
            for e in it["evidence"]:
                lines.append(f"  {e['tag']} [{e['actor']}; source: {e['source']}]: {e['text']}")
        else:
            lines.append("Evidence: none")
        lines.append("")
    return "\n".join(lines)


def parse_eval(text):
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}, False
    try:
        items = json.loads(m.group(0))["evaluations"]
        out = {}
        for it in items:
            v = str(it.get("verdict", "weak")).lower()
            out[str(it["technique_id"]).split(".")[0]] = {
                "verdict": v if v in ("sufficient", "weak", "contradictory") else "weak",
                "consistent": bool(it.get("consistent", True)),
                 "report_support": "no" if str(it.get("report_support", "yes")).strip().lower() == "no" else "yes",
                "supporting_tags": [str(t) for t in it.get("supporting_tags", [])] if isinstance(it.get("supporting_tags", []), list) else [],
                "conflicting_tags": [str(t) for t in it.get("conflicting_tags", [])] if isinstance(it.get("conflicting_tags", []), list) else [],
                "reason": str(it.get("reason", ""))[:200]}
        return out, True
    except Exception:
        return {}, False


CAP = {}
_prev_attach = ps.attach_packs


def _capturing_attach(cands, chunk_emb, store, exclude=frozenset(), n=2):
    cands = _prev_attach(cands, chunk_emb, store, exclude, n)
    CAP.update(cands=cands, ce=chunk_emb, exclude=set(exclude))
    return cands


ps.attach_packs = _capturing_attach


def base_record(store, row, ev_id):
    """Real corpus record behind a snippet (planted conflict snippets carry a -C3/-C3S suffix)."""
    return store.records[row[re.sub(r"-C3S?$", "", ev_id)]] if re.sub(r"-C3S?$", "", ev_id) in row else None


def criteria_for(c, mapping_quote, store, row, retr, ce, report_year):
    """Computed criteria for one candidate's pack."""
    ev = c.get("evidence", [])
    recs = [base_record(store, row, e["ev_id"]) for e in ev]
    rel_scores = []
    for e, r in zip(ev, recs):
        if r is not None:
            v = store.emb[row[re.sub(r"-C3S?$", "", e["ev_id"])]]
        else:
            v = retr.model.encode([e["text"]], normalize_embeddings=True, show_progress_bar=False)[0]
        rel_scores.append(float(np.max(ce @ v)))
    doms = {s.get("domain") or s.get("name") for r in recs if r for s in r.get("sources", [])}
    return {
        "n_snippets": len(ev),
        "reliability": max([source_reliability(r) for r in recs], default=0.0),
        "freshness": float(np.mean([freshness(r, report_year) for r in recs])) if recs else 0.0,
        "relevance": max(rel_scores, default=0.0),
        "completeness": min(1.0, len(doms) / 2) if ev else 0.0,
    }


def extend_pack(c, records):
    for rec in records:
        tag = f"{c['id']}#{len(c['evidence']) + 1}"
        c["evidence"].append({"tag": tag, "ev_id": rec["ev_id"], "technique_id": rec["technique_id"],
                              "actor": f"{rec['actor_type']}: {rec['actor_name']}",
                              "source": source_label(rec), "text": short(rec["text"])})


def run_system3(retr, store, gen, row, doc_id, raw, gold, cond, run_idx, k, model, log_path, evaluator="v1"):
    CAP.clear()
    rc.CTX.update(doc=doc_id, gold=gold, planted=[])
    draft = ps.run_pack_report("agentic", retr, store, store.records, doc_id, raw, run_idx, k, model, log_path)
    cands = {c["id"]: c for c in CAP["cands"]}
    ce, leak_ex = CAP["ce"], CAP["exclude"]
    planted = rc.CTX["planted"]
    gp = {g.split(".")[0] for g in gold}
    corpus_ex = set()
    if cond.startswith("C2"):     # evidence removed from the corpus itself: extra retrieval cannot restore it
        for t in gen.targets(doc_id, gp, "C2"):
            corpus_ex |= {store.records[i]["ev_id"] for i in store.by_parent.get(t, [])}
    rep_year = report_year_of(doc_id)

    # one item per proposed technique (parent level)
    props = {}
    for m in draft["mappings"]:
        props.setdefault(m["technique_id"].split(".")[0], []).append(m)
    evals, calls_in, calls_out, n_calls, rounds_used = {}, 0, 0, 0, 0
    pending = [p for p in props if p in cands]
    for rnd in range(CFG["max_rounds"] + 1):
        if not pending:
            break
        items = []
        for p in pending:
            c = cands[p]
            items.append({"technique_id": p, "name": c["name"], "description": c["description"],
                          "quote": props[p][0].get("evidence_quote", "")[:200], "evidence": c.get("evidence", [])})
        rec = call_llm(EVAL_SYSTEM_V3 if evaluator == "v3" else (EVAL_SYSTEM_V2 if evaluator == "v2" else EVAL_SYSTEM), build_eval_prompt(items), model, 4000, run_idx, log_path, f"system3|eval{rnd}|{doc_id}")
        n_calls += 1; calls_in += rec["input_tokens"]; calls_out += rec["output_tokens"]
        parsed, ok = parse_eval(rec["text"])
        for it in items:
            p = it["technique_id"]
            j = parsed.get(p, {"verdict": "weak", "consistent": True, "supporting_tags": [], "reason": "no judgement returned"})
            crit = criteria_for(cands[p], it["quote"], store, row, retr, ce, rep_year)
            evals[p] = {**crit, **j, "rounds": rnd, "eval_parse_ok": ok}
            if not cands[p].get("evidence"):
                evals[p]["verdict"] = "weak"
        weak = [p for p in pending if evals[p]["verdict"] == "weak"]
        if rnd == CFG["max_rounds"] or not weak:
            break
        pending = []
        for p in weak:
            shown = {e["ev_id"] for e in cands[p].get("evidence", [])}
            extra = store.pick(p, ce, leak_ex | corpus_ex | shown | {e[:-3] for e in shown if e.endswith("-C3")}, CFG["extra_examples"])
            if extra:
                extend_pack(cands[p], extra)
                pending.append(p)
                rounds_used = rnd + 1

    accepted, flagged = [], []
    for p, ms in props.items():
        ev = evals.get(p)
        if ev is None:
            continue
        conflict = evaluator in ("v2", "v3") and bool(ev.get("conflicting_tags"))
        unasserted = evaluator == "v3" and ev.get("report_support") == "no"
        ok = (ev["verdict"] == "sufficient" and ev["consistent"] and ev["reliability"] >= CFG["min_reliability"] and not conflict and not unasserted)
        if ok:
            tags = [t for t in ev["supporting_tags"] if any(t == e["tag"] for e in cands[p]["evidence"])] or [e["tag"] for e in cands[p]["evidence"]][:1]
            for m in ms:
                m = dict(m); m["evidence_ids"] = tags
                m["evidence_ids_valid"] = True; m["evidence_ids_on_topic"] = True
                accepted.append(m)
        else:
            reason = "contradictory" if ev["verdict"] == "contradictory" or not ev["consistent"] or conflict else ("unconfirmed" if unasserted else "weak")
            flagged.append({"technique_id": p, "reason": reason, "verdict": ev["verdict"], "why": ev["reason"], "report_support": ev.get("report_support"),
                            "criteria": {k: ev[k] for k in ("reliability", "freshness", "relevance", "completeness", "n_snippets")}})
    r = dict(draft)
    r.update({"system": "system3", "condition": cond, "draft_mappings": draft["mappings"], "mappings": accepted,
              "flagged": flagged, "evaluator": evaluator, "evaluations": evals, "planted": planted, "extra_retrieval_rounds": rounds_used,
              "n_calls": draft["n_calls"] + n_calls, "input_tokens": draft["input_tokens"] + calls_in,
              "output_tokens": draft["output_tokens"] + calls_out,
              "status": "mapped" if accepted else "insufficient evidence, human review required"})
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", default="C1", choices=["C1", "C2", "C3", "C3S", "C4", "C4S"])
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--era", default="none", choices=["none", "annoctr"])
    ap.add_argument("--evaluator", default="v1", choices=["v1", "v2", "v3"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if a.split == "test" and not a.allow_test:
        sys.exit("The test split is locked. Tune on train/dev only. Use --allow-test only for the final frozen run.")
    gold = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())["splits"][a.split]
    docs = sorted(gold)[: a.n]
    out_dir = ROOT / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    allowed = era_ids() if a.era == "annoctr" else None
    retr = Retriever(allowed_ids=allowed)
    store = EvidenceStore(allowed_ids=allowed)
    gen = ConditionGenerator(retr, store, seed=a.seed)
    rc.CTX["gen"], rc.CTX["cond"] = gen, a.condition
    row = {r["ev_id"]: i for i, r in enumerate(store.records)}
    rows = []
    for d in docs:
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        r = run_system3(retr, store, gen, row, d, raw, gold[d], a.condition, a.run, a.k, a.model, out_dir / "calls.jsonl", evaluator=a.evaluator)
        r["gold"], r["era"], r["seed"] = gold[d], a.era, a.seed
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold[d])
        gp = {g.split(".")[0] for g in gold[d]}
        r["cand_recall"] = len(gp & {i.split(".")[0] for i in r["candidates"]}) / len(gp)
        rows.append(r)
        print(f"{d[:38]:38} | gold {len(gp):2} draft {len(r['draft_mappings']):2} accepted {len(pred):2} flagged {len(r['flagged']):2} "
              f"| F1 {r['parent_f1']:.2f} | calls {r['n_calls']} | tok {r['input_tokens']}/{r['output_tokens']}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    fl = sum(len(r["flagged"]) for r in rows); dr = sum(len(r["draft_mappings"]) for r in rows)
    print(f"\nsystem3 / {a.condition}: mean parent F1 {sum(r['parent_f1'] for r in rows) / n:.3f} | draft mappings {dr} | flagged {fl} "
          f"| tokens in/out {sum(r['input_tokens'] for r in rows)}/{sum(r['output_tokens'] for r in rows)}")
    print("parse failures:", sum(1 for r in rows if not r["parse_ok"]), "| evaluator parse failures:",
          sum(1 for r in rows for e in r["evaluations"].values() if not e["eval_parse_ok"]),
          "| cut-off calls:", sum(1 for r in rows if r["stop_reason"] == "max_tokens"))


if __name__ == "__main__":
    main()

"""Run System 1, 2 or 3 on the TRAM external set (era-aligned to TRAM's ATT&CK version, TRAM leakage rule).
The frozen systems are reused unchanged; only the data source, the era list and the leakage rule differ.
Usage: python src/systems/run_tram.py --system s2 --condition C1 --run 0 --out results/p2_tram_C1_era [--subsample] [--n 3]"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import leak_guard  # noqa: E402
import systems.system3 as s3  # noqa: E402  (imports run_conditions and patches attach_packs)
import systems.pack_systems as ps  # noqa: E402
from evaluation.conditions import ConditionGenerator  # noqa: E402
from retrieval.evidence import EvidenceStore  # noqa: E402
from retrieval.retriever import Retriever  # noqa: E402
from systems.standard_rag import parent_prf  # noqa: E402

rc = s3.rc
ROOT = Path(__file__).resolve().parents[2]
# pack_systems asks leak_guard for the AnnoCTR rule; for TRAM the document id IS the title, so use the TRAM rule
leak_guard.leaky_for_annoctr = lambda doc_id, evidence: leak_guard.leaky_for_tram(doc_id, evidence)


def f1(pred, gold):
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=["s1", "s2", "s3"])
    ap.add_argument("--condition", default="C1", choices=["C1", "C2", "C3", "C3S", "C4", "C4S"])
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--n", type=int, default=0, help="limit the number of reports (0 = all)")
    ap.add_argument("--subsample", action="store_true", help="use the seeded 40-report subsample")
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    ev = json.loads((ROOT / "data/processed/tram_eval.json").read_text())
    reports = ev["reports"]
    titles = sorted(reports)
    if a.subsample:
        sub = set(json.loads((ROOT / "data/processed/tram_subsample.json").read_text()))
        titles = [t for t in titles if t in sub]
    if a.n:
        titles = titles[: a.n]
    out_dir = ROOT / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    allowed = set(ev["era_ids"])
    retr = Retriever(allowed_ids=allowed)
    store = EvidenceStore(allowed_ids=allowed)
    gen = ConditionGenerator(retr, store, seed=a.seed)
    rc.CTX["gen"], rc.CTX["cond"] = gen, a.condition
    row = {r["ev_id"]: i for i, r in enumerate(store.records)}

    rows = []
    for t in titles:
        text, gold = reports[t]["text"], reports[t]["gold"]
        rc.CTX.update(doc=t, gold=gold, planted=[])
        if a.system == "s3":
            r = s3.run_system3(retr, store, gen, row, t, text, gold, a.condition, a.run, a.k, a.model,
                               out_dir / "calls.jsonl", evaluator="v2")
        else:
            r = ps.run_pack_report("standard" if a.system == "s1" else "agentic", retr, store, store.records,
                                   t, text, a.run, a.k, a.model, out_dir / "calls.jsonl")
            r["condition"], r["planted"] = a.condition, rc.CTX["planted"]
        r["gold"], r["era"], r["seed"], r["dataset"] = gold, "tram", a.seed, "tram"
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold)
        r["sub_f1"] = f1(set(pred), set(gold))
        gp = {g.split(".")[0] for g in gold}
        r["cand_recall"] = len(gp & {i.split(".")[0] for i in r["candidates"]}) / len(gp)
        rows.append(r)
        extra = f" flagged {len(r['flagged']):2}" if a.system == "s3" else ""
        print(f"{t[:40]:40} | gold {len(gp):2} pred {len(pred):2}{extra} | parent F1 {r['parent_f1']:.2f} sub F1 {r['sub_f1']:.2f} | "
              f"leak-excluded {r.get('leak_excluded', 0)} | tok {r['input_tokens']}/{r['output_tokens']}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    print(f"\n{a.system} / {a.condition} / TRAM: mean parent F1 {sum(r['parent_f1'] for r in rows) / n:.3f} | mean sub-technique F1 "
          f"{sum(r['sub_f1'] for r in rows) / n:.3f} | tokens in/out {sum(r['input_tokens'] for r in rows)}/{sum(r['output_tokens'] for r in rows)}")
    print("parse failures:", sum(1 for r in rows if not r["parse_ok"]), "| cut-off calls:",
          sum(1 for r in rows if r["stop_reason"] == "max_tokens"))


if __name__ == "__main__":
    main()

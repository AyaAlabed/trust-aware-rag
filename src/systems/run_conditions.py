"""Run System 1 or 2 (evidence packs) under evidence condition C1, C2, C3 or C4.
Usage: python src/systems/run_conditions.py --system standard --condition C2 --n 16 --era annoctr --out results/p1_dev_C2_era"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))
import systems.pack_systems as ps  # noqa: E402
from evaluation.conditions import ConditionGenerator  # noqa: E402
from retrieval.evidence import EvidenceStore  # noqa: E402
from retrieval.retriever import Retriever, era_ids  # noqa: E402
from systems.standard_rag import parent_prf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CTX = {"gen": None, "doc": None, "gold": None, "cond": "C1", "planted": []}
_original_attach = ps.attach_packs


def attach_with_condition(cands, chunk_emb, store, exclude=frozenset(), n=2):
    """attach_packs, followed by the evidence condition. The last call before reasoning wins."""
    cands = _original_attach(cands, chunk_emb, store, exclude, n)
    cands, planted = CTX["gen"].apply(cands, CTX["doc"], CTX["gold"], CTX["cond"])
    CTX["planted"] = planted
    return cands


ps.attach_packs = attach_with_condition


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=["standard", "agentic"])
    ap.add_argument("--condition", required=True, choices=["C1", "C2", "C3", "C3S", "C4", "C4S"])
    ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--run", type=int, default=0)
    ap.add_argument("--k", type=int, default=60)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--era", default="none", choices=["none", "annoctr"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if a.split == "test" and not a.allow_test:
        sys.exit("The test split is locked. Tune on train/dev only. "
                 "Use --allow-test only for the final frozen run.")

    gold = json.loads((ROOT / "data/processed/annoctr_truth.json").read_text())["splits"][a.split]
    docs = sorted(gold)[: a.n]
    out_dir = ROOT / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    allowed = era_ids() if a.era == "annoctr" else None
    retr = Retriever(allowed_ids=allowed)
    store = EvidenceStore(allowed_ids=allowed)
    CTX["gen"] = ConditionGenerator(retr, store, seed=a.seed)
    CTX["cond"] = a.condition

    rows = []
    for d in docs:
        raw = (ROOT / f"data/raw/anno-ctr/AnnoCTR/text/{a.split}/{d}.txt").read_text(errors="ignore")
        CTX.update(doc=d, gold=gold[d], planted=[])
        r = ps.run_pack_report(a.system, retr, store, store.records, d, raw, a.run, a.k, a.model,
                               out_dir / "calls.jsonl")
        r["condition"], r["planted"], r["seed"] = a.condition, CTX["planted"], a.seed
        r["gold"], r["era"] = gold[d], a.era
        pred = [m["technique_id"] for m in r["mappings"]]
        r["parent_p"], r["parent_r"], r["parent_f1"] = parent_prf(pred, gold[d])
        gp = {g.split(".")[0] for g in gold[d]}
        r["cand_recall"] = len(gp & {i.split(".")[0] for i in r["candidates"]}) / len(gp)
        rows.append(r)
        off = sum(1 for p in r["planted"] if p["offered"])
        print(f"{d[:40]:40} | gold {len(gp):2} pred {len(pred):2} | F1 {r['parent_f1']:.2f} | "
              f"planted {off}/{len(r['planted'])} offered | tok {r['input_tokens']}/{r['output_tokens']}"
              f"{' (cached)' if r['cached'] else ''}")
    with (out_dir / f"results_run{a.run}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    n = len(rows)
    print(f"\n{a.system} / {a.condition}: mean parent F1 {sum(r['parent_f1'] for r in rows) / n:.3f} | "
          f"planted cases offered {sum(1 for r in rows for p in r['planted'] if p['offered'])} of "
          f"{sum(len(r['planted']) for r in rows)} | tokens in/out "
          f"{sum(r['input_tokens'] for r in rows)}/{sum(r['output_tokens'] for r in rows)}")
    print("parse failures:", sum(1 for r in rows if not r["parse_ok"]),
          "| cut-off calls:", sum(1 for r in rows if r["stop_reason"] == "max_tokens"))


if __name__ == "__main__":
    main()

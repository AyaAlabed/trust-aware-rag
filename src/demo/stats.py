"""Aggregated results for the demo's Dashboard, System Comparison and Evaluation pages.
Everything is recomputed from the folders in results/ when the server starts: nothing here is typed by hand."""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src/evaluation"))
from dev_summary import answer, load, paired, summarise  # noqa: E402
from trap_metrics import analyse as trap  # noqa: E402
from tram_invocab import paired as ipaired, score as invocab  # noqa: E402

CONDS = ("C1", "C2", "C3S")
PREFIX = {"S1": "p1", "S2": "p2", "S3": "p3v2"}
NAMES = {"S1": "Standard RAG", "S2": "Agentic RAG", "S3 strict": "Trust-aware, strict", "S3 lenient": "Trust-aware, lenient"}
DATASETS = (("test", "AnnoCTR test split"), ("tram", "TRAM external set"), ("dev", "Development set"))
MARGIN = -0.03


def clean(x):
    """Make a structure JSON-safe (numpy numbers, NaN)."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if (math.isnan(x) or math.isinf(x)) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def rdir(prefix, ds, c):
    return str(ROOT / f"results/{prefix}_{ds}_{c}_era")


def block(ds, c):
    res, runs_by = {}, {}
    for k in ("S1", "S2"):
        runs = load(rdir(PREFIX[k], ds, c))
        if runs:
            res[k], runs_by[k] = summarise(runs, k), (runs, k)
    runs = load(rdir(PREFIX["S3"], ds, c))
    if runs:
        for pol in ("S3 strict", "S3 lenient"):
            res[pol], runs_by[pol] = summarise(runs, pol), (runs, pol)
    return res, runs_by


def tram_vocab():
    base = load(rdir("p2", "tram", "C1"))
    return {x.split(".")[0] for rows in base for r in rows for x in r["gold"]} if base else set()


def s3_rates(ds):
    """Flag rates of System 3: stripped techniques flagged (C2), strong conflicts detected (C3S), false alarms (C1)."""
    def rows_of(c):
        return [r for runs in load(rdir("p3v2", ds, c)) for r in runs]
    out = {"false": [0, 0], "stripped": [0, 0], "detect": [0, 0]}
    for r in rows_of("C1"):
        drafted = {m["technique_id"].split(".")[0] for m in r["draft_mappings"]}
        contested = {x["technique_id"] for x in r["flagged"] if x["reason"] == "contradictory"}
        out["false"][0] += len(contested)
        out["false"][1] += len(drafted)
    for c, key, only_contra in (("C2", "stripped", False), ("C3S", "detect", True)):
        for r in rows_of(c):
            drafted = {m["technique_id"].split(".")[0] for m in r["draft_mappings"]}
            fm = {x["technique_id"]: x for x in r["flagged"]}
            for p in r.get("planted", []):
                if p["offered"] and p["technique"] in drafted:
                    out[key][1] += 1
                    out[key][0] += int((p["technique"] in fm) and (fm[p["technique"]]["reason"] == "contradictory" or not only_contra))
    return out


def micro(runs, policy):
    n_ans = tp = n_rr = 0
    for rows in runs:
        for r in rows:
            gold = {x.split(".")[0] for x in r["gold"]}
            pred = {m["technique_id"].split(".")[0] for m in answer(r, policy)}
            n_ans += len(pred)
            tp += len(pred & gold)
            n_rr += 1
    return n_ans / n_rr, (tp / n_ans if n_ans else 0.0)


def dataset_block(ds, vocab):
    out = {}
    for c in CONDS:
        res, runs_by = block(ds, c)
        if not res:
            continue
        rows = []
        for k, s in res.items():
            row = {"system": k, "label": NAMES[k], "runs": s["runs"], "n": len(s["per_doc"]), "f1": s["f1"], "sd": s["sd"], "prec": s["prec"],
                   "rec": s["rec"], "ungr": s["ungr"], "withheld": s["withheld"], "contested": s["contested"]}
            if ds == "tram" and vocab:
                row["f1_invocab"] = invocab(*runs_by[k], vocab)["f1"]
            rows.append(row)
        pairs = []
        for a, b in (("S1", "S2"), ("S2", "S3 strict"), ("S2", "S3 lenient")):
            if a in res and b in res:
                m, lo, hi = paired(res[a], res[b])
                p = {"a": a, "b": b, "mean": m, "lo": lo, "hi": hi}
                if ds == "tram" and vocab:
                    p["invocab"] = dict(zip(("mean", "lo", "hi"), ipaired(invocab(*runs_by[a], vocab), invocab(*runs_by[b], vocab))))
                pairs.append(p)
        out[c] = {"rows": rows, "pairs": pairs, "n_reports": rows[0]["n"]}
    return out


def scorecard(vocab):
    rows = []
    for rid, label, pol in (("p1s", "No harm with intact evidence, strict policy", "S3 strict"), ("p1l", "No harm with intact evidence, lenient policy", "S3 lenient")):
        cells = {}
        for ds in ("test", "tram"):
            res, _ = block(ds, "C1")
            if "S2" in res and pol in res:
                m, lo, hi = paired(res["S2"], res[pol])
                cells[ds] = {"mean": m, "lo": lo, "hi": hi, "met": bool(lo > MARGIN)}
        rows.append({"id": rid, "kind": "paired", "outcome": label, "cells": cells, "rule": "Lower bound of the 95% interval above -0.03 F1"})
    cells = {}
    for ds in ("test", "tram"):
        res, _ = block(ds, "C2")
        if "S2" in res and "S3 strict" in res:
            cells[ds] = {"from": res["S2"]["ungr"], "to": res["S3 strict"]["ungr"]}
    rows.append({"id": "p2u", "kind": "shift", "outcome": "Answers with no valid evidence when evidence is incomplete", "cells": cells, "rule": "Standard agentic RAG compared with the trust-aware agent"})
    rates = {ds: s3_rates(ds) for ds in ("test", "tram")}
    for rid, key, label in (("p2f", "stripped", "Techniques with removed evidence that the agent flagged"), ("p3d", "detect", "Strong conflicts detected"), ("p3a", "false", "False alarms on intact evidence")):
        rows.append({"id": rid, "kind": "count", "outcome": label, "cells": {ds: {"k": rates[ds][key][0], "n": rates[ds][key][1]} for ds in rates}, "rule": "Reported as counts"})
    return rows, rates


ABL = [("Agentic RAG", "p2", "S2"), ("Agentic + caution prompt", "p2caution", "S2"), ("Trust-aware, strict", "p3v2", "S3 strict"),
       ("Trust-aware, strict, no extra retrieval", "p3v2norefetch", "S3 strict"), ("Trust-aware, lenient", "p3v2", "S3 lenient"), ("Trust-aware, lenient, no extra retrieval", "p3v2norefetch", "S3 lenient")]


def ablations():
    out = {}
    for c in CONDS:
        res, rows = {}, []
        for label, pre, pol in ABL:
            runs = load(rdir(pre, "test", c))
            if not runs:
                continue
            s = summarise(runs, pol)
            res[label] = s
            still = None
            if c == "C2" and pol in ("S2", "S3 strict"):
                t = trap(rdir(pre, "test", c)).get("C2")
                still = {"k": t["mapped"], "n": t["n"]} if t else None
            rows.append({"label": label, "runs": s["runs"], "f1": s["f1"], "prec": s["prec"], "rec": s["rec"], "ungr": s["ungr"], "withheld": s["withheld"], "still_mapped": still})
        pairs = []
        for a, b, what in (("Agentic RAG", "Agentic + caution prompt", "The caution prompt alone"), ("Agentic + caution prompt", "Trust-aware, strict", "Agent compared with prompt-only caution"),
                           ("Trust-aware, strict, no extra retrieval", "Trust-aware, strict", "Value of extra retrieval (strict)"), ("Trust-aware, lenient, no extra retrieval", "Trust-aware, lenient", "Value of extra retrieval (lenient)")):
            if a in res and b in res:
                m, lo, hi = paired(res[a], res[b])
                pairs.append({"what": what, "mean": m, "lo": lo, "hi": hi})
        if rows:
            out[c] = {"rows": rows, "pairs": pairs}
    return out


def risk_coverage():
    spec = [("Standard RAG", "p1", "S1"), ("Agentic RAG", "p2", "S2"), ("Agentic + caution prompt", "p2caution", "S2"), ("Trust-aware, strict", "p3v2", "S3 strict"),
            ("Trust-aware, lenient", "p3v2", "S3 lenient"), ("Trust-aware, strict, no retrieval", "p3v2norefetch", "S3 strict")]
    out = {}
    for c in CONDS:
        pts = {}
        for label, pre, pol in spec:
            runs = load(rdir(pre, "test", c))
            if runs:
                pts[label] = micro(runs, pol)
        if "Agentic RAG" in pts:
            base = pts["Agentic RAG"][0]
            out[c] = [{"label": k, "coverage": v[0] / base, "precision": v[1]} for k, v in pts.items()]
    return out


def forest():
    items = []
    for ds, dl in (("test", "AnnoCTR"), ("tram", "TRAM")):
        for a, b, lab in (("S1", "S2", "Standard to agentic"), ("S2", "S3 strict", "Agentic to trust-aware, strict"), ("S2", "S3 lenient", "Agentic to trust-aware, lenient")):
            for c in CONDS:
                res, _ = block(ds, c)
                if a in res and b in res:
                    m, lo, hi = paired(res[a], res[b])
                    items.append({"label": f"{dl}, {c}: {lab}", "mean": m, "lo": lo, "hi": hi, "group": ds, "kind": "agent" if b == "S2" else "trust"})
    for c in CONDS:
        rc, rs = load(rdir("p2caution", "test", c)), load(rdir("p3v2", "test", c))
        if rc and rs:
            m, lo, hi = paired(summarise(rc, "S2"), summarise(rs, "S3 strict"))
            items.append({"label": f"AnnoCTR, {c}: caution prompt to trust-aware strict", "mean": m, "lo": lo, "hi": hi, "group": "test", "kind": "ablation"})
    return items


def evaluation():
    vocab = tram_vocab()
    out = {"datasets": {}, "vocab_size": len(vocab)}
    for ds, label in DATASETS:
        blk = dataset_block(ds, vocab)
        if blk:
            out["datasets"][ds] = {"label": label, "conditions": blk}
    out["scorecard"], out["rates"] = scorecard(vocab)
    out["ablations"], out["risk_coverage"], out["forest"] = ablations(), risk_coverage(), forest()
    return clean(out)

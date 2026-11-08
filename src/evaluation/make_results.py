"""Generate every table and figure for the results chapter from the results folders.
Usage: python src/evaluation/make_results.py
Writes reports/results/tables.md, one CSV per table and four PNG figures. Needs matplotlib (pip install matplotlib).
Nothing here is typed by hand: every number is recomputed from results/ each time it runs."""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dev_summary import answer, load, paired, summarise  # noqa: E402
from trap_metrics import analyse as trap  # noqa: E402
from tram_invocab import paired as ipaired, score as invocab  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/results"
CONDS = ["C1", "C2", "C3S"]
PREFIX = {"S1": "p1", "S2": "p2", "S3": "p3v2"}
GREY, BLUE, TEAL, AMBER, CORAL = "#888780", "#378ADD", "#1D9E75", "#BA7517", "#D85A30"


def rdir(prefix, ds, c):
    return str(ROOT / f"results/{prefix}_{ds}_{c}_era")


def block(ds, c):
    """Summaries of Systems 1, 2 and 3 (strict, lenient) for one dataset and condition, plus the runs they came from."""
    res, runs_by = {}, {}
    for k in ("S1", "S2"):
        runs = load(rdir(PREFIX[k], ds, c))
        if runs:
            res[k] = summarise(runs, k)
            runs_by[k] = (runs, k)
    runs = load(rdir(PREFIX["S3"], ds, c))
    if runs:
        for pol in ("S3 strict", "S3 lenient"):
            res[pol] = summarise(runs, pol)
            runs_by[pol] = (runs, pol)
    return res, runs_by


def ci(m, lo, hi):
    return f"{m:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})"


def write_table(name, header, rows, caption, notes=()):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="") as f:
        csv.writer(f).writerows([header] + rows)
    md = [f"**{caption}**", "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    md += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    if notes:
        md += [""] + [f"- {n}" for n in notes]
    return "\n".join(md) + "\n"


def main_table(ds, name, caption, vocab=None, extra_notes=()):
    header = ["Condition", "System", "Runs", "F1", "Run SD", "Precision", "Recall", "Ungrounded", "Withheld", "Contested"]
    if vocab:
        header.append("In-vocabulary F1 (exploratory)")
    rows, notes = [], list(extra_notes)
    for c in CONDS:
        res, runs_by = block(ds, c)
        for k, s in res.items():
            row = [c, k, s["runs"], f"{s['f1']:.3f}", "" if np.isnan(s["sd"]) else f"{s['sd']:.3f}", f"{s['prec']:.3f}",
                   f"{s['rec']:.3f}", f"{s['ungr']:.1%}", f"{s['withheld']:.1%}", f"{s['contested']:.1%}"]
            if vocab:
                row.append(f"{invocab(*runs_by[k], vocab)['f1']:.3f}")
            rows.append(row)
        for a, b in (("S1", "S2"), ("S2", "S3 strict"), ("S2", "S3 lenient")):
            if a in res and b in res:
                notes.append(f"{c}, paired parent-level F1 change {a} to {b}: {ci(*paired(res[a], res[b]))}")
                if vocab:
                    ia, ib = invocab(*runs_by[a], vocab), invocab(*runs_by[b], vocab)
                    notes.append(f"{c}, paired in-vocabulary F1 change {a} to {b} (exploratory): {ci(*ipaired(ia, ib))}")
    return write_table(name, header, rows, caption, notes), rows


def s3_rates(ds):
    """Flag rates of System 3: stripped techniques flagged (C2), strong conflicts detected (C3S), false alarms (C1)."""
    def rows_of(c):
        return [r for runs in load(rdir("p3v2", ds, c)) for r in runs]
    out = {"false": [0, 0], "stripped": [0, 0], "detect": [0, 0]}
    for r in rows_of("C1"):
        drafted = {m["technique_id"].split(".")[0] for m in r["draft_mappings"]}
        contested = {x["technique_id"] for x in r["flagged"] if x["reason"] == "contradictory"}
        out["false"][0] += len(contested); out["false"][1] += len(drafted)
    for c, key, only_contra in (("C2", "stripped", False), ("C3S", "detect", True)):
        for r in rows_of(c):
            drafted = {m["technique_id"].split(".")[0] for m in r["draft_mappings"]}
            fm = {x["technique_id"]: x for x in r["flagged"]}
            for p in r.get("planted", []):
                if p["offered"] and p["technique"] in drafted:
                    out[key][1] += 1
                    out[key][0] += (p["technique"] in fm) and (fm[p["technique"]]["reason"] == "contradictory" or not only_contra)
    return out


def frac(pair):
    return f"{pair[0]}/{pair[1]} ({pair[0] / pair[1]:.0%})" if pair[1] else "n/a"


def scorecard(tram_vocab):
    rows = []
    for label, pol in (("P1 no harm, strict policy (C1)", "S3 strict"), ("P1 no harm, lenient policy (C1)", "S3 lenient")):
        cells = []
        for ds in ("test", "tram"):
            res, _ = block(ds, "C1")
            m, lo, hi = paired(res["S2"], res[pol])
            cells.append(f"{ci(m, lo, hi)}: {'met' if lo > -0.03 else 'NOT met'}")
        rows.append([label, cells[0], cells[1], "lower CI bound above -0.03"])
    _, runs_by = block("tram", "C1")
    ia, ib = invocab(*runs_by["S2"], tram_vocab), invocab(*runs_by["S3 strict"], tram_vocab)
    rows.append(["Exploratory: P1 strict, in-vocabulary scoring", "not applicable", ci(*ipaired(ia, ib)), "post hoc"])
    cells = []
    for ds in ("test", "tram"):
        res, _ = block(ds, "C2")
        cells.append(f"{res['S2']['ungr']:.1%} to {res['S3 strict']['ungr']:.1%}")
    rows.append(["P2 unsupported mappings in C2, System 2 to System 3 strict", cells[0], cells[1], "descriptive"])
    rates = {ds: s3_rates(ds) for ds in ("test", "tram")}
    rows.append(["P2 stripped techniques flagged by System 3 (C2)", frac(rates["test"]["stripped"]), frac(rates["tram"]["stripped"]), "descriptive"])
    rows.append(["P3 strong conflicts detected (C3S)", frac(rates["test"]["detect"]), frac(rates["tram"]["detect"]), "descriptive"])
    rows.append(["P3 false alarms: contested share of drafted techniques (C1)", frac(rates["test"]["false"]), frac(rates["tram"]["false"]), "descriptive"])
    return rows, rates


def ablation_table():
    spec = [("S2 agentic", "p2", "S2"), ("S2 + caution prompt", "p2caution", "S2"), ("S3 strict", "p3v2", "S3 strict"),
            ("S3 strict, no extra retrieval", "p3v2norefetch", "S3 strict"), ("S3 lenient", "p3v2", "S3 lenient"),
            ("S3 lenient, no extra retrieval", "p3v2norefetch", "S3 lenient")]
    header = ["Condition", "System", "Runs", "F1", "Precision", "Recall", "Ungrounded", "Withheld", "Stripped techniques still mapped"]
    rows, notes = [], []
    for c in CONDS:
        res = {}
        for label, pre, pol in spec:
            runs = load(rdir(pre, "test", c))
            if not runs:
                continue
            s = summarise(runs, pol)
            res[label] = s
            still = ""
            if c == "C2" and pol in ("S2", "S3 strict"):
                t = trap(rdir(pre, "test", c)).get("C2")
                still = frac((t["mapped"], t["n"])) if t else ""
            rows.append([c, label, s["runs"], f"{s['f1']:.3f}", f"{s['prec']:.3f}", f"{s['rec']:.3f}", f"{s['ungr']:.1%}", f"{s['withheld']:.1%}", still])
        for a, b, what in (("S2 agentic", "S2 + caution prompt", "caution prompt alone"), ("S2 + caution prompt", "S3 strict", "agent versus prompt-only caution"),
                           ("S3 strict, no extra retrieval", "S3 strict", "value of extra retrieval, strict"),
                           ("S3 lenient, no extra retrieval", "S3 lenient", "value of extra retrieval, lenient")):
            if a in res and b in res:
                notes.append(f"{c}, paired F1 change {a} to {b} ({what}): {ci(*paired(res[a], res[b]))}")
    return write_table("table_ablations", header, rows, "Ablations on the AnnoCTR test split", notes), res


def micro(runs, policy):
    n_ans = tp = g = n_rr = 0
    for rows in runs:
        for r in rows:
            gold = {x.split(".")[0] for x in r["gold"]}
            pred = {m["technique_id"].split(".")[0] for m in answer(r, policy)}
            n_ans += len(pred); tp += len(pred & gold); g += len(gold); n_rr += 1
    return n_ans / n_rr, (tp / n_ans if n_ans else 0.0)


def fig_grounding():
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True)
    for ax, (ds, title) in zip(axes, (("test", "AnnoCTR test"), ("tram", "TRAM"))):
        for i, (k, col) in enumerate((("S1", GREY), ("S2", BLUE), ("S3 strict", TEAL))):
            vals = []
            for c in CONDS:
                res, _ = block(ds, c)
                vals.append(100 * res[k]["ungr"] if k in res else 0)
            ax.bar(np.arange(3) + (i - 1) * 0.26, vals, 0.26, color=col, label=k.replace("S1", "System 1").replace("S2", "System 2").replace("S3 strict", "System 3 (strict)"))
        ax.set_xticks(range(3)); ax.set_xticklabels(["C1 intact", "C2 incomplete", "C3S conflicting"]); ax.set_title(title)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Mappings citing no valid evidence (%)"); axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "fig_grounding.png", dpi=300); plt.close(fig)


def fig_risk_coverage():
    spec = [("System 1", "p1", "S1", GREY, "o"), ("System 2", "p2", "S2", BLUE, "s"), ("S2 + caution prompt", "p2caution", "S2", CORAL, "^"),
            ("S3 strict", "p3v2", "S3 strict", TEAL, "D"), ("S3 lenient", "p3v2", "S3 lenient", AMBER, "P"),
            ("S3 strict, no extra retrieval", "p3v2norefetch", "S3 strict", "#534AB7", "v")]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.2))
    handles = {}
    for ax, c in zip(axes, CONDS):
        pts = {}
        for label, pre, pol, col, mk in spec:
            runs = load(rdir(pre, "test", c))
            if runs:
                pts[label] = (micro(runs, pol), col, mk)
        base = pts["System 2"][0][0] if "System 2" in pts else 1.0
        for label, ((ans, prec), col, mk) in pts.items():
            handles[label] = ax.scatter(ans / base, prec, color=col, marker=mk, s=60, zorder=3, label=label)
        ax.set_title({"C1": "C1 intact", "C2": "C2 incomplete", "C3S": "C3S conflicting"}[c]); ax.set_xlabel("Answers relative to System 2")
        ax.spines[["top", "right"]].set_visible(False); ax.grid(alpha=0.2)
    axes[0].set_ylabel("Precision of the answers given")
    fig.legend(list(handles.values()), list(handles.keys()), loc="lower center", ncol=3, frameon=False, fontsize=8)
    fig.tight_layout(rect=(0, 0.1, 1, 1)); fig.savefig(OUT / "fig_risk_coverage.png", dpi=300); plt.close(fig)


def fig_forest():
    items = []
    for ds, dl in (("test", "AnnoCTR"), ("tram", "TRAM")):
        for a, b, lab in (("S1", "S2", "S1 to S2"), ("S2", "S3 strict", "S2 to S3 strict"), ("S2", "S3 lenient", "S2 to S3 lenient")):
            for c in CONDS:
                res, _ = block(ds, c)
                if a in res and b in res:
                    items.append((f"{dl} {c}: {lab}", *paired(res[a], res[b])))
    for c in CONDS:
        runs_c, runs_s = load(rdir("p2caution", "test", c)), load(rdir("p3v2", "test", c))
        if runs_c and runs_s:
            items.append((f"AnnoCTR {c}: caution prompt to S3 strict", *paired(summarise(runs_c, "S2"), summarise(runs_s, "S3 strict"))))
    fig, ax = plt.subplots(figsize=(8, 0.28 * len(items) + 1.2))
    for i, (lab, m, lo, hi) in enumerate(items):
        y = len(items) - i
        ax.plot([lo, hi], [y, y], color=TEAL if "S3" in lab else BLUE, lw=2); ax.scatter([m], [y], color="black", s=14, zorder=3)
    ax.set_yticks(range(len(items), 0, -1)); ax.set_yticklabels([x[0] for x in items], fontsize=7)
    ax.axvline(0, color="black", lw=0.8); ax.axvline(-0.03, color=CORAL, lw=0.8, ls="--")
    ax.set_xlabel("Paired change in parent-level F1 (95% bootstrap CI); dashed line = pre-registered margin -0.03")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "fig_forest.png", dpi=300); plt.close(fig)


def fig_detection(rates):
    labels = ["Stripped techniques flagged (C2)", "Strong conflicts detected (C3S)", "False alarms (C1)"]
    keys = ["stripped", "detect", "false"]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for i, (ds, dl, col) in enumerate((("test", "AnnoCTR test", TEAL), ("tram", "TRAM", BLUE))):
        vals = [100 * rates[ds][k][0] / rates[ds][k][1] if rates[ds][k][1] else 0 for k in keys]
        bars = ax.bar(np.arange(3) + (i - 0.5) * 0.36, vals, 0.36, color=col, label=dl)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.0f}%", ha="center", fontsize=8)
    ax.set_xticks(range(3)); ax.set_xticklabels(labels, fontsize=8); ax.set_ylabel("Share of cases (%)"); ax.set_ylim(0, 112)
    ax.legend(frameon=False, fontsize=8); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "fig_detection.png", dpi=300); plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = load(rdir("p2", "tram", "C1"))
    vocab = {x.split(".")[0] for rows in base for r in rows for x in r["gold"]} if base else set()
    parts = ["# Results tables (generated by src/evaluation/make_results.py; do not edit by hand)\n"]
    t, _ = main_table("test", "table_annoctr_test", "Table A. AnnoCTR test split (33 reports), parent-level scores")
    parts.append(t)
    t, _ = main_table("tram", "table_tram", "Table B. TRAM (C1: 149 reports; C2 and C3S: fixed 40-report subsample; one run each)", vocab=vocab,
                      extra_notes=["TRAM annotates only 50 techniques; about two thirds of wrong drafted answers lie outside that vocabulary, so raw TRAM F1 "
                                   "understates every system and is not comparable with AnnoCTR. The in-vocabulary column is post hoc and exploratory."])
    parts.append(t)
    rows, rates = scorecard(vocab)
    parts.append(write_table("table_scorecard", ["Outcome", "AnnoCTR test", "TRAM", "Rule"], rows, "Table C. Pre-registered outcomes"))
    t, _ = ablation_table()
    parts.append(t)
    t, _ = main_table("dev", "table_dev", "Table D (appendix). Development set (16 reports), three runs")
    parts.append(t)
    (OUT / "tables.md").write_text("\n".join(parts))
    fig_grounding(); fig_risk_coverage(); fig_forest(); fig_detection(rates)
    print("wrote:", ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()

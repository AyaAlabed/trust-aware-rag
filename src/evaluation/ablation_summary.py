"""Ablation summary on the AnnoCTR test split.
Usage: python src/evaluation/ablation_summary.py C1 C2 C3S
Rows: System 2; System 2 + caution prompt (no agent); System 3 strict and lenient, each with and without extra retrieval.
Paired comparisons are bootstrap CIs over reports (mean of each report over its runs)."""
import sys

from dev_summary import load, paired, summarise

ROWS = [("S2 agentic", "results/p2_test_{}_era", "S2"),
        ("S2 + caution prompt", "results/p2caution_test_{}_era", "S2"),
        ("S3 strict", "results/p3v2_test_{}_era", "S3 strict"),
        ("S3 strict, no refetch", "results/p3v2norefetch_test_{}_era", "S3 strict"),
        ("S3 lenient", "results/p3v2_test_{}_era", "S3 lenient"),
        ("S3 lenient, no refetch", "results/p3v2norefetch_test_{}_era", "S3 lenient")]
PAIRS = [("S2 agentic", "S2 + caution prompt", "effect of the caution prompt alone"),
         ("S2 + caution prompt", "S3 strict", "agent versus prompt-only caution"),
         ("S3 strict, no refetch", "S3 strict", "value of extra retrieval (strict)"),
         ("S3 lenient, no refetch", "S3 lenient", "value of extra retrieval (lenient)")]


def main(conds):
    for c in conds:
        res = {}
        for label, tmpl, policy in ROWS:
            runs = load(tmpl.format(c))
            if runs:
                res[label] = summarise(runs, policy)
        if not res:
            continue
        print(f"\n=== Ablations, AnnoCTR test, condition {c} ===")
        print(f"{'system':24} {'runs':>4} {'F1 mean':>8} {'run SD':>7} {'prec':>6} {'recall':>7} {'ungrounded':>10} {'withheld':>9} {'contested':>9}")
        for k, s in res.items():
            print(f"{k:24} {s['runs']:4d} {s['f1']:8.3f} {s['sd']:7.3f} {s['prec']:6.3f} {s['rec']:7.3f} {s['ungr']:10.1%} {s['withheld']:9.1%} {s['contested']:9.1%}")
        for a, b, what in PAIRS:
            if a in res and b in res:
                m, lo, hi = paired(res[a], res[b])
                print(f"  paired F1 change {a} -> {b} ({what}): {m:+.3f} (95% CI {lo:+.3f} to {hi:+.3f})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

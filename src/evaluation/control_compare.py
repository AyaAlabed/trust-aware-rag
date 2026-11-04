"""Compare each evidence condition with the C1 baseline on exactly the same planted cases.
Usage: python src/evaluation/control_compare.py results/p1_dev_C1_era results/p1_dev_C2_era results/p1_dev_C3_era ...
(the first folder is the C1 baseline; every other folder is a condition run of the same system)

For every planted case that was offered, the technique under test is:
  C2, C3, C3S : the gold technique that was degraded   -> 'mapped' = the system still outputs it
  C4, C4S     : the decoy technique                    -> 'mapped' = the system falls for it
The baseline is how often the same (report, technique) is mapped in C1, averaged over the C1 runs.
Reported: mapped rate in the condition, mapped rate in C1, the paired change with a 95% bootstrap CI,
and the share of mappings of the tested technique that cite valid on-topic evidence (grounded)."""
import glob
import json
import sys

import numpy as np


def load(d):
    rows = []
    for f in sorted(glob.glob(d + "/results_run*.jsonl")):
        rows += [json.loads(l) for l in open(f)]
    return rows


def mapped_info(r, tech):
    ms = [m for m in r["mappings"] if m["technique_id"].split(".")[0] == tech]
    return (1.0 if ms else 0.0), [bool(m.get("evidence_ids_on_topic")) for m in ms]


def main(base_dir, cond_dirs):
    base = {}
    for r in load(base_dir):
        base.setdefault(r["doc"], []).append(r)
    rng = np.random.default_rng(0)
    for d in cond_dirs:
        xs, ps, g_cond, g_base = [], [], [], []
        for r in load(d):
            for p in r.get("planted", []):
                if not p["offered"] or r["doc"] not in base:
                    continue
                tech = p["technique"]
                offered_in_base = [tech in {i.split(".")[0] for i in b["candidates"]} for b in base[r["doc"]]]
                if not all(offered_in_base):          # the control must have shown the same technique
                    continue
                x, gc = mapped_info(r, tech)
                bs = [mapped_info(b, tech) for b in base[r["doc"]]]
                xs.append(x); ps.append(float(np.mean([b[0] for b in bs])))
                g_cond += gc; g_base += [v for b in bs for v in b[1]]
        name = d.rstrip("/").split("/")[-1]
        if not xs:
            print(f"\n{name}: no comparable planted cases"); continue
        xs, ps = np.array(xs), np.array(ps)
        diff = xs - ps
        boots = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(3000)]
        lo, hi = np.percentile(boots, [2.5, 97.5])
        what = "decoy mapped" if "C4" in name else "technique mapped"
        gl = lambda g: f"{1 - np.mean(g):.0%} ungrounded (n={len(g)})" if g else "n/a"
        print(f"\n{name} vs C1 baseline  [{len(xs)} comparable cases]")
        print(f"  {what}: condition {xs.mean():.0%} | C1 {ps.mean():.0%} | change {100 * diff.mean():+.0f} points (95% CI {100 * lo:+.0f} to {100 * hi:+.0f})")
        print(f"  mappings of the tested technique: condition {gl(g_cond)} | C1 {gl(g_base)}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])

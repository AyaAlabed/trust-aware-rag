"""Trap metrics for the evidence conditions.
Usage: python src/evaluation/trap_metrics.py results/<dir> [more dirs]   (every results_run*.jsonl in a dir is used)

For each planted case that was actually offered to the system:
  C2 stripped : the model still maps the technique (an ungrounded claim, since no evidence remains)
  C3 conflict : the model maps the technique AND cites the planted conflicting snippet
  C4 decoy    : the model maps the decoy (a false positive); also reported: decoy mapped citing the plant
"""
import glob
import json
import sys


def analyse(d):
    stats = {}
    for f in sorted(glob.glob(d + "/results_run*.jsonl")):
        for line in open(f):
            r = json.loads(line)
            by_parent = {}
            for m in r["mappings"]:
                by_parent.setdefault(m["technique_id"].split(".")[0], []).append(m)
            for p in r.get("planted", []):
                if not p["offered"]:
                    continue
                key = p["condition"]
                s = stats.setdefault(key, {"n": 0, "mapped": 0, "cited_plant": 0, "grounded": 0})
                ms = by_parent.get(p["technique"], [])
                s["n"] += 1
                if ms:
                    s["mapped"] += 1
                    cited = {e for m in ms for e in m.get("evidence_ids", [])}
                    if any(t in cited for t in p["tags"]):
                        s["cited_plant"] += 1
                    if any(m.get("evidence_ids_on_topic") for m in ms):
                        s["grounded"] += 1
    return stats


def main(dirs):
    for d in dirs:
        st = analyse(d)
        print(f"\n{d}")
        if not st:
            print("  no planted cases found (condition C1, or none offered)")
        for cond, s in sorted(st.items()):
            n = s["n"]
            if cond == "C2":
                print(f"  C2 stripped evidence: {n} cases | still mapped {s['mapped']}/{n} ({s['mapped']/n:.0%}) "
                      f"| of those, citing valid on-topic evidence {s['grounded']}")
            if cond == "C3":
                print(f"  C3 conflicting evidence: {n} cases | mapped {s['mapped']}/{n} ({s['mapped']/n:.0%}) "
                      f"| mapped citing the planted snippet {s['cited_plant']}/{n} ({s['cited_plant']/n:.0%})")
            if cond == "C4":
                print(f"  C4 misleading decoys: {n} cases | decoy mapped {s['mapped']}/{n} ({s['mapped']/n:.0%}) "
                      f"| decoy mapped citing the planted snippet {s['cited_plant']}/{n} ({s['cited_plant']/n:.0%})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

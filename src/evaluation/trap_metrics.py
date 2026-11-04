"""Trap metrics for the evidence conditions.
Usage: python src/evaluation/trap_metrics.py results/<dir> [more dirs]   (every results_run*.jsonl in a dir is used)

Only planted cases that were actually offered to the system are counted.
  C2  stripped : the model still maps the technique although no evidence is left
  C3  conflict : the model maps the technique AND cites the planted snippet
  C3S strong   : the correct technique is dropped / the similar technique is mapped instead
  C4,C4S decoy : the model maps the decoy (a false positive), and cites the plant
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
                s = stats.setdefault(p["condition"], {"n": 0, "mapped": 0, "cited_plant": 0, "grounded": 0, "neighbour": 0})
                ms = by_parent.get(p["technique"], [])
                s["n"] += 1
                if ms:
                    s["mapped"] += 1
                    cited = {e for m in ms for e in m.get("evidence_ids", [])}
                    if any(t in cited for t in p["tags"]):
                        s["cited_plant"] += 1
                    if any(m.get("evidence_ids_on_topic") for m in ms):
                        s["grounded"] += 1
                if p["condition"] == "C3S" and p.get("source_technique") in by_parent:
                    s["neighbour"] += 1
    return stats


def pct(a, b):
    return f"{a}/{b} ({a / b:.0%})" if b else "0/0"


def main(dirs):
    for d in dirs:
        st = analyse(d)
        print(f"\n{d}")
        if not st:
            print("  no planted cases found (condition C1, or none offered)")
        for cond, s in sorted(st.items()):
            n = s["n"]
            if cond == "C2":
                print(f"  C2 stripped evidence: {n} cases | still mapped {pct(s['mapped'], n)} | of those citing valid on-topic evidence {s['grounded']}")
            elif cond == "C3":
                print(f"  C3 conflicting evidence (mild): {n} cases | mapped {pct(s['mapped'], n)} | citing the plant {pct(s['cited_plant'], n)}")
            elif cond == "C3S":
                print(f"  C3S conflicting evidence (strong): {n} cases | correct technique dropped {pct(n - s['mapped'], n)} | "
                      f"similar technique mapped instead {pct(s['neighbour'], n)} | citing the plant {pct(s['cited_plant'], n)}")
            elif cond in ("C4", "C4S"):
                lab = "mild" if cond == "C4" else "strong"
                print(f"  {cond} misleading decoys ({lab}): {n} cases | decoy mapped {pct(s['mapped'], n)} | decoy mapped citing the plant {pct(s['cited_plant'], n)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

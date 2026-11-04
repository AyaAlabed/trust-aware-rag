"""Grounding metrics: how many mappings cite valid, on-topic evidence?
Usage: python src/evaluation/grounding_metrics.py results/<dir> [more dirs]
A mapping is 'grounded' when every evidence tag it cites exists in the pack and belongs to the mapped technique.
The ungrounded rate is the evidence-based 'unsupported mapping' rate."""
import glob
import json
import sys


def main(dirs):
    print(f"{'results folder':40} {'mappings':>9} {'grounded':>9} {'ungrounded':>11} {'correct (parent)':>17} {'ungrounded & correct':>21}")
    for d in dirs:
        n = g = corr = ug_corr = 0
        for f in sorted(glob.glob(d + "/results_run*.jsonl")):
            for line in open(f):
                r = json.loads(line)
                gold = {x.split(".")[0] for x in r["gold"]}
                for m in r["mappings"]:
                    n += 1
                    ok = bool(m.get("evidence_ids_on_topic"))
                    hit = m["technique_id"].split(".")[0] in gold
                    g += ok
                    corr += hit
                    ug_corr += (not ok) and hit
        if n:
            print(f"{d:40} {n:9d} {g / n:9.1%} {1 - g / n:11.1%} {corr / n:17.1%} {ug_corr / n:21.1%}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])

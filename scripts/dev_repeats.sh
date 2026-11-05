#!/bin/bash
# Development-set repeats for confidence intervals. Frozen configuration: evaluator v2, K=60, era annoctr, seed 13.
# Drafts that were already run are served from the cache, so only new calls cost money.
set -e
cd "$(dirname "$0")/.."
# 1. complete the v2 matrix at run 0
for c in C2 C4 C4S; do
  python src/systems/system3.py --condition $c --evaluator v2 --n 16 --run 0 --era annoctr --out results/p3v2_dev_${c}_era
done
# 2. extra runs of Systems 1 and 2 for the two conditions that carry the story
for c in C2 C3S; do
  for r in 1 2; do
    python src/systems/run_conditions.py --system standard --condition $c --n 16 --run $r --era annoctr --out results/p1_dev_${c}_era
    python src/systems/run_conditions.py --system agentic  --condition $c --n 16 --run $r --era annoctr --out results/p2_dev_${c}_era
  done
done
# 3. System 3 (evaluator v2): three runs on C1, C2 and C3S
for c in C1 C2 C3S; do
  for r in 0 1 2; do
    python src/systems/system3.py --condition $c --evaluator v2 --n 16 --run $r --era annoctr --out results/p3v2_dev_${c}_era
  done
done
echo "ALL DONE"

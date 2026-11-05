#!/bin/bash
# CONFIRMATORY RUN on the AnnoCTR test split (33 reports). Frozen configuration, as pre-registered in docs/analysis_plan.md.
# Plan: C1 x3 runs, C2 x2 runs, C3S x2 runs, for Systems 1, 2 and 3. Do not edit code between this run and the end of the project.
# If it crashes, re-run the identical command: finished calls are served from the cache at no cost.
set -e
cd "$(dirname "$0")/.."
run_all () {   # $1 = condition, $2 = run index
  python src/systems/run_conditions.py --system standard --condition $1 --split test --allow-test --n 33 --run $2 --era annoctr --out results/p1_test_${1}_era
  python src/systems/run_conditions.py --system agentic  --condition $1 --split test --allow-test --n 33 --run $2 --era annoctr --out results/p2_test_${1}_era
  python src/systems/system3.py --condition $1 --evaluator v2 --split test --allow-test --n 33 --run $2 --era annoctr --out results/p3v2_test_${1}_era
}
for r in 0 1 2; do run_all C1 $r; done
for r in 0 1; do run_all C2 $r; done
for r in 0 1; do run_all C3S $r; done
echo "TEST RUN COMPLETE"

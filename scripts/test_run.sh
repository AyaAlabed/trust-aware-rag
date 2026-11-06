#!/bin/bash
# One run index of the pre-registered confirmatory plan (C1 runs 0-2, C2 and C3S runs 0-1), for Systems 1, 2 and 3.
# Usage: bash scripts/test_run.sh <run index>        Same commands and arguments as scripts/test_annoctr.sh.
# Different run indices use different cache keys, so they can safely run in parallel terminals.
set -e
cd "$(dirname "$0")/.."
r=$1
conds="C1"
if [ "$r" -le 1 ]; then conds="C1 C2 C3S"; fi
for c in $conds; do
  python src/systems/run_conditions.py --system standard --condition $c --split test --allow-test --n 33 --run $r --era annoctr --out results/p1_test_${c}_era
  python src/systems/run_conditions.py --system agentic  --condition $c --split test --allow-test --n 33 --run $r --era annoctr --out results/p2_test_${c}_era
  python src/systems/system3.py --condition $c --evaluator v2 --split test --allow-test --n 33 --run $r --era annoctr --out results/p3v2_test_${c}_era
done
echo "TEST RUN $r COMPLETE"

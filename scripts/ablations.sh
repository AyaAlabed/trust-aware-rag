#!/bin/bash
# Pre-registered ablations on the AnnoCTR test split (see docs/analysis_plan_amendment_2.md).
# Usage: bash scripts/ablations.sh caution     -> System 2 + caution prompt (about 1.1 dollars, new calls)
#        bash scripts/ablations.sh norefetch   -> System 3 without extra retrieval (all calls cached, about 0 dollars)
# If it crashes, re-run the identical command: finished calls are served from the cache at no cost.
set -e
cd "$(dirname "$0")/.."
mode=$1
common="--split test --allow-test --n 33 --era annoctr"
if [ "$mode" = "caution" ]; then
  for spec in "C1 0" "C1 1" "C2 0" "C3S 0"; do
    set -- $spec
    python src/systems/run_ablations.py --ablation caution --system agentic --condition $1 $common --run $2 --out results/p2caution_test_${1}_era
  done
elif [ "$mode" = "norefetch" ]; then
  for spec in "C1 0" "C1 1" "C1 2" "C2 0" "C2 1" "C3S 0" "C3S 1"; do
    set -- $spec
    python src/systems/run_ablations.py --ablation norefetch --condition $1 --evaluator v2 $common --run $2 --out results/p3v2norefetch_test_${1}_era
  done
else
  echo "usage: bash scripts/ablations.sh caution|norefetch"; exit 1
fi
echo "ABLATION $mode COMPLETE"

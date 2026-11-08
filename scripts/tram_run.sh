#!/bin/bash
# TRAM external evaluation (see docs/analysis_plan_amendment_1.md).
# Usage: bash scripts/tram_run.sh full   -> C1 on all 149 reports, one run
#        bash scripts/tram_run.sh sub    -> C2 and C3S on the fixed 40-report subsample, one run each
# If it crashes, re-run the identical command: finished calls are served from the cache at no cost.
set -e
cd "$(dirname "$0")/.."
one () {   # $1 = condition, $2 = extra flag
  python src/systems/run_tram.py --system s1 --condition $1 $2 --run 0 --out results/p1_tram_${1}_era
  python src/systems/run_tram.py --system s2 --condition $1 $2 --run 0 --out results/p2_tram_${1}_era
  python src/systems/run_tram.py --system s3 --condition $1 $2 --run 0 --out results/p3v2_tram_${1}_era
}
if [ "$1" = "full" ]; then
  one C1 ""
elif [ "$1" = "sub" ]; then
  one C2 "--subsample"
  one C3S "--subsample"
else
  echo "usage: bash scripts/tram_run.sh full|sub"; exit 1
fi
echo "TRAM $1 COMPLETE"

"""Ablation runner. The frozen systems are reused unchanged; only one thing is switched.

  --ablation caution    System 2 with an added evidence rule in the reasoner prompt (no Evidence Evaluation Agent).
                        Takes the arguments of run_conditions.py, e.g.
                        python src/systems/run_ablations.py --ablation caution --system agentic --condition C2 --split test --allow-test --n 33 --era annoctr --run 0 --out results/p2caution_test_C2_era
  --ablation norefetch  System 3 with extra retrieval switched off (max_rounds = 0). Takes the arguments of system3.py, e.g.
                        python src/systems/run_ablations.py --ablation norefetch --condition C1 --evaluator v2 --split test --allow-test --n 33 --era annoctr --run 0 --out results/p3v2norefetch_test_C1_era
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data"))

CAUTION = ("\n\nEvidence rule: report a technique only if at least one of the evidence snippets listed for that candidate "
           "supports it, and cite those snippets in evidence_ids. If a candidate has no evidence, or its evidence is weak, "
           "off-topic or in conflict with its definition, do not report it, even if the report text seems to describe it.")


def main():
    if "--ablation" not in sys.argv:
        sys.exit(__doc__)
    i = sys.argv.index("--ablation")
    mode = sys.argv[i + 1]
    del sys.argv[i:i + 2]
    if mode == "caution":
        import systems.pack_systems as ps
        ps.SYSTEM_V2 = ps.SYSTEM_V2 + CAUTION
        ps.REASON1_V2 = ps.REASON1_V2 + CAUTION
        import systems.run_conditions as rc
        rc.main()
    elif mode == "norefetch":
        import systems.system3 as s3
        s3.CFG["max_rounds"] = 0
        s3.main()
    else:
        sys.exit("unknown ablation: " + mode)


if __name__ == "__main__":
    main()

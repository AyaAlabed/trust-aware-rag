# Amendment 2 to the analysis plan (ablations)

Written and committed before any ablation was run. The frozen system (git tag `dev-frozen-v1`) is unchanged; each ablation switches exactly one thing.

## Record of the TRAM results (git tag `tram-run-v1`)
Pre-specified P1 on TRAM, C1, 149 reports, one run, parent-level F1, System 3 minus System 2: strict +0.004 (95% CI -0.000 to +0.008), lenient +0.001
(95% CI -0.001 to +0.002). Both meet the non-inferiority margin of -0.03. On AnnoCTR test the strict policy did not (-0.022, CI -0.042 to -0.005).
P2 on the 40-report subsample, C2: unsupported mappings 44.3% (System 2) and 47.4% (System 1) against 0.0% for System 3 strict; label F1 change
for System 3 strict -0.166 (95% CI -0.196 to -0.134). P3 detection rates are reported from `src/evaluation/s3_metrics.py`.

## Ablations (AnnoCTR test split, 33 reports)
A1 Prompt-only caution. System 2 with one added evidence rule in the reasoner prompt (see `CAUTION` in `src/systems/run_ablations.py`), and no
Evidence Evaluation Agent. Runs: C1 two runs, C2 one run, C3S one run. Question: can an instruction alone produce the grounding that the agent produces?
Decision rule fixed now: the separate agent is said to add grounding beyond prompting if, in C2, the caution prompt leaves more than 10% of final
mappings ungrounded, or more than 10% of the stripped techniques still mapped. Otherwise the dissertation will state that prompting alone achieves the
grounding and that the agent's added value is the audit trail, the explicit flags and the conflict marking.
A2 No extra retrieval. System 3 with `max_rounds = 0`, using the same cached drafts as the main runs (C1 three runs, C2 two runs, C3S two runs).
Question: how much does the extra-retrieval step contribute? Reported descriptively with paired intervals; no decision threshold.

## Not run
A stronger evaluator model (a different, larger model as the Evidence Evaluation Agent) is not run because of the API budget. It is listed as a limitation
and as future work.

## Reporting
All ablation results are reported, including negative ones, with the paired comparisons printed by `src/evaluation/ablation_summary.py`. No tuning.

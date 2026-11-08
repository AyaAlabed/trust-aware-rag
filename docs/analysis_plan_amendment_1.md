# Amendment 1 to the analysis plan (TRAM external evaluation)

Written and committed before any TRAM run. The frozen system (git tag `dev-frozen-v1`, `configs/system3_frozen.json`) is unchanged.

## Record of the AnnoCTR confirmatory run (git tag `test-run-annoctr-v1`)
The run was completed as planned (C1 three runs, C2 two runs, C3S two runs; Systems 1, 2 and 3; 33 reports) and no code was changed after freezing.
Pre-specified primary outcome P1 (C1, System 3 strict minus System 2, parent-level F1): change -0.022, 95% CI -0.042 to -0.005.
The lower bound is below the margin of -0.03, so non-inferiority is NOT shown for the strict policy. The lenient policy gave -0.008 (95% CI -0.019 to +0.001).
P2 and P3 are reported from `src/evaluation/test_summary.py` and `src/evaluation/s3_metrics.py`. Any further analysis of why the strict policy lost
recall on the test split is exploratory and will be labelled as such.

## TRAM design
- Reports are reassembled from the sentence-level source data (`multi_label.json`); the leading "title: ... url: ..." header is removed
  (it can span several source sentences). Reports with at least one label: 149; label pairs: 1,653; distinct labels: 50.
- Labels are reconciled to ATT&CK v20 with the same two mappings as before (T1562.001 to T1685, T1574.002 to T1574.001).
- Era alignment uses the techniques active in TRAM's own ATT&CK file (version 13.1) plus the two mapped successors.
- Leakage rule: evidence whose citation text contains the start of the report's title is excluded (9 of 149 reports affected; a lower bound).
- Parent-level F1 is the primary score. Sub-technique (exact identifier) F1 is a secondary score reported for TRAM only.

## Deviation from the plan, caused by the API budget
Planned: C1 three runs, C2 two runs, C3S two runs on TRAM. Actual: C1 one run on all 149 reports; C2 and C3S one run each on a fixed random
subsample of 40 reports (seed 13, `data/processed/tram_subsample.json`). Reason: about 2.3 dollars per full condition-run.
Consequences: no run-to-run SD for TRAM; confidence intervals are bootstrap intervals over reports; the C2 and C3S results are descriptive.

## Outcomes and decision rules
P1, P2 and P3 and their margins are unchanged, and both System 3 policies are reported together. No tuning on TRAM.

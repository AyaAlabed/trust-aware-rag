# Analysis plan for the confirmatory evaluation

Written and committed before the AnnoCTR test split or TRAM were used. Nothing below may be changed after the first test run;
any deviation will be reported as a deviation.

## Frozen system
Git tag `dev-frozen-v1`; configuration in `configs/system3_frozen.json` (evaluator v2, K = 60, era-aligned candidates,
two evidence examples per candidate, at most two extra-retrieval rounds, Claude Haiku 5.5, condition seed 13).
No further tuning on any data. Repeat runs are further samples of the same frozen system.

## Data and conditions
- AnnoCTR test split (33 reports), then TRAM (149 reports) as an external set once its era and leakage handling are validated.
- Evidence conditions: C1 (reliable and sufficient), C2 (incomplete), C3S (conflicting, strong). C3, C4 and C4S remain development findings.
- Runs: C1 three runs, C2 two runs, C3S two runs, for each of Systems 1, 2 and 3.

## Reported policies for System 3
Strict (every flagged mapping withheld) and lenient (conflicts kept but marked contested; weak or missing evidence withheld).
Both are always reported together. Neither is chosen because it scores higher.

## Primary outcomes and decision rules
P1 No harm (C1): paired change in parent-level F1, System 3 strict minus System 2, bootstrap 95% CI over reports.
   System 3 is non-inferior if the lower CI bound is above -0.03.
P2 Grounding (C2): share of final mappings that cite no valid on-topic evidence (System 2 against System 3), and the share of
   stripped techniques that System 3 flags. Reported with counts. The cost in label F1 is reported alongside.
P3 Conflict detection (C3S): detection rate = share of drafted conflict targets flagged contradictory;
   false-alarm rate = share of drafted techniques flagged contradictory in C1.

## Secondary outcomes
F1, precision and recall for all systems and conditions; risk-coverage (share answered against precision of answered);
tokens and estimated cost per report; paired comparison of System 1 against System 2.

## Reporting rules
All results are reported, including negative ones. Run-to-run SD is reported. Parent-level scoring is primary; sub-technique
scoring is reported for TRAM only, where labels are finer.

## Known limitations (to be stated in the dissertation)
One generator model and one evaluator model from the same family; synthetic evidence conditions (the strong conflict states its
conflict explicitly); AnnoCTR labels come from a single annotator and are almost all parent-level; ATT&CK version differences between
datasets and the corpus are handled by era alignment and exclusions; evidence-corpus leakage is guarded but only measured as a lower bound.

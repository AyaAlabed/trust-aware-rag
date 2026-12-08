# Trust-Aware Agentic RAG for Reliable MITRE ATT&CK Mapping from Cyber Threat Intelligence

Code, stored runs and result tables of an MSc dissertation (Northumbria University London, MSc Artificial Intelligence and Technology).
Author: Aya Alabed. Supervisor: Dr Abulrahman Salih.

## What the project does

Three systems map cyber threat intelligence (CTI) reports to MITRE ATT&CK techniques and are compared on identical inputs:

1. **System 1**: standard retrieval-augmented generation (RAG).
2. **System 2**: agentic RAG (planner, retriever and reasoner).
3. **System 3**: trust-aware agentic RAG, which adds an Evidence Evaluation Agent. The agent scores the evidence of every drafted technique and accepts the technique, marks it as contested, or withholds it.

The systems are compared under three evidence conditions: C1 (intact evidence), C2 (incomplete evidence) and C3S (conflicting evidence). The test sets are the AnnoCTR test split (33 reports) and the TRAM reports (149 reports for C1 and a seeded subsample of 40 reports for C2 and C3S).

## Structure of the repository

| Folder | Content |
|---|---|
| `src/data/` | Corpus builder and leakage guard |
| `src/retrieval/` | Retriever, evidence store and agentic retrieval |
| `src/systems/` | The three systems, the run scripts and the ablations |
| `src/evaluation/` | Evidence conditions, scoring and the generator of the result tables |
| `configs/` | Frozen configurations |
| `docs/` | Analysis plan and its amendments |
| `results/` | One folder per run; `results/accuracy_round/` holds the exploratory tests of the dissertation (Section 5.9) |
| `reports/results/` | `tables.md` and the result charts |
| `data/processed/` | Processed data files |
| `notebooks/`, `scripts/`, `tools/` | Exploration notebooks, run scripts and analysis helpers |

## Data

The raw data are not stored in this repository. They keep their own licences:

- MITRE ATT&CK Enterprise (STIX bundle, version 20.0): https://github.com/mitre-attack/attack-stix-data
- AnnoCTR (CC BY-SA 4.0): https://github.com/boschresearch/anno-ctr-lrec-coling-2024
- TRAM (Apache 2.0): https://github.com/center-for-threat-informed-defense/tram

## Requirements

- Python packages: see `requirements.txt`.
- An Anthropic API key in a local `.env` file. The file is excluded from Git and is not part of the repository.

## Result tables

`reports/results/tables.md` is generated from the stored runs by `src/evaluation/make_results.py`. Every model call of the experiments is cached and logged, so the stored runs can be analysed again without new calls.

## Version-control tags

The tags mark the steps of the experimental protocol (Appendix F of the dissertation):
`dev-frozen-v1`, `analysis-plan-v1`, `test-run-annoctr-v1`, `analysis-plan-amendment-1`, `tram-run-v1`, `analysis-plan-amendment-2` and `ablations-v1`.
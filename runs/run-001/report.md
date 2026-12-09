# ChainReaction Evaluation Report

## Run Metadata

- **Run ID**: `run-20261209T034932Z-9046ad27`
- **Snapshot ID**: `snap-db12d4609af5b8b6`
- **Timestamp (UTC)**: `2026-12-09T03:49:32.405041+00:00`
- **Fixture Mode**: `False`
- **Methods**: `chainreaction, patent_similarity, network_search, link_prediction`
- **Scenarios**: `12`
- **Label-Leakage Isolated**: `True`

## Stratified Retrieval Results (Method x Direction x K)

| Method | Direction | K | N | P@K | R@K | F1@K | Hit@K | MRR | nDCG@K | MAP@K | Error Rate | Mean ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| chainreaction | backward | 1 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 29.604 |
| chainreaction | backward | 3 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 29.604 |
| chainreaction | backward | 5 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 29.604 |
| chainreaction | forward | 1 | 7 | 0.142857 | 0.028571 | 0.047619 | 0.142857 | 0.142857 | 0.142857 | 0.142857 | 0.0 | 6.803 |
| chainreaction | forward | 3 | 7 | 0.095238 | 0.057143 | 0.071429 | 0.142857 | 0.142857 | 0.10056 | 0.079365 | 0.0 | 6.803 |
| chainreaction | forward | 5 | 7 | 0.114286 | 0.114286 | 0.114286 | 0.142857 | 0.142857 | 0.112288 | 0.091905 | 0.0 | 6.803 |
| link_prediction | backward | 1 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.122 |
| link_prediction | backward | 3 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.122 |
| link_prediction | backward | 5 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.122 |
| link_prediction | forward | 1 | 7 | 0.142857 | 0.028571 | 0.047619 | 0.142857 | 0.142857 | 0.142857 | 0.142857 | 0.0 | 0.157 |
| link_prediction | forward | 3 | 7 | 0.095238 | 0.057143 | 0.071429 | 0.142857 | 0.142857 | 0.109337 | 0.095238 | 0.0 | 0.157 |
| link_prediction | forward | 5 | 7 | 0.085714 | 0.085714 | 0.085714 | 0.142857 | 0.142857 | 0.099888 | 0.078571 | 0.0 | 0.157 |
| network_search | backward | 1 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.114 |
| network_search | backward | 3 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.114 |
| network_search | backward | 5 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.114 |
| network_search | forward | 1 | 7 | 0.0 | 0.0 | 0.0 | 0.0 | 0.047619 | 0.0 | 0.0 | 0.0 | 0.117 |
| network_search | forward | 3 | 7 | 0.047619 | 0.028571 | 0.035714 | 0.142857 | 0.047619 | 0.03352 | 0.015873 | 0.0 | 0.117 |
| network_search | forward | 5 | 7 | 0.085714 | 0.085714 | 0.085714 | 0.142857 | 0.047619 | 0.063836 | 0.040952 | 0.0 | 0.117 |
| patent_similarity | backward | 1 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.101 |
| patent_similarity | backward | 3 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.101 |
| patent_similarity | backward | 5 | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.101 |
| patent_similarity | forward | 1 | 7 | 0.0 | 0.0 | 0.0 | 0.0 | 0.071429 | 0.0 | 0.0 | 0.0 | 0.103 |
| patent_similarity | forward | 3 | 7 | 0.095238 | 0.057143 | 0.071429 | 0.142857 | 0.071429 | 0.075817 | 0.055556 | 0.0 | 0.103 |
| patent_similarity | forward | 5 | 7 | 0.085714 | 0.085714 | 0.085714 | 0.142857 | 0.071429 | 0.073539 | 0.050476 | 0.0 | 0.103 |

## Coverage & Applicability Summary

| Method | Predictions | Non-Empty Ranked | Mean Candidates | Path Metrics Applicable |
|---|---:|---:|---:|---|
| chainreaction | 12 | 11 | 2.42 | True |
| link_prediction | 12 | 12 | 23.0 | False |
| network_search | 12 | 12 | 7.58 | True |
| patent_similarity | 12 | 12 | 22.0 | False |

- **Path Assessments**: 2 assessed, 46 not_applicable.
- **Quantitative Assessments**: 3 assessed (3 within tolerance).

## Failure Taxonomy Summary

| Method | Failure Category | Count |
|---|---|---:|
| chainreaction | unresolved | 2 |
| network_search | truncated | 3 |

## Reproduction Commands

```bash
python -m evaluation validate --manifest datasets\evaluation\manifest.json
python -m evaluation run --manifest datasets\evaluation\manifest.json --methods chainreaction patent_similarity network_search link_prediction --out runs\run-001
python -m evaluation score --run runs\run-001 --judgments <judgments.jsonl>
python -m evaluation report --run runs\run-001
```

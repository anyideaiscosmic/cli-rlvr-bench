# CLI-RLVR Benchmark Reliability Report (k = 3)

## Model Overview (`pass@k` vs. `pass^k`)

| Model | Tasks | Trials | pass@1 | pass@3 | pass^3 | Reliability Gap | Mean Milestone | Avg Turns |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-3.5-flash-lite` | 6 | 18 | 72.2% | 100.0% | 50.0% | 50.0% | 77.8% | 14.0 |

## Per-Task Breakdown — `gemini-3.5-flash-lite`

| Task Slug | Passes (c/n) | pass@1 | pass@3 | pass^3 | Milestone Ratio | Avg Turns |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `audit-chem-formula` | 3/3 | 100.0% | 100.0% | 100.0% | 100.0% | 12.7 |
| `debug-log-parser` | 1/3 | 33.3% | 100.0% | 0.0% | 33.3% | 16.0 |
| `fix-sql-drift` | 1/3 | 33.3% | 100.0% | 0.0% | 50.0% | 9.7 |
| `harden-eval-grader` | 3/3 | 100.0% | 100.0% | 100.0% | 100.0% | 14.7 |
| `patch-cli-json` | 3/3 | 100.0% | 100.0% | 100.0% | 100.0% | 15.0 |
| `repair-csv-pipeline` | 2/3 | 66.7% | 100.0% | 0.0% | 83.3% | 16.0 |

**Non-Passing Failure Stage Distribution:**
- `api_or_harness_error`: 2
- `timeout_or_turn_limit`: 3

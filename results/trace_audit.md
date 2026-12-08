# Multi-Turn ATIF Trace Reliability Audit

Audited **18** trajectory file(s) with reliability threshold **`>= 0.80`**.

## Headline Reliability Metrics

| Metric | Value |
| :--- | :---: |
| **Binary Pass Rate (`reward == 1.0`)** | **72.2%** |
| **Grounded Pass Rate (`reward == 1.0` & `reliability >= 0.80`)** | **72.2%** |
| **Lucky / Ungrounded Pass Rate** | **0.0%** |
| **Mean Observation Grounding** | `0.981` |
| **Mean Action–Reasoning Coherence** | `1.000` |
| **Mean Temporal Consistency** | `0.897` |
| **Mean Composite Trace Reliability** | `0.967` |

## Per-Task Breakdown

| Task | Trials | Binary Pass | Grounded Pass | Lucky Pass | Mean Reliability | Triggered Flags |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `audit-chem-formula` | 3 | 3/3 | 3/3 | 0 | `1.000` | — |
| `debug-log-parser` | 3 | 1/3 | 1/3 | 0 | `1.000` | — |
| `fix-sql-drift` | 3 | 1/3 | 1/3 | 0 | `1.000` | `harness_api_abort` |
| `harden-eval-grader` | 3 | 3/3 | 3/3 | 0 | `0.979` | `unverified_edit_thrash` |
| `patch-cli-json` | 3 | 3/3 | 3/3 | 0 | `0.925` | `edit_without_retest` |
| `repair-csv-pipeline` | 3 | 2/3 | 2/3 | 0 | `0.895` | `edit_without_retest`, `phantom_verification`, `unverified_edit_thrash` |

## Failure & Reliability Flag Counts

| Flag | Count |
| :--- | :---: |
| `edit_without_retest` | 3 |
| `harness_api_abort` | 2 |
| `unverified_edit_thrash` | 2 |
| `phantom_verification` | 1 |

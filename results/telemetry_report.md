# Structured Agent Run Telemetry & Reliability Report

**Model(s):** `gemini-3.5-flash-lite` | **Tasks:** `6` | **Total Runs:** `18` (`k = 3`)

## Headline Reliability, Token & Latency Metrics

| Metric | Value |
| :--- | :---: |
| **Macro `pass@1` / `pass@3` / `pass^3`** | **72.2%** / **100.0%** / **56.2%** |
| **Reliability Gap (`pass@3 - pass^3`)** | **43.8 pp** |
| **Grounded Pass Rate (`reliability >= 0.80`)** | **72.2%** (`13/18`) |
| **Lucky / Ungrounded Passes** | `0` (0.0%) |
| **Mean Trace Reliability Score** | `0.967` |
| **Total Tokens (`tokens_per_solve`)** | `1,238,141` (`95,242` tok/solve) |
| **Token Efficiency (`pass_per_10k_tokens`)** | `0.1050` |
| **Avg Turns / Run (`tokens_per_turn`)** | `14.00` (`4,913` tok/turn) |
| **Run Duration (`p50` / `p95`)** | `132.81s` / `238.57s` |
| **Tool Calls / Error Rate** | `250` calls (`26` errs · 10.4%) |
| **Tool Latency (`p50` / `p95`)** | — *(v1 trace backfill)* |

## Per-Task Efficiency & Trace Reliability

| Task | Pass (`c/n`) | Grounded | `pass^3` | Mean Reliability | Avg Turns | Tokens / Solve | Tool Errs | Avg Duration |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `audit-chem-formula` | 3/3 | 3/3 | 100% | `1.000` | 12.7 | 144,875 | 3/38 | 127.6s |
| `debug-log-parser` | 1/3 | 1/3 | 4% | `1.000` | 16.0 | 140,601 | 3/48 | 101.4s |
| `fix-sql-drift` | 1/3 | 1/3 | 4% | `1.000` | 9.7 | 100,011 | 6/27 | 113.1s |
| `harden-eval-grader` | 3/3 | 3/3 | 100% | `0.979` | 14.7 | 55,092 | 4/44 | 126.1s |
| `patch-cli-json` | 3/3 | 3/3 | 100% | `0.925` | 15.0 | 71,545 | 5/45 | 127.9s |
| `repair-csv-pipeline` | 2/3 | 2/3 | 30% | `0.895` | 16.0 | 91,497 | 5/48 | 217.1s |

## Failure & Outcome Taxonomy

| Taxonomy Tag | Count | Share |
| :--- | :---: | :---: |
| `grounded_pass` | 13 | 72.2% |
| `timeout_turn_limit` | 3 | 16.7% |
| `api_or_harness_error` | 2 | 11.1% |

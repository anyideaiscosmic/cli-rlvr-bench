# cli-rlvr-bench

[![Verify Harbor RLVR Tasks](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml/badge.svg)](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml)
[![License: MIT + CC-BY-4.0](https://img.shields.io/badge/License-MIT%20%2B%20CC--BY--4.0-blue.svg)](LICENSE)
[![Spec: Harbor / Terminal-Bench 2.0+](https://img.shields.io/badge/Spec-Harbor%20%2F%20Terminal--Bench%202.0%2B-10b981.svg)](scripts/audit_tasks.py)

An open-source, **Harbor / Terminal-Bench 2.0+ compatible** containerized CLI agent evaluation suite, deterministic **RLVR verifier harness**, and `pass@k` vs. `pass^k` reliability benchmark.

> **Data Provenance:** 100% original tasks, synthetic fixtures, reference solutions, and deterministic verifiers. Contains zero proprietary, confidential, or NDA-protected client data.

---

## Live Benchmark Highlights (`gemini-3.5-flash-lite`, `k = 3`)

Evaluated across **6 isolated Docker tasks × 3 trials (`18` runs)** on GitHub Actions (`--network none`, `max_turns = 16`, post-hoc verifier injection):

| Model | Tasks | Trials | `pass@1` | `pass@3` | `pass^3` | Reliability Gap | Mean Milestone | Avg Turns |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-3.5-flash-lite` | 6 | 18 | **72.2%** | **100.0%** | **50.0%** | **50.0%** | **77.8%** | 14.0 |

![CLI-RLVR Benchmark Reliability Gap](assets/reliability_gap.png)

*Full failure-stage breakdown, turn-budget ablation, and harness engineering notes are documented in [CASE_STUDY.md](CASE_STUDY.md) and [results/summary.md](results/summary.md).*

---

## Six-Task Harbor Benchmark Suite

Every task passes automated **Null (`0.0`)** and **Oracle (`1.0`)** Docker CI gates on every push and tests agent patches against unseen perturbed fixtures to prevent hardcoded reward hacking:

| Task Slug | Difficulty | Domain | Core Broken State & Anti-Reward-Hacking Verifier |
| :--- | :---: | :--- | :--- |
| [`fix-sql-drift`](tasks/fix-sql-drift/instruction.md) | Medium | SQLite / Data | Join fan-out duplication, `NULL` discount corruption, non-idempotent writes + hidden perturbed SQLite DB check |
| [`debug-log-parser`](tasks/debug-log-parser/instruction.md) | Medium | Linux / Gzip | Nested `.log.gz` discovery, invalid `\xff\xfe` UTF-8 bytes, invalid calendar dates + hidden log tree check |
| [`repair-csv-pipeline`](tasks/repair-csv-pipeline/instruction.md) | Medium | Data Science | Timezone string-sort drift, `NaN`/`inf` propagation, dedup order, cross-sensor rolling window + perturbed CSV check |
| [`patch-cli-json`](tasks/patch-cli-json/instruction.md) | Medium | Systems CLI | Shallow merge clobbering, `"__DELETE__"` sentinels, atomic `os.replace`, strict POSIX exit codes (`0`/`1`/`2`) |
| [`audit-chem-formula`](tasks/audit-chem-formula/instruction.md) | Medium | Scientific Python | Nested `()`/`[]` groups, hydrate coefficients (`·2H2O`), invalid formula rejection + isomorphic equivalence (`CH3COOH` vs `C2H4O2`) |
| [`harden-eval-grader`](tasks/harden-eval-grader/instruction.md) | Hard | Meta-RLVR Audit | Leaky grader vulnerable to static hardcoding & input tampering; verified against **1 good solver (`1.0`) + 5 adversarial cheaters (`0.0`)** |

---

## Engineering & Evaluation Standards

* **Canonical Harbor 5-Part Task Contract:** Each task isolates `task.toml`, goal-only `instruction.md`, `environment/Dockerfile` (with baked `pytest`), hidden `solution/solve.sh`, and `tests/test.sh` + `test_outputs.py`.
* **Dual-Signal RLVR Rewards:** Verifiers write scalar pass/fail rewards to `/logs/verifier/reward.txt` (`0.0` / `1.0`) and granular per-test milestone scores to `/logs/verifier/reward.json`.
* **Static Audit + Cloud Null/Oracle CI (`.github/workflows/verify-tasks.yml`):** `scripts/audit_tasks.py` enforces Harbor slug format (`<= 3` tokens), `task.toml` schema, LF script endings, Debian base images, instruction hygiene, and Dockerfile isolation (`tests/` and `solution/` never enter the agent image).
* **Multi-Turn Sandboxed Harness (`harness/run_agent.py`):** Executes tool-use agents inside `--network none` containers, injects `/tests` post-hoc only after execution ends, logs ATIF-style trajectories (`results/traces/`), and classifies failures (`timeout_or_turn_limit`, `api_or_harness_error`, `premature_finish_no_verification`, `partial_spec_miss`).
* **Unbiased Reliability Metrics (`scripts/score_metrics.py`):** Computes exact `pass@k`, consistency `pass^k`, the Reliability Gap (`pass@k - pass^k`), and unit-tested aggregation (`tests/test_metrics.py`).

---

## Repository Structure

```text
cli-rlvr-bench/
├── README.md                          # Architecture, live k=3 results, and quickstart
├── CASE_STUDY.md                      # 3-minute Reliability Gap & harness engineering analysis
├── LICENSE                            # MIT (code) + CC-BY-4.0 (tasks & evaluation artifacts)
├── assets/
│   └── reliability_gap.png            # Per-task & macro pass@1 / pass@3 / pass^3 / milestone chart
├── .github/workflows/
│   ├── verify-tasks.yml               # Static audit + pytest + cloud Docker Null (0.0) / Oracle (1.0) CI
│   └── run-benchmark.yml              # Manual workflow_dispatch cloud Docker agent benchmark runner
├── tasks/                             # 6 self-contained Harbor / Terminal-Bench 2.0+ tasks
│   ├── audit-chem-formula/
│   ├── debug-log-parser/
│   ├── fix-sql-drift/
│   ├── harden-eval-grader/
│   ├── patch-cli-json/
│   └── repair-csv-pipeline/
├── harness/
│   └── run_agent.py                   # Isolated multi-turn Gemini tool-use runner + ATIF logger
├── scripts/
│   ├── audit_tasks.py                 # Harbor static task & sandbox-isolation linter
│   ├── score_metrics.py               # Unbiased pass@k, pass^k, and failure-stage scorer
│   └── plot_results.py                # Reproducible reliability chart generator
├── tests/
│   └── test_metrics.py                # Unit tests for pass@k / pass^k math and slug rules
└── results/
    ├── benchmark_runs.jsonl           # 18 logged trial summaries (gemini-3.5-flash-lite, k=3)
    ├── summary.json                   # Aggregated JSON metrics
    ├── summary.md                     # Auto-generated Markdown reliability table
    └── traces/                        # Full turn-by-turn ATIF-style agent trajectories
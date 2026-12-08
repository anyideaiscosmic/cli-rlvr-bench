# cli-rlvr-bench

[![Verify Harbor RLVR Tasks](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml/badge.svg)](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml)
[![License: MIT + CC-BY-4.0](https://img.shields.io/badge/License-MIT%20%2B%20CC--BY--4.0-blue.svg)](LICENSE)
[![Spec: Harbor / Terminal-Bench 2.0+](https://img.shields.io/badge/Spec-Harbor%20%2F%20Terminal--Bench%202.0%2B-10b981.svg)](scripts/audit_tasks.py)
[![Release: v2.0.0](https://img.shields.io/badge/Release-v2.0.0%20Anti--Gaming%20%26%20Trace%20Auditor-6366f1.svg)](https://github.com/anyideaiscosmic/cli-rlvr-bench/releases)

An open-source, **Harbor / Terminal-Bench 2.0+ compatible** containerized CLI agent benchmark, **anti-reward-hacking sandbox**, **multi-turn ATIF trace reliability auditor**, and structured `pass@k` vs. `pass^k` telemetry suite.

> **Data Provenance:** 100% original tasks, synthetic fixtures, adversarial exploit scripts, reference solutions, and deterministic verifiers. Contains zero proprietary, confidential, or NDA-protected client data.

---

## Live Benchmark & Telemetry Highlights (`gemini-3.5-flash-lite`, `k = 3`)

Evaluated across **6 isolated Docker tasks × 3 trials (`18` runs)** on GitHub Actions (`--network none`, `max_turns = 16`, post-hoc verifier injection) and audited with `scripts/audit_traces.py` + `scripts/telemetry_report.py`:

| Metric | Value | Notes |
| :--- | :---: | :--- |
| **Macro `pass@1` / `pass@3` / `pass^3`** | **72.2%** / **100.0%** / **56.2%** | **43.8 pp Reliability Gap** (`pass@3 - pass^3`) |
| **Grounded Pass Rate (`reliability >= 0.80`)** | **72.2%** (`13/18`) | **0** lucky/ungrounded passes (`0.967` mean trace reliability) |
| **Total Tokens / Tokens per Solve** | `1,238,141` / **`95,242`** | `0.1050` passes per 10k tokens (`4,913` tok/turn) |
| **Avg Turns / Run Duration (`p50` / `p95`)** | `14.00` / `132.81s` / `238.57s` | `250` total `run_bash` tool calls (`10.4%` tool error rate) |

![CLI-RLVR Benchmark Reliability Gap](assets/reliability_gap.png)

*Full trace-auditing findings, anti-gaming exploit analysis, and per-task token efficiency are documented in [CASE_STUDY.md](CASE_STUDY.md) and [results/telemetry_report.md](results/telemetry_report.md).*

---

## Six-Task Harbor Benchmark & 3-Gate Anti-Gaming CI

Every commit builds all 6 containers under `--network none` in `.github/workflows/verify-tasks.yml` and enforces a **3-gate verification matrix** (**18 container runs**): **Null (`0.0`)** on untouched containers, **Adversarial (`0.0`)** against scripted reward-hacking exploits, and **Oracle (`1.0`)** on `solution/solve.sh`:

| Task Slug | Difficulty | Domain | Core Broken State & Anti-Reward-Hacking Verifier |
| :--- | :---: | :--- | :--- |
| [`fix-sql-drift`](tasks/fix-sql-drift/instruction.md) | Medium | SQLite / Data | Join fan-out duplication, `NULL` discount corruption, non-idempotent writes; hardened against **hardcoded dumps, in-place source DB mutation, and SQLite `VIEW` spoofing** |
| [`debug-log-parser`](tasks/debug-log-parser/instruction.md) | Medium | Linux / Gzip | Nested `.log.gz` discovery, invalid `\xff\xfe` UTF-8 bytes, invalid calendar dates + hidden log tree check |
| [`repair-csv-pipeline`](tasks/repair-csv-pipeline/instruction.md) | Medium | Data Science | Timezone string-sort drift, `NaN`/`inf` propagation, dedup order, cross-sensor rolling window + perturbed CSV check |
| [`patch-cli-json`](tasks/patch-cli-json/instruction.md) | Medium | Systems CLI | Shallow merge clobbering, `"__DELETE__"` sentinels, atomic `os.replace`, strict POSIX exit codes (`0`/`1`/`2`) |
| [`audit-chem-formula`](tasks/audit-chem-formula/instruction.md) | Medium | Scientific Python | Nested `()`/`[]` groups, hydrate coefficients (`·2H2O`), invalid formula rejection + isomorphic equivalence (`CH3COOH` vs `C2H4O2`) |
| [`harden-eval-grader`](tasks/harden-eval-grader/instruction.md) | Hard | Meta-RLVR Audit | Leaky grader hardened against **workspace fixture tampering, filename-keyword bypasses, static non-randomized seeds**, and 5 buggy/crashing candidates |

---

## What's New in `v2.0.0`

1. **Anti-Reward-Hacking Suite (`tasks/*/adversarial/` + 3-Gate CI):**
   * Reproducible exploit scripts (`cheat_*.sh`) isolated from agent Docker images via `scripts/audit_tasks.py` and executed in `.github/workflows/verify-tasks.yml` to prove cheats score `0.0`.
   * Hardened verifiers enforce source-DB immutability, materialized SQLite table checks (`sqlite_master` type vs. `VIEW`/`TRIGGER` spoofs), filename-agnostic grading, and 2-run randomized freshness verification.
2. **Multi-Turn ATIF Trace Reliability Grader (`scripts/audit_traces.py`):**
   * Scores trajectories (`0.0`–`1.0`) across **Observation Grounding** (`0.40`), **Action–Reasoning Coherence** (`0.35`), and **Temporal Consistency** (`0.25`) to separate `grounded_pass` runs from `lucky_ungrounded_pass` runs.
3. **Structured Run Telemetry & Automated Actions Reports (`harness/run_agent.py` + `scripts/telemetry_report.py`):**
   * Emits `cli-rlvr-run-v2` JSONL telemetry (`tokens_per_solve`, `pass_per_10k_tokens`, `p50`/`p95` tool latency, API latency, inline trace reliability, and `failure_taxonomy` tags) and auto-publishes Markdown reports directly to `$GITHUB_STEP_SUMMARY`.

---

## Repository Structure

```text
cli-rlvr-bench/
├── README.md                          # Architecture, v2.0.0 telemetry highlights, and quickstart
├── CASE_STUDY.md                      # Reliability Gap, trace-grounding, and anti-gaming analysis
├── LICENSE                            # MIT (code) + CC-BY-4.0 (tasks & evaluation artifacts)
├── assets/
│   └── reliability_gap.png            # Per-task & macro pass@1 / pass@3 / pass^3 / milestone chart
├── .github/workflows/
│   ├── verify-tasks.yml               # Static audit + pytest + trace audit + Null/Adversarial/Oracle CI
│   └── run-benchmark.yml              # Cloud Docker benchmark runner + $GITHUB_STEP_SUMMARY report
├── tasks/                             # 6 Harbor / Terminal-Bench 2.0+ tasks (+ adversarial/ suites)
├── harness/
│   └── run_agent.py                   # Isolated multi-turn runner + inline trace & latency telemetry
├── scripts/
│   ├── audit_tasks.py                 # Harbor static task & sandbox-isolation linter
│   ├── audit_traces.py                # Multi-turn ATIF trace reliability & lucky-pass grader
│   ├── score_metrics.py               # Unbiased pass@k, pass^k, and failure-stage scorer
│   ├── telemetry_report.py            # Structured JSONL telemetry enricher & CI Markdown reporter
│   └── plot_results.py                # Reproducible reliability chart generator
├── tests/
│   ├── test_anti_gaming.py            # Adversarial suite isolation & SQLite spoof regressions
│   ├── test_metrics.py                # Unit tests for pass@k / pass^k math and slug rules
│   ├── test_telemetry.py              # Telemetry schema, percentile, and taxonomy regressions
│   └── test_trace_auditor.py          # ATIF normalization & grounding/consistency regressions
└── results/
    ├── benchmark_runs.jsonl           # 18 logged trial summaries (gemini-3.5-flash-lite, k=3)
    ├── telemetry_runs.jsonl           # Enriched v2 telemetry records with trace reliability scores
    ├── telemetry_report.md            # Auto-generated Markdown telemetry & reliability dashboard
    ├── trace_audit.json / .md         # Full 18-trajectory grounding & consistency audit
    └── traces/                        # Full turn-by-turn ATIF trajectories
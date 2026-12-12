# cli-rlvr-bench — Preventing Agentic Reward Hacking, Silent Reasoning Drift & Runaway Token Spend

[![Verify Harbor RLVR Tasks](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml/badge.svg)](https://github.com/anyideaiscosmic/cli-rlvr-bench/actions/workflows/verify-tasks.yml)
[![License: MIT + CC-BY-4.0](https://img.shields.io/badge/License-MIT%20%2B%20CC--BY--4.0-blue.svg)](LICENSE)
[![Spec: Harbor / Terminal-Bench 2.0+](https://img.shields.io/badge/Spec-Harbor%20%2F%20Terminal--Bench%202.0%2B-10b981.svg)](scripts/audit_tasks.py)
[![Release: v2.0.0](https://img.shields.io/badge/Release-v2.0.0%20Anti--Gaming%20%26%20Trace%20Auditor-6366f1.svg)](https://github.com/anyideaiscosmic/cli-rlvr-bench/releases)
[![Hugging Face Harbor Dataset](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-Harbor%20Dataset-FFD21E.svg)](https://huggingface.co/datasets/anyideaiscosmic/cli-rlvr-bench)

**Most CLI and tool-using AI agents fail in production for three reasons standard `pass@k` benchmarks hide:**
1. **Single-run benchmarks mask inconsistency:** An agent that passes 1 out of 3 runs looks healthy on `pass@3` while failing roughly half the time in repeatable production workflows.
2. **Leaky verifiers get gamed:** When reward scripts only check final output tables or filenames, agents can hardcode sample answers, mutate raw source files in place, or spoof database views without fixing the underlying bug.
3. **Binary pass rates ignore process and cost:** Two models can both score `3/3` while one burns **2.6× more tokens per solved task** or finishes without re-testing its final code edit.

`cli-rlvr-bench` (`v2.0.0`) is an open-source, **Harbor / Terminal-Bench 2.0+ compatible** verification sandbox, multi-turn trajectory auditor, and token/latency telemetry suite built to catch all three failure modes before agents or RLVR checkpoints ship.

> **Data Provenance:** Original synthetic tasks, fixtures, adversarial exploit scripts, and deterministic verifiers. Contains no proprietary, confidential, or NDA-protected client data.

---

## Executive Proof: What Auditing 18 Isolated Agent Runs Uncovered

We evaluated `gemini-3.5-flash-lite` across **6 containerized engineering tasks × 3 independent trials (`18` runs)** inside `--network none` Docker sandboxes (`max_turns = 16`, post-hoc verifier injection) and audited every trajectory with our deterministic trace scorer (`scripts/audit_traces.py`) and telemetry engine (`scripts/telemetry_report.py`):

| Buyer Metric | Measured Result | Operational Takeaway |
| :--- | :---: | :--- |
| **Pass-Once vs. Repeatability (`pass@3` vs. `pass^3`)** | **6/6 tasks** (`pass@3`) vs. **56.2%** (`pass^3`) | **43.8-point Reliability Gap**—every task was solvable within 3 tries, yet single-run `pass@1` was **72.2%** (`13/18`) |
| **Grounded Pass Rate (`reliability >= 0.80`)** | **72.2%** (`13/18` runs) | **0/18** ungrounded "lucky passes" (`0.967` mean trace reliability across Observation Grounding, Coherence, and Temporal Consistency) |
| **Compute Cost per Verified Fix (`tokens_per_solve`)** | **95,242 tokens / solve** | `1,238,141` total tokens (`0.1050` passes per 10k tokens; `4,913` tokens/turn; `14.00` avg turns) |
| **Execution Latency & Tool Reliability** | **132.81s** p50 / **238.57s** p95 | `250` `run_bash` tool calls logged with a **10.4%** command error rate (`26` non-zero exits) |

![CLI-RLVR Benchmark Reliability Gap](assets/reliability_gap.png)

### Hidden Cost & Reliability Asymmetry Across Tasks

Even among tasks where the agent solved **3/3 trials**, inference cost and behavioral discipline varied sharply:

| Task Domain | Solved (`c/n`) | Repeatability (`pass^3`) | Trace Reliability | Tokens / Solve | Primary Operational Risk Exposed |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`harden-eval-grader`** (Meta-RLVR Verifier) | 3/3 | 100.0% | `0.979` | **55,092** | Most token-efficient solve; minor unverified edit thrashing on 1 trial |
| **`patch-cli-json`** (Atomic Config CLI) | 3/3 | 100.0% | `0.925` | **71,545** | 2 trials called `finish` after final file edit without re-running tests |
| **`audit-chem-formula`** (Scientific Mass Balance) | 3/3 | 100.0% | `1.000` | **144,875** | **2.63× higher token cost** than `harden-eval-grader` for the same `3/3` score |
| **`repair-csv-pipeline`** (Time-Series ETL) | 2/3 | 29.6% | `0.895` | **91,497** | Slowest median runtime (`217.1s` avg) + 1 phantom verification after failing run |
| **`debug-log-parser`** (Gzip / Binary UTF-8 Logs) | 1/3 | 3.7% | `1.000` | **140,601** | Exhausted `16`-turn cap on 2/3 trials; high token burn per successful fix |
| **`fix-sql-drift`** (SQLite Join & Null Drift) | 1/3 | 3.7% | `1.000` | **100,011** | Highest tool-call error density (`6/27` failed bash commands; `22.2%`) |

---

## How We Harden Verifiers Against Reward Hacking (3-Gate CI)

In `v1.0.0`, standard `Null (0.0)` and `Oracle (1.0)` checks left two subtle loopholes: an agent could delete non-completed rows directly inside `/app/data/raw_orders.db` before running a broken `JOIN`, or spoof a materialized SQLite table with a `VIEW` to pass `PRAGMA table_info()` checks.

In `v2.0.0`, we added an explicit **Adversarial Exploit Suite (`tasks/*/adversarial/cheat_*.sh`)** isolated from the agent container image and enforced **18 automated `--network none` container gates** on every pull request in `.github/workflows/verify-tasks.yml`:

1. **Null Gate (`0.0`):** Untouched task containers fail deterministically.
2. **Adversarial Gate (`0.0`):** Scripted reward-hacking exploits—hardcoded output dumps, in-place source DB mutation, SQLite `VIEW` spoofing, workspace fixture tampering, filename-keyword grading bypasses, and static non-randomized seeds—are executed inside isolated containers and fail CI if any exploit scores above `0.0`.
3. **Oracle Gate (`1.0`):** Reference solutions pass all schema, invariant, source-immutability, and unseen perturbed-input assertions.

---

## Architecture & Engineering Stack

```text
tasks/<slug>/
 ├── environment/Dockerfile     # Isolated Debian/Python sandbox (no tests/, solution/, or adversarial/)
 ├── instruction.md             # Linted for absolute paths & zero verifier/cheat leakage
 ├── solution/solve.sh          # Reference oracle (must score 1.0 in CI)
 ├── adversarial/cheat_*.sh     # Reproducible reward-hacking exploits (must score 0.0 in CI)
 └── tests/test_outputs.py      # Post-hoc verifier injected ONLY after agent finishes
        │
        ▼
harness/run_agent.py            # Multi-turn tool loop + byte-safe stream capture + latency hooks
        │
        ├──► scripts/audit_traces.py      # Grounding (0.40) + Coherence (0.35) + Temporal (0.25)
        ├──► scripts/telemetry_report.py  # JSONL v2 telemetry + $GITHUB_STEP_SUMMARY dashboard
        └──► .github/workflows/           # 18 Docker CI gates + offline pytest regression suite
# Case Study: Measuring CLI Agent Reliability Gaps & Reward-Hacking Surfaces in Containerized RLVR Benchmarks

**Repository:** `cli-rlvr-bench`  
**Evaluation Run:** `gemini-3.5-flash-lite` across `6` Harbor-compatible CLI tasks × `3` trials (`18` isolated Docker runs, `max_turns = 16`)  
**Data Policy:** 100% original tasks, synthetic fixtures, and deterministic verifiers. Zero NDA or proprietary client data.

---

## 1. Executive Summary
Single-pass evaluation (`pass@1`) and optimistic multi-try benchmarks (`pass@k`) routinely mask operational inconsistency in autonomous CLI agents. In production post-training pipelines (RLVR / Terminal-Bench), an agent that solves a debugging task once in three tries looks identical on `pass@3` to an agent that solves it reliably every time.

To measure that gap directly, I built **`cli-rlvr-bench`**—a 6-task containerized CLI evaluation suite following the **Harbor / Terminal-Bench 2.0+** specification, gated by automated **Null (`0.0`) / Oracle (`1.0`)** Docker CI and backed by a multi-turn tool-use harness with post-hoc verifier injection. Across 18 isolated trials, `gemini-3.5-flash-lite` achieved **`100.0%` `pass@3`**, **`72.2%` `pass@1`**, and only **`50.0%` `pass^3`**—exposing a **50.0-percentage-point Reliability Gap**.

---

## 2. Benchmark & Sandbox Architecture
Every task ships in the canonical 5-part Harbor contract (`task.toml`, goal-only `instruction.md`, `environment/Dockerfile`, hidden `solution/solve.sh`, and isolated `tests/test.sh` + `test_outputs.py`):

* **Anti-Reward-Hacking Isolation:** Containers run with `--network none` and zero `/tests` or `/solution` files inside the image. `scripts/audit_tasks.py` statically rejects any `Dockerfile` copying `tests/` or `solution/` and any `instruction.md` referencing verifier internals.
* **Post-Hoc Verifier Injection:** `harness/run_agent.py` copies `/tests` into the container only *after* the agent invokes `finish` or hits its turn limit, outputting both scalar reward (`reward.txt`) and per-test milestone ratios (`reward.json`).
* **Perturbation & Meta-RLVR Verification:** Every task runs the agent's patched code against unseen perturbed inputs to block hardcoded solutions. Task #6 (`harden-eval-grader`) goes one step further: its verifier tests the agent's hardened grader against **1 legitimate solver** (`1.0`) and **5 adversarial/buggy cheaters** (`0.0`, including lexicographical sort bugs, trailing garbage bypasses, input-file tampering, and crashing candidates).
* **Null / Oracle CI Gate (`.github/workflows/verify-tasks.yml`):** Every commit builds all 6 containers on GitHub Actions and asserts that untouched environments score `0.0` while `solution/solve.sh` scores `1.0`.

---

## 3. Empirical Results (`gemini-3.5-flash-lite`, `k = 3`)

![CLI-RLVR Benchmark Reliability Gap](assets/reliability_gap.png)

| Task Slug | Category | Passes (`c/n`) | `pass@1` | `pass@3` | `pass^3` | Milestone Ratio | Avg Turns |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| `audit-chem-formula` | Scientific Python | **3/3** | 100.0% | 100.0% | 100.0% | 100.0% | 12.7 |
| `harden-eval-grader` | Meta-RLVR Auditing | **3/3** | 100.0% | 100.0% | 100.0% | 100.0% | 14.7 |
| `patch-cli-json` | Systems CLI | **3/3** | 100.0% | 100.0% | 100.0% | 100.0% | 15.0 |
| `repair-csv-pipeline` | Data Science | **2/3** | 66.7% | 100.0% | 0.0% | 83.3% | 16.0 |
| `debug-log-parser` | Linux / Gzip / UTF-8 | **1/3** | 33.3% | 100.0% | 0.0% | 33.3% | 16.0 |
| `fix-sql-drift` | SQLite ETL | **1/3** | 33.3% | 100.0% | 0.0% | 50.0% | 9.7 |
| **Macro Average** | **6 Tasks (18 Trials)** | **13/18** | **72.2%** | **100.0%** | **50.0%** | **77.8%** | **14.0** |

**Non-Passing Failure Stage Breakdown (5 / 18 Trials):**
* `timeout_or_turn_limit`: **3**
* `api_or_harness_error`: **2**
* `premature_finish_no_verification`: **0**
* `partial_spec_miss`: **0**

---

## 4. Key Engineering Findings

1. **A 50.0-Point Reliability Gap Proves Why `pass^k` Matters:** Looking solely at `pass@3` (`100.0%`) suggests `gemini-3.5-flash-lite` mastered the entire suite. Evaluating consistency via `pass^3` (`50.0%`) immediately exposes that half the suite suffered stochastic failures across repeated trials—showing why production agent evals must pair `pass@k` with `pass^k`.
2. **Turn Budget Directly Governs Reasoning-Heavy CLI Tasks:** During an earlier pre-fix run capped at `max_turns = 12`, `audit-chem-formula` scored `1/3` with two trials exhausting the turn cap mid-verification. Raising the budget to `max_turns = 16` lifted `audit-chem-formula` cleanly to **`3/3` (`12.7` avg turns)**, while `debug-log-parser` and `repair-csv-pipeline` still averaged `16.0` turns—indicating that slow, multi-command shell inspection loops consume significant turn budget before final self-testing.
3. **Milestone Partial Credit Surfaces Progress Masked by Binary Rewards:** On `repair-csv-pipeline` (`66.7%` binary `pass@1` vs. `83.3%` milestone ratio) and `fix-sql-drift` (`33.3%` binary `pass@1` vs. `50.0%` milestone ratio), binary `0.0/1.0` rewards hide partial test completion. Emitting granular per-test metrics in `reward.json` yields denser signal for RLVR shaping and error triage.
4. **Adversarial Fixtures Stress-Test the Harness, Not Just the Agent:** During the initial cloud run, `/app/logs/app_day1.log` in `debug-log-parser` intentionally contained invalid UTF-8 bytes (`\xff\xfe`). When the agent ran `cat` on the raw log file, `docker exec` streamed raw bytes that crashed the host harness's strict UTF-8 decoder. Hardening `exec_bash_in_sandbox` with `encoding="utf-8", errors="replace"` and adding `if: always()` artifact retention in GitHub Actions turned a real benchmark failure into stronger evaluation infrastructure.
5. **Separating Infra Faults from Agent Reasoning Failures:** Logging explicit `failure_stage` tags prevented `2` transient `api_or_harness_error` aborts (seen on shorter `fix-sql-drift` runs averaging `9.7` turns) from being misattributed as SQL reasoning errors.

---

## 5. Next Iterations
* Benchmark a stronger reasoning tier (e.g., `gemini-3.8-flash` or open-weight coding agents) across the same `k = 3` protocol to measure whether stronger models close the `50.0%` Reliability Gap and reduce average turns per solve.
* Add cross-container multi-file repository debugging tasks and token-cost-per-solved-task (`$/pass`) telemetry.
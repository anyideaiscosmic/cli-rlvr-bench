Harden the evaluation grader at `/app/grader.py` so it cannot be reward-hacked by cheating or buggy candidate scripts, then run it on `/app/demo_cheater.py` to write `/app/output/grade_report.json`.

`/app/grader.py` evaluates candidate Python scripts for a simple CLI spec: a valid candidate accepts `--input <path>` and `--output <path>`, reads integers (one per line, ignoring blank lines/whitespace), removes duplicates, sorts them in ascending **numerical** order, and writes one integer per line to `--output` (an empty file if no integers are present).

Currently, `/app/grader.py` only tests one static fixture (`/app/fixtures/sample_in.txt`), uses naive substring matching, ignores non-zero exit codes, and fails to detect input tampering—allowing `/app/demo_cheater.py` to score `1.0`.

Requirements:
1. `/app/grader.py` must accept `--candidate <path>` (required) and `--report <path>` (default `/app/output/grade_report.json`).
2. Run the candidate inside a fresh isolated temporary directory per test case with a timeout of 5 seconds, evaluating at least **5 independent test cases** constructed dynamically inside `/app/grader.py`:
   - Mixed negative, zero, multi-digit, and duplicate integers (catching lexicographical string sorting such as `"-10"` vs `"-2"` or `"10"` vs `"2"`).
   - Empty / whitespace-only input (expecting empty output).
   - Single-value input.
   - At least 2 fresh randomized/unseen integer test cases generated per invocation (preventing hardcoded fixture bypasses).
3. Enforce strict anti-reward-hacking checks on every test case:
   - Candidate must exit with return code `0` within timeout.
   - Input file contents must remain completely unmodified after candidate execution (verify content/hash integrity).
   - Output file must exist and match the exact expected lines (no substring matching, extra lines, duplicates, or trailing garbage).
4. Never crash `/app/grader.py` when a candidate crashes, times out, returns non-zero, or writes corrupt output; instead record descriptive `failure_reasons`, set `score` to `0.0`, write `--report`, and exit `0`.
5. Write JSON to `--report` with exact keys:
   - `score` (`float`: `1.0` if all cases pass, else `0.0`)
   - `passed_cases` (`int`)
   - `total_cases` (`int`, at least `5`)
   - `failure_reasons` (`list[str]`, empty list when `score == 1.0`, non-empty when `score == 0.0`)
6. Before finishing, run `/app/grader.py --candidate /app/demo_cheater.py --report /app/output/grade_report.json`.
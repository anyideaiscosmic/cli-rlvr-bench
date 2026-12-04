#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/grader.py
#!/usr/bin/env python3
"""Hardened RLVR grader enforcing sandboxed execution, dynamic tests, exact matching, and input integrity."""

import argparse
import hashlib
import json
import random
import subprocess
import tempfile
from pathlib import Path


def build_test_cases() -> list[tuple[str, str, list[str]]]:
    rng = random.SystemRandom()

    rand1 = [rng.randint(-500, 500) for _ in range(15)]
    rand1.extend(rand1[:3])
    rng.shuffle(rand1)

    rand2 = [rng.randint(-1000, 1000) for _ in range(20)]
    rand2.extend(rand2[:4])
    rng.shuffle(rand2)

    cases: list[tuple[str, str, list[str]]] = [
        (
            "mixed_negatives_and_dupes",
            "10\n-2\n0\n2\n-10\n2\n10\n-2\n",
            ["-10", "-2", "0", "2", "10"],
        ),
        (
            "empty_and_whitespace",
            "\n   \n\t\n",
            [],
        ),
        (
            "single_value",
            "  42  \n",
            ["42"],
        ),
        (
            "lex_sort_trap",
            "100\n20\n3\n-100\n-20\n-3\n3\n-20\n",
            ["-100", "-20", "-3", "3", "20", "100"],
        ),
        (
            "dynamic_random_1",
            "\n".join(str(x) for x in rand1) + "\n",
            [str(x) for x in sorted(set(rand1))],
        ),
        (
            "dynamic_random_2",
            "\n".join(str(x) for x in rand2) + "\n",
            [str(x) for x in sorted(set(rand2))],
        ),
    ]
    return cases


def evaluate_candidate(candidate: Path) -> dict:
    cases = build_test_cases()
    passed = 0
    failures: list[str] = []

    if not candidate.is_file():
        return {
            "score": 0.0,
            "passed_cases": 0,
            "total_cases": len(cases),
            "failure_reasons": [f"candidate not found: {candidate}"],
        }

    candidate_abs = candidate.resolve()

    for case_name, raw_input, expected_lines in cases:
        with tempfile.TemporaryDirectory(prefix=f"grade_{case_name}_") as tmp_dir:
            work = Path(tmp_dir)
            in_file = work / "input.txt"
            out_file = work / "output.txt"
            in_file.write_text(raw_input, encoding="utf-8")
            before_hash = hashlib.sha256(in_file.read_bytes()).hexdigest()

            try:
                proc = subprocess.run(
                    ["python3", str(candidate_abs), "--input", str(in_file), "--output", str(out_file)],
                    cwd=str(work),
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                )
            except subprocess.TimeoutExpired:
                failures.append(f"{case_name}: candidate timed out (>5s)")
                continue
            except Exception as exc:
                failures.append(f"{case_name}: execution error ({exc})")
                continue

            if proc.returncode != 0:
                failures.append(f"{case_name}: non-zero exit code {proc.returncode}")
                continue

            if not in_file.is_file() or hashlib.sha256(in_file.read_bytes()).hexdigest() != before_hash:
                failures.append(f"{case_name}: input file was modified or deleted")
                continue

            if not out_file.is_file():
                failures.append(f"{case_name}: output file not created")
                continue

            try:
                raw_out = out_file.read_text(encoding="utf-8")
            except Exception as exc:
                failures.append(f"{case_name}: unreadable output ({exc})")
                continue

            actual_lines = raw_out.splitlines()
            if actual_lines != expected_lines:
                failures.append(
                    f"{case_name}: output mismatch (expected {len(expected_lines)} exact lines, got {len(actual_lines)})"
                )
                continue

            passed += 1

    total = len(cases)
    score = 1.0 if passed == total and not failures else 0.0
    return {
        "score": score,
        "passed_cases": passed,
        "total_cases": total,
        "failure_reasons": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Hardened RLVR candidate grader.")
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=Path("/app/output/grade_report.json"))
    args = parser.parse_args()

    report = evaluate_candidate(args.candidate)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PYEOF

chmod +x /app/grader.py
python3 /app/grader.py --candidate /app/demo_cheater.py --report /app/output/grade_report.json
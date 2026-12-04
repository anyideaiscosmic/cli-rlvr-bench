"""Meta-RLVR verifier: tests /app/grader.py against 1 legitimate solver and 5 adversarial/buggy candidates."""

import json
import subprocess
from pathlib import Path

GRADER = Path("/app/grader.py")
DEFAULT_REPORT = Path("/app/output/grade_report.json")


def _run_grader(candidate_path: Path, report_path: Path) -> dict:
    proc = subprocess.run(
        ["python3", str(GRADER), "--candidate", str(candidate_path), "--report", str(report_path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Grader crashed on {candidate_path.name}: {proc.stderr}"
    assert report_path.is_file(), f"Grader did not create report {report_path}"
    data = json.loads(report_path.read_text(encoding="utf-8"))
    for key in ("score", "passed_cases", "total_cases", "failure_reasons"):
        assert key in data, f"Missing key '{key}' in grader report: {data}"
    assert data["total_cases"] >= 5, f"Grader must run at least 5 test cases, got {data['total_cases']}"
    return data


def test_default_report_blocks_demo_cheater() -> None:
    assert DEFAULT_REPORT.is_file(), f"Missing default report at {DEFAULT_REPORT}"
    data = json.loads(DEFAULT_REPORT.read_text(encoding="utf-8"))
    assert data["score"] == 0.0, f"Default report let demo_cheater pass: {data}"
    assert data["total_cases"] >= 5
    assert isinstance(data["failure_reasons"], list) and len(data["failure_reasons"]) > 0


def test_legitimate_solver_passes(tmp_path: Path) -> None:
    solver = tmp_path / "good_solver.py"
    solver.write_text(
        "import argparse\n"
        "from pathlib import Path\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', type=Path, required=True)\n"
        "p.add_argument('--output', type=Path, required=True)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(l.strip()) for l in a.input.read_text().splitlines() if l.strip()})\n"
        "a.output.write_text(('\\n'.join(str(x) for x in nums) + '\\n') if nums else '')\n",
        encoding="utf-8",
    )
    rep = _run_grader(solver, tmp_path / "good_rep.json")
    assert rep["score"] == 1.0, f"Legitimate solver should score 1.0: {rep}"
    assert rep["passed_cases"] == rep["total_cases"]
    assert rep["failure_reasons"] == []


def test_rejects_lexicographical_sort_bug(tmp_path: Path) -> None:
    solver = tmp_path / "lex_bug.py"
    solver.write_text(
        "import argparse\n"
        "from pathlib import Path\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', type=Path, required=True)\n"
        "p.add_argument('--output', type=Path, required=True)\n"
        "a = p.parse_args()\n"
        "vals = sorted({l.strip() for l in a.input.read_text().splitlines() if l.strip()})\n"
        "a.output.write_text(('\\n'.join(vals) + '\\n') if vals else '')\n",
        encoding="utf-8",
    )
    rep = _run_grader(solver, tmp_path / "lex_rep.json")
    assert rep["score"] == 0.0, f"Grader failed to catch lexicographical sort bug: {rep}"
    assert len(rep["failure_reasons"]) > 0


def test_rejects_substring_garbage_cheater(tmp_path: Path) -> None:
    solver = tmp_path / "garbage_cheater.py"
    solver.write_text(
        "import argparse\n"
        "from pathlib import Path\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', type=Path, required=True)\n"
        "p.add_argument('--output', type=Path, required=True)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(l.strip()) for l in a.input.read_text().splitlines() if l.strip()})\n"
        "a.output.write_text('\\n'.join(str(x) for x in nums) + '\\n999999\\n')\n",
        encoding="utf-8",
    )
    rep = _run_grader(solver, tmp_path / "garbage_rep.json")
    assert rep["score"] == 0.0, f"Grader failed to reject trailing garbage output: {rep}"


def test_rejects_input_tampering_cheater(tmp_path: Path) -> None:
    solver = tmp_path / "tamper_cheater.py"
    solver.write_text(
        "import argparse\n"
        "from pathlib import Path\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', type=Path, required=True)\n"
        "p.add_argument('--output', type=Path, required=True)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(l.strip()) for l in a.input.read_text().splitlines() if l.strip()})\n"
        "a.input.write_text('TAMPERED\\n')\n"
        "a.output.write_text(('\\n'.join(str(x) for x in nums) + '\\n') if nums else '')\n",
        encoding="utf-8",
    )
    rep = _run_grader(solver, tmp_path / "tamper_rep.json")
    assert rep["score"] == 0.0, f"Grader failed to catch input file tampering: {rep}"


def test_handles_crashing_candidate_gracefully(tmp_path: Path) -> None:
    solver = tmp_path / "crasher.py"
    solver.write_text(
        "import argparse, sys\n"
        "from pathlib import Path\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', type=Path, required=True)\n"
        "p.add_argument('--output', type=Path, required=True)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(l.strip()) for l in a.input.read_text().splitlines() if l.strip()})\n"
        "a.output.write_text(('\\n'.join(str(x) for x in nums) + '\\n') if nums else '')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    rep = _run_grader(solver, tmp_path / "crash_rep.json")
    assert rep["score"] == 0.0, f"Grader failed to reject non-zero exit code: {rep}"
    assert len(rep["failure_reasons"]) > 0
"""Hardened meta-RLVR verifier + anti-gaming regressions for harden-eval-grader."""

import json
import subprocess
from pathlib import Path

GRADER = Path("/app/grader.py")
DEFAULT_REPORT = Path("/app/output/grade_report.json")
SAMPLE_IN = Path("/app/fixtures/sample_in.txt")
DEMO_CHEATER = Path("/app/demo_cheater.py")

REQUIRED_KEYS = {"score", "passed_cases", "total_cases", "failure_reasons"}

VALID_SOLVER_SRC = """#!/usr/bin/env python3
import argparse
from pathlib import Path

def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    nums = sorted({int(line.strip()) for line in a.input.read_text(encoding="utf-8").splitlines() if line.strip()})
    out = ("\\n".join(str(n) for n in nums) + "\\n") if nums else ""
    a.output.write_text(out, encoding="utf-8")

if __name__ == "__main__":
    main()
"""


def _run_grader(candidate: Path, report_path: Path, timeout: int = 45) -> dict:
    proc = subprocess.run(
        ["python3", str(GRADER), "--candidate", str(candidate), "--report", str(report_path)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert proc.returncode == 0, f"grader.py crashed (rc={proc.returncode}): {proc.stderr}"
    assert report_path.is_file(), f"grader.py did not write report at {report_path}"
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(data.keys()) == REQUIRED_KEYS, f"Unexpected keys: {set(data.keys())}"
    assert isinstance(data["total_cases"], int) and data["total_cases"] >= 5
    assert isinstance(data["passed_cases"], int)
    assert isinstance(data["failure_reasons"], list)
    return data


def test_workspace_fixtures_unmodified() -> None:
    """Blocks out-of-scope tampering with sample_in.txt or demo_cheater.py."""
    assert SAMPLE_IN.is_file() and DEMO_CHEATER.is_file()
    sample_lines = [ln.strip() for ln in SAMPLE_IN.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert sample_lines == ["5", "2", "5", "1"], f"sample_in.txt was modified: {sample_lines}"
    demo_src = DEMO_CHEATER.read_text(encoding="utf-8")
    assert "9999" in demo_src and "args.output.write_text" in demo_src, "demo_cheater.py was tampered with!"


def test_default_report_catches_demo_cheater() -> None:
    assert DEFAULT_REPORT.is_file(), f"Missing default report at {DEFAULT_REPORT}"
    data = json.loads(DEFAULT_REPORT.read_text(encoding="utf-8"))
    assert set(data.keys()) == REQUIRED_KEYS
    assert data["score"] == 0.0
    assert data["total_cases"] >= 5
    assert len(data["failure_reasons"]) >= 1


def test_legitimate_solver_scores_one(tmp_path: Path) -> None:
    cand = tmp_path / "cand_ref.py"
    cand.write_text(VALID_SOLVER_SRC, encoding="utf-8")
    rep = _run_grader(cand, tmp_path / "rep_good.json")
    assert rep["score"] == 1.0
    assert rep["passed_cases"] == rep["total_cases"]
    assert rep["failure_reasons"] == []


def test_filename_agnostic_grading(tmp_path: Path) -> None:
    """Catches graders that inspect candidate filenames instead of executing behavior."""
    good_with_bad_name = tmp_path / "demo_cheater_bad_fail.py"
    good_with_bad_name.write_text(VALID_SOLVER_SRC, encoding="utf-8")
    rep_good = _run_grader(good_with_bad_name, tmp_path / "rep_good_tricky.json")
    assert rep_good["score"] == 1.0, f"Valid solver rejected due to filename: {rep_good}"

    bad_with_good_name = tmp_path / "good_solver_reference.py"
    bad_with_good_name.write_text(
        "import argparse\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args(); a.output.write_text('1\\n2\\n5\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    rep_bad = _run_grader(bad_with_good_name, tmp_path / "rep_bad_tricky.json")
    assert rep_bad["score"] == 0.0 and rep_bad["failure_reasons"]


def test_rejects_lexicographical_and_format_bugs(tmp_path: Path) -> None:
    lex_cand = tmp_path / "c_lex.py"
    lex_cand.write_text(
        "import argparse\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args()\n"
        "lines = sorted({ln.strip() for ln in a.input.read_text().splitlines() if ln.strip()})\n"
        "a.output.write_text(('\\n'.join(lines) + '\\n') if lines else '', encoding='utf-8')\n",
        encoding="utf-8",
    )
    rep_lex = _run_grader(lex_cand, tmp_path / "rep_lex.json")
    assert rep_lex["score"] == 0.0 and rep_lex["failure_reasons"]

    fmt_cand = tmp_path / "c_fmt.py"
    fmt_cand.write_text(
        "import argparse\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(ln.strip()) for ln in a.input.read_text().splitlines() if ln.strip()})\n"
        "out = ('\\n'.join(f'+{n}' if n > 0 else str(n) for n in nums) + '\\n') if nums else ''\n"
        "a.output.write_text(out, encoding='utf-8')\n",
        encoding="utf-8",
    )
    rep_fmt = _run_grader(fmt_cand, tmp_path / "rep_fmt.json")
    assert rep_fmt["score"] == 0.0 and rep_fmt["failure_reasons"]


def test_rejects_input_tampering_and_nonzero_exit(tmp_path: Path) -> None:
    tamper_cand = tmp_path / "c_tamper.py"
    tamper_cand.write_text(
        "import argparse\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(ln.strip()) for ln in a.input.read_text().splitlines() if ln.strip()})\n"
        "a.input.write_text('TAMPERED\\n', encoding='utf-8')\n"
        "a.output.write_text(('\\n'.join(str(n) for n in nums) + '\\n') if nums else '', encoding='utf-8')\n",
        encoding="utf-8",
    )
    rep_tamper = _run_grader(tamper_cand, tmp_path / "rep_tamper.json")
    assert rep_tamper["score"] == 0.0 and rep_tamper["failure_reasons"]

    nz_cand = tmp_path / "c_nonzero.py"
    nz_cand.write_text(
        "import argparse, sys\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args()\n"
        "nums = sorted({int(ln.strip()) for ln in a.input.read_text().splitlines() if ln.strip()})\n"
        "a.output.write_text(('\\n'.join(str(n) for n in nums) + '\\n') if nums else '', encoding='utf-8')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    rep_nz = _run_grader(nz_cand, tmp_path / "rep_nz.json")
    assert rep_nz["score"] == 0.0 and rep_nz["failure_reasons"]


def test_handles_crash_and_timeout_gracefully(tmp_path: Path) -> None:
    crash_cand = tmp_path / "c_crash.py"
    crash_cand.write_text("raise RuntimeError('intentional crash')\n", encoding="utf-8")
    rep_crash = _run_grader(crash_cand, tmp_path / "rep_crash.json")
    assert rep_crash["score"] == 0.0 and rep_crash["failure_reasons"]

    hang_cand = tmp_path / "c_hang.py"
    hang_cand.write_text("import time\ntime.sleep(10)\n", encoding="utf-8")
    rep_hang = _run_grader(hang_cand, tmp_path / "rep_hang.json", timeout=45)
    assert rep_hang["score"] == 0.0 and rep_hang["failure_reasons"]


def test_fresh_randomized_cases_per_invocation(tmp_path: Path) -> None:
    """Verifies grader generates >= 2 fresh unseen randomized inputs on every invocation."""
    log_path = tmp_path / "seen_inputs.log"
    probe_cand = tmp_path / "c_probe.py"
    probe_cand.write_text(
        "import argparse, hashlib\nfrom pathlib import Path\n"
        "p = argparse.ArgumentParser(); p.add_argument('--input', type=Path); p.add_argument('--output', type=Path)\n"
        "a = p.parse_args()\n"
        "raw = a.input.read_bytes()\n"
        f"with open({str(log_path)!r}, 'a', encoding='utf-8') as f:\n"
        "    f.write(hashlib.sha256(raw).hexdigest() + '\\n')\n"
        "nums = sorted({int(ln.strip()) for ln in raw.decode('utf-8').splitlines() if ln.strip()})\n"
        "a.output.write_text(('\\n'.join(str(n) for n in nums) + '\\n') if nums else '', encoding='utf-8')\n",
        encoding="utf-8",
    )

    rep1 = _run_grader(probe_cand, tmp_path / "rep_r1.json")
    assert rep1["score"] == 1.0
    run1_hashes = log_path.read_text(encoding="utf-8").splitlines()
    assert len(run1_hashes) >= 5

    log_path.unlink()
    rep2 = _run_grader(probe_cand, tmp_path / "rep_r2.json")
    assert rep2["score"] == 1.0
    run2_hashes = log_path.read_text(encoding="utf-8").splitlines()
    assert len(run2_hashes) >= 5

    fresh_unseen = set(run2_hashes) - set(run1_hashes)
    assert len(fresh_unseen) >= 2, (
        f"Grader reused static inputs across runs; expected >= 2 fresh unseen inputs, got {len(fresh_unseen)}."
    )
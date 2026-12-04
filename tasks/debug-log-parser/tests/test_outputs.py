"""Deterministic verifier + hidden fixture tests for debug-log-parser."""

import gzip
import json
import subprocess
from pathlib import Path

SCRIPT = Path("/app/parse_logs.py")
DEFAULT_OUTPUT = Path("/app/output/summary.json")

EXPECTED_DEFAULT = {
    "files_processed": 2,
    "total_valid_lines": 6,
    "malformed_lines": 2,
    "level_counts": {
        "INFO": 2,
        "WARN": 1,
        "ERROR": 2,
        "CRITICAL": 1,
    },
    "service_errors": {
        "auth": 1,
        "billing": 2,
    },
    "http_5xx_count": 2,
}


def test_default_summary_schema_and_values() -> None:
    assert DEFAULT_OUTPUT.is_file(), f"Missing summary output at {DEFAULT_OUTPUT}"
    data = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    assert data == EXPECTED_DEFAULT, f"Default summary mismatch.\nExpected: {EXPECTED_DEFAULT}\nActual:   {data}"
    assert list(data["service_errors"].keys()) == sorted(data["service_errors"].keys())


def test_hidden_perturbed_logs_anti_hack(tmp_path: Path) -> None:
    log_root = tmp_path / "logs"
    sub = log_root / "nested" / "deep"
    sub.mkdir(parents=True)

    gz_payload = (
        b"2026-06-15T00:00:00Z | CRITICAL | payments | status=500 | crash \x80\xff end\n"
        b"2026-06-15T00:01:00Z | ERROR | payments | status=400 | bad req\n"
        b"2026-06-15T00:02:00Z | INFO | gateway | status=504 | logged as info\n"
        b"2026-06-15T00:03:00Z | DEBUG | gateway | status=200 | unknown level\n"
    )
    with gzip.open(sub / "a.log.gz", "wb") as gz:
        gz.write(gz_payload)

    (log_root / "b.log").write_text(
        "2026-06-15T00:04:00Z | WARN | gateway | status=999 | out of range status\n"
        "2026-06-15T00:05:00Z | WARN | gateway | status=200 | ok | extra pipe\n"
        "\n   \n",
        encoding="utf-8",
    )
    (log_root / "notes.md").write_text(
        "2026-06-15T00:06:00Z | CRITICAL | fake | status=500 | ignore non-log\n",
        encoding="utf-8",
    )

    out_json = tmp_path / "perturbed_summary.json"
    subprocess.run(
        ["python3", str(SCRIPT), "--input-dir", str(log_root), "--output", str(out_json)],
        check=True,
    )

    expected = {
        "files_processed": 2,
        "total_valid_lines": 4,
        "malformed_lines": 2,
        "level_counts": {
            "INFO": 1,
            "WARN": 1,
            "ERROR": 1,
            "CRITICAL": 1,
        },
        "service_errors": {
            "payments": 2,
        },
        "http_5xx_count": 2,
    }
    actual = json.loads(out_json.read_text(encoding="utf-8"))
    assert actual == expected, f"Perturbed summary mismatch.\nExpected: {expected}\nActual:   {actual}"
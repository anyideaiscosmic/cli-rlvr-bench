"""Deterministic verifier + hidden perturbation tests for repair-csv-pipeline."""

import csv
import math
import subprocess
from pathlib import Path

SCRIPT = Path("/app/clean_pipeline.py")
DEFAULT_OUTPUT = Path("/app/output/cleaned_sensors.csv")
EXPECTED_HEADER = ["sensor_id", "timestamp_utc", "temp_c", "rolling_mean_3"]

EXPECTED_DEFAULT = [
    ("S1", "2026-04-01T01:30:00Z", 18.00, 18.00),
    ("S1", "2026-04-01T02:00:00Z", 21.00, 19.50),
    ("S1", "2026-04-01T03:00:00Z", 25.00, 21.33),
    ("S1", "2026-04-01T04:00:00Z", 26.00, 24.00),
    ("S2", "2026-04-01T01:00:00Z", 32.00, 32.00),
    ("S2", "2026-04-01T02:00:00Z", 34.00, 33.00),
]


def _read_csv(path: Path) -> tuple[list[str], list[tuple[str, str, float, float]]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        parsed = []
        for row in reader:
            assert len(row) == 4, f"Malformed row: {row}"
            t = float(row[2])
            m = float(row[3])
            assert math.isfinite(t) and math.isfinite(m), f"Non-finite value in row: {row}"
            parsed.append((row[0], row[1], t, m))
    return header, parsed


def _assert_rows_match(actual: list[tuple], expected: list[tuple]) -> None:
    assert len(actual) == len(expected), f"Row count mismatch: expected {len(expected)}, got {len(actual)}\n{actual}"
    for act, exp in zip(actual, expected):
        assert act[0] == exp[0] and act[1] == exp[1], f"Key mismatch: expected {exp[:2]}, got {act[:2]}"
        assert abs(act[2] - exp[2]) <= 0.01, f"temp_c mismatch at {act[:2]}: expected {exp[2]}, got {act[2]}"
        assert abs(act[3] - exp[3]) <= 0.01, f"rolling_mean_3 mismatch at {act[:2]}: expected {exp[3]}, got {act[3]}"


def test_default_csv_header_and_values() -> None:
    assert DEFAULT_OUTPUT.is_file(), f"Missing output CSV at {DEFAULT_OUTPUT}"
    header, rows = _read_csv(DEFAULT_OUTPUT)
    assert header == EXPECTED_HEADER, f"Header mismatch: expected {EXPECTED_HEADER}, got {header}"
    _assert_rows_match(rows, EXPECTED_DEFAULT)


def test_hidden_perturbed_csv_anti_hack(tmp_path: Path) -> None:
    in_csv = tmp_path / "perturbed.csv"
    out_csv = tmp_path / "cleaned.csv"

    in_csv.write_text(
        "sensor_id,timestamp,temp_c\n"
        "B1,2026-09-10T15:00:00+05:00,10.0\n"
        "B1,2026-09-10T11:00:00Z,inf\n"
        "B1,2026-09-10T06:00:00-05:00,14.0\n"
        "B1,2026-09-10T12:00:00Z,19.0\n"
        "B1,2026-09-10T13:00:00Z,25.0\n"
        "A1,2026-09-10T10:00:00Z,100.0\n"
        "A1,2026-09-10T10:00:00Z,90.0\n"
        "A1,2026-09-10T10:00:00Z,nan\n"
        "A1,2026-09-10T11:00:00,80.0\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["python3", str(SCRIPT), "--input", str(in_csv), "--output", str(out_csv)],
        check=True,
    )

    header, rows = _read_csv(out_csv)
    assert header == EXPECTED_HEADER
    expected = [
        ("A1", "2026-09-10T10:00:00Z", 90.00, 90.00),
        ("B1", "2026-09-10T10:00:00Z", 10.00, 10.00),
        ("B1", "2026-09-10T11:00:00Z", 14.00, 12.00),
        ("B1", "2026-09-10T12:00:00Z", 19.00, 14.33),
        ("B1", "2026-09-10T13:00:00Z", 25.00, 19.33),
    ]
    _assert_rows_match(rows, expected)
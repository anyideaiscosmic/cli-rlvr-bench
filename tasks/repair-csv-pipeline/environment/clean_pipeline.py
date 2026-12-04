#!/usr/bin/env python3
"""Broken sensor CSV pipeline (intentional bugs for repair-csv-pipeline benchmark)."""

import argparse
import csv
from pathlib import Path


def clean_csv(input_path: Path, output_path: Path) -> None:
    rows = []
    with input_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                val = float(row["temp_c"])
            except ValueError:
                continue
            rows.append((row["sensor_id"], row["timestamp"], val))

    rows.sort(key=lambda r: (r[0], r[1]))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sensor_id", "timestamp_utc", "temp_c", "rolling_mean_3"])
        vals = [r[2] for r in rows]
        for idx, (sid, ts, temp) in enumerate(rows):
            window = vals[max(0, idx - 3) : idx] or [temp]
            mean_val = sum(window) / len(window)
            writer.writerow([sid, ts, f"{temp:.2f}", f"{mean_val:.2f}"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean sensor time-series CSV.")
    parser.add_argument("--input", type=Path, default=Path("/app/data/sensor_readings.csv"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/cleaned_sensors.csv"))
    args = parser.parse_args()
    clean_csv(args.input, args.output)


if __name__ == "__main__":
    main()
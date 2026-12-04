#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/clean_pipeline.py
#!/usr/bin/env python3
"""Fixed sensor CSV cleaning pipeline with UTC normalization, dedup, and per-sensor rolling means."""

import argparse
import csv
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def parse_utc(ts_raw: str) -> str | None:
    text = (ts_raw or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_temp(temp_raw: str) -> float | None:
    text = (temp_raw or "").strip()
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return val


def clean_csv(input_path: Path, output_path: Path) -> None:
    deduped: dict[tuple[str, str], float] = {}

    with input_path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            sid = (row.get("sensor_id") or "").strip()
            if not sid:
                continue
            ts_utc = parse_utc(row.get("timestamp", ""))
            temp = parse_temp(row.get("temp_c", ""))
            if ts_utc is None or temp is None:
                continue
            deduped[(sid, ts_utc)] = temp

    by_sensor: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (sid, ts_utc), temp in deduped.items():
        by_sensor[sid].append((ts_utc, temp))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sensor_id", "timestamp_utc", "temp_c", "rolling_mean_3"])

        for sid in sorted(by_sensor.keys()):
            readings = sorted(by_sensor[sid], key=lambda item: item[0])
            window: list[float] = []
            for ts_utc, temp in readings:
                window.append(temp)
                if len(window) > 3:
                    window.pop(0)
                rolling = sum(window) / len(window)
                writer.writerow([sid, ts_utc, f"{temp:.2f}", f"{rolling:.2f}"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean sensor time-series CSV.")
    parser.add_argument("--input", type=Path, default=Path("/app/data/sensor_readings.csv"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/cleaned_sensors.csv"))
    args = parser.parse_args()
    clean_csv(args.input, args.output)


if __name__ == "__main__":
    main()
PYEOF

chmod +x /app/clean_pipeline.py
python3 /app/clean_pipeline.py --input /app/data/sensor_readings.csv --output /app/output/cleaned_sensors.csv
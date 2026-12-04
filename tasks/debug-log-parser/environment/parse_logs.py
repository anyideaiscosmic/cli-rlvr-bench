#!/usr/bin/env python3
"""Broken log parser (intentional bugs for debug-log-parser benchmark)."""

import argparse
import json
from pathlib import Path


def parse_logs(input_dir: Path, output_path: Path) -> None:
    counts = {"INFO": 0, "WARN": 0, "ERROR": 0, "CRITICAL": 0}
    total = 0
    files = list(input_dir.glob("*.log"))

    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split(" | ")
            if len(parts) == 5:
                level = parts[1]
                if level in counts:
                    counts[level] += 1
                    total += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps({"files_processed": len(files), "total_valid_lines": total, "level_counts": counts}),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze application logs.")
    parser.add_argument("--input-dir", type=Path, default=Path("/app/logs"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/summary.json"))
    args = parser.parse_args()
    parse_logs(args.input_dir, args.output)


if __name__ == "__main__":
    main()
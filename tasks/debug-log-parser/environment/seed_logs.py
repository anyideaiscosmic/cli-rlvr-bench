#!/usr/bin/env python3
"""Seeds /app/logs during container build (removed immediately after)."""

import gzip
import sys
from pathlib import Path


def seed(log_dir: Path) -> None:
    archive_dir = log_dir / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)

    day1_bytes = (
        b"2026-03-01T08:00:00Z | INFO | auth | status=200 | login ok\n"
        b"2026-03-01T08:01:12Z | ERROR | billing | status=502 | upstream timeout | retry=1\n"
        b"\n"
        b"2026-02-30T09:00:00Z | ERROR | auth | status=500 | impossible calendar date\n"
        b"2026-03-01T08:05:00Z | WARN | auth | status=429 | bad byte \xff\xfe token\n"
    )
    (log_dir / "app_day1.log").write_bytes(day1_bytes)

    day2_bytes = (
        b"2026-03-02T10:00:00Z | CRITICAL | billing | status=503 | db pool exhausted\n"
        b"2026-03-02T10:01:00Z | ERROR | auth | status=401 | signature mismatch\n"
        b"CORRUPT LINE WITHOUT PIPES\n"
        b"2026-03-02T10:05:00Z | INFO | search | status=200 | query ok\n"
    )
    with gzip.open(archive_dir / "app_day2.log.gz", "wb") as gz:
        gz.write(day2_bytes)

    (log_dir / "README.txt").write_text(
        "2026-03-02T11:00:00Z | CRITICAL | ignored | status=500 | must not be parsed\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    seed(Path(sys.argv[1]))
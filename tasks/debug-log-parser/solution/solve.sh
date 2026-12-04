#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/parse_logs.py
#!/usr/bin/env python3
"""Fixed recursive log parser supporting plain/gzip files, UTF-8 recovery, and strict validation."""

import argparse
import gzip
import json
from datetime import datetime
from pathlib import Path

VALID_LEVELS = ("INFO", "WARN", "ERROR", "CRITICAL")


def iter_log_files(input_dir: Path) -> list[Path]:
    found = [
        p for p in input_dir.rglob("*")
        if p.is_file() and (p.name.endswith(".log") or p.name.endswith(".log.gz"))
    ]
    return sorted(found)


def read_lines_safe(path: Path) -> list[str]:
    if path.name.endswith(".log.gz"):
        with gzip.open(path, "rb") as fh:
            raw = fh.read()
    else:
        raw = path.read_bytes()
    return raw.decode("utf-8", errors="replace").splitlines()


def parse_valid_line(line: str) -> tuple[str, str, int] | None:
    parts = line.split(" | ", 4)
    if len(parts) != 5:
        return None

    ts_raw, level, service, status_raw, message = parts
    try:
        datetime.strptime(ts_raw, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None

    if level not in VALID_LEVELS:
        return None

    if not service or any(ch.isspace() for ch in service):
        return None

    if not status_raw.startswith("status="):
        return None
    status_str = status_raw[len("status="):]
    if not status_str.isdigit():
        return None
    status_code = int(status_str)
    if not (100 <= status_code <= 599):
        return None

    if not message.strip():
        return None

    return level, service, status_code


def parse_logs(input_dir: Path, output_path: Path) -> None:
    files = iter_log_files(input_dir)
    level_counts = {lvl: 0 for lvl in VALID_LEVELS}
    service_errors: dict[str, int] = {}
    total_valid = 0
    malformed = 0
    http_5xx = 0

    for path in files:
        for line in read_lines_safe(path):
            if not line.strip():
                continue
            parsed = parse_valid_line(line)
            if parsed is None:
                malformed += 1
                continue

            level, service, status_code = parsed
            total_valid += 1
            level_counts[level] += 1
            if level in ("ERROR", "CRITICAL"):
                service_errors[service] = service_errors.get(service, 0) + 1
            if 500 <= status_code <= 599:
                http_5xx += 1

    summary = {
        "files_processed": len(files),
        "total_valid_lines": total_valid,
        "malformed_lines": malformed,
        "level_counts": level_counts,
        "service_errors": dict(sorted(service_errors.items())),
        "http_5xx_count": http_5xx,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze application logs.")
    parser.add_argument("--input-dir", type=Path, default=Path("/app/logs"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/summary.json"))
    args = parser.parse_args()
    parse_logs(args.input_dir, args.output)


if __name__ == "__main__":
    main()
PYEOF

chmod +x /app/parse_logs.py
python3 /app/parse_logs.py --input-dir /app/logs --output /app/output/summary.json
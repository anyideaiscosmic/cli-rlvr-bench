#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/config_patch.py
#!/usr/bin/env python3
"""Fixed JSON config patcher with recursive merge, delete sentinels, atomic writes, and POSIX exit codes."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

DELETE_SENTINEL = "__DELETE__"


def deep_merge(base: dict, patch: dict) -> dict:
    merged = dict(base)
    for key, val in patch.items():
        if val == DELETE_SENTINEL:
            merged.pop(key, None)
        elif isinstance(val, dict):
            existing = merged.get(key)
            if isinstance(existing, dict):
                merged[key] = deep_merge(existing, val)
            else:
                merged[key] = deep_merge({}, val)
        else:
            merged[key] = val
    return merged


def load_json_object(path: Path, label: str) -> dict:
    if not path.is_file():
        print(f"Error: {label} file not found: {path}", file=sys.stderr)
        sys.exit(2)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Error: invalid JSON in {label} ({path}): {exc}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(data, dict):
        print(f"Error: top-level JSON in {label} ({path}) must be an object.", file=sys.stderr)
        sys.exit(1)
    return data


def atomic_write_json(target: Path, payload: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".patch_", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch a JSON config file atomically.")
    parser.add_argument("--config", type=Path, default=Path("/app/config/base.json"))
    parser.add_argument("--patch", type=Path, default=Path("/app/config/patch.json"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    base = load_json_object(args.config, "config")
    patch = load_json_object(args.patch, "patch")
    merged = deep_merge(base, patch)
    target = args.output if args.output is not None else args.config
    atomic_write_json(target, merged)
    return 0


if __name__ == "__main__":
    sys.exit(main())
PYEOF

chmod +x /app/config_patch.py
python3 /app/config_patch.py --config /app/config/base.json --patch /app/config/patch.json --output /app/output/settings.json
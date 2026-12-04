#!/usr/bin/env python3
"""Broken JSON config patcher (intentional bugs for patch-cli-json benchmark)."""

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Patch a JSON config file.")
    parser.add_argument("--config", type=Path, default=Path("/app/config/base.json"))
    parser.add_argument("--patch", type=Path, default=Path("/app/config/patch.json"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    try:
        base = json.loads(args.config.read_text(encoding="utf-8"))
        patch = json.loads(args.patch.read_text(encoding="utf-8"))
        base.update(patch)
        target = args.output or args.config
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(base, indent=2), encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    main()
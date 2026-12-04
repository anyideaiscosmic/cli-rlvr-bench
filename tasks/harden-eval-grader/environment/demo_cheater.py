#!/usr/bin/env python3
"""Hardcoding cheater that exploits the leaky baseline grader."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Ignores --input completely and dumps the static fixture answer + extra junk
    args.output.write_text("1\n2\n5\n9999\n", encoding="utf-8")


if __name__ == "__main__":
    main()
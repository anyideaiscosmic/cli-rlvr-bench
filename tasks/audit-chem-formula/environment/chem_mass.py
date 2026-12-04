#!/usr/bin/env python3
"""Broken chemical formula parser (intentional bugs for audit-chem-formula benchmark)."""

import argparse
import json
import re
from pathlib import Path


def run(input_path: Path, weights_path: Path, output_path: Path) -> None:
    weights = json.loads(weights_path.read_text(encoding="utf-8"))
    results = []

    for line in input_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        counts: dict[str, int] = {}
        for elem, num in re.findall(r"([A-Z][a-z]?)(\d*)", item["formula"]):
            if elem in weights:
                counts[elem] = counts.get(elem, 0) + (int(num) if num else 1)
        mass = round(sum(weights[e] * c for e, c in counts.items()), 3)
        results.append({
            "id": item["id"],
            "formula": item["formula"],
            "valid": True,
            "elements": dict(sorted(counts.items())),
            "molar_mass": mass,
            "error": None,
        })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute elemental counts and molar masses.")
    parser.add_argument("--input", type=Path, default=Path("/app/data/formulas.jsonl"))
    parser.add_argument("--weights", type=Path, default=Path("/app/data/atomic_weights.json"))
    parser.add_argument("--output", type=Path, default=Path("/app/output/mass_report.json"))
    args = parser.parse_args()
    run(args.input, args.weights, args.output)


if __name__ == "__main__":
    main()
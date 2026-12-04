#!/usr/bin/env bash
set -euo pipefail

cat <<'PYEOF' > /app/chem_mass.py
#!/usr/bin/env python3
"""Fixed chemical formula parser supporting nested groups, hydrates, and strict validation."""

import argparse
import json
import re
from pathlib import Path

MATCHING_OPEN = {")": "(", "]": "["}


def _read_multiplier(text: str, pos: int) -> tuple[int, int]:
    start = pos
    while pos < len(text) and text[pos].isdigit():
        pos += 1
    if pos == start:
        return 1, pos
    mult = int(text[start:pos])
    if mult <= 0:
        raise ValueError(f"Non-positive multiplier '{text[start:pos]}'")
    return mult, pos


def parse_segment(segment: str, weights: dict[str, float]) -> dict[str, int]:
    if not segment:
        raise ValueError("Empty formula segment")
    if any(ch.isspace() for ch in segment):
        raise ValueError("Internal whitespace is not allowed")

    lead_match = re.match(r"^(\d+)(.*)$", segment)
    if lead_match:
        seg_mult = int(lead_match.group(1))
        if seg_mult <= 0:
            raise ValueError(f"Non-positive hydrate coefficient '{lead_match.group(1)}'")
        body = lead_match.group(2)
    else:
        seg_mult = 1
        body = segment

    if not body:
        raise ValueError("Missing formula body after coefficient")

    stack: list[tuple[dict[str, int], str | None]] = [({}, None)]
    pos = 0
    n = len(body)

    while pos < n:
        ch = body[pos]
        if ch in ("(", "["):
            stack.append(({}, ch))
            pos += 1
        elif ch in (")", "]"):
            if len(stack) == 1 or stack[-1][1] != MATCHING_OPEN[ch]:
                raise ValueError(f"Unbalanced or mismatched closing bracket '{ch}'")
            group_counts, _ = stack.pop()
            if not group_counts:
                raise ValueError("Empty bracket group")
            pos += 1
            mult, pos = _read_multiplier(body, pos)
            parent = stack[-1][0]
            for elem, cnt in group_counts.items():
                parent[elem] = parent.get(elem, 0) + cnt * mult
        elif ch.isupper():
            pos += 1
            if pos < n and body[pos].islower():
                symbol = ch + body[pos]
                pos += 1
            else:
                symbol = ch
            if symbol not in weights:
                raise ValueError(f"Unknown element symbol '{symbol}'")
            mult, pos = _read_multiplier(body, pos)
            parent = stack[-1][0]
            parent[symbol] = parent.get(symbol, 0) + mult
        else:
            raise ValueError(f"Unexpected character '{ch}' at position {pos}")

    if len(stack) != 1:
        raise ValueError(f"Unclosed opening bracket '{stack[-1][1]}'")

    seg_counts = stack[0][0]
    if not seg_counts:
        raise ValueError("No elements parsed in segment")

    return {elem: cnt * seg_mult for elem, cnt in seg_counts.items()}


def parse_formula(raw_formula: str, weights: dict[str, float]) -> tuple[dict[str, int], float]:
    formula = raw_formula.strip()
    if not formula:
        raise ValueError("Empty formula")

    segments = re.split(r"[.\u00b7]", formula)
    totals: dict[str, int] = {}
    for seg in segments:
        seg_counts = parse_segment(seg, weights)
        for elem, cnt in seg_counts.items():
            totals[elem] = totals.get(elem, 0) + cnt

    sorted_totals = dict(sorted(totals.items()))
    mass = round(sum(weights[elem] * cnt for elem, cnt in sorted_totals.items()), 3)
    return sorted_totals, mass


def run(input_path: Path, weights_path: Path, output_path: Path) -> None:
    weights = json.loads(weights_path.read_text(encoding="utf-8"))
    results = []

    for line in input_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        formula = item["formula"]
        try:
            elements, mass = parse_formula(formula, weights)
            results.append({
                "id": item["id"],
                "formula": formula,
                "valid": True,
                "elements": elements,
                "molar_mass": mass,
                "error": None,
            })
        except ValueError as exc:
            results.append({
                "id": item["id"],
                "formula": formula,
                "valid": False,
                "elements": None,
                "molar_mass": None,
                "error": str(exc),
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
PYEOF

chmod +x /app/chem_mass.py
python3 /app/chem_mass.py --input /app/data/formulas.jsonl --weights /app/data/atomic_weights.json --output /app/output/mass_report.json
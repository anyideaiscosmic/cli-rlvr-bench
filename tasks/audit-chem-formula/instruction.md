Fix the chemical formula and molar mass analyzer at `/app/chem_mass.py` and run it against `/app/data/formulas.jsonl` to write `/app/output/mass_report.json`.

Currently, `/app/chem_mass.py` uses a flat regex that ignores nested parentheses/brackets, drops hydrate coefficients, and silently accepts invalid formulas.

Requirements:
1. `/app/chem_mass.py` must accept `--input <path>` (default `/app/data/formulas.jsonl`), `--weights <path>` (default `/app/data/atomic_weights.json`), and `--output <path>` (default `/app/output/mass_report.json`).
2. Each line of `--input` is a JSON object with `id` and `formula`. Parse every formula according to these rules:
   - Strip leading/trailing whitespace; internal whitespace is invalid.
   - Support hydrate/adduct segments separated by ASCII `.` or middle dot `·` (`\u00b7`). Each segment may start with an optional positive integer coefficient (e.g., `2H2O`, `18H2O`); default coefficient is `1`.
   - Support arbitrarily nested `(...)` and `[...]` groups with optional trailing positive integer multipliers (e.g., `Ca3(PO4)2`, `K4[Fe(CN)6]`). Parentheses and square brackets must match properly.
   - Every element symbol must exist in `--weights` (`/app/data/atomic_weights.json`).
   - Reject empty formulas, empty segments, empty bracket groups (e.g., `()`), unbalanced or mismatched brackets, unknown elements, zero multipliers (e.g., `0H2O` or `O0`), or unexpected characters.
3. Write a JSON array to `--output` (preserving input order), where each entry has exact keys:
   - `id` (`str`)
   - `formula` (`str`, original formula string)
   - `valid` (`bool`)
   - `elements` (`dict[str, int]` sorted alphabetically by element symbol if valid, else `null`)
   - `molar_mass` (`float` rounded to 3 decimal places using `--weights` if valid, else `null`)
   - `error` (`null` if valid, else a non-empty error string)
4. Before finishing, run `/app/chem_mass.py` with its default paths so `/app/output/mass_report.json` is generated.
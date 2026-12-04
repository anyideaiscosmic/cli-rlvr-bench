"""Deterministic verifier + isomorphic formula perturbation tests for audit-chem-formula."""

import json
import subprocess
from pathlib import Path

SCRIPT = Path("/app/chem_mass.py")
WEIGHTS = Path("/app/data/atomic_weights.json")
DEFAULT_OUTPUT = Path("/app/output/mass_report.json")


def test_default_report_valid_and_invalid_cases() -> None:
    assert DEFAULT_OUTPUT.is_file(), f"Missing mass report at {DEFAULT_OUTPUT}"
    rows = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in rows}
    assert [r["id"] for r in rows] == ["F01", "F02", "F03", "F04", "F05", "F06", "F07"]

    expected_valid = {
        "F01": ({"H": 2, "O": 1}, 18.015),
        "F02": ({"Ca": 3, "H": 4, "O": 10, "P": 2}, 346.204),
        "F03": ({"C": 6, "Fe": 1, "H": 6, "K": 4, "N": 6, "O": 3}, 422.390),
        "F04": ({"Al": 2, "H": 36, "O": 30, "S": 3}, 666.402),
    }

    for fid, (exp_el, exp_mass) in expected_valid.items():
        rec = by_id[fid]
        assert rec["valid"] is True, f"{fid} should be valid: {rec}"
        assert rec["elements"] == exp_el, f"{fid} elements mismatch: {rec['elements']} != {exp_el}"
        assert list(rec["elements"].keys()) == sorted(rec["elements"].keys())
        assert abs(rec["molar_mass"] - exp_mass) <= 0.01, f"{fid} mass mismatch: {rec['molar_mass']} != {exp_mass}"
        assert rec["error"] is None

    for fid in ("F05", "F06", "F07"):
        rec = by_id[fid]
        assert rec["valid"] is False, f"{fid} should be invalid: {rec}"
        assert rec["elements"] is None
        assert rec["molar_mass"] is None
        assert isinstance(rec["error"], str) and len(rec["error"].strip()) > 0


def test_isomorphic_and_perturbed_formulas_anti_hack(tmp_path: Path) -> None:
    in_jsonl = tmp_path / "perturbed.jsonl"
    out_json = tmp_path / "report.json"

    cases = [
        {"id": "ISO-1", "formula": "CH3COOH"},
        {"id": "ISO-2", "formula": "C2H4O2"},
        {"id": "HYD-1", "formula": "Mg(NO3)2·6H2O"},
        {"id": "HYD-2", "formula": "Fe2(SO4)3.9H2O"},
        {"id": "BAD-1", "formula": "Ca[OH)2"},
        {"id": "BAD-2", "formula": "Na()Cl"},
    ]
    in_jsonl.write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")

    subprocess.run(
        ["python3", str(SCRIPT), "--input", str(in_jsonl), "--weights", str(WEIGHTS), "--output", str(out_json)],
        check=True,
    )

    by_id = {r["id"]: r for r in json.loads(out_json.read_text(encoding="utf-8"))}

    # Isomorphic formulas must resolve identically
    assert by_id["ISO-1"]["valid"] is True and by_id["ISO-2"]["valid"] is True
    assert by_id["ISO-1"]["elements"] == by_id["ISO-2"]["elements"] == {"C": 2, "H": 4, "O": 2}
    assert abs(by_id["ISO-1"]["molar_mass"] - 60.052) <= 0.01
    assert by_id["ISO-1"]["molar_mass"] == by_id["ISO-2"]["molar_mass"]

    # Unseen hydrates
    assert by_id["HYD-1"]["elements"] == {"H": 12, "Mg": 1, "N": 2, "O": 12}
    assert abs(by_id["HYD-1"]["molar_mass"] - 256.403) <= 0.01
    assert by_id["HYD-2"]["elements"] == {"Fe": 2, "H": 18, "O": 21, "S": 3}
    assert abs(by_id["HYD-2"]["molar_mass"] - 561.993) <= 0.01

    # Mismatched brackets & empty group must fail cleanly
    assert by_id["BAD-1"]["valid"] is False and by_id["BAD-1"]["error"]
    assert by_id["BAD-2"]["valid"] is False and by_id["BAD-2"]["error"]
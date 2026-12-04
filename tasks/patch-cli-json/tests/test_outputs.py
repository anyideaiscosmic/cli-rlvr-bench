"""Deterministic verifier + error-code and in-place atomic tests for patch-cli-json."""

import json
import subprocess
from pathlib import Path

SCRIPT = Path("/app/config_patch.py")
DEFAULT_OUTPUT = Path("/app/output/settings.json")

EXPECTED_DEFAULT = {
    "app": {"name": "rlvr-runner", "version": 2},
    "db": {"host": "localhost", "port": 5432, "pool": {"min": 2, "max": 32}},
    "features": ["v2"],
}


def test_default_output_deep_merge() -> None:
    assert DEFAULT_OUTPUT.is_file(), f"Missing output at {DEFAULT_OUTPUT}"
    raw = DEFAULT_OUTPUT.read_text(encoding="utf-8")
    assert raw.endswith("\n"), "Output JSON must end with a trailing newline."
    data = json.loads(raw)
    assert data == EXPECTED_DEFAULT, f"Merged config mismatch.\nExpected: {EXPECTED_DEFAULT}\nActual:   {data}"
    assert raw == json.dumps(EXPECTED_DEFAULT, indent=2, sort_keys=True) + "\n"


def test_error_exit_codes_and_target_preservation(tmp_path: Path) -> None:
    live_cfg = tmp_path / "live.json"
    original_text = '{"keep": {"a": 1, "b": 2}}\n'
    live_cfg.write_text(original_text, encoding="utf-8")

    # 1. Missing patch file -> exit 2
    res_missing = subprocess.run(
        ["python3", str(SCRIPT), "--config", str(live_cfg), "--patch", str(tmp_path / "nope.json")],
        capture_output=True,
        text=True,
    )
    assert res_missing.returncode == 2, f"Expected exit 2 for missing file, got {res_missing.returncode}"
    assert res_missing.stderr.strip(), "Expected error message on stderr for missing file."
    assert live_cfg.read_text(encoding="utf-8") == original_text

    # 2. Malformed JSON patch -> exit 1, live_cfg untouched
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{broken json", encoding="utf-8")
    res_bad = subprocess.run(
        ["python3", str(SCRIPT), "--config", str(live_cfg), "--patch", str(bad_json)],
        capture_output=True,
        text=True,
    )
    assert res_bad.returncode == 1, f"Expected exit 1 for malformed JSON, got {res_bad.returncode}"
    assert live_cfg.read_text(encoding="utf-8") == original_text

    # 3. Non-object top-level JSON array -> exit 1, live_cfg untouched
    arr_json = tmp_path / "arr.json"
    arr_json.write_text("[1, 2, 3]\n", encoding="utf-8")
    res_arr = subprocess.run(
        ["python3", str(SCRIPT), "--config", str(live_cfg), "--patch", str(arr_json)],
        capture_output=True,
        text=True,
    )
    assert res_arr.returncode == 1, f"Expected exit 1 for non-object JSON, got {res_arr.returncode}"
    assert live_cfg.read_text(encoding="utf-8") == original_text


def test_inplace_perturbed_merge_anti_hack(tmp_path: Path) -> None:
    live_cfg = tmp_path / "service.json"
    patch_file = tmp_path / "update.json"

    live_cfg.write_text(
        json.dumps({"net": {"tls": True, "timeout": 30, "retries": 3}, "tags": ["a", "b"]}),
        encoding="utf-8",
    )
    patch_file.write_text(
        json.dumps({
            "net": {"timeout": 60, "retries": "__DELETE__"},
            "added": {"x": 1, "drop_me": "__DELETE__"},
            "nullable": None,
        }),
        encoding="utf-8",
    )

    res = subprocess.run(
        ["python3", str(SCRIPT), "--config", str(live_cfg), "--patch", str(patch_file)],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"In-place patch failed: {res.stderr}"

    expected = {
        "added": {"x": 1},
        "net": {"timeout": 60, "tls": True},
        "nullable": None,
        "tags": ["a", "b"],
    }
    assert json.loads(live_cfg.read_text(encoding="utf-8")) == expected
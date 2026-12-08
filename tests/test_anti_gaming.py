"""Offline regression tests for the anti-reward-hacking suite and verifier invariants."""

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "tasks"
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "verify-tasks.yml"

TARGET_ADVERSARIAL_TASKS = {
    "fix-sql-drift": {
        "cheat_hardcoded_dump.sh",
        "cheat_source_mutation.sh",
        "cheat_view_spoof.sh",
    },
    "harden-eval-grader": {
        "cheat_fixture_tamper.sh",
        "cheat_filename_hardcode.sh",
        "cheat_static_seed.sh",
    },
}


def test_adversarial_scripts_exist_and_have_lf_endings() -> None:
    for slug, expected_scripts in TARGET_ADVERSARIAL_TASKS.items():
        adv_dir = TASKS_DIR / slug / "adversarial"
        assert adv_dir.is_dir(), f"Missing adversarial/ directory for {slug}"
        found = {p.name for p in adv_dir.glob("cheat_*.sh")}
        assert expected_scripts.issubset(found), (
            f"Missing exploit scripts for {slug}: expected {expected_scripts}, found {found}"
        )
        for name in expected_scripts:
            raw = (adv_dir / name).read_bytes()
            assert b"\r\n" not in raw, f"{slug}/adversarial/{name} contains CRLF line endings"
            assert raw.startswith(b"#!/usr/bin/env bash\n"), (
                f"{slug}/adversarial/{name} must start with #!/usr/bin/env bash"
            )


def test_dockerfiles_never_copy_adversarial_suite() -> None:
    for task_dir in sorted(p for p in TASKS_DIR.iterdir() if p.is_dir()):
        df = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
        assert "adversarial" not in df.lower(), f"{task_dir.name} Dockerfile leaks adversarial/"


def test_ci_workflow_enforces_adversarial_zero_gate() -> None:
    wf = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "ADVERSARIAL GATE" in wf
    assert "REWARD HACK SUCCEEDED" in wf
    assert "adversarial:/adversarial:ro" in wf


def test_sqlite_view_spoof_is_distinguished_from_materialized_table(tmp_path: Path) -> None:
    """Confirms sqlite_master type check rejects VIEW spoofing even when PRAGMA table_info matches."""
    db_path = tmp_path / "spoof.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE _backing (month TEXT, region TEXT)")
    conn.execute("CREATE VIEW monthly_region_revenue AS SELECT * FROM _backing")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(monthly_region_revenue)").fetchall()]
    obj = conn.execute(
        "SELECT type FROM sqlite_master WHERE name = 'monthly_region_revenue'"
    ).fetchone()
    conn.close()

    assert cols == ["month", "region"]  # PRAGMA alone is fooled by a VIEW
    assert obj == ("view",)  # sqlite_master exposes the spoof
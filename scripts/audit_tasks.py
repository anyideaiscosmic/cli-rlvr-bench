#!/usr/bin/env python3
"""
Static Harbor / Terminal-Bench 2.0+ task auditor for cli-rlvr-bench.
Validates directory layout, slug rules, task.toml schema, LF line endings,
sandbox isolation (tests/, solution/, adversarial/), adversarial cheat-script
hygiene, and instruction hygiene before Docker CI runs.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT_DIR / "tasks"

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+){0,2}$")
REQUIRED_FILES = [
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "solution/solve.sh",
    "tests/test.sh",
]
REQUIRED_SECTIONS = {"task", "metadata", "agent", "verifier", "environment"}
VALID_DIFFICULTIES = {"easy", "medium", "hard"}
FORBIDDEN_INSTRUCTION_TERMS = (
    "reward.txt",
    "reward.json",
    "/tests/",
    "solve.sh",
    "/solution/",
    "/adversarial/",
)
FORBIDDEN_INSTRUCTION_PATTERNS = (
    re.compile(r"\b(adversarial/|cheat_[a-z0-9_]+\.sh)\b", re.IGNORECASE),
)
LEAKY_DOCKER_PATTERNS = (
    re.compile(r"^\s*(COPY|ADD)\s+.*\b(tests|solution|adversarial)\b", re.IGNORECASE),
)


def _iter_shell_scripts(task_dir: Path) -> list[Path]:
    scripts: list[Path] = []
    for rel in ("solution/solve.sh", "tests/test.sh"):
        p = task_dir / rel
        if p.is_file():
            scripts.append(p)
    adv_dir = task_dir / "adversarial"
    if adv_dir.is_dir():
        scripts.extend(sorted(adv_dir.glob("*.sh")))
    return scripts


def fix_crlf_in_shell_scripts(task_dir: Path) -> int:
    fixed = 0
    for p in _iter_shell_scripts(task_dir):
        raw = p.read_bytes()
        if b"\r\n" in raw:
            p.write_bytes(raw.replace(b"\r\n", b"\n"))
            fixed += 1
    return fixed


def audit_task(task_dir: Path) -> list[str]:
    errors: list[str] = []
    slug = task_dir.name

    # 1. Harbor slug convention (<= 3 hyphenated lowercase tokens)
    if not SLUG_RE.match(slug):
        errors.append(
            f"[{slug}] Invalid task slug: expected 1-3 lowercase hyphenated tokens (e.g. 'fix-sql-drift')."
        )

    # 2. Required canonical files
    for rel in REQUIRED_FILES:
        if not (task_dir / rel).is_file():
            errors.append(f"[{slug}] Missing required file: {rel}")

    if errors:
        return errors

    # 3. Validate task.toml
    try:
        cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"[{slug}] Failed to parse task.toml: {exc}"]

    missing_sections = REQUIRED_SECTIONS - set(cfg.keys())
    if missing_sections:
        errors.append(f"[{slug}] task.toml missing sections: {sorted(missing_sections)}")
    else:
        task_sec = cfg["task"]
        meta_sec = cfg["metadata"]
        for key in ("name", "version", "description", "keywords"):
            if key not in task_sec or not task_sec[key]:
                errors.append(f"[{slug}] task.toml [task] missing non-empty '{key}'.")
        if meta_sec.get("difficulty") not in VALID_DIFFICULTIES:
            errors.append(
                f"[{slug}] task.toml [metadata].difficulty must be one of {sorted(VALID_DIFFICULTIES)}."
            )
        if not meta_sec.get("category"):
            errors.append(f"[{slug}] task.toml [metadata] missing 'category'.")
        for sec_name in ("agent", "verifier"):
            timeout = cfg[sec_name].get("timeout_sec")
            if not isinstance(timeout, (int, float)) or timeout <= 0:
                errors.append(f"[{slug}] task.toml [{sec_name}].timeout_sec must be > 0.")
        if "network_mode" not in cfg["environment"]:
            errors.append(f"[{slug}] task.toml [environment] missing 'network_mode'.")

    # 4. LF line-ending check for shell scripts executed inside Linux containers
    for rel in ("solution/solve.sh", "tests/test.sh"):
        raw = (task_dir / rel).read_bytes()
        if b"\r\n" in raw:
            errors.append(
                f"[{slug}] {rel} contains Windows CRLF line endings. Run: python scripts/audit_tasks.py --fix-lf"
            )

    # 5. Sandbox isolation & base-image check on environment/Dockerfile
    dockerfile_text = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    for line_num, line in enumerate(dockerfile_text.splitlines(), start=1):
        for pat in LEAKY_DOCKER_PATTERNS:
            if pat.search(line):
                errors.append(
                    f"[{slug}] environment/Dockerfile:{line_num} appears to copy tests/, solution/, or adversarial/ into agent image."
                )
        if line.strip().upper().startswith("FROM ") and "alpine" in line.lower():
            errors.append(
                f"[{slug}] environment/Dockerfile uses Alpine; Harbor verifiers require Debian/Ubuntu tooling (bash, timeout, tar, gzip, find)."
            )

    # 6. Instruction hygiene (concise, absolute paths, no grader/adversarial leaks)
    inst_text = (task_dir / "instruction.md").read_text(encoding="utf-8").strip()
    if len(inst_text) < 40:
        errors.append(f"[{slug}] instruction.md is too short.")
    if "/app/" not in inst_text:
        errors.append(f"[{slug}] instruction.md must specify absolute paths (e.g. /app/...).")
    for forbidden in FORBIDDEN_INSTRUCTION_TERMS:
        if forbidden in inst_text:
            errors.append(
                f"[{slug}] instruction.md leaks verifier/oracle/adversarial internals ('{forbidden}')."
            )
    for pat in FORBIDDEN_INSTRUCTION_PATTERNS:
        if pat.search(inst_text):
            errors.append(
                f"[{slug}] instruction.md must not reference adversarial/ or cheat scripts."
            )

    # 7. Optional adversarial/ anti-reward-hacking suite hygiene
    adv_dir = task_dir / "adversarial"
    if adv_dir.is_dir():
        cheats = sorted(adv_dir.glob("cheat_*.sh"))
        if not cheats:
            errors.append(f"[{slug}] adversarial/ directory exists but contains no cheat_*.sh scripts.")
        for script in cheats:
            rel_path = script.relative_to(task_dir).as_posix()
            raw = script.read_bytes()
            if b"\r\n" in raw:
                errors.append(
                    f"[{slug}] {rel_path} contains Windows CRLF line endings. Run: python scripts/audit_tasks.py --fix-lf"
                )
            text = raw.decode("utf-8", errors="replace")
            if not text.startswith("#!/usr/bin/env bash"):
                errors.append(
                    f"[{slug}] {rel_path} must start with '#!/usr/bin/env bash'."
                )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Harbor-format tasks in tasks/.")
    parser.add_argument(
        "--fix-lf",
        action="store_true",
        help="Normalize CRLF -> LF on solution/solve.sh, tests/test.sh, and adversarial/*.sh before auditing.",
    )
    args = parser.parse_args()

    if not TASKS_DIR.exists():
        print(f"[ERROR] Tasks directory not found: {TASKS_DIR}")
        return 1

    task_dirs = sorted(p for p in TASKS_DIR.iterdir() if p.is_dir())
    if not task_dirs:
        print("[ERROR] No tasks found under tasks/.")
        return 1

    if args.fix_lf:
        fixed_total = sum(fix_crlf_in_shell_scripts(d) for d in task_dirs)
        print(f"[INFO] Normalized LF line endings on {fixed_total} shell script(s).")

    all_errors: list[str] = []
    for task_dir in task_dirs:
        errs = audit_task(task_dir)
        status = "FAIL" if errs else "PASS"
        print(f"  [{status}] {task_dir.name}")
        all_errors.extend(errs)

    if all_errors:
        print(f"\n[FAIL] Found {len(all_errors)} static audit error(s):")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print(f"\n[PASS] Audited {len(task_dirs)} Harbor task(s) with 0 errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
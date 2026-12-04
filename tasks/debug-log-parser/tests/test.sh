#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier

python3 - <<'PYEOF'
import json
from pathlib import Path
import pytest


class RewardPlugin:
    def __init__(self) -> None:
        self.results: dict[str, float] = {}

    def pytest_runtest_logreport(self, report) -> None:
        name = report.nodeid.split("::")[-1]
        if report.when == "call":
            self.results[name] = 1.0 if report.passed else 0.0
        elif report.when == "setup" and report.failed:
            self.results[name] = 0.0


plugin = RewardPlugin()
exit_code = pytest.main(["-v", "--tb=short", "/tests/test_outputs.py"], plugins=[plugin])

passed = sum(1 for val in plugin.results.values() if val == 1.0)
total = len(plugin.results)
scalar_reward = 1.0 if (exit_code == 0 and total > 0 and passed == total) else 0.0

metrics = {
    "reward": scalar_reward,
    "milestone_ratio": round(passed / total, 4) if total else 0.0,
    "tests_passed": passed,
    "tests_total": total,
    **plugin.results,
}

Path("/logs/verifier/reward.txt").write_text(f"{scalar_reward}\n", encoding="utf-8")
Path("/logs/verifier/reward.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
print(f"\n[VERIFIER] reward={scalar_reward} ({passed}/{total} tests passed)")
PYEOF
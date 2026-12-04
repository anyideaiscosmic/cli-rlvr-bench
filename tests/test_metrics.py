"""Unit tests for scripts/score_metrics.py and scripts/audit_tasks.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_tasks import SLUG_RE  # noqa: E402
from score_metrics import aggregate_runs, pass_at_k, pass_power_k  # noqa: E402


def test_pass_at_k_and_pass_pow_k_exact_math() -> None:
    # 1 pass out of 3 trials -> pass@1 = 1/3, pass@3 = 1.0, pass^3 = 0.0
    assert abs(pass_at_k(3, 1, 1) - (1 / 3)) < 1e-9
    assert pass_at_k(3, 1, 3) == 1.0
    assert pass_power_k(3, 1, 3) == 0.0

    # 3 passes out of 3 trials -> both pass@3 and pass^3 are 1.0
    assert pass_at_k(3, 3, 3) == 1.0
    assert pass_power_k(3, 3, 3) == 1.0

    # 2 passes out of 4 trials, k=2 -> pass@2 = 1 - C(2,2)/C(4,2) = 5/6; pass^2 = C(2,2)/C(4,2) = 1/6
    assert abs(pass_at_k(4, 2, 2) - (5 / 6)) < 1e-9
    assert abs(pass_power_k(4, 2, 2) - (1 / 6)) < 1e-9

    # Insufficient trials returns None rather than raising
    assert pass_at_k(2, 1, 3) is None
    assert pass_power_k(2, 1, 3) is None


def test_aggregate_runs_reliability_gap_and_failures() -> None:
    rows = [
        {"model": "m1", "task_slug": "t1", "trial": 1, "reward": 1.0, "milestone_ratio": 1.0, "turns": 4, "duration_sec": 10.0, "failure_stage": "passed"},
        {"model": "m1", "task_slug": "t1", "trial": 2, "reward": 0.0, "milestone_ratio": 0.5, "turns": 6, "duration_sec": 15.0, "failure_stage": "partial_spec_miss"},
        {"model": "m1", "task_slug": "t1", "trial": 3, "reward": 0.0, "milestone_ratio": 0.0, "turns": 12, "duration_sec": 25.0, "failure_stage": "timeout_or_turn_limit"},
    ]
    summary = aggregate_runs(rows, k=3)
    m1 = summary["m1"]
    assert m1["macro_pass_at_k"] == 1.0
    assert m1["macro_pass_pow_k"] == 0.0
    assert m1["macro_reliability_gap"] == 1.0
    assert m1["failure_stages"] == {"partial_spec_miss": 1, "timeout_or_turn_limit": 1}


def test_harbor_slug_regex() -> None:
    assert SLUG_RE.match("fix-sql-drift")
    assert SLUG_RE.match("harden-eval-grader")
    assert not SLUG_RE.match("too-many-hyphen-tokens")
    assert not SLUG_RE.match("UpperCase")
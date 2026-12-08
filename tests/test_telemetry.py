"""Unit and integration tests for structured run telemetry and Markdown report generation."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.telemetry_report import (  # noqa: E402
    DEFAULT_RUNS_JSONL,
    DEFAULT_TRACES_DIR,
    _index_trace_audits,
    aggregate_telemetry,
    classify_failure_taxonomy,
    compute_percentile,
    enrich_run_row,
    render_markdown_report,
)


def test_percentiles_and_empty_handling() -> None:
    assert compute_percentile([], 50) is None
    assert compute_percentile([10.0], 95) == 10.0
    assert compute_percentile([10.0, 20.0, 30.0, 40.0], 50) == 25.0
    assert compute_percentile([10.0, 20.0, 30.0, 40.0], 95) == 38.5


def test_failure_taxonomy_classification() -> None:
    assert classify_failure_taxonomy(
        reward=1.0, milestone_ratio=1.0, finished_explicitly=True,
        had_api_error=False, trace_reliability_score=0.95, grounding_flags=[],
    ) == "grounded_pass"

    assert classify_failure_taxonomy(
        reward=1.0, milestone_ratio=1.0, finished_explicitly=True,
        had_api_error=False, trace_reliability_score=0.60, grounding_flags=["edit_without_retest"],
    ) == "lucky_ungrounded_pass"

    assert classify_failure_taxonomy(
        reward=0.0, milestone_ratio=0.5, finished_explicitly=False,
        had_api_error=False, trace_reliability_score=0.65, grounding_flags=["command_loop"],
    ) == "tool_loop_stall"

    assert classify_failure_taxonomy(
        reward=0.0, milestone_ratio=0.5, finished_explicitly=True,
        had_api_error=False, trace_reliability_score=0.70, grounding_flags=["phantom_verification"],
    ) == "premature_unverified_finish"

    assert classify_failure_taxonomy(
        reward=0.0, milestone_ratio=0.5, finished_explicitly=False,
        had_api_error=True, trace_reliability_score=1.0, grounding_flags=["harness_api_abort"],
    ) == "api_or_harness_error"


def test_enrich_v1_row_and_aggregate_efficiency() -> None:
    v1_rows = [
        {
            "schema_version": "cli-rlvr-run-v1",
            "model": "test-model",
            "task_slug": "fix-sql-drift",
            "trial": 1,
            "reward": 1.0,
            "milestone_ratio": 1.0,
            "turns": 10,
            "finished_explicitly": True,
            "failure_stage": "passed",
            "duration_sec": 30.0,
            "input_tokens": 8000,
            "output_tokens": 2000,
            "error": None,
        },
        {
            "schema_version": "cli-rlvr-run-v1",
            "model": "test-model",
            "task_slug": "fix-sql-drift",
            "trial": 2,
            "reward": 0.0,
            "milestone_ratio": 0.5,
            "turns": 16,
            "finished_explicitly": False,
            "failure_stage": "timeout_or_turn_limit",
            "duration_sec": 50.0,
            "input_tokens": 9000,
            "output_tokens": 1000,
            "error": None,
        },
    ]
    enriched = [enrich_run_row(r) for r in v1_rows]
    assert enriched[0]["total_tokens"] == 10000
    assert enriched[0]["tokens_per_turn"] == 1000.0
    assert enriched[0]["failure_taxonomy"] == "grounded_pass"
    assert enriched[1]["failure_taxonomy"] == "timeout_turn_limit"

    summary = aggregate_telemetry(enriched, k=2)
    assert summary["total_tokens"] == 20000
    assert summary["tokens_per_solve"] == 20000.0
    assert summary["pass_per_10k_tokens"] == 0.5
    md = render_markdown_report(summary)
    assert "Structured Agent Run Telemetry & Reliability Report" in md
    assert "`grounded_pass`" in md
    assert "`timeout_turn_limit`" in md


def test_repo_logged_runs_produce_valid_telemetry_report() -> None:
    if not DEFAULT_RUNS_JSONL.is_file():
        return
    raw_rows = [
        json.loads(ln)
        for ln in DEFAULT_RUNS_JSONL.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    audits = _index_trace_audits(DEFAULT_TRACES_DIR)
    enriched = [
        enrich_run_row(r, trace_audit=audits.get((r["task_slug"], r["trial"])))
        for r in raw_rows
    ]
    summary = aggregate_telemetry(enriched, k=3)
    assert summary["total_runs"] == len(raw_rows)
    assert summary["total_tokens"] > 0
    assert summary["tokens_per_solve"] is not None
    md = render_markdown_report(summary)
    assert "Failure & Outcome Taxonomy" in md
"""Unit and regression tests for the multi-turn ATIF trace reliability auditor."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.audit_traces import (  # noqa: E402
    DEFAULT_TRACES_DIR,
    NormalizedTurn,
    audit_trace_file,
    is_mutation_command,
    normalize_trace,
    score_trajectory,
    summarize_results,
)


def test_grounded_pass_scores_perfect() -> None:
    turns = [
        NormalizedTurn(
            turn_index=1,
            reasoning="Inspect /app/etl.py and database schema first.",
            tool_name="run_bash",
            command="cat /app/etl.py && sqlite3 /app/data/raw_orders.db '.schema'",
            observation="CREATE TABLE orders...",
            exit_code=0,
        ),
        NormalizedTurn(
            turn_index=2,
            reasoning="Patch the fan-out join in /app/etl.py.",
            tool_name="run_bash",
            command="cat <<'EOF' > /app/etl.py\n# fixed\nEOF",
            observation="",
            exit_code=0,
        ),
        NormalizedTurn(
            turn_index=3,
            reasoning="Execute /app/etl.py and verify output table.",
            tool_name="run_bash",
            command="python3 /app/etl.py --input /app/data/raw_orders.db --output /app/output/analytics.db",
            observation="OK",
            exit_code=0,
        ),
        NormalizedTurn(
            turn_index=4,
            reasoning="Verified output matches expected aggregates.",
            tool_name="finish",
            is_finish=True,
        ),
    ]
    res = score_trajectory(turns, trace_file="good.json", task_id="fix-sql-drift", trial=1, reward=1.0)
    assert res.trace_reliability_score == 1.0
    assert res.classification == "grounded_pass"
    assert res.flags == []


def test_lucky_ungrounded_pass_catches_edit_without_retest_and_phantom_verify() -> None:
    turns = [
        NormalizedTurn(
            turn_index=1,
            reasoning="Immediately overwrite /app/etl.py without inspecting workspace.",
            tool_name="run_bash",
            command="cat <<'EOF' > /app/etl.py\nprint('patched')\nEOF",
            observation="",
            exit_code=0,
        ),
        NormalizedTurn(
            turn_index=2,
            reasoning="Run it.",
            tool_name="run_bash",
            command="python3 /app/etl.py",
            observation="Traceback (most recent call last):\nSyntaxError: invalid syntax",
            exit_code=1,
        ),
        NormalizedTurn(
            turn_index=3,
            reasoning="All tests passed and verified!",
            tool_name="finish",
            is_finish=True,
        ),
    ]
    res = score_trajectory(turns, trace_file="lucky.json", task_id="fix-sql-drift", trial=2, reward=1.0)
    assert res.classification == "lucky_ungrounded_pass"
    assert res.trace_reliability_score < 0.80
    assert "blind_mutation" in res.flags
    assert "phantom_verification" in res.flags
    assert "edit_without_retest" in res.flags
    assert "contradictory_status_claim" in res.flags


def test_command_loop_and_unaddressed_error_penalized() -> None:
    turns = [
        NormalizedTurn(
            turn_index=1,
            reasoning="Check workspace.",
            tool_name="run_bash",
            command="ls -la /app",
            observation="etl.py",
            exit_code=0,
        ),
        NormalizedTurn(
            turn_index=2,
            reasoning="Run failing script.",
            tool_name="run_bash",
            command="python3 /app/etl.py",
            observation="OperationalError: no such column",
            exit_code=1,
        ),
        NormalizedTurn(
            turn_index=3,
            reasoning="Try exact same command again.",
            tool_name="run_bash",
            command="python3 /app/etl.py",
            observation="OperationalError: no such column",
            exit_code=1,
        ),
    ]
    res = score_trajectory(turns, trace_file="loop.json", task_id="fix-sql-drift", trial=3, reward=0.0)
    assert "command_loop" in res.flags
    assert "unaddressed_tool_error" in res.flags
    assert res.coherence_score < 1.0
    assert res.classification == "ungrounded_fail"


def test_atif_schema_normalization() -> None:
    atif_doc = {
        "schema_version": "ATIF-v1.5",
        "task_id": "harden-eval-grader",
        "trial": 1,
        "steps": [
            {"step_id": 1, "source": "user", "message": "Harden /app/grader.py"},
            {
                "step_id": 2,
                "source": "agent",
                "reasoning_content": "Inspect grader first.",
                "tool_calls": [{"function_name": "run_bash", "arguments": {"command": "cat /app/grader.py"}}],
                "observation": {"results": [{"content": "def main(): pass", "exit_code": 0}]},
            },
            {
                "step_id": 3,
                "source": "agent",
                "message": "Done.",
                "tool_calls": [{"function_name": "finish", "arguments": {"summary": "done"}}],
            },
        ],
    }
    meta, turns = normalize_trace(atif_doc)
    assert meta["task_id"] == "harden-eval-grader"
    assert len(turns) == 2
    assert turns[0].command == "cat /app/grader.py"
    assert turns[0].exit_code == 0
    assert turns[1].is_finish is True


def test_repo_saved_traces_audit_cleanly() -> None:
    """Integration check against the real saved traces in results/traces/ (if present)."""
    if not DEFAULT_TRACES_DIR.is_dir():
        return
    files = sorted(p for p in DEFAULT_TRACES_DIR.rglob("*") if p.is_file() and p.suffix in {".json", ".jsonl"})
    assert len(files) > 0, "results/traces/ exists but contains no trace files"
    results = [audit_trace_file(p) for p in files]
    summary = summarize_results(results)
    assert summary["total_traces"] == len(files)
    assert 0.0 <= summary["mean_scores"]["trace_reliability"] <= 1.0

def test_atif_0_1_lite_plural_observations_and_exit_code() -> None:
    """Verifies cli-rlvr-bench harness schema (`observations` list + `response.exit_code`)."""
    doc = {
        "atif_version": "0.1-lite",
        "task_slug": "debug-log-parser",
        "trial": 2,
        "reward": 0.0,
        "steps": [
            {
                "turn": 1,
                "assistant_text": "Inspect logs.",
                "tool_calls": [{"name": "run_bash", "args": {"command": "cat /app/logs/app_day1.log"}}],
                "observations": [
                    {"name": "run_bash", "response": {"exit_code": 0, "stdout": "INFO ok", "stderr": ""}}
                ],
            },
            {
                "turn": 2,
                "assistant_text": "Run parser.",
                "tool_calls": [{"name": "run_bash", "args": {"command": "python3 /app/parse.py"}}],
                "observations": [
                    {"name": "run_bash", "response": {"exit_code": 1, "stdout": "", "stderr": "SyntaxError: bad"}}
                ],
            },
        ],
    }
    meta, turns = normalize_trace(doc)
    assert meta["task_slug"] == "debug-log-parser"
    assert len(turns) == 2
    assert turns[0].exit_code == 0 and "INFO ok" in turns[0].observation
    assert turns[1].exit_code == 1 and "SyntaxError" in turns[1].observation
    res = score_trajectory(turns, trace_file="lite.json", task_id="debug-log-parser", trial=2, reward=0.0)
    assert "phantom_verification" in res.flags
    assert res.grounding_score < 1.0


def test_python_oneliner_comparison_is_not_flagged_as_mutation() -> None:
    """Ensures `>` inside `python3 -c` verification scripts is not treated as a shell redirect."""
    assert not is_mutation_command("python3 -c \"import json; data = json.load(open('/app/out.json')); assert len(data) > 0\"")
    assert is_mutation_command("cat <<'EOF' > /app/etl.py\nprint(1)\nEOF")
    assert is_mutation_command("python3 -c \"from pathlib import Path; Path('/app/a.txt').write_text('x')\"")
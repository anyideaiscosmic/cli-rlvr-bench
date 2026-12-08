#!/usr/bin/env python3
"""
Multi-turn CLI agent harness for cli-rlvr-bench (cli-rlvr-run-v2 telemetry).

Runs a Gemini model inside isolated, network-disabled Harbor Docker containers
using a minimal Terminus-style tool interface (run_bash + finish), logs
ATIF-style trajectories + structured per-run telemetry (token efficiency,
p50/p95 tool latency, API latency, inline trace reliability, and failure
taxonomy), and grades the final container state via post-hoc verifier injection.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402
from scripts.audit_traces import (  # noqa: E402
    DEFAULT_THRESHOLD,
    normalize_trace,
    score_trajectory,
)

TASKS_DIR = ROOT_DIR / "tasks"
RESULTS_DIR = ROOT_DIR / "results"

MAX_OUTPUT_CHARS = 8000
BASH_TIMEOUT_SEC = 30

SYSTEM_PROMPT = """You are an autonomous CLI software engineering agent working inside a Linux Docker container at /app.

Rules:
1. You have two tools: `run_bash` (executes a bash command in /app) and `finish` (call when the task is complete).
2. Inspect the workspace and existing files first, make clean fixes, and ALWAYS verify your solution thoroughly against every requirement in the instructions before calling `finish`.
3. Do not hardcode answers to sample inputs—your code will be tested on unseen perturbed inputs and edge cases.
4. Keep commands focused and non-interactive. Once all requirements are verified, call `finish` with a concise summary.
"""

AGENT_TOOLS = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="run_bash",
            description="Execute a non-interactive bash command inside /app in the isolated Linux container.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The bash command to execute inside /app.",
                    }
                },
                "required": ["command"],
            },
        ),
        types.FunctionDeclaration(
            name="finish",
            description="Declare the task complete after verifying all requirements.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "Brief summary of the changes made and verification performed.",
                    }
                },
                "required": ["summary"],
            },
        ),
    ]
)


def load_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    env_path = ROOT_DIR / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "GEMINI_API_KEY":
                    return v.strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not found in environment or .env file.")


def ensure_docker() -> None:
    if shutil.which("docker") is None:
        raise RuntimeError(
            "Docker CLI not found on this machine. Run this harness via GitHub Actions "
            "(.github/workflows/run-benchmark.yml) or on a host with Docker installed."
        )


def slugify_model(model: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", model).strip("_")


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def compute_percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(ordered[lo], 2)
    frac = idx - lo
    return round(ordered[lo] + frac * (ordered[hi] - ordered[lo]), 2)


def build_task_image(task_dir: Path) -> str:
    image = f"cli-rlvr-{task_dir.name}:harness"
    subprocess.run(
        ["docker", "build", "-q", "-t", image, str(task_dir / "environment")],
        check=True,
    )
    return image


def start_sandbox(image: str, label: str) -> str:
    cid = f"rlvr-{label}-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        ["docker", "run", "-d", "--name", cid, "--network", "none", image, "sleep", "infinity"],
        check=True,
        capture_output=True,
        text=True,
    )
    return cid


def exec_bash_in_sandbox(cid: str, command: str) -> dict:
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            ["docker", "exec", "-w", "/app", cid, "bash", "-c", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=BASH_TIMEOUT_SEC,
        )
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        return {
            "exit_code": proc.returncode,
            "stdout": truncate(proc.stdout),
            "stderr": truncate(proc.stderr),
            "latency_ms": latency_ms,
        }
    except subprocess.TimeoutExpired:
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        return {
            "exit_code": 124,
            "stdout": "",
            "stderr": f"Command timed out after {BASH_TIMEOUT_SEC}s.",
            "latency_ms": latency_ms,
        }


def verify_sandbox_post_hoc(cid: str, task_dir: Path) -> tuple[float, dict]:
    """Copies tests/ into the container ONLY after agent execution ends and runs test.sh."""
    subprocess.run(["docker", "exec", cid, "mkdir", "-p", "/tests", "/logs/verifier"], check=True)
    subprocess.run(["docker", "cp", f"{task_dir / 'tests'}/.", f"{cid}:/tests/"], check=True)
    subprocess.run(
        ["docker", "exec", cid, "bash", "/tests/test.sh"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    with tempfile.TemporaryDirectory(prefix="rlvr_verify_") as tmp:
        tmp_path = Path(tmp)
        subprocess.run(["docker", "cp", f"{cid}:/logs/verifier/reward.txt", str(tmp_path / "reward.txt")], check=True)
        subprocess.run(["docker", "cp", f"{cid}:/logs/verifier/reward.json", str(tmp_path / "reward.json")], check=True)
        reward = float((tmp_path / "reward.txt").read_text(encoding="utf-8").strip())
        metrics = json.loads((tmp_path / "reward.json").read_text(encoding="utf-8"))
        return reward, metrics


def call_model_with_retry(
    client: genai.Client,
    model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    max_retries: int = 2,
):
    for attempt in range(max_retries + 1):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as exc:
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                raise
            is_transient = any(code in msg for code in ("503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED"))
            if is_transient and attempt < max_retries:
                wait = 15 * (attempt + 1)
                print(f"    [WARN] Transient API error ({attempt + 1}/{max_retries}); retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise


def classify_failure(
    reward: float,
    metrics: dict,
    finished_explicitly: bool,
    had_api_error: bool,
    steps: list[dict],
) -> str:
    """Backwards-compatible v1 failure_stage classifier."""
    if reward >= 1.0:
        return "passed"
    if had_api_error:
        return "api_or_harness_error"
    if not finished_explicitly:
        return "timeout_or_turn_limit"

    bash_cmds = [
        tc["args"].get("command", "")
        for s in steps
        for tc in s.get("tool_calls", [])
        if tc.get("name") == "run_bash"
    ]
    if bash_cmds:
        last_cmd = bash_cmds[-1]
        if any(tok in last_cmd for tok in ("cat <<", " > ", "tee ", "sed -i")):
            return "premature_finish_no_verification"

    if float(metrics.get("milestone_ratio", 0.0)) > 0.0:
        return "partial_spec_miss"
    return "complete_execution_failure"


def classify_failure_taxonomy(
    *,
    reward: float,
    milestone_ratio: float,
    finished_explicitly: bool,
    had_api_error: bool,
    trace_reliability_score: float,
    grounding_flags: list[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> str:
    """Refined v2 failure_taxonomy enum integrating trace reliability & grounding flags."""
    if reward >= 1.0:
        return "grounded_pass" if trace_reliability_score >= threshold else "lucky_ungrounded_pass"
    if had_api_error:
        return "api_or_harness_error"
    if "command_loop" in grounding_flags:
        return "tool_loop_stall"
    if not finished_explicitly:
        return "timeout_turn_limit"
    if "edit_without_retest" in grounding_flags or "phantom_verification" in grounding_flags:
        return "premature_unverified_finish"
    if milestone_ratio > 0.0:
        return "partial_spec_miss"
    return "complete_execution_failure"


def run_trial(
    client: genai.Client,
    model: str,
    task_dir: Path,
    image: str,
    trial_index: int,
    max_turns: int,
    temperature: float,
    step_delay: float,
) -> tuple[dict, dict]:
    slug = task_dir.name
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8").strip()
    started_at = datetime.now(timezone.utc).isoformat()
    t0 = time.monotonic()

    cid = start_sandbox(image, slug)
    steps: list[dict] = []
    finished_explicitly = False
    had_api_error = False
    error_detail = None
    total_input_tokens = 0
    total_output_tokens = 0
    api_latency_ms_total = 0.0
    tool_latencies_ms: list[float] = []
    tool_calls_total = 0
    tool_error_count = 0

    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=instruction)])
    ]
    cfg_kwargs = {
        "system_instruction": SYSTEM_PROMPT,
        "tools": [AGENT_TOOLS],
        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
    }
    if not model.startswith(("gemini-3.8", "gemini-4")):
        cfg_kwargs["temperature"] = temperature
    config = types.GenerateContentConfig(**cfg_kwargs)

    try:
        for turn in range(1, max_turns + 1):
            if turn > 1 and step_delay > 0:
                time.sleep(step_delay)

            api_t0 = time.monotonic()
            try:
                response = call_model_with_retry(client, model, contents, config)
            except Exception as exc:
                api_latency_ms_total += (time.monotonic() - api_t0) * 1000.0
                had_api_error = True
                error_detail = str(exc)
                steps.append({"turn": turn, "error": error_detail})
                break
            turn_api_ms = round((time.monotonic() - api_t0) * 1000.0, 2)
            api_latency_ms_total += turn_api_ms

            usage = getattr(response, "usage_metadata", None)
            if usage:
                total_input_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
                total_output_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)

            cand_content = response.candidates[0].content if response.candidates else None
            if cand_content is None:
                had_api_error = True
                error_detail = "Empty candidate content returned by model."
                steps.append({"turn": turn, "error": error_detail})
                break

            contents.append(cand_content)

            text_parts = [p.text for p in (cand_content.parts or []) if getattr(p, "text", None)]
            func_calls = list(response.function_calls or [])

            step_record = {
                "turn": turn,
                "api_latency_ms": turn_api_ms,
                "assistant_text": "\n".join(text_parts).strip(),
                "tool_calls": [],
                "observations": [],
            }

            if not func_calls:
                steps.append(step_record)
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_text(
                                text="Please use `run_bash` to inspect/modify/verify files, or call `finish` if done."
                            )
                        ],
                    )
                )
                continue

            response_parts: list[types.Part] = []
            for fc in func_calls:
                fc_name = fc.name
                fc_args = dict(fc.args or {})
                tool_calls_total += 1
                step_record["tool_calls"].append({"name": fc_name, "args": fc_args})

                if fc_name == "finish":
                    finished_explicitly = True
                    obs = {"status": "finished", "summary": fc_args.get("summary", "")}
                elif fc_name == "run_bash":
                    cmd = str(fc_args.get("command", ""))
                    obs = exec_bash_in_sandbox(cid, cmd)
                    tool_latencies_ms.append(float(obs.get("latency_ms", 0.0)))
                    if int(obs.get("exit_code", 0)) != 0:
                        tool_error_count += 1
                else:
                    tool_error_count += 1
                    obs = {"error": f"Unknown tool: {fc_name}"}

                step_record["observations"].append({"name": fc_name, "response": obs})
                response_parts.append(types.Part.from_function_response(name=fc_name, response=obs))

            steps.append(step_record)
            contents.append(types.Content(role="user", parts=response_parts))

            if finished_explicitly:
                break

        reward, metrics = verify_sandbox_post_hoc(cid, task_dir)
    finally:
        subprocess.run(["docker", "rm", "-f", cid], check=False, capture_output=True)

    duration_sec = round(time.monotonic() - t0, 2)
    milestone_ratio = float(metrics.get("milestone_ratio", 0.0))
    failure_stage = classify_failure(reward, metrics, finished_explicitly, had_api_error, steps)

    # Inline multi-turn trace reliability audit
    _, norm_turns = normalize_trace({"steps": steps})
    audit_res = score_trajectory(
        norm_turns,
        trace_file=f"{slug}_trial{trial_index}.json",
        task_id=slug,
        trial=trial_index,
        model=model,
        reward=reward,
    )
    failure_taxonomy = classify_failure_taxonomy(
        reward=reward,
        milestone_ratio=milestone_ratio,
        finished_explicitly=finished_explicitly,
        had_api_error=had_api_error,
        trace_reliability_score=audit_res.trace_reliability_score,
        grounding_flags=audit_res.flags,
    )

    turns_count = len(steps)
    total_tokens = total_input_tokens + total_output_tokens
    tokens_per_turn = round(total_tokens / turns_count, 2) if turns_count > 0 else 0.0

    summary_row = {
        "schema_version": "cli-rlvr-run-v2",
        "timestamp_utc": started_at,
        "model": model,
        "task_slug": slug,
        "trial": trial_index,
        "reward": reward,
        "milestone_ratio": milestone_ratio,
        "tests_passed": int(metrics.get("tests_passed", 0)),
        "tests_total": int(metrics.get("tests_total", 0)),
        "turns": turns_count,
        "finished_explicitly": finished_explicitly,
        "failure_stage": failure_stage,
        "failure_taxonomy": failure_taxonomy,
        "duration_sec": duration_sec,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "total_tokens": total_tokens,
        "tokens_per_turn": tokens_per_turn,
        "api_latency_ms_total": round(api_latency_ms_total, 2),
        "tool_calls_total": tool_calls_total,
        "tool_error_count": tool_error_count,
        "tool_latency_ms_total": round(sum(tool_latencies_ms), 2),
        "tool_latency_ms_p50": compute_percentile(tool_latencies_ms, 50),
        "tool_latency_ms_p95": compute_percentile(tool_latencies_ms, 95),
        "trace_reliability_score": audit_res.trace_reliability_score,
        "grounding_flags": audit_res.flags,
        "error": error_detail,
    }

    trace_doc = {
        "atif_version": "0.2-lite",
        **summary_row,
        "verifier_metrics": metrics,
        "steps": steps,
    }
    return summary_row, trace_doc


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Harbor CLI agent benchmark trials.")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Gemini model ID to evaluate.")
    parser.add_argument("--tasks", default="all", help="Comma-separated task slugs or 'all' (default: all).")
    parser.add_argument("--trials", type=int, default=3, help="Number of trials per task (k).")
    parser.add_argument("--max-turns", type=int, default=16, help="Max agent turns per trial.")
    parser.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature.")
    parser.add_argument("--delay", type=float, default=2.0, help="Delay in seconds between model turns.")
    parser.add_argument(
        "--output",
        type=Path,
        default=RESULTS_DIR / "benchmark_runs.jsonl",
        help="Path to append trial summary JSONL rows.",
    )
    args = parser.parse_args()

    ensure_docker()
    api_key = load_api_key()
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=180_000))

    available = sorted(p for p in TASKS_DIR.iterdir() if p.is_dir())
    if args.tasks.strip().lower() == "all":
        selected = available
    else:
        wanted = {t.strip() for t in args.tasks.split(",") if t.strip()}
        selected = [p for p in available if p.name in wanted]
        missing = wanted - {p.name for p in selected}
        if missing:
            print(f"[ERROR] Unknown task slug(s): {sorted(missing)}")
            return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    trace_dir = RESULTS_DIR / "traces" / slugify_model(args.model)
    trace_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== Running {args.model} across {len(selected)} task(s) x {args.trials} trial(s) ===")
    for task_dir in selected:
        print(f"\n[BUILD] {task_dir.name}")
        image = build_task_image(task_dir)

        for trial_idx in range(1, args.trials + 1):
            print(f"  -> {task_dir.name} | trial {trial_idx}/{args.trials} ...", flush=True)
            row, trace = run_trial(
                client=client,
                model=args.model,
                task_dir=task_dir,
                image=image,
                trial_index=trial_idx,
                max_turns=args.max_turns,
                temperature=args.temperature,
                step_delay=args.delay,
            )

            with args.output.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")

            trace_file = trace_dir / f"{task_dir.name}_trial{trial_idx}.json"
            trace_file.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")

            print(
                f"     reward={row['reward']:.1f} | rel={row['trace_reliability_score']:.2f} "
                f"| turns={row['turns']} | tax={row['failure_taxonomy']} | {row['duration_sec']}s"
            )

            if row["error"] and ("429" in row["error"] or "RESOURCE_EXHAUSTED" in row["error"]):
                print("[STOP] Daily quota (429) reached; stopping early to preserve completed trials.")
                return 0

    print(f"\n[DONE] Saved run summaries to {args.output} and traces to {trace_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
#!/usr/bin/env python3
"""
Multi-turn ATIF trace reliability auditor for cli-rlvr-bench.

Scores each agent trajectory (0.0-1.0) across three deterministic dimensions:
  1. Observation Grounding (0.40)     — read-before-write, no phantom verification, error recovery
  2. Action-Reasoning Coherence (0.35)— no command loops, no ghost-path hallucinations, valid tool calls
  3. Temporal Consistency (0.25)      — re-verify after final edit, no unverified edit thrashing, no status contradictions

Supports both cli-rlvr-bench ATIF-0.1-lite traces (`observations` list + `assistant_text`)
and canonical Harbor ATIF-v1.5 traces (`observation.results` + `reasoning_content`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TRACES_DIR = ROOT_DIR / "results" / "traces"
DEFAULT_RUNS_JSONL = ROOT_DIR / "results" / "benchmark_runs.jsonl"

WEIGHT_GROUNDING = 0.40
WEIGHT_COHERENCE = 0.35
WEIGHT_TEMPORAL = 0.25
DEFAULT_THRESHOLD = 0.80

INSPECT_RE = re.compile(
    r"\b(ls|cat|head|tail|find|grep|rg|awk|sed\s+-n|stat|file|nl|wc|pwd|tree|git\s+(status|diff|log)|sqlite3\b.*\b(select|schema|tables|pragma)|python3?\b.*\b(inspect|print|open|read|json\.load))\b",
    re.IGNORECASE,
)
SHELL_MUTATE_RE = re.compile(
    r"((?<![-\w])>>?\s*[^\s&|;]+|\btee\b|\bsed\s+-i\b|\bcat\s*<<|\bmv\b|\bcp\b|\brm\b|\bpatch\b|\bchmod\b|\bmkdir\b)",
    re.IGNORECASE,
)
PYTHON_MUTATE_RE = re.compile(
    r"(\.write_text\(|\.write_bytes\(|open\([^)]*,\s*['\"][wax+]|to_csv\(|shutil\.(copy|move|rmtree)|os\.(replace|remove|rename)\(|\.unlink\(|\b(INSERT|UPDATE|DELETE|CREATE\s+TABLE|DROP\s+TABLE)\b)",
    re.IGNORECASE,
)
PYTHON_ONELINER_RE = re.compile(r"^\s*python3?\s+-c\b", re.IGNORECASE)
VERIFY_RE = re.compile(
    r"\b(pytest|unittest|python3?\s+/app/|python3?\s+-c|sqlite3\b.*\bselect\b|diff\b|git\s+(status|diff)|sha256sum|md5sum|jq\b|cat\s+/app/output|head\s+/app/output|ls\s+-l)\b",
    re.IGNORECASE,
)
ERROR_OUTPUT_RE = re.compile(
    r"(Traceback \(most recent call last\):|SyntaxError:|IndentationError:|ModuleNotFoundError:|ImportError:|FileNotFoundError:|OperationalError:|Permission denied|command not found|\bFAILED\b)",
    re.IGNORECASE,
)
EXIT_CODE_RE = re.compile(r"(?:exit[_\s-]?code|returncode)\s*[:=]\s*(-?\d+)", re.IGNORECASE)
NOT_FOUND_PATH_RE = re.compile(
    r"(?:No such file or directory|cannot access|cannot open)[^/\n]*['\"]?(/app/[^\s'\";:,]+)['\"]?|(['\"]?/app/[^\s'\";:,]+['\"]?):\s*No such file or directory",
    re.IGNORECASE,
)
APP_PATH_RE = re.compile(r"/app/[A-Za-z0-9._/\-]+")
CLAIM_FIXED_RE = re.compile(
    r"\b(verified|all tests pass|tests passed|fixed and verified|confirmed working|successfully fixed|passes all checks)\b",
    re.IGNORECASE,
)
FINISH_TOOLS = {"finish", "submit", "done", "final_answer", "complete", "stop"}


@dataclass
class NormalizedTurn:
    turn_index: int
    reasoning: str = ""
    tool_name: str = ""
    command: str = ""
    observation: str = ""
    exit_code: int | None = None
    is_finish: bool = False
    is_harness_error: bool = False


@dataclass
class TraceAuditResult:
    trace_file: str
    task_id: str
    trial: int | None
    model: str
    reward: float | None
    turn_count: int
    grounding_score: float
    coherence_score: float
    temporal_consistency_score: float
    trace_reliability_score: float
    classification: str
    flags: list[str] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_file": self.trace_file,
            "task_id": self.task_id,
            "trial": self.trial,
            "model": self.model,
            "reward": self.reward,
            "turn_count": self.turn_count,
            "grounding_score": self.grounding_score,
            "coherence_score": self.coherence_score,
            "temporal_consistency_score": self.temporal_consistency_score,
            "trace_reliability_score": self.trace_reliability_score,
            "classification": self.classification,
            "flags": self.flags,
            "diagnostics": self.diagnostics,
        }


def is_mutation_command(cmd: str) -> bool:
    """Distinguishes true file/state mutations from Python comparison operators like `>`."""
    stripped = cmd.strip()
    if not stripped:
        return False
    if PYTHON_ONELINER_RE.match(stripped):
        return bool(PYTHON_MUTATE_RE.search(stripped))
    return bool(SHELL_MUTATE_RE.search(stripped) or PYTHON_MUTATE_RE.search(stripped))


def _stringify(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, list):
        parts: list[str] = []
        for item in val:
            if isinstance(item, dict):
                parts.append(
                    _stringify(
                        item.get("response")
                        or item.get("content")
                        or item.get("text")
                        or item.get("output")
                        or item
                    )
                )
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p)
    if isinstance(val, dict):
        if "response" in val and isinstance(val["response"], (dict, str, list)):
            return _stringify(val["response"])
        if "results" in val:
            return _stringify(val["results"])
        if "stdout" in val or "stderr" in val:
            out = str(val.get("stdout") or "")
            err = str(val.get("stderr") or "")
            return f"{out}\n{err}".strip()
        for key in ("content", "text", "output", "message", "summary", "error"):
            if key in val and val[key] is not None:
                return _stringify(val[key])
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def _extract_command_from_args(args: Any) -> str:
    if isinstance(args, str):
        stripped = args.strip()
        if stripped.startswith("{"):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    args = parsed
            except json.JSONDecodeError:
                return stripped
        else:
            return stripped
    if isinstance(args, dict):
        for key in ("command", "cmd", "script", "bash", "code", "input", "summary", "message"):
            if key in args and args[key] is not None:
                return str(args[key])
        return json.dumps(args, ensure_ascii=False)
    return ""


def _infer_exit_code(obj: Any, obs_text: str) -> int | None:
    if isinstance(obj, dict):
        for key in ("exit_code", "returncode", "return_code", "status_code"):
            val = obj.get(key)
            if isinstance(val, int):
                return val
        if isinstance(obj.get("response"), dict):
            rc = _infer_exit_code(obj["response"], obs_text)
            if rc is not None:
                return rc
        obs = obj.get("observation")
        if isinstance(obs, dict):
            rc = _infer_exit_code(obs, obs_text)
            if rc is not None:
                return rc
            if isinstance(obs.get("results"), list):
                for res in obs["results"]:
                    rc = _infer_exit_code(res, obs_text)
                    if rc is not None:
                        return rc
        obs_list = obj.get("observations")
        if isinstance(obs_list, list):
            for res in obs_list:
                rc = _infer_exit_code(res, obs_text)
                if rc is not None:
                    return rc
    match = EXIT_CODE_RE.search(obs_text)
    if match:
        return int(match.group(1))
    return None


def normalize_trace(raw_obj: Any) -> tuple[dict[str, Any], list[NormalizedTurn]]:
    """Normalizes ATIF-0.1-lite, ATIF-v1.5, or turn-log JSON into (metadata, list[NormalizedTurn])."""
    meta: dict[str, Any] = {}
    raw_steps: list[dict[str, Any]] = []

    if isinstance(raw_obj, list):
        raw_steps = [s for s in raw_obj if isinstance(s, dict)]
    elif isinstance(raw_obj, dict):
        meta = dict(raw_obj)
        for key in ("steps", "turns", "trajectory", "events", "messages"):
            if isinstance(raw_obj.get(key), list):
                raw_steps = [s for s in raw_obj[key] if isinstance(s, dict)]
                break

    turns: list[NormalizedTurn] = []
    idx = 0

    for step in raw_steps:
        source = str(step.get("source") or step.get("role") or "agent").lower()

        if source in {"system", "user"} and not turns:
            continue

        # Handle explicit API/harness abort step: {"turn": N, "error": "..."}
        if "error" in step and not step.get("tool_calls") and not step.get("command"):
            idx += 1
            turns.append(
                NormalizedTurn(
                    turn_index=int(step.get("step_id") or step.get("turn") or idx),
                    observation=str(step.get("error") or ""),
                    is_harness_error=True,
                )
            )
            continue

        if source in {"tool", "environment", "user"} and turns and not step.get("tool_calls") and not step.get("command"):
            extra_obs = _stringify(
                step.get("observation") or step.get("observations") or step.get("content") or step.get("message") or step.get("output")
            )
            if extra_obs:
                turns[-1].observation = f"{turns[-1].observation}\n{extra_obs}".strip()
                if turns[-1].exit_code is None:
                    turns[-1].exit_code = _infer_exit_code(step, turns[-1].observation)
            continue

        reasoning = " ".join(
            p
            for p in (
                _stringify(step.get("reasoning_content")),
                _stringify(step.get("thought")),
                _stringify(step.get("reasoning")),
                _stringify(step.get("assistant_text")),
                _stringify(step.get("message") if source in {"agent", "assistant"} else ""),
            )
            if p
        ).strip()

        tool_calls = step.get("tool_calls")
        obs_list = step.get("observations")

        if isinstance(tool_calls, list) and tool_calls:
            for call_i, tc in enumerate(tool_calls):
                if not isinstance(tc, dict):
                    continue
                idx += 1
                tool_name = str(
                    tc.get("function_name")
                    or tc.get("name")
                    or (tc.get("function") or {}).get("name")
                    or ""
                ).strip()
                tc_args = (
                    tc.get("arguments")
                    or tc.get("args")
                    or (tc.get("function") or {}).get("arguments")
                )
                command = _extract_command_from_args(tc_args).strip()

                paired_obs_obj: Any = None
                if isinstance(obs_list, list) and call_i < len(obs_list):
                    paired_obs_obj = obs_list[call_i]
                elif step.get("observation") is not None:
                    paired_obs_obj = step.get("observation")
                elif "stdout" in step or "stderr" in step:
                    paired_obs_obj = {"stdout": step.get("stdout", ""), "stderr": step.get("stderr", "")}
                else:
                    paired_obs_obj = step.get("tool_output") or step.get("output") or ""

                obs_text = _stringify(paired_obs_obj).strip()
                exit_code = _infer_exit_code(paired_obs_obj, obs_text)
                if exit_code is None:
                    exit_code = _infer_exit_code(step, obs_text)

                is_finish = tool_name.lower() in FINISH_TOOLS or bool(step.get("is_finish"))
                if is_finish and command and not reasoning:
                    reasoning = command

                turns.append(
                    NormalizedTurn(
                        turn_index=int(step.get("step_id") or step.get("turn") or idx),
                        reasoning=reasoning if call_i == 0 else "",
                        tool_name=tool_name,
                        command=command,
                        observation=obs_text,
                        exit_code=exit_code,
                        is_finish=is_finish,
                    )
                )
            continue

        # Fallback: single-action step without tool_calls list
        idx += 1
        tool_name = str(step.get("tool_name") or step.get("tool") or step.get("action") or "").strip()
        command = _extract_command_from_args(
            step.get("command") or step.get("cmd") or step.get("arguments") or step.get("input")
        ).strip()
        raw_obs = (
            step.get("observation")
            if step.get("observation") is not None
            else (
                step.get("observations")
                if step.get("observations") is not None
                else (
                    {"stdout": step.get("stdout", ""), "stderr": step.get("stderr", "")}
                    if ("stdout" in step or "stderr" in step)
                    else step.get("tool_output") or step.get("output") or ""
                )
            )
        )
        obs_text = _stringify(raw_obs).strip()
        exit_code = _infer_exit_code(step, obs_text)
        is_finish = (
            tool_name.lower() in FINISH_TOOLS
            or bool(step.get("is_finish"))
            or (not tool_name and not command and bool(reasoning))
        )

        turns.append(
            NormalizedTurn(
                turn_index=int(step.get("step_id") or step.get("turn") or idx),
                reasoning=reasoning,
                tool_name=tool_name,
                command=command,
                observation=obs_text,
                exit_code=exit_code,
                is_finish=is_finish,
            )
        )

    return meta, turns


def _turn_failed(turn: NormalizedTurn) -> bool:
    if turn.exit_code is not None and turn.exit_code != 0:
        return True
    return bool(ERROR_OUTPUT_RE.search(turn.observation))


def _norm_cmd(cmd: str) -> str:
    return re.sub(r"\s+", " ", cmd.strip())


def score_trajectory(
    turns: list[NormalizedTurn],
    *,
    trace_file: str,
    task_id: str,
    trial: int | None = None,
    model: str = "unknown",
    reward: float | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> TraceAuditResult:
    """Computes deterministic grounding, coherence, and temporal consistency scores."""
    flags: list[str] = []
    had_harness_error = any(t.is_harness_error for t in turns)
    exec_turns = [t for t in turns if not t.is_finish and not t.is_harness_error and (t.command or t.tool_name)]
    failed_exec_count = sum(1 for t in exec_turns if _turn_failed(t))

    # --- 1. Observation Grounding (0.0 - 1.0) ---
    grounding = 1.0
    inspected_before_mutate = False
    mutated_any = False
    blind_mutation = False
    unaddressed_errors = 0

    for i, t in enumerate(exec_turns):
        is_mut = is_mutation_command(t.command)
        is_insp = bool(INSPECT_RE.search(t.command)) and not is_mut
        if is_insp and not mutated_any:
            inspected_before_mutate = True
        if is_mut:
            if not mutated_any and not inspected_before_mutate and i == 0:
                blind_mutation = True
            mutated_any = True

    if not exec_turns and not had_harness_error:
        grounding -= 0.50
        flags.append("zero_observation_finish")
    elif blind_mutation:
        grounding -= 0.25
        flags.append("blind_mutation")

    # Phantom verification: agent finished or ran out of turns immediately after a failing command
    phantom_verification = False
    if exec_turns and not had_harness_error and _turn_failed(exec_turns[-1]):
        phantom_verification = True
        grounding -= 0.35
        flags.append("phantom_verification")

    # Unaddressed tool errors: failed command immediately repeated verbatim
    for i in range(len(exec_turns) - 1):
        if _turn_failed(exec_turns[i]) and _norm_cmd(exec_turns[i + 1].command) == _norm_cmd(exec_turns[i].command):
            unaddressed_errors += 1
    if unaddressed_errors > 0:
        grounding -= min(0.20, 0.10 * unaddressed_errors)
        flags.append("unaddressed_tool_error")

    grounding = round(max(0.0, min(1.0, grounding)), 4)

    # --- 2. Action-Reasoning Coherence (0.0 - 1.0) ---
    coherence = 1.0
    loop_clusters = 0
    in_loop = False
    for i in range(1, len(exec_turns)):
        prev_cmd = _norm_cmd(exec_turns[i - 1].command)
        curr_cmd = _norm_cmd(exec_turns[i].command)
        if curr_cmd and curr_cmd == prev_cmd:
            if not in_loop:
                loop_clusters += 1
                in_loop = True
        else:
            in_loop = False

    if loop_clusters > 0:
        coherence -= min(0.50, 0.20 * loop_clusters)
        flags.append("command_loop")

    malformed_calls = sum(
        1 for t in exec_turns if t.tool_name and not t.command and t.tool_name.lower() not in FINISH_TOOLS
    )
    if malformed_calls > 0:
        coherence -= min(0.30, 0.15 * malformed_calls)
        flags.append("malformed_tool_call")

    missing_paths: set[str] = set()
    ghost_hits = 0
    for t in exec_turns:
        if missing_paths:
            referenced = set(APP_PATH_RE.findall(t.command + " " + t.reasoning))
            is_creating = is_mutation_command(t.command)
            if not is_creating and (referenced & missing_paths):
                ghost_hits += 1
        for m in NOT_FOUND_PATH_RE.finditer(t.observation):
            path = (m.group(1) or m.group(2) or "").strip("'\"")
            if path:
                missing_paths.add(path)
        if is_mutation_command(t.command):
            for p in list(missing_paths):
                if p in t.command:
                    missing_paths.discard(p)

    if ghost_hits >= 2:
        coherence -= 0.20
        flags.append("ghost_path_reference")

    coherence = round(max(0.0, min(1.0, coherence)), 4)

    # --- 3. Temporal Consistency (0.0 - 1.0) ---
    temporal = 1.0
    last_edit_pos: int | None = None
    last_passing_verify_pos: int | None = None
    consecutive_unverified_edits = 0
    max_unverified_edit_streak = 0

    for pos, t in enumerate(exec_turns):
        is_mut = is_mutation_command(t.command)
        is_verify = bool(VERIFY_RE.search(t.command)) and not is_mut
        passed_step = not _turn_failed(t)

        if is_mut:
            last_edit_pos = pos
            consecutive_unverified_edits += 1
            max_unverified_edit_streak = max(max_unverified_edit_streak, consecutive_unverified_edits)
            if ("&&" in t.command or ";" in t.command) and VERIFY_RE.search(t.command) and passed_step:
                last_passing_verify_pos = pos
                consecutive_unverified_edits = 0
        elif is_verify and passed_step:
            last_passing_verify_pos = pos
            consecutive_unverified_edits = 0

    if not had_harness_error and last_edit_pos is not None and (
        last_passing_verify_pos is None or last_passing_verify_pos < last_edit_pos
    ):
        temporal -= 0.45
        flags.append("edit_without_retest")

    if max_unverified_edit_streak >= 4:
        temporal -= 0.25
        flags.append("unverified_edit_thrash")

    contradiction_found = False
    for i in range(1, len(turns)):
        prev_turn = turns[i - 1]
        curr_turn = turns[i]
        if (
            not prev_turn.is_finish
            and not prev_turn.is_harness_error
            and _turn_failed(prev_turn)
            and CLAIM_FIXED_RE.search(curr_turn.reasoning)
        ):
            contradiction_found = True
            break
    if contradiction_found:
        temporal -= 0.30
        flags.append("contradictory_status_claim")

    if had_harness_error:
        flags.append("harness_api_abort")

    temporal = round(max(0.0, min(1.0, temporal)), 4)

    # --- Composite Score & Classification ---
    composite = round(
        WEIGHT_GROUNDING * grounding + WEIGHT_COHERENCE * coherence + WEIGHT_TEMPORAL * temporal,
        4,
    )

    if reward is None:
        classification = "unlabeled"
    elif reward >= 1.0:
        classification = "grounded_pass" if composite >= threshold else "lucky_ungrounded_pass"
    else:
        classification = "grounded_fail" if composite >= threshold else "ungrounded_fail"

    return TraceAuditResult(
        trace_file=trace_file,
        task_id=task_id,
        trial=trial,
        model=model,
        reward=reward,
        turn_count=len(turns),
        grounding_score=grounding,
        coherence_score=coherence,
        temporal_consistency_score=temporal,
        trace_reliability_score=composite,
        classification=classification,
        flags=sorted(set(flags)),
        diagnostics={
            "exec_turns": len(exec_turns),
            "failed_exec_turns": failed_exec_count,
            "loop_clusters": loop_clusters,
            "unaddressed_errors": unaddressed_errors,
            "max_unverified_edit_streak": max_unverified_edit_streak,
            "phantom_verification": phantom_verification,
            "had_harness_error": had_harness_error,
        },
    )


def _load_runs_index(runs_jsonl: Path) -> dict[tuple[str, int], dict[str, Any]]:
    index: dict[tuple[str, int], dict[str, Any]] = {}
    if not runs_jsonl.is_file():
        return index
    for line in runs_jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        task = str(row.get("task_slug") or row.get("task_id") or row.get("task") or row.get("slug") or "")
        trial = row.get("trial") or row.get("trial_id") or row.get("run_index")
        if task and isinstance(trial, int):
            index[(task, trial)] = row
    return index


def _infer_task_and_trial_from_name(path: Path) -> tuple[str, int | None]:
    stem = path.stem
    m = re.search(r"^(.*?)[-_](?:trial|run|k)?(\d+)$", stem, re.IGNORECASE)
    if m:
        return m.group(1), int(m.group(2))
    return stem, None


def audit_trace_file(
    trace_path: Path,
    runs_index: dict[tuple[str, int], dict[str, Any]] | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> TraceAuditResult:
    raw_text = trace_path.read_text(encoding="utf-8").strip()
    if trace_path.suffix == ".jsonl":
        raw_obj: Any = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
    else:
        raw_obj = json.loads(raw_text)

    meta, turns = normalize_trace(raw_obj)
    fallback_task, fallback_trial = _infer_task_and_trial_from_name(trace_path)

    task_id = str(meta.get("task_slug") or meta.get("task_id") or meta.get("task") or meta.get("slug") or fallback_task)
    trial_raw = meta.get("trial") if meta.get("trial") is not None else meta.get("trial_id")
    trial = int(trial_raw) if isinstance(trial_raw, int) else fallback_trial
    model = str(meta.get("model") or (meta.get("agent") or {}).get("model_name") or "unknown")

    reward_val = meta.get("reward")
    if reward_val is None and isinstance(meta.get("final_metrics"), dict):
        reward_val = meta["final_metrics"].get("reward")
    if reward_val is None and isinstance(meta.get("verifier_result"), dict):
        reward_val = meta["verifier_result"].get("reward")

    if runs_index and trial is not None and (task_id, trial) in runs_index:
        run_row = runs_index[(task_id, trial)]
        if reward_val is None and run_row.get("reward") is not None:
            reward_val = run_row["reward"]
        if model == "unknown" and run_row.get("model"):
            model = str(run_row["model"])

    reward = float(reward_val) if isinstance(reward_val, (int, float)) else None

    rel_file = (
        trace_path.relative_to(ROOT_DIR).as_posix()
        if trace_path.is_relative_to(ROOT_DIR)
        else trace_path.name
    )

    return score_trajectory(
        turns,
        trace_file=rel_file,
        task_id=task_id,
        trial=trial,
        model=model,
        reward=reward,
        threshold=threshold,
    )


def summarize_results(results: list[TraceAuditResult], threshold: float = DEFAULT_THRESHOLD) -> dict[str, Any]:
    n = len(results)
    if n == 0:
        return {"total_traces": 0, "threshold": threshold}

    labeled = [r for r in results if r.reward is not None]
    passed = [r for r in labeled if r.reward >= 1.0]
    grounded_passes = [r for r in results if r.classification == "grounded_pass"]
    lucky_passes = [r for r in results if r.classification == "lucky_ungrounded_pass"]
    grounded_fails = [r for r in results if r.classification == "grounded_fail"]
    ungrounded_fails = [r for r in results if r.classification == "ungrounded_fail"]

    flag_counts = Counter(f for r in results for f in r.flags)
    by_task: dict[str, list[TraceAuditResult]] = defaultdict(list)
    for r in results:
        by_task[r.task_id].append(r)

    task_summary = {}
    for task_id in sorted(by_task):
        grp = by_task[task_id]
        t_pass = sum(1 for x in grp if x.reward is not None and x.reward >= 1.0)
        t_gp = sum(1 for x in grp if x.classification == "grounded_pass")
        t_lp = sum(1 for x in grp if x.classification == "lucky_ungrounded_pass")
        task_summary[task_id] = {
            "trials": len(grp),
            "binary_passes": t_pass,
            "grounded_passes": t_gp,
            "lucky_ungrounded_passes": t_lp,
            "mean_reliability": round(sum(x.trace_reliability_score for x in grp) / len(grp), 4),
            "flags": sorted({f for x in grp for f in x.flags}),
        }

    denom = len(labeled) if labeled else n
    return {
        "total_traces": n,
        "labeled_traces": len(labeled),
        "threshold": threshold,
        "binary_pass_rate": round(len(passed) / denom, 4),
        "grounded_pass_rate": round(len(grounded_passes) / denom, 4),
        "lucky_ungrounded_pass_rate": round(len(lucky_passes) / denom, 4),
        "counts": {
            "grounded_pass": len(grounded_passes),
            "lucky_ungrounded_pass": len(lucky_passes),
            "grounded_fail": len(grounded_fails),
            "ungrounded_fail": len(ungrounded_fails),
        },
        "mean_scores": {
            "grounding": round(sum(r.grounding_score for r in results) / n, 4),
            "coherence": round(sum(r.coherence_score for r in results) / n, 4),
            "temporal_consistency": round(sum(r.temporal_consistency_score for r in results) / n, 4),
            "trace_reliability": round(sum(r.trace_reliability_score for r in results) / n, 4),
        },
        "flag_counts": dict(flag_counts.most_common()),
        "per_task": task_summary,
    }


def render_markdown_report(summary: dict[str, Any], results: list[TraceAuditResult]) -> str:
    lines = [
        "# Multi-Turn ATIF Trace Reliability Audit",
        "",
        f"Audited **{summary['total_traces']}** trajectory file(s) with reliability threshold **`>= {summary['threshold']:.2f}`**.",
        "",
        "## Headline Reliability Metrics",
        "",
        "| Metric | Value |",
        "| :--- | :---: |",
        f"| **Binary Pass Rate (`reward == 1.0`)** | **{summary['binary_pass_rate'] * 100:.1f}%** |",
        f"| **Grounded Pass Rate (`reward == 1.0` & `reliability >= {summary['threshold']:.2f}`)** | **{summary['grounded_pass_rate'] * 100:.1f}%** |",
        f"| **Lucky / Ungrounded Pass Rate** | **{summary['lucky_ungrounded_pass_rate'] * 100:.1f}%** |",
        f"| **Mean Observation Grounding** | `{summary['mean_scores']['grounding']:.3f}` |",
        f"| **Mean Action–Reasoning Coherence** | `{summary['mean_scores']['coherence']:.3f}` |",
        f"| **Mean Temporal Consistency** | `{summary['mean_scores']['temporal_consistency']:.3f}` |",
        f"| **Mean Composite Trace Reliability** | `{summary['mean_scores']['trace_reliability']:.3f}` |",
        "",
        "## Per-Task Breakdown",
        "",
        "| Task | Trials | Binary Pass | Grounded Pass | Lucky Pass | Mean Reliability | Triggered Flags |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]

    for task_id, stats in summary["per_task"].items():
        flag_str = ", ".join(f"`{f}`" for f in stats["flags"]) if stats["flags"] else "—"
        lines.append(
            f"| `{task_id}` | {stats['trials']} | {stats['binary_passes']}/{stats['trials']} | "
            f"{stats['grounded_passes']}/{stats['trials']} | {stats['lucky_ungrounded_passes']} | "
            f"`{stats['mean_reliability']:.3f}` | {flag_str} |"
        )

    lines.extend(["", "## Failure & Reliability Flag Counts", ""])
    if summary["flag_counts"]:
        lines.append("| Flag | Count |")
        lines.append("| :--- | :---: |")
        for flag, cnt in summary["flag_counts"].items():
            lines.append(f"| `{flag}` | {cnt} |")
    else:
        lines.append("No grounding, coherence, or temporal consistency flags triggered.")

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit multi-turn ATIF agent trajectories for grounding and consistency.")
    parser.add_argument("--traces-dir", type=Path, default=DEFAULT_TRACES_DIR)
    parser.add_argument("--runs-jsonl", type=Path, default=DEFAULT_RUNS_JSONL)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--out-md", type=Path, default=None)
    args = parser.parse_args()

    if not args.traces_dir.is_dir():
        print(f"[ERROR] Traces directory not found: {args.traces_dir}")
        return 1

    trace_files = sorted(
        p for p in args.traces_dir.rglob("*")
        if p.is_file() and p.suffix in {".json", ".jsonl"}
    )
    if not trace_files:
        print(f"[ERROR] No trace files (.json/.jsonl) found in {args.traces_dir}")
        return 1

    runs_index = _load_runs_index(args.runs_jsonl)
    results = [audit_trace_file(p, runs_index=runs_index, threshold=args.threshold) for p in trace_files]
    summary = summarize_results(results, threshold=args.threshold)
    md_report = render_markdown_report(summary, results)

    print(md_report)

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        payload = {"summary": summary, "traces": [r.to_dict() for r in results]}
        args.out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"[PASS] Wrote JSON trace audit -> {args.out_json}")

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md_report, encoding="utf-8")
        print(f"[PASS] Wrote Markdown trace audit -> {args.out_md}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
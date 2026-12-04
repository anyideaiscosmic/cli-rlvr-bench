#!/usr/bin/env python3
"""
Computes unbiased pass@k, reliability pass^k, milestone partial-credit scores,
and trajectory failure-stage breakdowns from results/benchmark_runs.jsonl.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT_DIR / "results" / "benchmark_runs.jsonl"


def pass_at_k(n: int, c: int, k: int) -> float | None:
    """Unbiased Codex estimator: P(at least 1 pass in k trials without replacement)."""
    if n < k or k <= 0:
        return None
    if n - c < k:
        return 1.0
    return 1.0 - (math.comb(n - c, k) / math.comb(n, k))


def pass_power_k(n: int, c: int, k: int) -> float | None:
    """Exact consistency estimator (pass^k): P(all k trials pass without replacement)."""
    if n < k or k <= 0:
        return None
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def aggregate_runs(rows: list[dict], k: int) -> dict:
    by_model_task: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_model_task[r["model"]][r["task_slug"]].append(r)

    summary: dict[str, dict] = {}
    for model, tasks in sorted(by_model_task.items()):
        task_stats = {}
        p1_vals, pk_vals, powk_vals = [], [], []
        milestones, turns_all, durations = [], [], []
        failure_counts: Counter[str] = Counter()

        for slug, trials in sorted(tasks.items()):
            n = len(trials)
            c = sum(1 for t in trials if float(t.get("reward", 0.0)) >= 1.0)
            p1 = pass_at_k(n, c, 1)
            pk = pass_at_k(n, c, k)
            powk = pass_power_k(n, c, k)
            mean_ms = sum(float(t.get("milestone_ratio", 0.0)) for t in trials) / n
            mean_turns = sum(int(t.get("turns", 0)) for t in trials) / n
            mean_dur = sum(float(t.get("duration_sec", 0.0)) for t in trials) / n

            for t in trials:
                stage = t.get("failure_stage", "passed" if float(t.get("reward", 0.0)) >= 1.0 else "unknown")
                if stage != "passed":
                    failure_counts[stage] += 1

            task_stats[slug] = {
                "n": n,
                "c": c,
                "pass_at_1": p1,
                "pass_at_k": pk,
                "pass_pow_k": powk,
                "reliability_gap": (pk - powk) if (pk is not None and powk is not None) else None,
                "mean_milestone_ratio": round(mean_ms, 4),
                "mean_turns": round(mean_turns, 2),
                "mean_duration_sec": round(mean_dur, 2),
            }

            if p1 is not None:
                p1_vals.append(p1)
            if pk is not None:
                pk_vals.append(pk)
            if powk is not None:
                powk_vals.append(powk)
            milestones.append(mean_ms)
            turns_all.append(mean_turns)
            durations.append(mean_dur)

        avg_p1 = sum(p1_vals) / len(p1_vals) if p1_vals else None
        avg_pk = sum(pk_vals) / len(pk_vals) if pk_vals else None
        avg_powk = sum(powk_vals) / len(powk_vals) if powk_vals else None

        summary[model] = {
            "k": k,
            "tasks_evaluated": len(tasks),
            "total_trials": sum(len(v) for v in tasks.values()),
            "macro_pass_at_1": round(avg_p1, 4) if avg_p1 is not None else None,
            "macro_pass_at_k": round(avg_pk, 4) if avg_pk is not None else None,
            "macro_pass_pow_k": round(avg_powk, 4) if avg_powk is not None else None,
            "macro_reliability_gap": round(avg_pk - avg_powk, 4)
            if (avg_pk is not None and avg_powk is not None)
            else None,
            "mean_milestone_ratio": round(sum(milestones) / len(milestones), 4) if milestones else 0.0,
            "mean_turns": round(sum(turns_all) / len(turns_all), 2) if turns_all else 0.0,
            "mean_duration_sec": round(sum(durations) / len(durations), 2) if durations else 0.0,
            "failure_stages": dict(sorted(failure_counts.items())),
            "tasks": task_stats,
        }

    return summary


def _fmt_pct(val: float | None) -> str:
    return "n/a" if val is None else f"{val * 100:.1f}%"


def render_markdown(summary: dict, k: int) -> str:
    lines = [
        f"# CLI-RLVR Benchmark Reliability Report (k = {k})",
        "",
        "## Model Overview (`pass@k` vs. `pass^k`)",
        "",
        f"| Model | Tasks | Trials | pass@1 | pass@{k} | pass^{k} | Reliability Gap | Mean Milestone | Avg Turns |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model, stats in summary.items():
        lines.append(
            f"| `{model}` | {stats['tasks_evaluated']} | {stats['total_trials']} "
            f"| {_fmt_pct(stats['macro_pass_at_1'])} | {_fmt_pct(stats['macro_pass_at_k'])} "
            f"| {_fmt_pct(stats['macro_pass_pow_k'])} | {_fmt_pct(stats['macro_reliability_gap'])} "
            f"| {_fmt_pct(stats['mean_milestone_ratio'])} | {stats['mean_turns']:.1f} |"
        )

    for model, stats in summary.items():
        lines.extend([
            "",
            f"## Per-Task Breakdown — `{model}`",
            "",
            f"| Task Slug | Passes (c/n) | pass@1 | pass@{k} | pass^{k} | Milestone Ratio | Avg Turns |",
            "| :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for slug, t in stats["tasks"].items():
            lines.append(
                f"| `{slug}` | {t['c']}/{t['n']} | {_fmt_pct(t['pass_at_1'])} "
                f"| {_fmt_pct(t['pass_at_k'])} | {_fmt_pct(t['pass_pow_k'])} "
                f"| {_fmt_pct(t['mean_milestone_ratio'])} | {t['mean_turns']:.1f} |"
            )

        lines.append("")
        lines.append("**Non-Passing Failure Stage Distribution:**")
        if stats["failure_stages"]:
            for stage, count in stats["failure_stages"].items():
                lines.append(f"- `{stage}`: {count}")
        else:
            lines.append("- None (100% pass rate across logged trials)")

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Score pass@k and pass^k from benchmark_runs.jsonl.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--k", type=int, default=3, help="Target k for pass@k and pass^k.")
    parser.add_argument("--markdown-out", type=Path, default=None, help="Optional path to write Markdown report.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON summary.")
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"[ERROR] Run log not found: {args.input}")
        return 1

    rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        print(f"[ERROR] No run records found in {args.input}")
        return 1

    summary = aggregate_runs(rows, k=args.k)
    md = render_markdown(summary, k=args.k)
    print(md)

    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(md, encoding="utf-8")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
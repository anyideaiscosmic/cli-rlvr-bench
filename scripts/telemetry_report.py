#!/usr/bin/env python3
"""
Structured run telemetry enricher and Markdown report generator for cli-rlvr-bench.

Reads benchmark_runs.jsonl (supports both cli-rlvr-run-v1 and cli-rlvr-run-v2),
enriches each run with ATIF trace reliability scores, tool call/error telemetry,
token efficiency metrics (tokens_per_solve, pass_per_10k_tokens), latency
percentiles, and refined failure_taxonomy tags, then writes:
  - Structured JSONL telemetry (--out-jsonl)
  - Clean Markdown dashboard report (--out-md), ready for $GITHUB_STEP_SUMMARY
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.audit_traces import (  # noqa: E402
    DEFAULT_THRESHOLD,
    DEFAULT_TRACES_DIR,
    TraceAuditResult,
    audit_trace_file,
)

DEFAULT_RUNS_JSONL = ROOT_DIR / "results" / "benchmark_runs.jsonl"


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


def pass_at_k(n: int, c: int, k: int) -> float:
    if n <= 0 or k <= 0 or c <= 0:
        return 0.0
    k_eff = min(k, n)
    if n - c < k_eff:
        return 1.0
    return 1.0 - (math.comb(n - c, k_eff) / math.comb(n, k_eff))


def pass_pow_k(n: int, c: int, k: int) -> float:
    if n <= 0 or k <= 0:
        return 0.0
    return (c / n) ** k


def classify_failure_taxonomy(
    *,
    reward: float,
    milestone_ratio: float,
    finished_explicitly: bool,
    had_api_error: bool,
    trace_reliability_score: float | None,
    grounding_flags: list[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> str:
    if reward >= 1.0:
        if trace_reliability_score is None or trace_reliability_score >= threshold:
            return "grounded_pass"
        return "lucky_ungrounded_pass"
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


def _index_trace_audits(
    traces_dir: Path,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[tuple[str, int], TraceAuditResult]:
    audits: dict[tuple[str, int], TraceAuditResult] = {}
    if not traces_dir.is_dir():
        return audits
    for path in sorted(traces_dir.rglob("*")):
        if not path.is_file() or path.suffix not in {".json", ".jsonl"}:
            continue
        res = audit_trace_file(path, threshold=threshold)
        if res.task_id and res.trial is not None:
            audits[(res.task_id, res.trial)] = res
    return audits


def enrich_run_row(
    row: dict[str, Any],
    trace_audit: TraceAuditResult | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Upgrades v1 or v2 run rows into a uniform structured telemetry record."""
    out = dict(row)
    in_tok = int(out.get("input_tokens") or 0)
    out_tok = int(out.get("output_tokens") or 0)
    total_tokens = int(out.get("total_tokens") if out.get("total_tokens") is not None else (in_tok + out_tok))
    turns = int(out.get("turns") or 0)
    reward = float(out.get("reward") or 0.0)
    milestone_ratio = float(out.get("milestone_ratio") or 0.0)
    finished_explicitly = bool(out.get("finished_explicitly", False))
    had_api_error = bool(out.get("error")) or out.get("failure_stage") == "api_or_harness_error"

    rel_score = out.get("trace_reliability_score")
    flags = list(out.get("grounding_flags") or [])
    tool_calls_total = out.get("tool_calls_total")
    tool_error_count = out.get("tool_error_count")

    if trace_audit is not None:
        if rel_score is None:
            rel_score = trace_audit.trace_reliability_score
        if not flags:
            flags = list(trace_audit.flags)
        if tool_calls_total is None:
            tool_calls_total = int(trace_audit.diagnostics.get("exec_turns", 0)) + (1 if finished_explicitly else 0)
        if tool_error_count is None:
            tool_error_count = int(trace_audit.diagnostics.get("failed_exec_turns", 0))

    taxonomy = out.get("failure_taxonomy") or classify_failure_taxonomy(
        reward=reward,
        milestone_ratio=milestone_ratio,
        finished_explicitly=finished_explicitly,
        had_api_error=had_api_error,
        trace_reliability_score=rel_score,
        grounding_flags=flags,
        threshold=threshold,
    )

    out.update(
        {
            "telemetry_schema": "cli-rlvr-telemetry-v2",
            "total_tokens": total_tokens,
            "tokens_per_turn": round(total_tokens / turns, 2) if turns > 0 else 0.0,
            "tool_calls_total": int(tool_calls_total or 0),
            "tool_error_count": int(tool_error_count or 0),
            "trace_reliability_score": rel_score,
            "grounding_flags": flags,
            "failure_taxonomy": taxonomy,
        }
    )
    return out


def aggregate_telemetry(
    rows: list[dict[str, Any]],
    *,
    k: int = 3,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    if not rows:
        return {"total_runs": 0, "k": k, "threshold": threshold}

    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_task[str(r.get("task_slug") or r.get("task_id") or "unknown")].append(r)

    per_task: dict[str, dict[str, Any]] = {}
    p1_vals: list[float] = []
    pk_vals: list[float] = []
    ppk_vals: list[float] = []

    for slug in sorted(by_task):
        grp = by_task[slug]
        n = len(grp)
        c = sum(1 for x in grp if float(x.get("reward", 0.0)) >= 1.0)
        gp = sum(1 for x in grp if x.get("failure_taxonomy") == "grounded_pass")
        p1 = pass_at_k(n, c, 1)
        pk = pass_at_k(n, c, k)
        ppk = pass_pow_k(n, c, k)
        p1_vals.append(p1)
        pk_vals.append(pk)
        ppk_vals.append(ppk)

        tok_sum = sum(int(x.get("total_tokens", 0)) for x in grp)
        rel_vals = [float(x["trace_reliability_score"]) for x in grp if x.get("trace_reliability_score") is not None]
        dur_vals = [float(x.get("duration_sec", 0.0)) for x in grp]
        p50_tool_vals = [float(x["tool_latency_ms_p50"]) for x in grp if x.get("tool_latency_ms_p50") is not None]

        per_task[slug] = {
            "trials": n,
            "passes": c,
            "grounded_passes": gp,
            "pass_at_1": round(p1, 4),
            "pass_at_k": round(pk, 4),
            "pass_pow_k": round(ppk, 4),
            "mean_turns": round(sum(int(x.get("turns", 0)) for x in grp) / n, 2),
            "total_tokens": tok_sum,
            "tokens_per_solve": round(tok_sum / c, 1) if c > 0 else None,
            "mean_duration_sec": round(sum(dur_vals) / n, 2),
            "mean_reliability": round(sum(rel_vals) / len(rel_vals), 4) if rel_vals else None,
            "tool_latency_ms_p50": compute_percentile(p50_tool_vals, 50),
            "tool_calls_total": sum(int(x.get("tool_calls_total", 0)) for x in grp),
            "tool_error_count": sum(int(x.get("tool_error_count", 0)) for x in grp),
        }

    total_runs = len(rows)
    total_passes = sum(1 for r in rows if float(r.get("reward", 0.0)) >= 1.0)
    grounded_passes = sum(1 for r in rows if r.get("failure_taxonomy") == "grounded_pass")
    lucky_passes = sum(1 for r in rows if r.get("failure_taxonomy") == "lucky_ungrounded_pass")
    total_tokens = sum(int(r.get("total_tokens", 0)) for r in rows)
    total_turns = sum(int(r.get("turns", 0)) for r in rows)
    total_tool_calls = sum(int(r.get("tool_calls_total", 0)) for r in rows)
    total_tool_errors = sum(int(r.get("tool_error_count", 0)) for r in rows)

    durations = [float(r.get("duration_sec", 0.0)) for r in rows]
    tool_p50s = [float(r["tool_latency_ms_p50"]) for r in rows if r.get("tool_latency_ms_p50") is not None]
    tool_p95s = [float(r["tool_latency_ms_p95"]) for r in rows if r.get("tool_latency_ms_p95") is not None]
    rel_scores = [float(r["trace_reliability_score"]) for r in rows if r.get("trace_reliability_score") is not None]

    macro_p1 = round(sum(p1_vals) / len(p1_vals), 4)
    macro_pk = round(sum(pk_vals) / len(pk_vals), 4)
    macro_ppk = round(sum(ppk_vals) / len(ppk_vals), 4)
    taxonomy_counts = Counter(str(r.get("failure_taxonomy", "unknown")) for r in rows)

    return {
        "models": sorted({str(r.get("model", "unknown")) for r in rows}),
        "total_tasks": len(per_task),
        "total_runs": total_runs,
        "k": k,
        "threshold": threshold,
        "total_passes": total_passes,
        "grounded_passes": grounded_passes,
        "lucky_ungrounded_passes": lucky_passes,
        "macro_pass_at_1": macro_p1,
        "macro_pass_at_k": macro_pk,
        "macro_pass_pow_k": macro_ppk,
        "reliability_gap": round(macro_pk - macro_ppk, 4),
        "grounded_pass_rate": round(grounded_passes / total_runs, 4),
        "lucky_ungrounded_pass_rate": round(lucky_passes / total_runs, 4),
        "mean_trace_reliability": round(sum(rel_scores) / len(rel_scores), 4) if rel_scores else None,
        "total_tokens": total_tokens,
        "tokens_per_run": round(total_tokens / total_runs, 1),
        "tokens_per_turn": round(total_tokens / total_turns, 1) if total_turns > 0 else 0.0,
        "tokens_per_solve": round(total_tokens / total_passes, 1) if total_passes > 0 else None,
        "pass_per_10k_tokens": round((total_passes / total_tokens) * 10_000, 4) if total_tokens > 0 else 0.0,
        "mean_turns": round(total_turns / total_runs, 2),
        "duration_sec_p50": compute_percentile(durations, 50),
        "duration_sec_p95": compute_percentile(durations, 95),
        "tool_calls_total": total_tool_calls,
        "tool_error_count": total_tool_errors,
        "tool_error_rate": round(total_tool_errors / total_tool_calls, 4) if total_tool_calls > 0 else 0.0,
        "tool_latency_ms_p50": compute_percentile(tool_p50s, 50),
        "tool_latency_ms_p95": compute_percentile(tool_p95s, 95),
        "failure_taxonomy_counts": dict(taxonomy_counts.most_common()),
        "per_task": per_task,
    }


def render_markdown_report(summary: dict[str, Any]) -> str:
    k = summary["k"]
    models_str = ", ".join(f"`{m}`" for m in summary["models"])
    tps = f"{summary['tokens_per_solve']:,.0f}" if summary["tokens_per_solve"] is not None else "N/A"
    mean_rel = f"`{summary['mean_trace_reliability']:.3f}`" if summary["mean_trace_reliability"] is not None else "—"
    tool_lat_str = (
        f"`{summary['tool_latency_ms_p50']:.1f} ms` / `{summary['tool_latency_ms_p95']:.1f} ms`"
        if summary["tool_latency_ms_p50"] is not None and summary["tool_latency_ms_p95"] is not None
        else "— *(v1 trace backfill)*"
    )

    lines = [
        "# Structured Agent Run Telemetry & Reliability Report",
        "",
        f"**Model(s):** {models_str} | **Tasks:** `{summary['total_tasks']}` | **Total Runs:** `{summary['total_runs']}` (`k = {k}`)",
        "",
        "## Headline Reliability, Token & Latency Metrics",
        "",
        "| Metric | Value |",
        "| :--- | :---: |",
        f"| **Macro `pass@1` / `pass@{k}` / `pass^{k}`** | **{summary['macro_pass_at_1']*100:.1f}%** / **{summary['macro_pass_at_k']*100:.1f}%** / **{summary['macro_pass_pow_k']*100:.1f}%** |",
        f"| **Reliability Gap (`pass@{k} - pass^{k}`)** | **{summary['reliability_gap']*100:.1f} pp** |",
        f"| **Grounded Pass Rate (`reliability >= {summary['threshold']:.2f}`)** | **{summary['grounded_pass_rate']*100:.1f}%** (`{summary['grounded_passes']}/{summary['total_runs']}`) |",
        f"| **Lucky / Ungrounded Passes** | `{summary['lucky_ungrounded_passes']}` ({summary['lucky_ungrounded_pass_rate']*100:.1f}%) |",
        f"| **Mean Trace Reliability Score** | {mean_rel} |",
        f"| **Total Tokens (`tokens_per_solve`)** | `{summary['total_tokens']:,}` (`{tps}` tok/solve) |",
        f"| **Token Efficiency (`pass_per_10k_tokens`)** | `{summary['pass_per_10k_tokens']:.4f}` |",
        f"| **Avg Turns / Run (`tokens_per_turn`)** | `{summary['mean_turns']:.2f}` (`{summary['tokens_per_turn']:,.0f}` tok/turn) |",
        f"| **Run Duration (`p50` / `p95`)** | `{summary['duration_sec_p50']:.2f}s` / `{summary['duration_sec_p95']:.2f}s` |",
        f"| **Tool Calls / Error Rate** | `{summary['tool_calls_total']}` calls (`{summary['tool_error_count']}` errs · {summary['tool_error_rate']*100:.1f}%) |",
        f"| **Tool Latency (`p50` / `p95`)** | {tool_lat_str} |",
        "",
        "## Per-Task Efficiency & Trace Reliability",
        "",
        f"| Task | Pass (`c/n`) | Grounded | `pass^{k}` | Mean Reliability | Avg Turns | Tokens / Solve | Tool Errs | Avg Duration |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for slug, st in summary["per_task"].items():
        t_tps = f"{st['tokens_per_solve']:,.0f}" if st["tokens_per_solve"] is not None else "—"
        t_rel = f"`{st['mean_reliability']:.3f}`" if st["mean_reliability"] is not None else "—"
        lines.append(
            f"| `{slug}` | {st['passes']}/{st['trials']} | {st['grounded_passes']}/{st['trials']} | "
            f"{st['pass_pow_k']*100:.0f}% | {t_rel} | {st['mean_turns']:.1f} | {t_tps} | "
            f"{st['tool_error_count']}/{st['tool_calls_total']} | {st['mean_duration_sec']:.1f}s |"
        )

    lines.extend(
        [
            "",
            "## Failure & Outcome Taxonomy",
            "",
            "| Taxonomy Tag | Count | Share |",
            "| :--- | :---: | :---: |",
        ]
    )
    for tag, cnt in summary["failure_taxonomy_counts"].items():
        lines.append(f"| `{tag}` | {cnt} | {(cnt / summary['total_runs']) * 100:.1f}% |")

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate structured JSONL telemetry and Markdown CI report.")
    parser.add_argument("--input", type=Path, default=DEFAULT_RUNS_JSONL)
    parser.add_argument("--traces-dir", type=Path, default=DEFAULT_TRACES_DIR)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--out-jsonl", type=Path, default=None)
    parser.add_argument("--out-md", type=Path, default=None)
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"[ERROR] Input JSONL not found: {args.input}")
        return 1

    raw_rows = [
        json.loads(line)
        for line in args.input.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not raw_rows:
        print(f"[ERROR] No run rows found in {args.input}")
        return 1

    trace_audits = _index_trace_audits(args.traces_dir, threshold=args.threshold)
    enriched_rows = []
    for row in raw_rows:
        slug = str(row.get("task_slug") or row.get("task_id") or "")
        trial = row.get("trial")
        audit = trace_audits.get((slug, trial)) if isinstance(trial, int) else None
        enriched_rows.append(enrich_run_row(row, trace_audit=audit, threshold=args.threshold))

    summary = aggregate_telemetry(enriched_rows, k=args.k, threshold=args.threshold)
    report_md = render_markdown_report(summary)
    print(report_md)

    if args.out_jsonl:
        args.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
        args.out_jsonl.write_text(
            "\n".join(json.dumps(r) for r in enriched_rows) + "\n",
            encoding="utf-8",
        )
        print(f"[PASS] Wrote structured telemetry JSONL -> {args.out_jsonl}")

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(report_md, encoding="utf-8")
        print(f"[PASS] Wrote telemetry Markdown report -> {args.out_md}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
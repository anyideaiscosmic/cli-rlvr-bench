#!/usr/bin/env python3
"""Generates assets/reliability_gap.png from results/summary.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
SUMMARY_PATH = ROOT_DIR / "results" / "summary.json"
OUT_PATH = ROOT_DIR / "assets" / "reliability_gap.png"


def main() -> None:
    data = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    model = next(iter(data.keys()))
    stats = data[model]
    k = stats["k"]
    tasks = stats["tasks"]

    slugs = list(tasks.keys())
    p1 = [tasks[s]["pass_at_1"] * 100 for s in slugs]
    pk = [tasks[s]["pass_at_k"] * 100 for s in slugs]
    powk = [tasks[s]["pass_pow_k"] * 100 for s in slugs]
    ms = [tasks[s]["mean_milestone_ratio"] * 100 for s in slugs]

    plt.style.use("seaborn-v0_8-whitegrid")
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [2.2, 1.0]}
    )

    x = np.arange(len(slugs))
    w = 0.2
    ax1.bar(x - 1.5 * w, p1, width=w, label="pass@1", color="#3b82f6")
    ax1.bar(x - 0.5 * w, pk, width=w, label=f"pass@{k}", color="#10b981")
    ax1.bar(x + 0.5 * w, powk, width=w, label=f"pass^{k}", color="#f59e0b")
    ax1.bar(x + 1.5 * w, ms, width=w, label="Milestone Ratio", color="#6366f1", alpha=0.85)

    ax1.set_xticks(x)
    ax1.set_xticklabels(slugs, rotation=22, ha="right", fontsize=9)
    ax1.set_ylim(0, 115)
    ax1.set_ylabel("Score (%)")
    ax1.set_title(f"Per-Task Agent Performance — {model} (n = {k} trials/task)", fontweight="bold")
    ax1.legend(loc="upper right", ncol=2, frameon=True, fontsize=8.5)

    macro_labels = ["pass@1", f"pass@{k}", f"pass^{k}", "Milestone"]
    macro_vals = [
        stats["macro_pass_at_1"] * 100,
        stats["macro_pass_at_k"] * 100,
        stats["macro_pass_pow_k"] * 100,
        stats["mean_milestone_ratio"] * 100,
    ]
    macro_colors = ["#3b82f6", "#10b981", "#f59e0b", "#6366f1"]
    bars = ax2.bar(macro_labels, macro_vals, color=macro_colors, width=0.58)
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("Macro Average (%)")
    ax2.set_title(
        f"Macro Reliability Gap: {stats['macro_reliability_gap'] * 100:.1f} pts",
        fontweight="bold",
    )
    for bar, val in zip(bars, macro_vals):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 2.5,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )

    fig.tight_layout()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, dpi=180)
    print(f"[PASS] Saved reliability chart to {OUT_PATH}")


if __name__ == "__main__":
    main()  
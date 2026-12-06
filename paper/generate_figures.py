#!/usr/bin/env python3
"""Generate publication-quality English vector PDF & PNG figures for paper/main.tex."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from enterprise2sql.metrics import (
    TEST_OOD_CLASSES,
    compare_systems,
    reconstruct_per_task_from_legacy_eval,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
FIG_DIR = REPO_ROOT / "paper/figures"


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.edgecolor": "#334155",
            "axes.linewidth": 0.9,
            "axes.grid": True,
            "grid.linestyle": "--",
            "grid.alpha": 0.4,
            "grid.color": "#CBD5E1",
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
        }
    )


def plot_main_ood_4way(comp: dict, out_dir: Path) -> None:
    systems = comp["systems"]
    order = [
        ("1_pure_nl2sql", "1. Pure NL2SQL\n(DB Only)"),
        ("2_naive_search", "2. Naive LLM\n+ Top-5 Search"),
        ("3_static_dev_graph", "3. Static Dev-Only\nContext Graph"),
        ("4_adaptive_v31", "4. Adaptive Graph\n+ Live Search"),
    ]

    labels = [lbl for _, lbl in order]
    dev_means, dev_lo, dev_hi = [], [], []
    tst_means, tst_lo, tst_hi = [], [], []

    for key, _ in order:
        d = systems[key]["by_split"]["dev"]
        t = systems[key]["by_split"]["test"]
        dm = d["accuracy_pct"]
        tm = t["accuracy_pct"]
        dev_means.append(dm)
        dev_lo.append(max(0.0, dm - d["ci_95"][0]))
        dev_hi.append(max(0.0, d["ci_95"][1] - dm))
        tst_means.append(tm)
        tst_lo.append(max(0.0, tm - t["ci_95"][0]))
        tst_hi.append(max(0.0, t["ci_95"][1] - tm))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.7), gridspec_kw={"width_ratios": [1.45, 1.0]})

    x = np.arange(len(labels))
    w = 0.35
    b_dev = ax1.bar(
        x - w / 2,
        dev_means,
        width=w,
        yerr=[dev_lo, dev_hi],
        capsize=4,
        label="Public Dev (Known Domain, n=18)",
        color="#2563EB",
        edgecolor="#0F172A",
        linewidth=0.7,
        error_kw={"ecolor": "#1E293B", "lw": 1.1},
    )
    b_tst = ax1.bar(
        x + w / 2,
        tst_means,
        width=w,
        yerr=[tst_lo, tst_hi],
        capsize=4,
        label="Private OOD Test (Strict Axiom-2, n=12)",
        color="#059669",
        edgecolor="#0F172A",
        linewidth=0.7,
        error_kw={"ecolor": "#1E293B", "lw": 1.1},
    )

    ax1.set_ylim(0, 122)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9.2, fontweight="bold")
    ax1.set_ylabel("Accuracy (%) with 95% Bootstrap CI", fontweight="bold")
    ax1.set_title("(a) Dev vs. Unseen Strict Axiom-2 OOD Test", fontweight="bold", pad=22)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True, fontsize=8.5)

    for grp, hi_arr in ((b_dev, dev_hi), (b_tst, tst_hi)):
        for bar, hi in zip(grp, hi_arr):
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                min(115, h + hi + 2.5),
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                fontsize=8.6,
                fontweight="bold",
                color="#0F172A",
            )

    # Panel (b): Novel OOD 3-class breakdown for Adaptive v3.1 vs Naive Search
    ood_labels = [
        "M&A Divestiture\n(ASC 205-20)\n[n=4]",
        "Retroactive FX\nHedge Collar\n[n=4]",
        "DevRel Hackathon\nPartner Cohort\n[n=2]",
    ]
    ad_ood = [systems["4_adaptive_v31"]["by_ood_class"][c]["accuracy_pct"] for c in TEST_OOD_CLASSES]
    st_ood = [systems["3_static_dev_graph"]["by_ood_class"][c]["accuracy_pct"] for c in TEST_OOD_CLASSES]
    y = np.arange(len(ood_labels))
    bh = 0.34
    ax2.barh(y - bh / 2, ad_ood, height=bh, label="Adaptive Graph + Search", color="#059669", edgecolor="#0F172A", linewidth=0.7)
    ax2.barh(y + bh / 2, st_ood, height=bh, label="Static Dev-Only Graph", color="#94A3B8", edgecolor="#0F172A", linewidth=0.7)
    ax2.set_xlim(0, 122)
    ax2.set_yticks(y)
    ax2.set_yticklabels(ood_labels, fontsize=8.8, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlabel("OOD Test Accuracy (%)", fontweight="bold")
    ax2.set_title("(b) Novel Private Test OOD Classes", fontweight="bold", pad=22)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True, fontsize=8.2)

    for idx, (a_val, s_val) in enumerate(zip(ad_ood, st_ood)):
        ax2.text(a_val + 2.2, idx - bh / 2, f"{a_val:.0f}%", va="center", fontsize=8.8, fontweight="bold", color="#047857")
        ax2.text(s_val + 2.2, idx + bh / 2, f"{s_val:.0f}%", va="center", fontsize=8.8, color="#475569")

    plt.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(out_dir / f"fig_main_ood_4way.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_ablation_3way(out_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    cats = [
        "1. Unknown Side-Letter",
        "2. Unsynced Reorg",
        "3. False Recency Chain",
        "4. Hidden Exec Conflict",
        "5. Silent Infra Drift",
        "6. Compound Chaos",
    ]
    pure = [0.0, 0.0, 0.0, 60.0, 0.0, 0.0]
    naive = [0.0, 0.0, 0.0, 100.0, 40.0, 40.0]
    graph = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0]

    y = np.arange(len(cats))
    h = 0.26
    ax.barh(y - h, graph, height=h, label="Full Context Graph Upper Bound (100% SQL)", color="#059669", edgecolor="#0F172A", linewidth=0.6)
    ax.barh(y, naive, height=h, label="Naive LLM + Top-5 Search (16% SQL)", color="#D97706", edgecolor="#0F172A", linewidth=0.6)
    ax.barh(y + h, pure, height=h, label="Pure NL2SQL (0% SQL)", color="#94A3B8", edgecolor="#0F172A", linewidth=0.6)

    ax.set_xlim(0, 118)
    ax.set_yticks(y)
    ax.set_yticklabels(cats, fontsize=9.0, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlabel("Category Accuracy (%)", fontweight="bold")
    ax.set_title("Per-Category Ablation: Same Frontier LLM Across Context Architectures", fontweight="bold", pad=22)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True, fontsize=8.0)

    for idx in range(len(cats)):
        ax.text(graph[idx] + 1.8, idx - h, f"{graph[idx]:.0f}%", va="center", fontsize=8.2, fontweight="bold", color="#047857")
        ax.text(naive[idx] + 1.8, idx, f"{naive[idx]:.0f}%", va="center", fontsize=8.2, fontweight="bold", color="#B45309")
        ax.text(pure[idx] + 1.8, idx + h, f"{pure[idx]:.0f}%", va="center", fontsize=8.2, color="#475569")

    plt.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(out_dir / f"fig_ablation_3way.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    _setup_style()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    eval_4way = json.loads((DATA_DIR / "eval_v2_1_4way.json").read_text(encoding="utf-8"))
    eval_v31 = json.loads((DATA_DIR / "eval_v3_1_adaptive_axiom2.json").read_text(encoding="utf-8"))

    comp = compare_systems(
        {
            "1_pure_nl2sql": reconstruct_per_task_from_legacy_eval(eval_4way["1_gemini_pure_nl2sql"]),
            "2_naive_search": reconstruct_per_task_from_legacy_eval(eval_4way["2_gemini_naive_search"]),
            "3_static_dev_graph": reconstruct_per_task_from_legacy_eval(eval_4way["3_static_dev_graph_only"]),
            "4_adaptive_v31": reconstruct_per_task_from_legacy_eval(eval_v31),
        },
        n_resamples=10_000,
        seed=42,
    )
    plot_main_ood_4way(comp, FIG_DIR)
    plot_ablation_3way(FIG_DIR)
    print(f"Generated English paper figures in {FIG_DIR}")


if __name__ == "__main__":
    main()

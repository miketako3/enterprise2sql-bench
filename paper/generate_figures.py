#!/usr/bin/env python3
"""Generate deterministic, publication-quality vector PDF & PNG figures from frozen v4.1 evaluation JSONs.

Zero hardcoded numbers: every point estimate, Wilson 95% CI, Delta_OOD badge, and cluster
accuracy cell is loaded directly from `data/eval_v4/summary_*.json`.
PDF metadata CreationDate is stripped (`metadata={"CreationDate": None}`) for bit-for-bit determinism.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = REPO_ROOT / "data/eval_v4"
DEFAULT_FIG_DIR = REPO_ROOT / "paper/figures"
ASSETS_DIR = REPO_ROOT / "assets"

ARCH_ORDER = [
    ("pure_nl2sql", "Pure Schema\nNL2SQL"),
    ("static_dev_graph", "Static Dev\nGraph"),
    ("bm25_rag", "Naive BM25\nRAG"),
    ("hybrid_rag", "Multi-Query\nHybrid RAG"),
    ("react_agent", "ReAct\nAgent"),
    ("adaptive_graph", "Adaptive\nContext Graph"),
]

CLUSTER_META = [
    ("ood_c01_ma_divestiture_q2", "C01: M&A Divestiture [Ax.2]"),
    ("ood_c02_treasury_fx_collar_sep", "C02: Treasury FX Collar [Ax.2]"),
    ("ood_c03_devrel_partner_promo", "C03: DevRel Promo Cohort [Ax.2]"),
    ("ood_c04_tokyo_gateway_replay", "C04: Tokyo GW Replay [Ax.2]"),
    ("ood_c05_apac_vat_rebate_q1", "C05: SG GST Gross-Up [Ax.2]"),
    ("ood_c06_loadtest_tenant_purge", "C06: Load-Test Purge [Ax.2]"),
    ("ood_c07_q2_false_recency_rev", "C07: Q2 Revenue Recency [Ax.3]"),
    ("ood_c08_q1_false_recency_churn", "C08: Q1 Churn Recency [Ax.3]"),
    ("ood_c09_offledger_adj_q2_recency", "C09: Q2 Off-Ledger Adj. [Ax.3]"),
    ("ood_c10_resolved_codename_api", "C10: Resolved Codename [Ctrl]"),
    ("ood_c11_conflict_active_mrr", "C11: Active MRR Dispute [Ax.4]"),
    ("ood_c12_conflict_api_tokens", "C12: Compute Token Dispute [Ax.4]"),
]


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "axes.edgecolor": "#334155",
            "axes.linewidth": 0.9,
            "axes.grid": True,
            "grid.linestyle": "--",
            "grid.alpha": 0.35,
            "grid.color": "#CBD5E1",
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
        }
    )


def _save_deterministic(fig: plt.Figure, out_dir: Path, stem: str) -> Path:
    pdf_path = out_dir / f"{stem}.pdf"
    png_path = out_dir / f"{stem}.png"
    fig.savefig(pdf_path, dpi=240, bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(png_path, dpi=240, bbox_inches="tight", metadata={"Creation Time": None})
    return png_path


def plot_main_dev_vs_ood_and_scaling(
    comp_flash_120: dict,
    comp_tier24: dict,
    out_dir: Path,
) -> Path:
    """Two-panel hero figure: (a) 6-arch Dev vs OOD on Flash; (b) 3-tier scaling interaction with Wilson CIs."""
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.8, 5.3), gridspec_kw={"width_ratios": [1.52, 1.0]}
    )

    # Panel (a): Dev-60 vs OOD-60 across all 6 Gemini Flash architectures
    labels = [lbl for _, lbl in ARCH_ORDER]
    dev_m, dev_lo, dev_hi = [], [], []
    ood_m, ood_lo, ood_hi = [], [], []
    gaps = []

    for arch, _ in ARCH_ORDER:
        sys_m = comp_flash_120["systems"][f"flash_{arch}"]
        d = sys_m["dev_acc"]
        o = sys_m["ood_acc"]
        dm, om = d["accuracy_pct"], o["accuracy_pct"]
        dev_m.append(dm)
        dev_lo.append(max(0.0, dm - d["ci_95"][0]))
        dev_hi.append(max(0.0, d["ci_95"][1] - dm))
        ood_m.append(om)
        ood_lo.append(max(0.0, om - o["ci_95"][0]))
        ood_hi.append(max(0.0, o["ci_95"][1] - om))
        gaps.append(sys_m["ood_generalization_gap"]["delta_ood_pp"])

    x = np.arange(len(labels))
    w = 0.36
    b_dev = ax1.bar(
        x - w / 2, dev_m, width=w, yerr=[dev_lo, dev_hi], capsize=3.5,
        label="In-Distribution Dev (N=60, 12 clusters)",
        color="#2563EB", edgecolor="#0F172A", linewidth=0.7,
        error_kw={"ecolor": "#1E293B", "lw": 1.0},
    )
    b_ood = ax1.bar(
        x + w / 2, ood_m, width=w, yerr=[ood_lo, ood_hi], capsize=3.5,
        label="Policy-Disjoint Public OOD (N=60, 12 unseen clusters)",
        color="#059669", edgecolor="#0F172A", linewidth=0.7,
        error_kw={"ecolor": "#1E293B", "lw": 1.0},
    )

    ax1.set_ylim(0, 118)
    ax1.set_yticks([0, 20, 40, 60, 80, 100])
    ax1.spines["left"].set_bounds(0, 100)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.6, fontweight="bold")
    ax1.set_ylabel("Overall Accuracy (%) with 95% Wilson CI", fontweight="bold")
    ax1.set_title("(a) Dev vs. Unseen OOD Generalization (Gemini Flash)", fontweight="bold", pad=28)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.005), ncol=2, frameon=True, fontsize=8.2)

    for bar, hi in zip(b_dev, dev_hi):
        h = bar.get_height()
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            min(111.0, h + hi + 1.8),
            f"{h:.1f}%",
            ha="center", va="bottom", fontsize=7.9, fontweight="bold", color="#1D4ED8",
        )
    for bar, hi in zip(b_ood, ood_hi):
        h = bar.get_height()
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            min(111.0, h + hi + 1.8),
            f"{h:.1f}%",
            ha="center", va="bottom", fontsize=7.9, fontweight="bold", color="#047857",
        )

    # Highlight Static Dev Graph OOD collapse cleanly in open upper-middle whitespace
    static_idx = 1
    ax1.annotate(
        f"OOD Collapse\nΔ = {gaps[static_idx]:+.1f} pp",
        xy=(static_idx + w / 2 + 0.02, ood_m[static_idx] + ood_hi[static_idx] + 9.0),
        xytext=(static_idx + 1.25, 92.0),
        ha="center", fontsize=8.1, fontweight="bold", color="#B91C1C",
        bbox={"boxstyle": "round,pad=0.30", "fc": "#FEF2F2", "ec": "#DC2626", "lw": 0.9},
        arrowprops={"arrowstyle": "->", "color": "#DC2626", "lw": 1.15, "connectionstyle": "arc3,rad=0.18"},
    )

    # Panel (b): 3-Tier Model Scaling × Context Architecture Interaction on Axiom-2 (Matched OOD-24)
    # Include 95% Wilson CIs and small x-jitter so markers at 0% are never occluded!
    tiers = [("flashlite", "Gemini\nFlash-Lite"), ("flash", "Gemini\nFlash"), ("pro", "Gemini\nPro")]
    tx = np.arange(len(tiers), dtype=float)
    series = [
        ("adaptive_graph", "Adaptive Context Graph", "#059669", "o", "-", -0.04),
        ("react_agent", "ReAct Multi-Hop Agent", "#2563EB", "s", "-", +0.04),
        ("bm25_rag", "Naive BM25 RAG", "#D97706", "^", "--", -0.07),
        ("static_dev_graph", "Static Dev Context Graph", "#64748B", "D", ":", +0.07),
    ]
    sys24 = comp_tier24["systems"]
    for arch, lbl, col, mk, ls, dx in series:
        ys, ylo, yhi = [], [], []
        for t, _ in tiers:
            rec = sys24[f"{t}_{arch}"]["by_axiom"]["axiom_2"]
            v = rec["accuracy_pct"]
            ys.append(v)
            ylo.append(max(0.0, v - rec["ci_95"][0]))
            yhi.append(max(0.0, rec["ci_95"][1] - v))
        if arch in ("adaptive_graph", "react_agent"):
            ax2.errorbar(
                tx + dx, ys, yerr=[ylo, yhi],
                marker=mk, linestyle=ls, linewidth=2.1, markersize=7.0,
                capsize=3.2, elinewidth=1.0, color=col, label=lbl, zorder=4,
            )
            for i, yval in enumerate(ys):
                if arch == "adaptive_graph":
                    y_txt = min(107.0, yval + yhi[i] + 3.8)
                    x_txt = tx[i] + dx - (0.04 if i == 2 else 0.0)
                else:
                    y_txt = max(-9.0, yval - ylo[i] - 5.2) if yval > 5 else -8.0
                    x_txt = tx[i] + dx + (0.04 if i == 2 else 0.0)
                ax2.text(
                    x_txt, y_txt, f"{yval:.0f}%",
                    ha="center", va="center", fontsize=8.1, fontweight="bold", color=col,
                )
        else:
            ax2.plot(
                tx + dx, ys, marker=mk, linestyle=ls, linewidth=1.8, markersize=6.4,
                color=col, label=lbl, alpha=0.92, zorder=3,
            )

    ax2.set_ylim(-14, 114)
    ax2.set_yticks([0, 20, 40, 60, 80, 100])
    ax2.spines["left"].set_bounds(0, 100)
    ax2.set_xlim(-0.32, 2.34)
    ax2.set_xticks(tx)
    ax2.set_xticklabels([t[1] for t in tiers], fontsize=8.8, fontweight="bold")
    ax2.set_ylabel("Axiom-2 Accuracy (%) with 95% Wilson CI", fontweight="bold")
    ax2.set_title("(b) Architecture × Model Scaling (Matched OOD-24)", fontweight="bold", pad=28)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", frameon=True, framealpha=0.96, fontsize=7.8)

    plt.tight_layout(w_pad=2.2)
    out_png = _save_deterministic(fig, out_dir, "fig_main_dev_vs_ood_6way")
    plt.close(fig)
    return out_png


def plot_ood_cluster_heatmap(
    comp_flash_ood: dict,
    comp_lite_ood: dict,
    comp_tier24: dict,
    out_dir: Path,
) -> Path:
    """Two-panel cluster heatmap with strictly matched denominators:
    Panel (a): Public OOD-60 (n=5/cluster) across architectures;
    Panel (b): Matched Public OOD-24 (n=2/cluster) across 3 model tiers.
    """
    cols_60 = [
        ("Pure\nNL2SQL\n(Flash)", comp_flash_ood["systems"]["flash_pure_nl2sql"]["by_policy_cluster"]),
        ("Static Dev\nGraph\n(Flash)", comp_flash_ood["systems"]["flash_static_dev_graph"]["by_policy_cluster"]),
        ("BM25\nRAG\n(Flash)", comp_flash_ood["systems"]["flash_bm25_rag"]["by_policy_cluster"]),
        ("Hybrid\nRAG\n(Flash)", comp_flash_ood["systems"]["flash_hybrid_rag"]["by_policy_cluster"]),
        ("ReAct\nAgent\n(Flash)", comp_flash_ood["systems"]["flash_react_agent"]["by_policy_cluster"]),
        ("Adaptive\nGraph\n(Lite)", comp_lite_ood["systems"]["flashlite_adaptive_graph"]["by_policy_cluster"]),
        ("Adaptive\nGraph\n(Flash)", comp_flash_ood["systems"]["flash_adaptive_graph"]["by_policy_cluster"]),
    ]
    cols_24 = [
        ("ReAct\n(Lite)", comp_tier24["systems"]["flashlite_react_agent"]["by_policy_cluster"]),
        ("ReAct\n(Flash)", comp_tier24["systems"]["flash_react_agent"]["by_policy_cluster"]),
        ("ReAct\n(Pro)", comp_tier24["systems"]["pro_react_agent"]["by_policy_cluster"]),
        ("Adaptive\n(Lite)", comp_tier24["systems"]["flashlite_adaptive_graph"]["by_policy_cluster"]),
        ("Adaptive\n(Flash)", comp_tier24["systems"]["flash_adaptive_graph"]["by_policy_cluster"]),
        ("Adaptive\n(Pro)", comp_tier24["systems"]["pro_adaptive_graph"]["by_policy_cluster"]),
    ]

    def _build_mat(cols):
        m = np.zeros((len(CLUSTER_META), len(cols)), dtype=float)
        for r_idx, (cid, _) in enumerate(CLUSTER_META):
            for c_idx, (_, cmap) in enumerate(cols):
                m[r_idx, c_idx] = cmap[cid]["accuracy_pct"]
        return m

    mat_60 = _build_mat(cols_60)
    mat_24 = _build_mat(cols_24)

    fig, (ax_l, ax_r) = plt.subplots(
        1, 2, figsize=(13.6, 6.4), sharey=True, gridspec_kw={"width_ratios": [1.18, 1.0]}
    )

    for ax, mat, cols, title, vsep in [
        (ax_l, mat_60, cols_60, "(a) Public OOD-60 (n=5/cluster, N=60)", 4.5),
        (ax_r, mat_24, cols_24, "(b) Matched Public OOD-24 (n=2/cluster, N=24)", 2.5),
    ]:
        im = ax.imshow(mat, cmap="YlGn", vmin=0, vmax=100, aspect="auto")
        ax.set_xticks(np.arange(len(cols)))
        ax.set_xticklabels([c[0] for c in cols], fontsize=8.3, fontweight="bold")
        ax.xaxis.tick_top()
        for sep in (5.5, 8.5, 9.5):
            ax.axhline(sep, color="#0F172A", linewidth=1.6)
        ax.axvline(vsep, color="#334155", linewidth=1.3, linestyle="--")
        for r in range(mat.shape[0]):
            for c in range(mat.shape[1]):
                val = mat[r, c]
                txt_color = "#FFFFFF" if val >= 65 else "#0F172A"
                ax.text(
                    c, r, f"{val:.0f}%",
                    ha="center", va="center", fontsize=8.5, fontweight="bold", color=txt_color,
                )
        ax.set_title(title, fontweight="bold", y=1.135, fontsize=10.2)
        ax.grid(False)

    ax_l.set_yticks(np.arange(len(CLUSTER_META)))
    ax_l.set_yticklabels([lbl for _, lbl in CLUSTER_META], fontsize=8.8, fontweight="bold")

    cbar = fig.colorbar(im, ax=[ax_l, ax_r], fraction=0.020, pad=0.02)
    cbar.set_label("Cluster Accuracy (%)", fontweight="bold")

    out_png = _save_deterministic(fig, out_dir, "fig_ood_cluster_heatmap")
    plt.close(fig)
    return out_png


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Enterprise2SQL-Bench v4.1 publication figures.")
    parser.add_argument("--output-dir", default=str(DEFAULT_FIG_DIR), help="Directory for generated PDF/PNG figures")
    parser.add_argument("--mirror-assets", action="store_true", help="Copy PNG figures into repository assets/")
    args = parser.parse_args(argv)

    _setup_style()
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    comp_flash_120 = json.loads((EVAL_DIR / "summary_flash_dev_vs_ood120.json").read_text(encoding="utf-8"))
    comp_flash_ood = json.loads((EVAL_DIR / "summary_flash_ood60.json").read_text(encoding="utf-8"))
    comp_lite_ood = json.loads((EVAL_DIR / "summary_flashlite_ood60.json").read_text(encoding="utf-8"))
    comp_tier24 = json.loads((EVAL_DIR / "summary_cross_tier_ood24.json").read_text(encoding="utf-8"))

    p1 = plot_main_dev_vs_ood_and_scaling(comp_flash_120, comp_tier24, out_dir)
    p2 = plot_ood_cluster_heatmap(comp_flash_ood, comp_lite_ood, comp_tier24, out_dir)

    if args.mirror_assets or out_dir.resolve() == DEFAULT_FIG_DIR.resolve():
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p1, ASSETS_DIR / p1.name)
        shutil.copy2(p2, ASSETS_DIR / p2.name)

    print(f"Generated v4.1 publication figures -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

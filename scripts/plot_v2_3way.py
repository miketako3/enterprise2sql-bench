#!/usr/bin/env python3
"""Generate publication-quality v2.0 3-Way Architectural Comparison Chart."""
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from pathlib import Path

parser = argparse.ArgumentParser(description="Generate 3-way architectural comparison chart.")
parser.add_argument("--output-dir", default=str(Path(__file__).resolve().parents[1] / "assets"))
_args, _ = parser.parse_known_args()

for fname in ["Noto Sans CJK JP", "Noto Sans JP", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "IPAGothic", "DejaVu Sans"]:
    if any(fname in f.name for f in fm.fontManager.ttflist):
        plt.rcParams["font.family"] = fname
        break
plt.rcParams["axes.unicode_minus"] = False

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 6.2), gridspec_kw={"width_ratios": [1.05, 1.3]})
fig.patch.set_facecolor("#FFFFFF")

# --- Panel 1: 3-Way Architectural Comparison (Same Frontier LLM: Gemini) ---
labels = [
    "Gemini Pure\nNL2SQL\n(DBのみ)",
    "Naive Gemini\n+ Search Tool\n(都度Top-5検索)",
    "Gemini +\nContext Graph\n(組織コンテキスト層)",
]
all30 = [10.0, 30.0, 100.0]
sql25 = [0.0, 16.0, 100.0]

x = np.arange(len(labels))
w = 0.34
b_sql = ax1.bar(x - w/2, sql25, width=w, label="SQL実行タスク (25問)", color="#3B82F6", edgecolor="#1E293B", linewidth=0.8)
b_all = ax1.bar(x + w/2, all30, width=w, label="全タスク (Clarify含 30問)", color="#10B981", edgecolor="#1E293B", linewidth=0.8)

ax1.set_ylim(0, 120)
ax1.set_xticks(x)
ax1.set_xticklabels(labels, fontsize=9.8, fontweight="bold", color="#1E293B")
ax1.set_ylabel("正答率 / Execution Accuracy (%)", fontsize=10.5, fontweight="bold", color="#1E293B")
ax1.set_title("同一LLM（Gemini）の3アーキテクチャ比較", fontsize=12, fontweight="bold", color="#0F172A", pad=28)
ax1.grid(axis="y", linestyle="--", alpha=0.45, color="#CBD5E1")
ax1.set_axisbelow(True)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True,
           facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9.2)

for grp in (b_sql, b_all):
    for bar in grp:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom",
                 fontsize=9.8, fontweight="bold", color="#0F172A")

ax1.annotate(
    "+84.0pt (SQL)\n単純検索の壁を突破",
    xy=(2 - w/2, 100), xytext=(1.02, 76),
    ha="center", fontsize=9.3, fontweight="bold", color="#047857",
    bbox=dict(boxstyle="round,pad=0.38", facecolor="#ECFDF5", edgecolor="#10B981", lw=1.2),
    arrowprops=dict(arrowstyle="->", color="#047857", lw=1.5),
)

# --- Panel 2: 6-Category Breakdown (Pure vs Naive Search vs Context Graph) ---
cats = [
    "1. 未知の個別免除\n(Unknown Side-Letter)",
    "2. 未同期テリトリー再編\n(Unsynced Reorg)",
    "3. 偽最新性＋多段差分\n(False Recency Chain)",
    "4. 隠れ部門対立\n(Hidden Conflict)",
    "5. 暗黙インフラ事故\n(Silent Infra Drift)",
    "6. 複合Unknowns\n(Compound)",
]
pure_c = [0.0, 0.0, 0.0, 60.0, 0.0, 0.0]
naive_c = [0.0, 0.0, 0.0, 100.0, 40.0, 40.0]
graph_c = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0]

y = np.arange(len(cats))
h = 0.26
ax2.barh(y - h, graph_c, height=h, label="Context Graph (計100%)", color="#10B981", edgecolor="#1E293B", linewidth=0.6)
ax2.barh(y, naive_c, height=h, label="Naive Search (SQL 16% / 計30%)", color="#F59E0B", edgecolor="#1E293B", linewidth=0.6)
ax2.barh(y + h, pure_c, height=h, label="Pure NL2SQL (SQL 0% / 計10%)", color="#94A3B8", edgecolor="#1E293B", linewidth=0.6)

ax2.set_xlim(0, 118)
ax2.set_yticks(y)
ax2.set_yticklabels(cats, fontsize=9.2, color="#1E293B")
ax2.invert_yaxis()
ax2.set_xlabel("カテゴリ別正答率 (%)", fontsize=10.5, fontweight="bold", color="#1E293B")
ax2.set_title("カテゴリ別比較（50,043文書・匿名ID・盲検30問）", fontsize=12, fontweight="bold", color="#0F172A", pad=28)
ax2.grid(axis="x", linestyle="--", alpha=0.45, color="#CBD5E1")
ax2.set_axisbelow(True)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.legend(loc="lower center", bbox_to_anchor=(0.48, 1.01), ncol=3, frameon=True,
           facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.4)

for idx in range(len(cats)):
    ax2.text(graph_c[idx] + 1.8, y[idx] - h, f"{graph_c[idx]:.0f}%", va="center", fontsize=8.6, fontweight="bold", color="#047857")
    ax2.text(naive_c[idx] + 1.8, y[idx], f"{naive_c[idx]:.0f}%", va="center", fontsize=8.6, fontweight="bold", color="#B45309")
    ax2.text(pure_c[idx] + 1.8, y[idx] + h, f"{pure_c[idx]:.0f}%", va="center", fontsize=8.6, color="#475569")

fig.suptitle(
    "Enterprise2SQL-Bench v2.0 (Unknown-Unknowns Edition): なぜ「LLM＋単純検索」では破綻し、組織コンテキスト層が必要か",
    fontsize=13.2, fontweight="bold", color="#0F172A", y=0.99
)
plt.tight_layout(rect=[0, 0, 1, 0.93])

out_dir = Path(_args.output_dir)
out_dir.mkdir(parents=True, exist_ok=True)
out_path = out_dir / "e2s_v2_3way_comparison.png"
fig.savefig(out_path, dpi=180, bbox_inches="tight")
plt.close(fig)
print(f"Generated {out_path}")

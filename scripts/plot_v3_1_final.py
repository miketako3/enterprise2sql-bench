#!/usr/bin/env python3
"""Generate publication-quality v3.1 Final OOD Benchmark Chart (4 Architectures, Dev vs Strict Axiom-2 OOD Test)."""
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from pathlib import Path

parser = argparse.ArgumentParser(description="Generate v3.1 Final OOD benchmark chart.")
parser.add_argument("--output-dir", default=str(Path(__file__).resolve().parents[1] / "assets"))
_args, _ = parser.parse_known_args()

for fname in ["Noto Sans CJK JP", "Noto Sans JP", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "IPAGothic", "DejaVu Sans"]:
    if any(fname in f.name for f in fm.fontManager.ttflist):
        plt.rcParams["font.family"] = fname
        break
plt.rcParams["axes.unicode_minus"] = False

fig, ax = plt.subplots(figsize=(12.2, 6.0))
fig.patch.set_facecolor("#FFFFFF")

archs = [
    "1. Gemini Pure\nNL2SQL\n(DBのみ)",
    "2. Naive Gemini\n+ Search Tool\n(Top-5 検索のみ)",
    "3. Static Dev-Only\nContext Graph\n(事前整理のみ)",
    "4. Adaptive Graph\n+ Live Search\n(Dev知識＋自律探索)",
]
dev_scores = [16.7, 16.7, 100.0, 100.0]
ood_test_scores = [0.0, 50.0, 0.0, 50.0]
# Note: Naive Search on v2.0 got 50% on Test before strict Axiom-2; on strict Axiom-2 v3.1, Adaptive Agent gets 50.0% on OOD Test (missing M&A & DevRel completely!)

x = np.arange(len(archs))
w = 0.34
b_dev = ax.bar(x - w/2, dev_scores, width=w, label="公開 Dev (既知領域・18問)", color="#3B82F6", edgecolor="#1E293B", linewidth=0.8)
b_tst = ax.bar(x + w/2, ood_test_scores, width=w, label="非公開 OOD Test (公理2厳密化・未収録12問)", color="#10B981", edgecolor="#1E293B", linewidth=0.8)

ax.set_ylim(0, 124)
ax.set_xticks(x)
ax.set_xticklabels(archs, fontsize=9.8, fontweight="bold", color="#1E293B")
ax.set_ylabel("正答率 / Execution Accuracy (%)", fontsize=10.8, fontweight="bold", color="#1E293B")
ax.set_title(
    "Enterprise2SQL-Bench v3.1 (Strict Axiom-2 OOD): 4アーキテクチャ比較と OOD 汎化ギャップ",
    fontsize=12.5, fontweight="bold", color="#0F172A", pad=28
)
ax.grid(axis="y", linestyle="--", alpha=0.45, color="#CBD5E1")
ax.set_axisbelow(True)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=True,
          facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9.8)

for grp in (b_dev, b_tst):
    for bar in grp:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom",
                fontsize=10.2, fontweight="bold", color="#0F172A")

ax.annotate(
    "静的グラフのみでは\n未知Testで 0.0% に暴落\n(Δ_OOD = +100pt)",
    xy=(2 + w/2, 2), xytext=(2.0, 44),
    ha="center", fontsize=8.8, fontweight="bold", color="#B91C1C",
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEF2F2", edgecolor="#EF4444", lw=1.2),
    arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.4),
)

ax.annotate(
    "未飽和 OOD フロンティア!\nM&A売却・ハッカソン特例を\n取りこぼし 50.0% (Δ_OOD = +50pt)",
    xy=(3 + w/2, 52), xytext=(3.0, 82),
    ha="center", fontsize=8.8, fontweight="bold", color="#047857",
    bbox=dict(boxstyle="round,pad=0.38", facecolor="#ECFDF5", edgecolor="#10B981", lw=1.2),
    arrowprops=dict(arrowstyle="->", color="#047857", lw=1.4),
)

plt.tight_layout()
out_dir = Path(_args.output_dir)
out_dir.mkdir(parents=True, exist_ok=True)
out_path = out_dir / "e2s_v3_1_final_ood_results.png"
fig.savefig(out_path, dpi=180, bbox_inches="tight")
plt.close(fig)
print(f"Generated {out_path}")

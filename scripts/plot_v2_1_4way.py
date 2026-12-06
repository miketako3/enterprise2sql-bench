#!/usr/bin/env python3
"""Generate publication-quality v2.1 4-Way Dev vs Unseen Private Test comparison chart."""
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from pathlib import Path

parser = argparse.ArgumentParser(description="Generate v2.1 4-way Dev vs Test comparison chart.")
parser.add_argument("--output-dir", default=str(Path(__file__).resolve().parents[1] / "assets"))
_args, _ = parser.parse_known_args()

for fname in ["Noto Sans CJK JP", "Noto Sans JP", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "IPAGothic", "DejaVu Sans"]:
    if any(fname in f.name for f in fm.fontManager.ttflist):
        plt.rcParams["font.family"] = fname
        break
plt.rcParams["axes.unicode_minus"] = False

fig, ax = plt.subplots(figsize=(11.8, 5.8))
fig.patch.set_facecolor("#FFFFFF")

archs = [
    "1. Gemini Pure\nNL2SQL\n(DBのみ)",
    "2. Naive Gemini\n+ Search Tool\n(Top-5 検索のみ)",
    "3. Static Dev-Only\nContext Graph\n(事前整理のみ・検索なし)",
    "4. Adaptive Graph\n+ Live Search\n(事前知識＋未知領域を自律探索)",
]
dev_scores = [16.7, 16.7, 100.0, 100.0]
test_scores = [0.0, 50.0, 0.0, 100.0]

x = np.arange(len(archs))
w = 0.34
b_dev = ax.bar(x - w/2, dev_scores, width=w, label="公開 Dev (既知領域・18問)", color="#3B82F6", edgecolor="#1E293B", linewidth=0.8)
b_tst = ax.bar(x + w/2, test_scores, width=w, label="非公開 Test (グラフ未収録の未知領域・12問)", color="#10B981", edgecolor="#1E293B", linewidth=0.8)

ax.set_ylim(0, 122)
ax.set_xticks(x)
ax.set_xticklabels(archs, fontsize=9.8, fontweight="bold", color="#1E293B")
ax.set_ylabel("正答率 / Execution Accuracy (%)", fontsize=10.8, fontweight="bold", color="#1E293B")
ax.set_title(
    "Enterprise2SQL-Bench v2.1: 事前Context Graph（Dev専用・Testリーク0）の限界と自律探索の効果",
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
    "静的グラフのみでは\n未知Testで 0.0% に暴落",
    xy=(2 + w/2, 2), xytext=(2.0, 44),
    ha="center", fontsize=9.2, fontweight="bold", color="#B91C1C",
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEF2F2", edgecolor="#EF4444", lw=1.2),
    arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.5),
)

ax.annotate(
    "Devの失敗パターンを\n事前知識(Prior)にして\n未知領域を自律探索",
    xy=(3 + w/2, 100), xytext=(2.55, 77),
    ha="center", fontsize=9.0, fontweight="bold", color="#047857",
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#ECFDF5", edgecolor="#10B981", lw=1.2),
    arrowprops=dict(arrowstyle="->", color="#047857", lw=1.5),
)

plt.tight_layout()
out_dir = Path(_args.output_dir)
out_dir.mkdir(parents=True, exist_ok=True)
out_path = out_dir / "e2s_v2_1_4way_dev_vs_test.png"
fig.savefig(out_path, dpi=180, bbox_inches="tight")
plt.close(fig)
print(f"Generated {out_path}")

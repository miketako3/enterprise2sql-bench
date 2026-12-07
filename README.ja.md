# Enterprise2SQL-Bench

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Spec: v4.0](https://img.shields.io/badge/Spec-v4.0%20Red--Team%20Verified-059669.svg)](./docs/BENCHMARK_SPEC.md)
[![Version: 0.0.1](https://img.shields.io/badge/Release-v0.0.1-2563EB.svg)](./pyproject.toml)
[![Zenodo DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.PENDING-64748B.svg)](https://zenodo.org)

**[English README](./README.md)** | **[日本語 README](./README.ja.md)** | **[Paper (EN)](./docs/PAPER.md)** | **[論文 (JA)](./docs/PAPER.ja.md)** | **[LaTeX ソース](./paper/main.tex)** | **[再現手順](./REPRODUCIBILITY.md)**

> **組織コンテキスト・カオス環境下におけるデータ分析 AI エージェントの評価ベンチマーク** — 15 テーブル不透明 DuckDB DWH（20,610 行）、51 件の匿名企業文書（5,000 文書オフライン標準 / 50,000 文書フルモード）、**24 独立ポリシークラスタ・480 重複ゼロタスク**（`dev` 12 クラスタ + 未知 `test_ood_public` 12 クラスタ）、**CI 自動 Red-Team 攻撃者 5 種**、および **6 アーキテクチャ × 3 モデルティア（計 1,176 問）のゼロ汚染実測評価** を提供します。

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](./assets/fig_main_dev_vs_ood_6way.png)

---

## Enterprise2SQL-Bench v4.0 が測る 4 つの公理（Organizational Context Chaos）

Spider や BIRD のような従来ベンチマークと異なり、実企業の DWH 分析は以下 4 つの公理が同時発火することで破綻します（詳細は [`docs/PAPER.ja.md`](./docs/PAPER.ja.md) および [`docs/BENCHMARK_SPEC.md`](./docs/BENCHMARK_SPEC.md)）：

1. **公理 1（スキーマ非識別性）**: `amt_a/b/c`・`acct_type_flg IN (0,1,2,9)`・`wf_state IN (10,20,30,90)`・加算 `seq_tag=2`（970 行）等を含み、スキーマ名や統計比からの逆推定を遮断（DB 統計攻撃 36 通り全失敗・最小誤差 **1.38%**）。
2. **公理 2（語彙的非結合性 / Unknown-Unknowns）**: M&A 売却除外・エスクロー免除・財務 FX カラー・DevRel 昇格コホート・APAC GST リベート・ゲートウェイリプレイ等の隠れ例外文書は、質問文と標準 NLTK ストップワード除外 FTS5 Porter 語幹の重複が **0/220 件**（生質問 Top-5 BM25 / TF-IDF ヒット **0/220 件**）。
3. **公理 3（時間・権限の非単調性 / False Recency）**: 最新タイムスタンプの Slack 提案が未承認・却下であり、過去の公式役員決裁が優先される（最新文書オラクル正答率 **0.0%** / 120 問）。
4. **公理 4（組織的決定不能性＋解決済みコントロール）**: 同格 VP の未決裁対立では数値を捏造せず `action="clarify"` を返すことが正解。一方、C-suite 裁定で解決済みのコントロールクラスタでは `sql` が必須となり、安易なキーワード反応型棄却を厳格に罰する（キーワード攻撃者 Clarify F1 = **0.000**）。

---

## 主要実測結果（Gemini 3 ティア × 6 アーキテクチャ、計 1,176 問）

### 1. In-Distribution Dev-60 vs. 未知 Policy-Disjoint OOD-60（Gemini Flash）

| アーキテクチャ（Gemini Flash） | Dev 精度 (95% Wilson CI) | OOD 精度 (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (pp) | OOD Ax.2 | OOD Clarify F1 | OOD 誤差中央値 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 8.3% [3.6, 18.1] | 8.3% [3.6, 18.1] | [0.0, 25.0] | +0.0 | 0.0% | 0.000 | 66.3% |
| Static Dev Context Graph | **98.3%** [91.1, 99.7] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+73.3** | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG + SQL | 58.3% [45.7, 69.9] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +8.3 | 0.0% | 1.000 | 23.9% |
| Multi-Query Hybrid RAG | 58.3% [45.7, 69.9] | 51.7% [39.3, 63.8] | [25.0, 76.7] | +6.7 | 3.3% | 1.000 | 26.4% |
| ReAct Multi-Hop Agent | 85.0% [73.9, 91.9] | 65.0% [52.4, 75.8] | [40.0, 88.3] | +20.0 | 33.3% | 1.000 | 9.0% |
| **Adaptive Context Graph** | 90.0% [79.8, 95.3] | **73.3%** [61.0, 82.9] | [56.7, 88.3] | +16.7 | **53.3%** | **1.000** | **8.4%** |

### 2. 3 モデルティア × アーキテクチャのスケーリング相乗効果（同一 OOD-24）

| アーキテクチャ | Flash-Lite (全体 / Ax.2) | Flash (全体 / Ax.2) | Pro (全体 / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 25.0% / **0.0%** | 25.0% / **0.0%** | 33.3% / **0.0%** |
| Naive BM25 RAG + SQL | 37.5% / **0.0%** | 50.0% / **0.0%** | 50.0% / **0.0%** |
| ReAct Multi-Hop Agent | 41.7% / **0.0%** | 62.5% / **33.3%** | 70.8% / **50.0%** |
| **Adaptive Context Graph** | 41.7% / **0.0%** | 70.8% / **50.0%** | **83.3%** / **75.0%** |

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](./assets/fig_ood_cluster_heatmap.png)

全予測 JSONL・統計レポート・Holm–Bonferroni 補正 McNemar 検定・クラスタ符号検定の詳細は [`data/eval_v4/EVALUATION_REPORT.md`](./data/eval_v4/EVALUATION_REPORT.md) に保存しています。

---

## クイックスタート（1 コマンド再現・監査・エージェント評価）

```bash
# 1. 依存インストール
pip install -r requirements-lock.txt
pip install --no-deps --no-build-isolation -e .

# 2. DWH (20,610行) + 5,000文書 FTS5 の決定論的再構築 + 全監査 + 5種 Red-Team 検証（約3秒）
make reproduce-quick
make audit
pytest -v

# 3. （任意）50,000文書 EnterpriseRAG-Bench 固定コミットでのフル再構築
make reproduce

# 4. 参照エージェントを任意の Gemini / OpenAI 互換 API で評価
export GEMINI_API_KEY="your-key"
e2s-bench run-agent --arch adaptive_graph --split test_ood_public --provider gemini --model gemini-2.5-flash --per-cluster 5 --output /tmp/preds.jsonl
e2s-bench eval /tmp/preds.jsonl --split test_ood_public --subset-only --output /tmp/report.json
e2s-bench report /tmp/report.json --format markdown
```

---

## 引用（Citation）

```bibtex
@misc{hiruta2026enterprise2sql,
  title        = {Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos},
  author       = {Hiruta, Kaito},
  year         = {2026},
  version      = {0.0.1},
  doi          = {10.5281/zenodo.PENDING},
  howpublished = {\url{https://github.com/miketako3/enterprise2sql-bench}}
}
```

## ライセンス・帰属

**MIT License**（[`LICENSE`](./LICENSE)）。フルコーパスモード（`--full`）では MIT ライセンスの [`onyx-dot-app/EnterpriseRAG-Bench`](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench)（固定コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`）を利用します（帰属表記は [`NOTICE`](./NOTICE) を参照）。

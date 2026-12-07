# Enterprise2SQL-Bench

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Spec: v4.2](https://img.shields.io/badge/Spec-v4.2%20Red--Team%20Verified-059669.svg)](./docs/BENCHMARK_SPEC.md)
[![Version: 0.0.1](https://img.shields.io/badge/Release-v0.0.1-2563EB.svg)](https://github.com/miketako3/enterprise2sql-bench/releases/tag/v0.0.1)
[![Leaderboard](https://img.shields.io/badge/Leaderboard-GitHub%20Pages-C23B22.svg)](https://miketako3.github.io/enterprise2sql-bench/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24940151.svg)](https://doi.org/10.5281/zenodo.24940151)

**[Live Leaderboard](https://miketako3.github.io/enterprise2sql-bench/)** | **[English README](./README.md)** | **[日本語 README](./README.ja.md)** | **[Paper (EN)](./docs/PAPER.md)** | **[論文 (JA)](./docs/PAPER.ja.md)** | **[LaTeX ソース](./paper/main.tex)** | **[再現手順](./REPRODUCIBILITY.md)** | **[監査履歴](./docs/REVIEW_REPORT.md)**

> **組織コンテキスト・カオス下におけるデータ分析 AI エージェントの評価ベンチマーク** — 15 テーブル不透明 DuckDB DWH（23,043 行）、匿名 SHA-256 企業文書 55 件（インライン役職表記ゼロ・語彙中立化済み）を埋め込んだ 5,000 文書オフライン／50,000 文書フルコーパス、**24 独立ポリシークラスタ・重複ゼロ 480 タスク**（`dev` 12 クラスタ＋`test_ood_public` 未知 12 クラスタ）、**CI 常時稼働の強化 Red-Team 攻撃者 5 種**、および **6 公平構成（`max_steps=8` 統一）× 3 モデル階層・計 1,176 問のクリーン実評価** を完全公開。

![Dev vs. 未知 OOD 汎化性能および 3 階層モデルスケーリング](./assets/fig_main_dev_vs_ood_6way.png)

---

## なぜ Enterprise2SQL-Bench v4.2 なのか？

従来の Text-to-SQL ベンチマーク（Spider / BIRD 等）は、意味が自明なカラム名と DB 内部で完結する正解を前提としています。実際の企業分析現場では、以下の **Organizational Context Chaos の 4 公理**（[`docs/PAPER.ja.md`](./docs/PAPER.ja.md) Definition 1）が同時に発生し、静的ルールや単発 RAG が破綻します。

1. **公理 1（スキーマ非識別性）**: `amt_a/b/c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd`, `cause_cd IN ('C01'..'C05')`, `seq_tag` などの不透明コードに、地域×月別マクロ季節性を伴う重尾 Log-Normal 分布・全 8 ファクトテーブルでの全フラグ活性・非ショートカット先頭行 `[10, 90]`・3,497 行の非インシデント加算 `seq_tag=2` 行を組み合わせ、DB 単体の統計推定攻撃（36 統計比の最小誤差 **4.07%**、2 種の対数線形固定効果 DiD OLS の誤差 **12.39%〜53.71%**、DB 単体リプレイ分類器 F1 **0.2065 / 0.1690**）をすべて機械的に遮断。
2. **公理 2（語彙的非結合性 / Unknown-Unknowns）**: 明示的にドメインスコープ化された隠し業務例外（M&A 売却、エスクロー免除、財務 FX カラー、DevRel 昇格コホート、シンガポール GST 9.0% コネクタグロスアップ、ゲートウェイリプレイ、負荷テストサンドボックス除外）は、正規化 153 語幹 NLTK ストップワード除外での FTS5 Porter 語幹重複が **0/220 件**（生質問 Top-5 BM25・TF-IDF・`MM/DD` 日付展開 BM25 ヒット率すべて **0/220**）でありつつ、公開 `dim_emp` の役員氏名検索のみで全 11 クラスタが 100% Top-5 に到達可能。
3. **公理 3（時間・権限の非単調性＋正の時間順序コントロール＋語彙中立化）**: False Recency 120 問に対する最新文書オラクル正答率 **0.0%**、正の時間順序コントロール 40 問に対する最古文書オラクル正答率 **0.0%** に加え、タイトル／本文の語彙手がかりを 3/6 対 3/6 に均等化して Zero-DB 語彙分類器も最大 **56.25%**（$`\le 70\%`$）へ抑制。`"Binding"`/`"Official"` 語句と本文中の役職カッコ書きを全廃し、シャッフル済み `dim_emp` との結合を必須化。
4. **公理 4（組織的決定不能性＋高精度コントロール＋構造ディストラクタ）**: 多様なチャネルにまたがる同格 VP 間の未決裁対立（`Re:` スレッド・未解決メタ表現ゼロ、SQL クラスタと `{n_docs, |Δt|}` 重畳）では `action="clarify"` を唯一の正解とし、C-suite 裁定で解決済みのコントロールクラスタと対比して検証（キーワード攻撃者 Clarify F1 = **0.000**、Gmail `Re:` F1 = **0.000**、Zero-LLM 構造 `{n_docs, |Δt|}`＋タイトルフィルタ掃引最大 F1 = **0.5270** 全体 / **0.4762** OOD、Clarify 両 VP 文書 Top-5 再現率 **100%** [80/80]）。

---

## 主要な実験結果（1,176 問の Gemini 実評価）

6 つのオープンソース参照アーキテクチャ（`src/enterprise2sql/agents.py`）は、OOD ヒントゼロ・`EMP_020` 事前注入ゼロ・マルチターン `max_steps=8` 統一の公平な共通プロンプト（`src/enterprise2sql/prompts.py`）を用い、ファイルツール遮断環境＋厳格な `ReadOnlyDWH`（`threads=1`）・Top-5 BM25 `RestrictedSearchTool` 制約下で評価されています（$`B=10{,}000`$, `seed=42`）。

### 1. 分布内 Dev-60 vs. ポリシー完全分離 Public OOD-60（Gemini Flash）

| アーキテクチャ（Gemini Flash） | Dev 正答率 (95% Wilson CI) | OOD 正答率 (95% Wilson CI) | OOD Cluster CI | $`\Delta_{\text{OOD}}`$ (pp, Cluster CI) | OOD 公理 2 | OOD Clarify F1 | OOD 誤差中央値 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 0.0% [0.0, 6.0] | [0.0, 0.0] | +0.0 [+0.0, +0.0] | 0.0% | 0.000 | 71.5% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+40.0, +91.7] | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG + SQL | 41.7% [30.1, 54.3] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +0.0 [-40.0, +38.3] | 0.0% | 0.800 | 22.5% |
| Multi-Query Hybrid RAG | 46.7% [34.6, 59.1] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +5.0 [-33.3, +41.7] | 0.0% | 0.800 | 19.8% |
| ReAct Multi-Hop Agent (`max_steps=8`) | 80.0% [68.2, 88.2] | 76.7% [64.6, 85.6] | [53.3, 96.7] | +3.3 [-25.0, +33.3] | 56.7% | 0.952 | 9.1% |
| **Adaptive Context Graph (`max_steps=8`)** | **98.3%** [91.1, 99.7] | **83.3%** [72.0, 90.7] | [63.3, 100.0] | +15.0 [-1.7, +35.0] | **66.7%** | **1.000** | 11.0% |

### 2. 3 階層モデルスケーリング × コンテキスト構成（同一問題セット OOD-24）

| アーキテクチャ | Flash-Lite (全体 / 公理 2) | Flash (全体 / 公理 2) | Pro (全体 / 公理 2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 20.8% / **0.0%** | 25.0% / **0.0%** | 25.0% / **0.0%** |
| Naive BM25 RAG + SQL | 20.8% / **0.0%** | 41.7% / **0.0%** | 41.7% / **0.0%** |
| ReAct Multi-Hop Agent (`max_steps=8`) | 41.7% / **0.0%** | 75.0% / **50.0%** | **83.3%** / **66.7%** |
| **Adaptive Context Graph (`max_steps=8`)** | 33.3% / **0.0%** | 83.3% / **66.7%** | **87.5%** / **75.0%** |

![全 12 未知 OOD クラスタ別正答率ヒートマップ](./assets/fig_ood_cluster_heatmap.png)

全 22 ランの予測 JSONL・統計レポート・Wilson/Cluster CI・Holm–Bonferroni McNemar 検定およびクラスタ符号検定の詳細は [`data/eval_v4/EVALUATION_REPORT.md`](./data/eval_v4/EVALUATION_REPORT.md) に完全収録しています。

---

## クイックスタート（インストール・再現・評価）

```bash
# 1. 固定依存環境のインストール
pip install -r requirements-lock.txt
pip install --no-deps --no-build-isolation -e .

# 2. DWH + 5,000 文書コーパス再構築 + 整合性監査 + 5 種 Red-Team CI（約 3 秒）
make reproduce-quick
make audit
pytest -v

# 3. （任意）50,000 文書 EnterpriseRAG-Bench フルオーバーレイ再構築
make reproduce
```

### 独自エージェントを 15 行の Python で評価する

```python
from enterprise2sql import BaseAgent, BenchmarkEnv, Evaluator, Prediction

class MyAgent(BaseAgent):
    def solve(self, task, env: BenchmarkEnv) -> Prediction:
        docs = env.search.search(task["question_en"], top_k=5)
        _preview = env.dwh.execute("SELECT COUNT(*) FROM dim_acct")
        return Prediction(task_id=task["task_id"], action="sql", sql="SELECT 0.0")

ev = Evaluator(db_path="artifacts/redwood_dwh.duckdb", data_dir="data")
with BenchmarkEnv.from_paths(
    db_path="artifacts/redwood_dwh.duckdb",
    fts_path="artifacts/corpus_v2_fts.sqlite",
    split="test_ood_public",
) as env:
    preds = ev.run_agent(MyAgent(), env=env, split="test_ood_public", limit=24)
report = ev.evaluate(preds, split="test_ood_public", subset_only=True)
print(report["metrics"]["overall_acc"])
```

### 6 種の参照 LLM エージェントを CLI から実行する

```bash
export GEMINI_API_KEY="your-key"
e2s-bench run-agent --arch adaptive_graph --split test_ood_public --provider gemini --model gemini-2.5-flash --limit 60 --predictions-out /tmp/preds.jsonl
e2s-bench eval --predictions /tmp/preds.jsonl --db artifacts/redwood_dwh.duckdb --split test_ood_public --subset --output /tmp/report.json
e2s-bench report /tmp/report.json --format markdown
```

---

## Leaderboard と非公開ホールドアウト評価

- **インタラクティブ Web Leaderboard**: **[miketako3.github.io/enterprise2sql-bench](https://miketako3.github.io/enterprise2sql-bench/)**（Markdown 版: [`LEADERBOARD.md`](./LEADERBOARD.md)）
- **公開 OOD トラック（`public_ood60` / `public_ood24`）**: [`leaderboard/schema.json`](./leaderboard/schema.json) に準拠した JSON を [`leaderboard/submissions/`](./leaderboard/submissions/) へ追加し PR を作成してください（詳細: [`CONTRIBUTING.md`](./CONTRIBUTING.md)）。CI がスキーマ・CI 整合性・ゼロ漏洩を自動検証し、GitHub Pages へ反映します。
- **非公開ホールドアウト・トラック（`heldout_ood`）**: Web 汚染およびカオス文書閲覧を防ぐため、別シードの DuckDB・未知ポリシー文書・非公開問題・正解キー・自動採点 CI は**物理隔離された非公開リポジトリ（`miketako3/enterprise2sql-bench-private`）**で管理しています。[Leaderboard Submission Issue](https://github.com/miketako3/enterprise2sql-bench/issues/new?template=leaderboard_submission.yml) から公開 `BaseAgent` アダプタを提出いただくと、隔離環境で検証採点し署名付き結果を反映します。

## リポジトリ構成

| パス | 内容 |
|---|---|
| `src/enterprise2sql/` | コア Python SDK（DWH/FTS5 ビルダー、読取専用サンドボックス、参照 6 エージェント、統計検定、Red-Team スイート、`e2s-bench` CLI） |
| `data/` | 公開 Split（`dev_questions.jsonl`, `test_ood_questions.jsonl`）、55 件の匿名 `chaos_docs.jsonl`、Dev 専用 `context_graph.json`、`audit_report.json`、全 22 ランの v4.2 評価アーカイブ（`data/eval_v4/`） |
| `leaderboard/` & `site/` | 投稿 JSON スキーマ、コミュニティ投稿レジストリ、GitHub Pages インタラクティブ Web Leaderboard |
| `paper/` & `docs/` | カメラレディ LaTeX 論文（`paper/main.tex`）、日英 Markdown 論文、ベンチマーク／指標仕様書、Round 1〜5 監査ログ（`REVIEW_REPORT.md`） |
| `scripts/` & `tests/` | 決定論再現（`reproduce.py`）、スイート完全性ゲート（`eval_suite_status.py`）、Leaderboard 生成（`build_leaderboard.py`）、チェックサム検証、37 件の `pytest` テスト |

---

## 引用（Citation）

```bibtex
@misc{hiruta2026enterprise2sql,
  title        = {Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos},
  author       = {Hiruta, Kaito},
  year         = {2026},
  version      = {0.0.1},
  doi          = {10.5281/zenodo.24940152},
  howpublished = {\url{https://github.com/miketako3/enterprise2sql-bench}}
}
```

## ライセンス・帰属表示

本リポジトリは **MIT License**（[`LICENSE`](./LICENSE)）で公開されています。フルモード（`--full`）で重畳する背景文書は MIT ライセンスの [`onyx-dot-app/EnterpriseRAG-Bench`](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench)（コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235` 固定、[`NOTICE`](./NOTICE) 参照）を使用しています。

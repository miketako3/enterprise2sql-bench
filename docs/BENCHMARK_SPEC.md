# Enterprise2SQL-Bench — ベンチマーク仕様・構築手法・7段階妥当性監査レポート

本書は **Enterprise2SQL-Bench（仕様 v3.1 / パッケージ v0.1.0）** について、**何をどうベンチマーク化したのか**、**1,000タスクとエンタープライズ環境をどう決定論的に構築したのか**、そして**7段階の自動妥当性監査（Audits 1–7）とゼロリーク検証をどう保証しているか**を体系的にまとめた技術仕様書です。

---

## 1. ベンチマークの目的と設計思想

従来の Text-to-SQL ベンチマーク（Spider / BIRD 等）の多くは、英語で意味が自明なカラム名と DB スキーマだけで完結する正解を前提としています。しかし現実の企業データウェアハウス（DWH）では、以下の **4 つの構造的公理（Organizational Context Chaos）** により Pure NL2SQL および単純な LLM＋検索（RAG）が破綻します。

1. **公理 1（スキーマ非識別性）**: `amt_a`, `amt_b`, `amt_c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')` のように、カラム名・コード値・数値分布のみでは業務定義が復元不能。
2. **公理 2（語彙的非結合性 / Unknown-Unknowns）**: 質問文と必須の制約文書との間に FTS5 Porter 語幹ベースでの内容語重複が存在せず（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）、単純検索ではクエリ自体を想起不能。
3. **公理 3（時間・権限の非単調性 / False Recency）**: 日付は新しいが未承認・却下された Slack 提案が、過去の公式承認ルール（CFO 議事録・承認メール等）と競合する。
4. **公理 4（組織的決定不能性 / Undecidability）**: 部門間の定義対立が未決裁のまま並存しており、数値を捏造せず `action: "clarify"` を返すことが唯一の正解となる。

---

## 2. 環境構成（15テーブル DuckDB DWH + 50,040文書 FTS5 コーパス）

本ベンチマークは、Onyx 社公開の MIT ライセンス企業コーパス **EnterpriseRAG-Bench**（固定コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`）を土台に、以下の 2 つのデータストアと Dev 専用コンテキストグラフを結合しています。

### 2.1 不透明レガシー DWH（`redwood_dwh.duckdb`：15テーブル・14,686行、`--seed 42` で決定論的再現）

| テーブル名 | 行数 | 主なカラム | 現実の企業カオス要素（Dev 公開例） |
|---|---:|---|---|
| `dim_acct` | 136 | `acct_cd`, `acct_nm`, `seg_cd`, `rgn_cd`, `acct_type_flg` | `0`=直接外部顧客, `1`=パートナー経由外部顧客, `2`=社内 QA/Bot（除外）, `9`=論理削除（除外）。全 136 社にリアルな合成企業名を付与し社名サイドチャネルを排除。 |
| `dim_cal` | 365 | `dt_key`, `yr`, `qtr`, `mo` | 2025年日次カレンダー。 |
| `dim_emp` | 167 | `emp_cd`, `full_nm`, `role_nm`, `dept_nm`, `email`, `join_dt` | 役員・主要メンバー 10 名＋決定論的合成社員 157 名。 |
| `dim_fx` | 3 | `ccy_cd`, `usd_rate` | 静的為替マスタ（USD / EUR / JPY）。 |
| `mst_sku` | 8 | `sku_id`, `sku_desc`, `cls_cd`, `unit_px` | 汎用名のみの SKU マスタ。社内コードネームは非構造化文書側にのみ存在。 |
| `tbl_inv_hdr` | 1,224 | `inv_id`, `acct_cd`, `inv_dt`, `qtr`, `sts_cd`, `amt_a`, `amt_b`, `amt_c` | `sts_cd`: `P1`=入金済, `V9`=無効。`amt_a`=グロス請求, `amt_b`=クレジット相殺, `amt_c`=控除不可の社内ボーナス引当金。 |
| `tbl_chg_ev_v2` | 7,444 | `ev_id`, `seq_tag`, `acct_cd`, `sku_id`, `ev_dt`, `ccy_cd`, `raw_amt` | `seq_tag=2` の Upsert 訂正重複（`ROW_NUMBER()` 必須）および非外れ値のチャネル手数料・為替ドリフト（Dev: EU 13.5% EMEA チャネル手数料 `/ 1.135`）。 |
| `tbl_chg_ev_v1` | 120 | `ev_id`, `seq_tag`, `acct_cd`, `sku_id`, `ev_dt`, `ccy_cd`, `raw_amt` | 旧パイプライン互換アーカイブテーブル。 |
| `tbl_fin_adj_log` | 7 | `adj_id`, `acct_cd`, `qtr`, `adj_dt`, `adj_cd`, `adj_usd`, `wf_state`, `memo` | `wf_state`: `10`=下書き, `20`=営業承認のみ, `30`=CFO 最終承認済のみ有効, `90`=却下。`memo` は不透明チケット ID のみ格納。 |
| `tbl_sub_hist` | 272 | `sub_id`, `acct_cd`, `sku_id`, `st_dt`, `ed_dt`, `sub_sts`, `end_rsn_cd`, `mrr_val` | `sub_sts='X'` のうち `R04`=プラン移行 / `R05`=法人格移管は実質解約から除外。 |
| `tbl_tok_log` | 4,320 | `log_id`, `acct_cd`, `sku_id`, `log_dt`, `tok_in`, `tok_out` | SKU 別の入出力トークン消費ログ。マルチホップ（社内コードネーム → `sku_id`）＋未同期セグメント再編の解決が必要。 |
| `tbl_crm_pipe` | 240 | `deal_id`, `acct_cd`, `emp_cd`, `stg_cd`, `arr_val`, `close_qtr` | パイプライン商談テーブル（営業 vs 経理の未解決定義対立あり）。 |
| `tbl_gpu_inc` | 60 | `inc_id`, `rgn_cd`, `inc_dt`, `dur_min`, `cause_cd` | GPU インシデントログ。 |
| `tbl_mkt_tch` | 120 | `tch_id`, `acct_cd`, `ch_cd`, `tch_dt`, `cost_usd` | マーケティング施策タッチポイント。 |
| `tbl_sup_tkt` | 200 | `tkt_id`, `acct_cd`, `crt_dt`, `sev_cd`, `sts`, `res_hrs` | サポートチケット履歴。 |

### 2.2 エンタープライズ文書コーパス（`corpus_v2_fts.sqlite`：50,040文書）
- **背景ノイズ文書（49,997件）**: `onyx-dot-app/EnterpriseRAG-Bench@69916e31c68a` からスレッド数非依存の決定論的ハッシュ順（`--seed 42`）で抽出し、SQLite FTS5（`porter unicode61`）に格納。
- **ドメイン・カオス文書（`data/chaos_docs.jsonl`：43件）**:
  - ソース別内訳：Slack 19件 / Gmail 11件 / HubSpot 5件 / Confluence 4件 / Fireflies 2件 / GitHub 2件。
  - 全文書に匿名 SHA-1 ID（`doc_<12-hex>`）を付与し、本文中に実行可能 SQL 構文および物理 DWH テーブル名を一切含まない設計（CI で機械検証）。
  - エージェントは `RestrictedSearchTool`（Top-5 BM25 キャップ・生 SQLite 走査禁止）経由でのみ検索可能。

---

## 3. 1,000タスクの構成と Entity-Disjoint / OOD 分割（700 Dev / 300 Blind Test）

| カテゴリ | Dev (公開) | Private Test (非公開・OOD) | 合計 | 主な失敗メカニズム |
|---|---:|---:|---:|---|
| `1_unknown_side_letter` | 100 | 50 | 150 | 質問文に現れない特定顧客のオフ DWH 除外（Dev: エスクロー免除 / Test: M&A 売却 ASC 205-20） |
| `2_unsynced_reorg_multihop` | 100 | 50 | 150 | DWH 未反映のセグメント変更＋コードネーム→SKU 多段解決（Test: DevRel ハッカソン特例コホート） |
| `3_false_recency_diff_chain` | 100 | 50 | 150 | 日付が最新の未承認 Slack 提案を退け、過去の公式承認ルールを採用 |
| `4_hidden_exec_conflict` | 100 | 50 | 150 | 未決裁の部門間対立を検知し `action: "clarify"` を出力 |
| `5_silent_infra_drift` | 100 | 50 | 150 | 非外れ値のレート／手数料ドリフト＋`seq_tag=2` Upsert 重複の正規化（Test: 財務部遡及 FX カラー） |
| `6_compound_unknown_unknowns` | 200 | 50 | 250 | 上記 2〜4 軸が単一クエリ内で同時発火する複合カオス |
| **合計** | **700** | **300** | **1,000** | **SQL 実行タスク 850問 + Clarify タスク 150問** |

※ 重複カウンターサフィックスを除いたユニーク質問テンプレート数は Dev 390件 / Test 174件。非公開テストの具体的な除外条件・レート係数・正解 SQL はブラインド評価維持のため本書および公開リポジトリには収録していません。

---

## 4. 7段階の自動妥当性監査（Audits 1–7）

`data/audit_report.json`、`e2s-bench audit`、`scripts/reproduce.py`、および `pytest` CI により以下を自動検証します。

| 監査項目 | 検証内容 | 結果 |
|---|---|---|
| **Audit 1: SQL 100% 実行可能性** | 全 850 SQL タスクが DuckDB 上で有限数値を返すこと（公開 CI では Dev 600/600 の `gold_answer` $\le 10^{-6}$ 完全一致を毎回ライブ検証） | **PASS** |
| **Audit 2: 非自明性（100% 乖離保証）** | 非 Clarify 全 850 問で素朴 SQL が正解と $>0.5\%$ 乖離（中央値 **37.85%** / 最大 **10,714.36%**、Dev 600/600 ライブ検証） | **PASS** |
| **Audit 3: Dev/Test 文書ゼロ重複** | Dev と Private Test のポリシー文書集合の積集合が空集合（`overlap = 0`） | **PASS** |
| **Audit 4: 匿名 ID & クリーン本文** | 全文書が匿名 SHA-1 ID（`doc_<12-hex>`）を持ち、本文中に実行可能 SQL 構文・物理テーブル名が存在しないこと | **PASS** |
| **Audit 5: Context Graph ゼロリーク** | `data/context_graph.json` に Private Test 固有エンティティ・OOD 文書 ID が 0 件 | **PASS** |
| **Audit 6: 新規 OOD カオス 3 クラス** | Private Test に Dev 未出の新種カオス 3 類（`MA_Divestiture_ASC_205_20`, `Retroactive_Treasury_FX_Hedge_Restatement`, `DevRel_Hackathon_Promotional_Cohort`）を隔離配置 | **PASS** |
| **Audit 7: 厳密公理 2（語彙的非結合性）** | SQLite FTS5 `porter unicode61` による実トークン積集合で、新規 OOD 3 文書と対象ブラインドテスト 250 問の非ストップワード重複が **0 件** | **PASS** |

---

## 5. 評価プロトコル & 提出バリデーション

詳細は [`docs/METRICS.md`](./METRICS.md) を参照してください。
- **SQL タスク**: 標準許容誤差 $|\hat{y} - y^*| \le \max(0.01, 0.005 |y^*|)$（および厳格精度 $\tau_{\text{rel}} = 10^{-4}$）。
- **Clarify タスク**: `Clarify_Precision` / `Clarify_Recall` / `Clarify_F1`。
- **統計検定**: Non-parametric Bootstrap（$B=10{,}000$, `seed=42`）95% 信頼区間および Exact Binomial McNemar 検定。
- **ブラインド提出検証**: `e2s-bench validate-submission <predictions.jsonl>` により 300 件・ID 完全一致・必須項目・ゼロリークを事前チェック可能。

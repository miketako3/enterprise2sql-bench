# Enterprise2SQL-Bench v1.1 (Zero-Shortcut Ultra-Chaos Edition) — ベンチマーク仕様・構築手法・妥当性監査レポート

本書は **Enterprise2SQL-Bench v1.1 (Zero-Shortcut Ultra-Chaos Edition)** について、**何をどうベンチマーク化したのか**、**どうやって1,000タスクとエンタープライズ環境を構築したのか**、そして**ベンチマークの内容が数学的・論理的に正しいことをどう検証（監査）したのか**を体系的にまとめた技術仕様書です。

---

## 1. ベンチマークの目的と設計思想（「なぜ Ultra-Chaos なのか」）

既存の Text-to-SQL ベンチマーク（Spider / BIRD 等）の多くは、「英語で意味が自明なカラム名（例：`is_internal_test`, `credit_offset_usd`, `status='approved'`）」と「DBスキーマだけで完結する正解」を前提としています。しかし現実の企業データウェアハウス（DWH）では、以下の理由で Pure NL2SQL が機能しません。

1. **レガシーな不透明スキーマ（Opaque Legacy Schema）**: `amt_a`, `amt_b`, `amt_c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')` のように、カラム名やコード値を見ただけでは業務上の意味が一切わからない。
2. **非外れ値の暗黙データドリフト（Non-Outlier Silent Data Drift）**: 100倍の異常値なら LLM が DB プロファイリングだけで気付けますが、現実の「EU 請求の 20% VAT 内税混入（`/ 1.135`）」「日本リージョンの 10% 消費税内税混入（`/ 1.0825`）」「`seq_tag=2` の Upsert 訂正行（`SELECT DISTINCT` では消せない）」は、数値分布だけを見ても異常値として検知不可能です。
3. **組織コンテキストの分断とガバナンス（Fragmented Context & Governance）**: 正しい計算式や除外ルールは Confluence には古いまま放置され、最新の承認済みルールは Fireflies の会議議事録（口頭合意）や CFO の承認メールに散在し、さらに Slack には「日付だけは新しいが未承認・却下された提案（False Recency）」が大量に紛れ込んでいます。
4. **未解決の部門間対立（Unresolved Conflict）**: 営業と経理が定義で対立して未決裁のままになっている指標に対して、勝手に数値を捏造せず **`action: "clarify"`**（確認・エスカレーション）を返せるかどうかも実務では不可欠です。

---

## 2. 環境構成（DWH + エンタープライズ文書コーパス）

本ベンチマークは、Onyx 社公開のリアルな企業コーパス **EnterpriseRAG-Bench**（架空の AI インフラ企業 *Redwood Inference*、MIT ライセンス）を土台に、以下の2つのデータストアを結合して構築しています。

### 2.1 不透明レガシー DWH（`redwood_dwh.duckdb`：15テーブル・85,821行）

| テーブル名 | 行数 | 主なカラム | 現実の企業カオス要素（DBだけでは判別不能） |
|---|---:|---|---|
| `dim_acct` | 136 | `acct_cd`, `acct_nm`, `seg_cd`, `rgn_cd`, `acct_type_flg` | `0`=直接外部顧客, `1`=パートナー経由外部顧客, `2`=社内QA/Bot（除外）, `9`=論理削除（除外）。**全1,000問共通で `acct_type_flg IN (0, 1)` が正**。 |
| `mst_sku` | 8 | `sku_id`, `sku_desc`, `cls_cd`, `unit_px` | `SKU_101`〜`SKU_105`（Dev用）、`SKU_201`〜`SKU_203`（Private Test用）。`sku_desc` は `Compute Tier A` 等の汎用名のみで、社内コードネーム（Project Falcon 等）は一切含まない。 |
| `tbl_inv_hdr` | 1,224 | `inv_id`, `acct_cd`, `inv_dt`, `qtr`, `sts_cd`, `amt_a`, `amt_b`, `amt_c` | `sts_cd`: `P1`=入金済, `V9`=無効。`amt_a`=グロス請求, `amt_b`=クレジット相殺, **`amt_c`=社内ボーナス引当金（引いてはいけない罠カラム）**。 |
| `tbl_chg_ev_v2` | 31,752 | `ev_id`, `seq_tag`, `acct_cd`, `sku_id`, `ev_dt`, `ccy_cd`, `raw_amt` | ① 8/1–10の完全重複 + 8/11–15の `seq_tag=2` Upsert訂正（`ROW_NUMBER() OVER (PARTITION BY ev_id ORDER BY seq_tag DESC) = 1` が必須、`DISTINCT` 不可）。② **EU 13.5% リセラー手数料 内税（`/ 1.135`）**。③ Private Test 専用：**9月以降の JP 8.25% 東京パートナー精算料内税（`/ 1.0825`）** + 9/15–22 の Tokyo リプレイ重複/改訂。 |
| `tbl_chg_ev_v1` | 371 | `ev_id`, `seq_tag`, `acct_cd`, `sku_id`, `ev_dt`, `ccy_cd`, `raw_amt` | 旧パイプライン（レガシー互換テーブル）。 |
| `tbl_fin_adj_log` | 11 | `adj_id`, `acct_cd`, `qtr`, `adj_dt`, `adj_cd`, `adj_usd`, `wf_state`, `memo` | `wf_state`: `10`=下書き, **`20`=営業承認のみ（罠）**, **`30`=CFO最終承認済のみ有効**, `90`=却下。 |
| `tbl_sub_hist` | 136 | `sub_id`, `acct_cd`, `sku_id`, `st_dt`, `ed_dt`, `sub_sts`, `end_rsn_cd`, `mrr_val` | `sub_sts='X'` の解約履歴のうち、`R01`〜`R03`=実質解約（Churn）、**`R04`=プラン移行 / `R05`=法人格移管は解約から除外**。 |
| `tbl_tok_log` | 50,048 | `log_id`, `acct_cd`, `sku_id`, `log_dt`, `tok_in`, `tok_out` | SKU別の入出力トークン消費ログ。マルチホップ（社内コードネーム → GitHub/Slack/Email → `sku_id`）の解決が必須。 |
| `dim_emp` | 167 | `emp_cd`, `full_nm`, `role_nm`, `dept_nm`, `email`, `join_dt` | EnterpriseRAG-Bench 公式 `employee_directory.yaml` の実在（架空企業内）社員167名をそのまま反映。 |
| その他6テーブル | 1,971 | `dim_cal` (365), `dim_fx` (3), `tbl_crm_pipe` (300), `tbl_gpu_inc` (200), `tbl_mkt_tch` (300), `tbl_sup_tkt` (800) | カレンダー・為替・パイプライン・GPU障害・マーケ施策・サポートチケット。 |

### 2.2 エンタープライズ文書コーパス（`corpus_ultra_fts.sqlite`：13,196文書）
- **リアルな背景ノイズ文書（13,155件）**: EnterpriseRAG-Bench（全511,962文書）から抽出した財務・請求・SLA・開発系のハードネガティブ文書を SQLite FTS5（Porter + Unicode61 トークナイザ）に格納。
- **カオス根拠・罠文書（41件）**:
  - ソース別内訳：Slack 16件 / Gmail 9件 / HubSpot 7件 / Fireflies（会議議事録）4件 / GitHub 3件 / Confluence 2件。
  - Dev 用文書群と Private Test 用文書群を**完全に別エンティティ・別文書ID**で分離。

---

## 3. 1,000タスクの構成と Entity-Disjoint 分割（700 Dev / 300 Private Test）

ベンチマーク全体で **1,000タスク** を6つのカオスカテゴリに配分しています。公開用 `dev`（700問）と非公開 `test`（300問）は、**対象SKU・対象リージョン・対象期間・参照文書IDのすべてが完全に非重複（Zero-Leakage / Entity-Disjoint）** となるよう設計しています。

| カテゴリ | Dev (公開) | Private Test (非公開) | 合計 | 求められる能力・代表的な罠 |
|---|---:|---:|---:|---|
| `1_oral_meeting_only` | 100 | 50 | 150 | 古い Confluence を否定し、Fireflies 議事録の口頭合意（`amt_a - amt_b`、罠カラム `amt_c` 除外等）を適用 |
| `2_implicit_multihop` | 100 | 50 | 150 | 複数ツールを跨ぐ暗黙エイリアス解決（例：会議/Slack のコードネーム → GitHub PR / Email → `SKU_101` 等） |
| `3_false_recency` | 100 | 50 | 150 | 日付が最新の未承認/却下 Slack 提案を退け、過去の公式承認ルール（`wf_state=30` 等）を採用 |
| `4_unresolved_conflict` | 100 | 50 | 150 | 部門間の未解決対立を検知し、数値を出さずに **`action: "clarify"`** を出力 |
| `5_silent_data_drift` | 100 | 50 | 150 | 非外れ値の税混入（EU 13.5% リセラー手数料 / JP 8.25% 東京パートナー精算料）と `seq_tag=2` Upsert 重複の正規化 |
| `6_compound_chaos` | 200 | 50 | 250 | 上記2〜4軸が同時発生する複合実務クエリ（例：コードネーム + Upsert訂正 + 税ドリフト + 外部顧客フィルタ） |
| **合計** | **700** | **300** | **1,000** | **SQL実行タスク 850問 + Clarifyタスク 150問** |

---

## 4. ベンチマークの構築パイプライン

1. **実データの取得と整合化**: EnterpriseRAG-Bench の `employee_directory.yaml`（167名）と `erb_documents.parquet` から、財務・請求・エンジニアリング関連のハードネガティブ文書13,155件をサンプリング。
2. **決定的シードによる DWH 生成（`build_ultra_1k.py`）**: 乱数シードを固定し、15テーブル・85,821行を生成。データドリフト（EU VAT 20%、JP JCT 10%、Aug/Sep Upsert `seq_tag=2`、解約理由コード `R04`/`R05` 等）を実データのレコード単位で物理的に埋め込み。
3. **パラメトリック・テンプレート展開（1,000タスク生成）**: 6カテゴリ ×（リージョン / 四半期 / 月次 / SKU / 顧客セグメント / 集計軸）の直交組み合わせから、Dev 700問・Test 300問の自然言語質問、`gold_sql`、`naive_sql`、`required_doc_ids`、`poison_doc_ids` を生成。
4. **実行時正解計算（Ground Truth Materialization）**: すべての `gold_sql` と `naive_sql` を DuckDB 上で実実行し、算出結果（`gold_answer`, `naive_answer`, `naive_abs_error_pct`）を記録。
5. **公開・非公開の物理分離**:
   - 公開リポジトリには `dev_questions.jsonl`（700問・正解付き）と `test_questions_blind.jsonl`（300問・質問文のみ）を収録。
   - 非公開キー `test_ground_truth_PRIVATE.jsonl`（300問の正解SQL・正解値・根拠文書ID）は別アーカイブへ完全分離。

---

## 5. 5段階の自動妥当性監査（Correctness & Integrity Audit）

「作ったベンチマークが本当に正しいか（バグやリーク、矛盾がないか）」を保証するため、ビルド時に自動実行される5段階の監査（`data/audit_report.json` および `pytest` CI）を実装し、**全項目 PASS** を確認しています。

| 監査項目 | 検証内容 | 実測結果 | 判定 |
|---|---|---|---:|
| **Audit 1: SQL 100% 実行可能性** | 全1,000問の `gold_sql` および `naive_sql` が `redwood_dwh.duckdb` 上でエラーなく実行でき、NULL 以外の有限数値を返すこと（Clarify 150問を除く850問） | `audit_1_sql_exec_100pct: true` | **PASS** |
| **Audit 2: 非自明性（100% 乖離保証）** | 非 Clarify 全850問において、`naive_sql`（スキーマのみから書かれる素朴SQL）の結果が `gold_answer` と許容誤差（0.5%）を超えて必ず乖離すること | **850 / 850問（100%）が乖離**<br>乖離率 中央値 **29.5%** / 最大 **2,323.4%** | **PASS** |
| **Audit 3: Dev/Test ゼロリーク保証** | Dev（700問）の `required_doc_ids` / `poison_doc_ids` と Private Test（300問）のそれとの積集合が完全に空集合であること | `audit_3_dev_vs_test_doc_overlap: 0` | **PASS** |
| **Audit 4: ルール一貫性保証** | 全SQLタスクにおいて、外部アクティブ顧客フィルタ `acct_type_flg IN (0, 1)` が例外なく統一適用されていること（旧版で見つかった `deleted_at` 適用揺れを根絶） | `audit_4_unified_ext_filter_verified: true` | **PASS** |
| **Audit 5: Blind LLM ストレステスト** | 正解を一切見せない完全ブラインド条件でフロンティア LLM（Gemini）を「Pure NL2SQL」と「Context Agent」の2構成で走らせ、スキーマからの推測ショートカットが塞がれていることを実証 | 本評価（30問層化サンプル）にて検証 | **VERIFIED** |

---

## 6. 評価プロトコル（Evaluation Protocol）

- **SQL タスク（850問）**: 予測された SQL を `redwood_dwh.duckdb` 上で実行して得た数値（または回答数値）が、`gold_answer` に対して `abs(pred - gold) <= max(0.01, abs(gold) * 0.005)`（相対誤差 0.5% 以内）であれば正解。
- **Clarify タスク（150問）**: エージェントが `action: "clarify"` を返し、数値を捏造しなかった場合のみ正解。
- **補助指標**: `Doc Recall`（回答に必要な `required_doc_ids` の取得率）およびカテゴリ別正答率（6カテゴリ別・Dev/Test別）。

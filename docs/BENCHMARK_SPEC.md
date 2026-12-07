# Enterprise2SQL-Bench v4.1 — ベンチマーク仕様・環境設計・自動 Red-Team 監査仕様書

本書は **Enterprise2SQL-Bench（仕様 v4.1 / パッケージ v0.0.1）** について、**Organizational Context Chaos の 4 公理の数理的実装**、**15 テーブル不透明レガシー DWH（23,043 行）と文書コーパス（標準オフライン 5,000 文書 / フルモード 50,000 文書）の決定論的構築**、**24 独立ポリシークラスタ（Dev 12 クラスタ・240 問 / Public OOD 12 クラスタ・240 問）**、および **5 種の強化自動 Red-Team 攻撃者＋整合性監査（`make audit` / `e2s-bench redteam`）** を体系的にまとめた技術仕様書です。

---

## 1. ベンチマークの目的と 4 公理（Organizational Context Chaos）

従来の Text-to-SQL ベンチマーク（Spider / BIRD 等）の多くは、英語で意味が自明なカラム名と DB スキーマだけで完結する正解を前提としています。現実の企業データウェアハウス（DWH）では、以下の **4 つの構造的公理** により Pure NL2SQL、静的コンテキストグラフ、および単発 RAG が破綻します。

1. **公理 1（スキーマ非識別性 / Schema Non-Identifiability）**:
   `amt_a`, `amt_b`, `amt_c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')`, `cause_cd IN ('C01'..'C05')` のように、スキーマ名・コード値・テーブル統計分布のみからは業務定義・控除係数・除外対象を統計的に復元不能。
   - **v4.1 の強化**: 重尾対数正規分布＋**地域×月別の独立マクロ季節性**＋シャッフル顧客 ID＋全 8 ファクトテーブルでの全フラグ値 `{0,1,2,9}` 活性＋サンプル行ショートカット遮断（`tbl_fin_adj_log` 先頭 2 行 `[10, 90]`）＋DB 単体分類不能な非インシデント加算 `seq_tag=2` 行（3,497 行、日次分類 F1 = `0.2065`・イベント比分類 F1 = `0.1690`）＋不透明 GPU 障害コード（`C01..C05`）を導入し、36 種の統計比および **対数線形固定効果 DiD OLS（`acct+sku+month FE` および `ccy+sku+month FE`）** 攻撃を自動 Red-Team CI で機械的に遮断（最小誤差 12.4%〜53.7%）。
2. **公理 2（語彙的非結合性 / Lexical Disjointness: Unknown-Unknowns）**:
   質問文と必須の隠れ制約文書との間に、**標準 NLTK 179 英語ストップワードのみを除外した SQLite FTS5 `porter unicode61` 実トークン** ベースでの語幹重複が **0 件**（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）。生質問での Top-5 BM25 および Top-5 TF-IDF 検索ヒット率 0/220、質問文の物理 DB コードリーク 0 件を CI で強制し、さらに **`dim_emp` の役員・担当者名のみによる完全非オラクル検索**（隠し文書固有のキーワードゼロ）で全 11 公理 2 クラスタが Top-5 に到達可能（Discoverable）であることを検証。また全コホート型隠しポリシーに明示的ドメインスコープを付与し、他クラスタとのポリシー矛盾をゼロ化。
3. **公理 3（時間・権限の非単調性 / Temporal-Authority Non-Monotonicity）+ 正の時間順序（Executive Supersession）コントロール**:
   最新タイムスタンプの文書が未承認の一般社員ノートであり、**過去の正式承認ルール（CFO / 部門長決裁）** が実効ポリシーとして優先される（最新文書オラクル正答率 **0.0%**, 0/120 問）。さらに `"Binding"` のようなテンプレート手がかり語と本文中のインライン役職カッコ書き（`(VP ...)`, `(Junior ...)`）を全廃し、`dim_emp`（シャッフル済み `emp_cd`・多様な入社日・プレースホルダ 0 件）との結合を必須化。同時に **「古い役員暫定案を新しい正式役員裁定が上書きする正の時間順序コントロール」**（`dev_c09`, `ood_c10`, 計 40 問）を配置し、素朴な最古文書オラクルの正答率も **0.0%（0/40 問）** となることを CI で保証。
4. **公理 4（組織的決定不能性 / Organizational Undecidability）+ 解決済み対立コントロール**:
   同格の VP 2 名が相反する業務定義を多様なチャネル（Confluence / Slack / Fireflies / Gmail）で主張したまま未決裁で並存するタスクでは、数値を捏造せず `action: "clarify"` を返すことが唯一の正解。`Re:` スレッド形式や未解決メタ表現（`"pending leadership review"`, `"still need executive alignment"` 等）および定型接頭辞（`"Executive Ruling:"`）を全廃し、キーワード攻撃者 F1 = **`0.000`** および Zero-LLM 構造攻撃者（Gmail `Re:` タイトル重複）F1 = **`0.000`** を CI で強制。

---

## 2. 環境構成（15 テーブル DuckDB DWH + FTS5 企業文書コーパス）

### 2.1 不透明レガシー DWH（`artifacts/redwood_dwh.duckdb`：15 テーブル・23,043 行、`--seed 42` で `CANONICAL_DWH_SEED = 20251201` による完全決定論的再現）

| テーブル名 | 主な役割・特徴 |
|---|---|
| `dim_acct` | 160 社（ID 順序を完全シャッフル済み）。`rgn_cd IN ('US','EU','JP','APAC')`、`acct_type_flg IN (0,1,2,9)` 全値活性。全社名にリアルな合成法人名を使用（`Org_NNN` ゼロ）。 |
| `dim_cal` | 2025 年日次カレンダー（365 行）。 |
| `dim_emp` | 167 名の完全シャッフル済み社員マスタ（役員・主要メンバー＋リアルな合成一般社員、多様な入社日、`EMP_001..020` 偏在・プレースホルダ 0 件）。 |
| `dim_fx` | 静的為替マスタ（USD / EUR / JPY / SGD）。遡及 FX カラー・シンガポール GST グロスアップ等の例外は文書側のみに存在。 |
| `mst_sku` | 汎用名のみの SKU マスタ（`SKU_203` の `cls_cd='MLR'` により `cls_cd='API'` ショートカットを遮断）。社内コードネームは非構造化文書側にのみ存在。 |
| `tbl_inv_hdr` | 請求ヘッダ。`sts_cd`（`P1`/`V9`）、`amt_a`（グロス）、`amt_b`（クレジット相殺）、`amt_c`（控除不可の社内ボーナス引当金）。 |
| `tbl_chg_ev_v2` | メーター課金イベント（重尾 Log-Normal 分布＋地域×月別マクロ季節性）。3,497 行の**正当な加算 `seq_tag=2` 行**と、特定障害ウィンドウのみ発生する**重複リプレイ `seq_tag=2` 行**が DB 単体で分類不能な分布で混在。 |
| `tbl_chg_ev_v1` | 旧課金パイプライン互換テーブル（2024 年アーカイブ）。 |
| `tbl_fin_adj_log` | オフ台帳会計調整ログ。全 4 フラグ値 `{0,1,2,9}`・全 4 `wf_state IN (10,20,30,90)` 活性、先頭 2 行 `[10, 90]`、`memo` は不透明チケット番号（`FIN-ADJ-*`）のみ。 |
| `tbl_sub_hist` | サブスクリプション履歴（`sub_sts`, `end_rsn_cd IN ('R01'..'R05')`, `mrr_val`）。 |
| `tbl_tok_log` | API トークン消費ログ（`tok_in`, `tok_out`）。 |
| `tbl_crm_pipe` | パイプライン商談テーブル（営業 vs マーケティングの未決裁定義対立対象）。 |
| `tbl_gpu_inc` | GPU インシデント・SLA ダウンタイムログ（不透明障害コード `C01..C05`、`C05` が計画メンテナンス）。 |
| `tbl_mkt_tch` | マーケティング施策タッチポイント（解決済み対立＋正の時間順序コントロール対象）。 |
| `tbl_sup_tkt` | サポートチケット履歴（負荷テスト除外・未決裁対立対象）。 |

### 2.2 企業文書コーパス（`artifacts/corpus_v2_fts.sqlite`）
- **ドメイン・カオス文書（`data/chaos_docs.jsonl`：53 文書）**: Slack / Gmail / Confluence / HubSpot / Fireflies / GitHub 等の多様な社内ソース形式。全文書に匿名 **SHA-256** ID（`doc_<12-hex>`）を付与し、本文中に SQL 構文・物理テーブル名・インライン役職カッコ書きを一切含まない（CI で機械検証）。
- **オフライン標準モード（`--mode quick`、デフォルト 5,000 文書）**: 53 件のカオス文書＋決定論的に生成した 4,947 件の現実的な企業ノイズ文書。約 2 秒で再構築可能であり、全 5 種の強化 Red-Team 攻撃を突破することを確認済み。
- **フルモード（`--mode full`、50,000 文書）**: `onyx-dot-app/EnterpriseRAG-Bench`（MIT・コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`・Parquet SHA-256 `6b0747bf...` 固定検証、実スキーマ `doc_id, source_type, title, content`）の 49,947 実文書へ 53 カオス文書をオーバーレイ。
- **検索・DWH ツール制限**: エージェントは `RestrictedSearchTool`（Top-5 BM25 キャップ・生 SQLite / FTS5 シャドウテーブル / 大文字小文字 `ALL` 走査禁止）および `ReadOnlyDWH`（`read_only=True`・`threads=1` 決定論的浮動小数点集約・DuckDB ネイティブ AST 単一 `SELECT`/`EXPLAIN` 検証・`query()`/`query_table()`/`json_execute_serialized_sql()`/`EXPLAIN ANALYZE`/`PREPARE`/`EXECUTE` 等の全バイパス遮断・タイムアウト・行数上限）経由でのみアクセス可能。

---

## 3. 480 タスク・24 独立ポリシークラスタ構成（100% 公開・重複ゼロ）

従来の v3.x に存在したテンプレート複製サフィックス（`(ref #k)`）を完全撤廃し、**全 400 SQL タスクで 400/400 ユニーク `gold_sql`**（両 Split とも `SUM`/`COUNT`/`AVG`/`MAX`/`GROUP BY`/`CASE WHEN` を包含）・**全 480 タスクでシャッフル ID** を採用しています。

| Split | タスク数 | SQL 問 | Clarify 問 | ポリシークラスタ（各 20 問 × 12 クラスタ） | `context_graph.json` 収録 |
|---|---:|---:|---:|---|---|
| **`dev`** (`data/dev_questions.jsonl`) | 240 | 200 | 40 | `dev_c01`–`dev_c12`（エスクロー免除、テリトリー再編、EU 13.5% チャネル手数料、8月 Kafka リプレイ、コードネーム SKU、Q3 会計調整、Q3 False Recency 売上/解約、解決済みマーケ帰属＋正の時間順序、GPU SLA `C05`、パイプライン/サポート未決裁対立） | あり（Dev 専用・`schema_semantics` は中立コード辞書のみ） |
| **`test_ood_public`** (`data/test_ood_questions.jsonl`) | 240 | 200 | 40 | `ood_c01`–`ood_c12`（Q2 M&A 売却 ASC 205-20、9月財務 FX カラー、DevRel ハッカソン昇格コホート、東京 GW リプレイ、Q1 シンガポール GST 9.0% グロスアップ、負荷テストテナント除外、Q2/Q1 False Recency 売上/解約/調整、解決済み API コードネーム＋正の時間順序、Active MRR/Compute Token 未決裁対立） | **なし（ゼロリーク）** |
| **合計** | **480** | **400** | **80** | **24 独立クラスタ（Dev ∩ OOD ポリシー文書 = 0）** | — |

---

## 4. 整合性監査 & 5 種強化自動 Red-Team CI 検証結果（`data/audit_report.json`）

| 監査・Red-Team 項目 | 検証基準 | v4.1 実測結果 |
|---|---|---|
| **SQL 実行性 & 一意性** | 全 400 SQL タスクの `gold_sql` が一意かつ DuckDB 実行結果と $\le 10^{-2}$ 一致 | **400 / 400 PASS** |
| **忠実な素朴 SQL 乖離** | 全 400 SQL タスクで素朴 SQL が $>0.5\%$ 乖離 | **400 / 400 PASS**（中央値 **56.43%** / 最大 **683.73%**） |
| **Leave-One-Rule-Out アブレーション** | 各複合ルールの任意 1 要素欠落でも $>0.5\%$ 乖離 | **400 / 400 PASS**（中央値 **17.22%**） |
| **Dev/OOD ポリシー文書ゼロ重複 & グラフ隔離** | `Dev ∩ OOD = 0`、匿名 SHA-256 ID、SQL/テーブル名/インライン役職非含有、`context_graph.json` 中立化・OOD リーク 0 | **PASS** |
| **Red-Team 1a（DB 統計倍率＋固定効果 DiD OLS 攻撃）** | 36 通りの比＋2 種の対数線形 DiD OLS（`acct+sku+month FE`, `ccy+sku+month FE`）すべて誤差 $>1.0\%$（OLS 誤差 12.4%〜53.7%） | **PASS（0 突破）** |
| **Red-Team 1b（周期性・全 8 テーブル網羅・DB リプレイ分類）** | 周期性攻撃精度 20.0%、全 8 テーブル `{0,1,2,9}` 活性、`tbl_fin_adj_log` 先頭 `[10, 90]`、シャッフル `dim_emp`、不透明 GPU `C01..C05`、加算 `seq_tag=2` 3,497 行、日次リプレイ分類 F1 `0.2065`・イベント比分類 F1 `0.1690` | **PASS** |
| **Red-Team 2（厳密公理 2 検索攻撃）** | 標準 NLTK 179 ストップワード除外での FTS5 Porter 重複 0/220、生質問 BM25/TF-IDF Top-5 ヒット 0/220、質問コードリーク 0、`dim_emp` 氏名のみの完全非オラクル検索で全 11 クラスタ Top-5 発見可能 | **PASS** |
| **Red-Team 3（最新・最古双方向オラクル攻撃）** | 公理 3 全 120 問で最新オラクル正答率 **0.0%**、正の時間順序コントロール全 40 問で最古オラクル正答率 **0.0%**、`"Binding"` 手がかり 0 件、インライン役職 0 件 | **PASS（0.0% / 0.0%）** |
| **Red-Team 4（キーワード＆構造 Clarify 攻撃）** | 質問リーク語・未解決メタ表現・サフィックス 0 件、キーワード攻撃 F1 `0.000`、Zero-LLM Gmail `Re:` 構造攻撃 F1 `0.000` | **PASS（F1=0.000）** |

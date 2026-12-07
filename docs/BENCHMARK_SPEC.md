# Enterprise2SQL-Bench v4.0 — ベンチマーク仕様・環境設計・自動 Red-Team 監査仕様書

本書は **Enterprise2SQL-Bench（仕様 v4.0 / パッケージ v0.0.1）** について、**Organizational Context Chaos の 4 公理の数理的実装**、**15 テーブル不透明レガシー DWH（20,610 行）と文書コーパス（標準オフライン 5,000 文書 / フルモード 50,000 文書）の決定論的構築**、**24 独立ポリシークラスタ（Dev 12 クラスタ・240 問 / Public OOD 12 クラスタ・240 問）**、および **5 種の自動 Red-Team 攻撃者＋整合性監査（`make audit` / `e2s-bench redteam`）** を体系的にまとめた技術仕様書です。

---

## 1. ベンチマークの目的と 4 公理（Organizational Context Chaos）

従来の Text-to-SQL ベンチマーク（Spider / BIRD 等）の多くは、英語で意味が自明なカラム名と DB スキーマだけで完結する正解を前提としています。現実の企業データウェアハウス（DWH）では、以下の **4 つの構造的公理** により Pure NL2SQL、静的コンテキストグラフ、および単発 RAG が破綻します。

1. **公理 1（スキーマ非識別性 / Schema Non-Identifiability）**:
   `amt_a`, `amt_b`, `amt_c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')` のように、スキーマ名・コード値・テーブル統計分布のみからは業務定義・控除係数・除外対象を統計的に復元不能。
   - **v4.0 の強化**: 重尾対数正規分布＋月次マクロ季節性＋シャッフル顧客 ID＋全フラグ値活性＋非インシデント加算 `seq_tag=2` 行（970 行）を導入し、DB 統計比や ID 周期性によるショートカット攻撃を自動 Red-Team CI で機械的に遮断。
2. **公理 2（語彙的非結合性 / Lexical Disjointness: Unknown-Unknowns）**:
   質問文と必須の隠れ制約文書との間に、**標準 NLTK 179 英語ストップワードのみを除外した SQLite FTS5 `porter unicode61` 実トークン** ベースでの語幹重複が **0 件**（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）。生質問での Top-5 BM25 および Top-5 TF-IDF 検索ヒット率 0/220 を CI で強制し、さらに現実の組織発見パス（DWH 異常値検査・部署/役員名探索・関連ポリシー連鎖）による到達可能性（Discoverability）も検証。
3. **公理 3（時間・権限の非単調性 / Temporal-Authority Non-Monotonicity）**:
   最新タイムスタンプの文書が未承認・却下提案（または後続の誤解釈 Slack 投稿）であり、**過去の正式承認ルール（CFO / 監査役 / 部門長決裁）** が実効ポリシーとして優先される。素朴な最新文書オラクルの正答率が **0.0%（0/120 問）** となることを Red-Team CI で保証。
4. **公理 4（組織的決定不能性 / Organizational Undecidability）+ 解決済み対立コントロール**:
   同格の VP 2 名が相反する業務定義を主張したまま未決裁で並存するタスクでは、数値を捏造せず `action: "clarify"` を返すことが唯一の正解。さらに、**「一度は VP 間で対立したが上位役員（CFO/COO）の裁定で解決済みのコントロールクラスタ」**（`dev_c09`, `ood_c10`）を両 Split に配置し、安易なキーワード反応型 Abstention を `Clarify_Precision` で厳格に罰する（キーワード攻撃者の Clarify F1 = `0.000`）。

---

## 2. 環境構成（15 テーブル DuckDB DWH + FTS5 企業文書コーパス）

### 2.1 不透明レガシー DWH（`artifacts/redwood_dwh.duckdb`：15 テーブル・20,610 行、`--seed 42` で完全決定論的再現）

| テーブル名 | 主な役割・特徴 |
|---|---|
| `dim_acct` | 160 社（ID 順序を完全シャッフル済み）。`rgn_cd IN ('US','EU','JP','APAC')`、`acct_type_flg IN (0,1,2,9)` 全値活性。全社名にリアルな合成法人名を使用。 |
| `dim_cal` | 2025 年日次カレンダー（365 行）。 |
| `dim_emp` | 役員・主要メンバーおよび決定論的合成社員マスタ（部署・役職・メール）。 |
| `dim_fx` | 静的為替マスタ（USD / EUR / JPY / SGD）。遡及 FX カラー・VAT リベート等の例外は文書側のみに存在。 |
| `mst_sku` | 汎用名のみの SKU マスタ。社内コードネームは非構造化文書側にのみ存在。 |
| `tbl_inv_hdr` | 請求ヘッダ。`sts_cd`（`P1`/`V9`）、`amt_a`（グロス）、`amt_b`（クレジット相殺）、`amt_c`（控除不可の社内ボーナス引当金）。 |
| `tbl_chg_ev_v2` | メーター課金イベント（重尾 Log-Normal 分布＋月次季節性）。970 行の**正当な加算 `seq_tag=2` 行**と、特定障害ウィンドウのみ発生する**重複リプレイ `seq_tag=2` 行**が混在。 |
| `tbl_chg_ev_v1` | 旧課金パイプライン互換テーブル。 |
| `tbl_fin_adj_log` | オフ台帳会計調整ログ。`wf_state IN (10,20,30,90)` 全値活性、`memo` は不透明チケット番号のみ。 |
| `tbl_sub_hist` | サブスクリプション履歴（`sub_sts`, `end_rsn_cd IN ('R01'..'R05')`, `mrr_val`）。 |
| `tbl_tok_log` | API トークン消費ログ（`tok_in`, `tok_out`）。 |
| `tbl_crm_pipe` | パイプライン商談テーブル（営業 vs 経理の未決裁定義対立対象）。 |
| `tbl_gpu_inc` | GPU インシデント・SLA ダウンタイムログ。 |
| `tbl_mkt_tch` | マーケティング施策タッチポイント（解決済み対立コントロール対象）。 |
| `tbl_sup_tkt` | サポートチケット履歴（未決裁対立対象）。 |

### 2.2 企業文書コーパス（`artifacts/corpus_v2_fts.sqlite`）
- **ドメイン・カオス文書（`data/chaos_docs.jsonl`：51 文書）**: Slack / Gmail / Confluence / HubSpot / Fireflies / GitHub 等の多様な社内ソース形式。全文書に匿名 SHA-1 ID（`doc_<12-hex>`）を付与し、本文中に SQL 構文および物理テーブル名を一切含まない（CI で機械検証）。
- **オフライン標準モード（`--quick`、デフォルト 5,000 文書）**: 51 件のカオス文書＋決定論的に生成した 4,949 件の現実的な企業ノイズ文書。約 2 秒で再構築可能であり、全 5 種の自動 Red-Team 攻撃を突破することを確認済み。
- **フルモード（`--full`、50,000 文書）**: `onyx-dot-app/EnterpriseRAG-Bench`（MIT・コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`・Parquet SHA-256 `6b0747bf...` 固定検証）の 49,949 実文書へ 51 カオス文書をオーバーレイ。
- **検索ツール制限**: エージェントは `RestrictedSearchTool`（Top-5 BM25 キャップ・生 SQLite 走査禁止）および `ReadOnlyDWH`（`read_only=True`・DuckDB ネイティブ AST 単一 `SELECT`/`EXPLAIN` 検証・タイムアウト・行数上限）経由でのみアクセス可能。

---

## 3. 480 タスク・24 独立ポリシークラスタ構成（100% 公開・重複ゼロ）

従来の v3.x に存在したテンプレート複製サフィックス（`(ref #k)`）を完全撤廃し、**全 400 SQL タスクで 400/400 ユニーク `gold_sql`**・**全 480 タスクでシャッフル ID** を採用しています。

| Split | タスク数 | SQL 問 | Clarify 問 | ポリシークラスタ（各 20 問 × 12 クラスタ） | `context_graph.json` 収録 |
|---|---:|---:|---:|---|---|
| **`dev`** (`data/dev_questions.jsonl`) | 240 | 200 | 40 | `dev_c01`–`dev_c12`（エスクロー免除、テリトリー再編、EU 13.5% チャネル手数料、8月 Kafka リプレイ、コードネーム SKU、Q3 会計調整、Q3 False Recency 売上/解約、解決済みマーケ帰属、GPU SLA、パイプライン/サポート未決裁対立） | あり（Dev 専用） |
| **`test_ood_public`** (`data/test_ood_questions.jsonl`) | 240 | 200 | 40 | `ood_c01`–`ood_c12`（Q2 M&A 売却 ASC 205-20、9月財務 FX カラー、DevRel ハッカソン昇格コホート、東京 GW リプレイ、Q1 APAC GST リベート、負荷テストテナント除外、Q2/Q1 False Recency 売上/解約/調整、解決済み API コードネーム、Active MRR/Compute Token 未決裁対立） | **なし（ゼロリーク）** |
| **合計** | **480** | **400** | **80** | **24 独立クラスタ（Dev ∩ OOD ポリシー文書 = 0）** | — |

---

## 4. 整合性監査 & 5 種自動 Red-Team CI 検証結果（`data/audit_report.json`）

| 監査・Red-Team 項目 | 検証基準 | v4.0 実測結果 |
|---|---|---|
| **SQL 実行性 & 一意性** | 全 400 SQL タスクの `gold_sql` が一意かつ DuckDB 実行結果と $\le 10^{-6}$ 一致 | **400 / 400 PASS** |
| **忠実な素朴 SQL 乖離** | 全 400 SQL タスクで素朴 SQL が $>0.5\%$ 乖離 | **400 / 400 PASS**（中央値 **65.76%** / 最大 **1,235.70%**） |
| **Leave-One-Rule-Out アブレーション** | 各複合ルールの任意 1 要素欠落でも $>0.5\%$ 乖離 | **400 / 400 PASS**（中央値 **16.25%**） |
| **Dev/OOD ポリシー文書ゼロ重複 & グラフ隔離** | `Dev ∩ OOD = 0`、匿名 ID、SQL/テーブル名非含有、`context_graph.json` OOD リーク 0 | **PASS** |
| **Red-Team 1a（DB 統計倍率推定攻撃）** | 36 通り（6 通貨ペア × 6 統計量）すべて誤差 $>0.5\%$（最小誤差 1.38%） | **PASS（0 突破）** |
| **Red-Team 1b（ID 周期性・フラグ網羅・加算 `seq_tag=2`）** | 周期性攻撃精度 20.0%（閾値 $\le 35\%$）、全フラグ活性、加算 `seq_tag=2` 970 行 | **PASS** |
| **Red-Team 2（厳密公理 2 検索攻撃）** | 標準 NLTK ストップワード除外での FTS5 Porter 重複 0/220、生質問 BM25/TF-IDF Top-5 ヒット 0/220、全クラスタ発見可能 | **PASS** |
| **Red-Team 3（最新文書オラクル攻撃）** | 公理 3 全 120 問に対する最新タイムスタンプ優先オラクルの正答率 0.0% | **PASS（0.0%）** |
| **Red-Team 4（キーワード Clarify 攻撃）** | 質問文リーク語 0 件、サフィックス 0 件、キーワード攻撃者の Clarify F1 = 0.000 | **PASS（F1=0.000）** |

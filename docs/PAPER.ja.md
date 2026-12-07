# Enterprise2SQL-Bench: 組織コンテキスト・カオス下におけるデータ分析 AI エージェントの評価ベンチマーク

**仕様バージョン**: v4.2（強化 Red-Team 検証済み） | **パッケージ版**: `v0.0.1` | **ライセンス**: MIT | **LaTeX ソース**: [`paper/main.tex`](../paper/main.tex) | **English Version**: [`docs/PAPER.md`](./PAPER.md)

---

## 概要（Abstract）

Spider や BIRD に代表される従来の Text-to-SQL ベンチマークは、意味が自明なカラム名とデータベース内で完結する正解を前提としている。しかし実企業のデータ分析現場では、**(i) 固定効果計量経済回帰（DiD OLS）ですら復元不能な不透明スキーマ**、**(ii) 質問文と非ストップワード語幹重複・`MM/DD` 日付展開 BM25 ヒットがともに完全ゼロの「未知の未知（Unknown-Unknowns）」**（ドメインスコープ化された M&A 売却、エスクロー免除、遡及 FX カラー、シンガポール GST コネクタグロスアップ、リプレイ障害等）、**(iii) 最新文書が未承認の一般社員ノートである一方、上位役員の正式裁定が旧暫定案を上書きするコントロールと中立的な語彙バランス（3/6 対 3/6）を併設し、時間順序も Zero-DB タイトル語彙選択も破綻する時間・権限の非単調性**、**(iv) 多様なチャネルにまたがる同格 VP 間の未決裁対立（`clarify` 必須）と解決済み対立コントロール・構造ディストラクタ**という 4 軸の **Organizational Context Chaos（組織コンテキスト・カオス）** により、従来手法が構造的に破綻する。

本論文では、15 テーブル不透明 DuckDB DWH（**23,043 行**、地域×月別マクロ季節性付き重尾 Log-Normal 分布および DB 単体識別不能な非インシデント加算 `seq_tag=2` 3,497 行）と、匿名 **SHA-256** 企業文書 **55 件**（SQL 構文・物理テーブル名・インライン役職表記ゼロ）を 5,000 文書オフライン／50,000 文書 `EnterpriseRAG-Bench`（MIT ライセンス・コミット `69916e31c68a` 固定）へ埋め込んだ完全公開・決定論的再現ベンチマーク **Enterprise2SQL-Bench v4.2（パッケージ `v0.0.1`）** を提案する。24 独立ポリシークラスタ（`dev` 12 クラスタ 240 問＋完全分離 `test_ood_public` 12 クラスタ 240 問、400/400 ユニーク `gold_sql`）は 5 種の強化 Red-Team 攻撃者により CI で常時検証される。

ステップ上限を公平に統一した（`max_steps=8`・OOD ヒントゼロ・`EMP_020` 事前注入ゼロ）6 参照構成 × 3 モデル階層（**Gemini Flash-Lite / Flash / Pro**）の **計 1,176 問のクリーン実評価** から、以下の 3 つの主要知見が得られた。
1. **静的 Dev コンテキストグラフの壊滅的 OOD 崩壊と単発 RAG の二重の壁**: Gemini Flash（Dev $`N=60`$ vs. OOD $`N=60`$）において、Static Dev Context Graph は Dev で **93.3%** [84.1, 97.4] を達成する一方、未知 OOD で **25.0%** [15.8, 37.2] へと **$`\Delta_{\text{OOD}} = +68.3\text{ pp}`$**（Task CI $`[+55.0, +80.0]`$、Cluster CI $`[+40.0, +91.7]`$）暴落した。また単発の Naive BM25 RAG と Multi-Query Hybrid RAG はいずれも **41.7%**（公理 2 **0.0%**、`dim_emp` 未照会による公理 3 **66.7%**）で完全停止した。
2. **公平なマルチターン探索によるタスク・クラスタ両水準で有意な OOD 回復と残存ヘッドルーム**: 同一 `max_steps=8` 条件で、Flash 上の ReAct は **76.7%**（公理 2 **56.7%**）、Adaptive Context Graph は **83.3%**（公理 2 **66.7%**、Dev **98.3%**）へ到達し、Gemini Pro Adaptive は同一 OOD-24 で **87.5%**（公理 2 **75.0%**）まで単調伸長した（Static / BM25 に対しタスク Holm 検定・クラスタ符号検定の双方で有意）一方、部門横断の Unknown-Unknowns（Security & Trust、DevRel、Legal M&A）により **12.5%〜25.0%** の未飽和余地が残存した。
3. **軽量モデルの能力閾値と `dim_emp` 権限照合ギャップ**: **Flash-Lite** は全 6 構成で公理 2 正答率 **0.0%〜3.3%**（最大 45.0% OOD-60）の明確な能力壁に直面し、語彙バランス強化と役職表記排除により単発 RAG の公理 3 正答率は **20.0%〜46.7%** へ低下する一方、`dim_emp` を SQL 照会するマルチターンエージェントは **80.0%〜93.3%** へ回復した。

---

## 1. 定式化：Definition 1（Organizational Context Chaos）

不透明な物理スキーマ $`\mathcal{S}(\mathcal{D})`$ をもつ企業 DWH $`\mathcal{D}`$ と、タイムスタンプ $`t_i`$・組織権限ランク $`\alpha_i`$（`dim_emp` との結合でのみ確定）・チャネル $`s_i \in \{\text{Slack}, \text{Gmail}, \text{Confluence}, \text{HubSpot}, \text{Fireflies}, \text{GitHub}\}`$ をもつ企業文書群 $`\mathcal{K}`$ を考える。

**Definition 1（Organizational Context Chaos）**: 業務分析クエリ $`q`$ は、正当な実行可能 SQL $`\psi^*(q)`$ または必須の明確化確認 $`a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}`$ の決定において以下の 4 公理の 1 つ以上を満たすとき、組織コンテキスト・カオスを呈すると定義する。
- **公理 1（スキーマ非識別性 / Axiom 1）**: スキーマ名・サンプル行・周辺統計比・対数線形固定効果 DiD OLS・DB 単体リプレイ分類器のいずれからも $`\psi^*(q)`$ を識別できず、忠実なスキーマ単独 SQL は正解から $`>0.5\%`$ 乖離する。
- **公理 2（語彙的非結合性 / Axiom 2: Unknown-Unknowns）**: 任意 1 ルール欠落で $`>0.5\%`$ 乖離するドメインスコープ済み隠し文書 $`R^*_{\mathrm{hidden}}(q)`$ が存在し、FTS5 `porter unicode61` トークン化＋正規化 153 語幹 NLTK 英語ストップワード除外で $`\mathrm{Lex}_{\mathrm{FTS5}}(q) \cap \mathrm{Lex}_{\mathrm{FTS5}}(R^*_{\mathrm{hidden}}(q)) = \emptyset`$ を満たす（生質問 BM25 / TF-IDF / `MM/DD` カレンダー日付展開 BM25 Top-5 ヒット率すべて 0/220）一方、公開 `dim_emp` の役員氏名検索で全クラスタが Top-5 に到達可能。
- **公理 3（時間・権限の非単調性＋正の時間順序コントロール＋語彙中立化 / Axiom 3）**: False Recency 群では最新文書 $`d_{\mathrm{latest}}`$ が未承認の一般社員ノートであり過去の正式役員ルール $`d^*`$ が優先され、かつ 6 ペアすべてでタイトル／本文語彙手がかりを 3/6 対 3/6 に均等化して Zero-DB 語彙分類器を破綻させる。同時に正の時間順序コントロール群では新しい役員正式裁定が古い暫定案を上書きし、「常に最新」「常に最古」の双方のショートカットを破綻させる。
- **公理 4（組織的決定不能性＋解決済みコントロール＋構造ディストラクタ / Axiom 4）**: 同格 VP 2 名が多様なチャネルで相反する定義を主張したまま未決裁で並存し、文書数・時間差 $`\{n_{\mathrm{docs}}, |\Delta t|\}`$ も SQL クラスタと重畳するため Zero-LLM 構造分類器が破綻する（`action="clarify"` 必須）。上位役員裁定で解決済みのコントロールクラスタでは `action="sql"` が厳格に要求される。

---

## 2. 環境設計・24 独立クラスタ・5 種強化 Red-Team CI

- **15 テーブル不透明 DuckDB DWH**（`artifacts/redwood_dwh.duckdb`, 23,043 行, `--seed 42` $`\mapsto`$ `CANONICAL_DWH_SEED = 20251201`, 合成 SaaS 企業 *Redwood Inference*）：完全シャッフル済み `dim_acct`（160 社）および `dim_emp`（167 名・プレースホルダ 0 件・役員最大番号 `130`）、`SKU_203` の `cls_cd='MLR'` 化、地域×月別マクロ季節性付き重尾 Log-Normal 課金、全 8 ファクトテーブルでの全フラグ `{0,1,2,9}` 活性、`tbl_fin_adj_log` 先頭 2 行 `[10, 90]`、不透明 GPU 障害コード `C01..C05`、および 3,497 行の非インシデント加算 `seq_tag=2` 行を実装。
- **55 件の匿名 SHA-256 カオス文書**（`data/chaos_docs.jsonl`）：SQL 構文・物理テーブル名・インライン役職カッコ書き・`"Binding"`/`"Official"`/`"Superseding"` 手がかり・未解決メタ表現をすべて 0 件に排除し、公理 3 ペアの語彙中立化（3/6 vs 3/6）・Clarify/SQL 間の $`\{n_{\mathrm{docs}}, |\Delta t|\}`$ 重畳・全コホート型例外への明示的ドメインスコープを実装。オフライン標準 5,000 文書（`--quick`、全対象カレンダー窓を網羅する 2025 年運用スケジュールログを含む 4,945 背景文書）および `EnterpriseRAG-Bench` 固定コミット `69916e31c68a` による 50,000 文書フルモード（`--full`、1,500 件の Redwood 運用スケジュールログ＋48,445 件の `EnterpriseRAG-Bench` 背景文書で名前空間を明確分離）の両方に対応。
- **480 重複ゼロタスク・24 独立ポリシークラスタ**：`dev`（240 問、`dev_c01`–`dev_c12`、ゼロリーク `data/context_graph.json` 収録）と `test_ood_public`（240 問、`ood_c01`–`ood_c12`、ポリシー文書重複 0・OOD トークンリーク 0）。400/400 ユニーク `gold_sql`（`SUM`/`COUNT`/`AVG`/`MAX`/`GROUP BY`/`CASE WHEN` を両 Split に包含）、400/400 実行一致（$`\le 10^{-2}`$）、400/400 素朴 SQL 乖離（中央値 **56.43%**・最大 **683.73%**）、400/400 アブレーション乖離（中央値 **17.22%**）。
- **5 種強化自動 Red-Team 攻撃者（`e2s-bench redteam`）**：
  1. **Attacker 1a**: 36 統計比（最小誤差 **4.07%**）＋2 種の対数線形固定効果 DiD OLS（誤差 **12.39%〜53.71%**、0 突破）。
  2. **Attacker 1b**: 周期性攻撃精度 **20.0%**、全 8 テーブル全フラグ網羅、`tbl_fin_adj_log` 先頭 `[10, 90]`、シャッフル `dim_emp`、不透明 GPU コード `C01..C05`、DB 単体リプレイ分類器 F1 **0.2065**（日次）・**0.1690**（イベント比）。
  3. **Attacker 2**: 正規化 153 語幹 NLTK Porter 重複 **0/220**、生質問 BM25 / TF-IDF Top-5 ヒット **0/220**、**`MM/DD` 日付展開 BM25 Top-5 ヒット 0/220**、質問コードリーク（`CMP`/`CLU`/`MLR`/`V9`・物理カラム名）0 件、`dim_emp` 氏名のみによる完全非オラクル発見率 **11/11**。
  4. **Attacker 3**: 最新オラクル正答率 **0.0%**（0/120）、最古オラクル正答率 **0.0%**（0/40）、**Zero-DB 語彙タイトル／本文権限分類器の最大正答率 56.25%**（閾値 $`\le 70\%`$）、`"Binding"` 0 件、インライン役職表記 0 件。
  5. **Attacker 4**: リーク語・メタ表現・サフィックス 0 件、キーワード攻撃 F1 **0.000**、Gmail `Re:` 構造攻撃 F1 **0.000**、**Zero-LLM 構造 `{n_docs, |Δt|}`＋タイトルフィルタ掃引最大 F1 0.5270（全体）／0.4762（OOD）**（閾値 $`< 0.60`$）、および **Clarify 両 VP 文書 Top-5 BM25 再現率 100%（80/80）**。

---

## 3. 堅牢評価 SDK・サンドボックス・統計プロトコル

- **`ReadOnlyDWH`**: `read_only=True`・`threads=1` 決定論的浮動小数点集約、DuckDB ネイティブ AST 単一 `SELECT`/`EXPLAIN` 検証、`re.DOTALL` 置換スキャン遮断（`TABLE`, `PIVOT`, `UNPIVOT`, `DESCRIBE TABLE`, `DESC TABLE`, `SUMMARIZE TABLE`）、動的 SQL 関数（`QUERY`, `QUERY_TABLE`, `JSON_EXECUTE_SERIALIZED_SQL`, `JSON_SERIALIZE_PLAN`）・メタデータ／副作用関数（`WHICH_SECRET`, `TRUNCATE_DUCKDB_LOGS`, `WRITE_LOG`, `REGISTER_EXTERNAL_RESOURCE_TYPE`, `CHECKPOINT`, `ADD_PARQUET_KEY`, `ENABLE_PROFILE`/`DISABLE_PROFILE`, `ENABLE_CHECKPOINT_ON_SHUTDOWN`/`DISABLE_CHECKPOINT_ON_SHUTDOWN`）・セッション変更文（`PREPARE`, `EXECUTE`, `DEALLOCATE`, `EXPLAIN ANALYZE`）の完全遮断、および有限値チェック（`math.isfinite`）付きタイムアウト制限。
- **`RestrictedSearchTool`**: 読取専用 FTS5 Top-5 BM25 上限、大文字小文字 `ALL` ワイルドカード・`sqlite_master`・`docs_fts_*` シャドウテーブル遮断。
- **クラスタ考慮統計プロトコル（$`B=10{,}000`$, `seed=42`）**: **Wilson Score 95% CI**、Clopper–Pearson 正確二項 CI、タスク＆ポリシークラスタブロック Bootstrap 95% CI（$`\Delta_{\text{OOD}}`$ のクラスタ CI を含む）、**丸め前精度での Holm–Bonferroni 補正付き正確両側 McNemar 検定**、ポリシークラスタ対応符号検定、全 SQL 分母の厳密 `ex_sql_strict_1e4`（常に $`\le \mathrm{EX}_{\mathrm{sql}}`$）および `sql_exec_rate` を採用。

---

## 4. 実験結果（1,176 問のクリーン実評価）

6 参照構成はすべて OOD ヒントゼロ・`EMP_020` 事前注入ゼロ・`max_steps=8` 統一で実行され、全 22 ランで API エラー 0（Flash・Pro は空 SQL 違反 0、Flash-Lite ReAct の `ood_0015` のみステップ 8 でスキーマ外検索出力となりそのまま誤答計上）を確認した。

![Dev vs. 未知 OOD 汎化性能および 3 階層モデルスケーリング](../assets/fig_main_dev_vs_ood_6way.png)

### 4.1 分布内 Dev-60 vs. Public OOD-60（Gemini Flash）

| アーキテクチャ（Gemini Flash） | Dev 正答率 (95% Wilson CI) | OOD 正答率 (95% Wilson CI) | OOD Cluster CI | $`\Delta_{\text{OOD}}`$ (Task CI) | $`\Delta_{\text{OOD}}`$ Cluster CI | OOD 公理 2 | OOD 誤差中央値 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 0.0% [0.0, 6.0] | [0.0, 0.0] | +0.0 [+0.0, +0.0] | [+0.0, +0.0] | 0.0% | 71.5% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+55.0, +80.0] | [+40.0, +91.7] | 0.0% | 9.0% |
| Naive BM25 RAG + SQL | 41.7% [30.1, 54.3] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +0.0 [-18.3, +18.3] | [-40.0, +38.3] | 0.0% | 22.5% |
| Multi-Query Hybrid RAG | 46.7% [34.6, 59.1] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +5.0 [-13.3, +23.3] | [-33.3, +41.7] | 0.0% | 19.8% |
| ReAct Multi-Hop Agent | 80.0% [68.2, 88.2] | 76.7% [64.6, 85.6] | [53.3, 96.7] | +3.3 [-11.7, +18.3] | [-25.0, +33.3] | 56.7% | 9.1% |
| **Adaptive Context Graph** | **98.3%** [91.1, 99.7] | **83.3%** [72.0, 90.7] | [63.3, 100.0] | +15.0 [+5.0, +25.0] | [-1.7, +35.0] | **66.7%** | 11.0% |

主要な統計検定結果（Flash OOD-60、`m=15` Holm & クラスタ符号検定）：
- **Adaptive vs. Static Dev Graph**: $`+58.3\text{ pp}`$、Holm $`p < 10^{-6}`$、クラスタ符号検定 $`p = 0.00781`$（8 勝 0 敗）。
- **ReAct vs. Static Dev Graph**: $`+51.7\text{ pp}`$、Holm $`p < 10^{-6}`$、クラスタ符号検定 $`p = 0.0391`$（8 勝 1 敗）。
- **Adaptive vs. BM25 / Hybrid RAG**: $`+41.7\text{ pp}`$、Holm $`p < 10^{-6}`$、クラスタ符号検定 $`p = 0.0313`$（6 勝 0 敗）。
- **ReAct vs. BM25 / Hybrid RAG**: $`+35.0\text{ pp}`$、Holm $`p = 7.0 \times 10^{-6}`$、クラスタ符号検定 $`p = 0.0313`$（6 勝 0 敗）。
- **Adaptive vs. 公平条件 ReAct**: OOD-60 では $`+6.7\text{ pp}`$（公理 2 で $`+10.0\text{ pp}`$、5 勝 1 敗、クラスタ 3 勝 1 敗）であり改善傾向を示すものの、$`\alpha=0.05`$ では有意差未達（正確 McNemar $`p = 0.2188`$、Holm $`p = 0.4375`$、クラスタ符号検定 $`p = 0.625`$）。一方 Dev-60 では Adaptive が ReAct を $`+18.3\text{ pp}`$ 上回り有意（正確 $`p = 0.00342`$、Holm $`p = 0.0137`$、クラスタ符号検定 $`p = 0.375`$）。

### 4.2 3 階層モデルスケーリング × コンテキスト構成（同一 OOD-24 & Flash-Lite OOD-60）

| アーキテクチャ | Flash-Lite OOD-24 (Wilson CI / 公理 2) | Flash OOD-24 (Wilson CI / 公理 2) | Pro OOD-24 (Wilson CI / 公理 2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 20.8% [9.2, 40.5] / 0.0% | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% |
| Naive BM25 RAG + SQL | 20.8% [9.2, 40.5] / 0.0% | 41.7% [24.5, 61.2] / 0.0% | 41.7% [24.5, 61.2] / 0.0% |
| ReAct Multi-Hop Agent | 41.7% [24.5, 61.2] / 0.0% | 75.0% [55.1, 88.0] / 50.0% | **83.3%** [64.2, 93.3] / **66.7%** |
| **Adaptive Context Graph** | 33.3% [18.0, 53.3] / 0.0% | 83.3% [64.2, 93.3] / 66.7% | **87.5%** [69.0, 95.7] / **75.0%** |

- **Flash-Lite OOD-60**: 6 構成中 5 構成で公理 2 は **0.0%**、ReAct でも **3.3%**（1/30）に留まった（ReAct **45.0%** [33.1, 57.5], Adaptive **38.3%** [27.1, 51.0], BM25 **30.0%**, Hybrid/Static **23.3%**, Pure **10.0%**）。Flash vs. Flash-Lite（OOD-60）は Adaptive $`+45.0\text{ pp}`$（Holm $`p < 10^{-6}`$、クラスタ符号検定 $`p = 0.00195`$）、ReAct $`+31.7\text{ pp}`$（Holm $`p = 0.000818`$、クラスタ符号検定 $`p = 0.00781`$）。語彙中立化と役職表記排除により、単発 BM25 / Hybrid RAG は公理 3 で **46.7% / 20.0%**・解決済み対立で **40.0% / 20.0%** へ低下する一方、`dim_emp` を SQL 照会するマルチターン構成は **80.0%〜93.3%**（公理 3）・**80.0%**（解決済み対立）を回復した。
- **Pro OOD-24**: マルチターン両構成が単調にスケール。Pro Adaptive は **87.5%**（公理 2 **75.0%**、$`\mathrm{EX}_{\mathrm{sql}}`$ **85.0%**、Clarify F1 **1.000**；Pro Static 比 $`+62.5\text{ pp}`$、Pro 内 $`m=6`$ Holm $`p = 0.000366`$、全階層 $`m=66`$ Holm $`p = 0.00391`$、クラスタ符号検定 $`p = 0.00781`$；Pro BM25 比 $`+45.8\text{ pp}`$、Pro 内 $`m=6`$ Holm $`p = 0.00391`$、全階層 $`m=66`$ Holm $`p = 0.0459`$、クラスタ符号検定 $`p = 0.0313`$）、Pro ReAct は **83.3%**（公理 2 **66.7%**；Pro Static 比 $`+58.3\text{ pp}`$、Pro 内 $`m=6`$ Holm $`p = 0.000610`$、全階層 $`m=66`$ Holm $`p = 0.00708`$、クラスタ符号検定 $`p = 0.0156`$；Pro BM25 比 $`+41.7\text{ pp}`$、Pro 内 $`m=6`$ Holm $`p = 0.00586`$、全階層 $`m=66`$ Holm $`p = 0.0859`$、クラスタ符号検定 $`p = 0.0625`$）。Pro Adaptive vs. Pro ReAct は $`+4.2\text{ pp}`$（$`p = 1.000`$）。

![全 12 未知 OOD クラスタ別正答率ヒートマップ](../assets/fig_ood_cluster_heatmap.png)

### 4.3 実ログに基づくエラー分類（v4.2 Error Taxonomy）

1. **部門横断の組織的盲点（最大ボトルネック）**: Flash Adaptive の OOD-60 誤答 10 問（100%）および Pro Adaptive の OOD-24 誤答 3 問（100%）はすべて公理 2 クラスタ内に集中した（`ood_c06`: Flash Adaptive 0/5・Flash ReAct 1/5・Pro 両構成 0/2、`ood_c03`: Flash Adaptive 2/5・Flash ReAct 1/5・Pro Adaptive 1/2、`ood_c01`: Flash Adaptive 3/5・Flash ReAct 0/5・Pro ReAct 0/2）。サポートチケットやトークン分析で直接部門のみを検索し、**Security & Trust 責任者（`Owen Park`）**、**DevRel 責任者（`Maya Lin`）**、**法務責任者（`Marcus Sterling`）** を探索対象に含めない盲点が主因である。
2. **語彙中立化に伴う単発 RAG の権限判定不能**: v4.2 で公理 3 文書の語彙手がかりを完全中立化した結果、`ood_c08`（Q1 解約 False Recency）では単発 BM25 / Hybrid RAG が Flash（0/5）・Pro（0/2）の双方で全問 `false_clarify`（Clarify F1 = **0.800**, P=0.67 / R=1.00）へ転落した一方、`dim_emp` を SQL 結合するマルチターン構成は **93.3%〜100.0%** を回復し、フロンティアモデルでも社員マスタ結合が本質的に不可欠であることを実証した。
3. **無指示スキーマフィルタと文書横断セマンティック・ドリフト**: `ood_0005`（`ood_c06`, 誤差 **56.6%**）では、Gemini Pro Adaptive が `Owen Park` の隠し文書 `doc_263725dd3b0c` を**発見し 6 社の負荷テスト口座も完全除外した**にもかかわらず、Q3 サポート SLA 文書由来の未指示フィルタ `t.sts = 'CLOSED'` を付与して誤答した（Flash Adaptive の `ood_c06` 3/5 問でも同様）。また Flash Adaptive の Dev-60 唯一の誤答（`dev_0031`, `dev_c04`, 誤差 **42.8%**）は `doc_2c16071c5aa2` を発見し `QUALIFY` 重複排除も正確に実装した一方、「Compute 製品群」を `mst_sku.cls_cd = 'CMP'` ではなく `SKU_101..105`（`CMP`+`CLU`）へ誤マッピングしていた。

---

## 5. 限界・倫理・ライセンス（Limitations, Ethics, and Licensing）

- **Limitations（限界）**: (1) 参照評価は Gemini ファミリー 3 階層（Flash-Lite / Flash / Pro）であり、`e2s-bench run-agent` を用いた他社モデル（Claude / GPT / DeepSeek・Qwen 等）の横断評価が次の優先課題である。(2) 未知 OOD は 12 独立クラスタのため大規模差（Static 崩壊・BM25 対マルチターン・Lite→Flash 跳躍）はクラスタ検定でも強く有意（$`p \le 0.039`$）だが、強いマルチターン同士の微差（+4.2〜6.7 pp）の検出力向上には 30+ クラスタへの拡張が望ましい。(3) 参照評価は再現速度のため 5,000 文書オフライン環境で実施しており、50,000 文書 `--mode full`（Redwood 運用スケジュールログ 1,500 件＋`EnterpriseRAG-Bench` 48,445 件）では検索ノイズ耐性がさらに厳しくなる。(4) Redwood Inference は 15 テーブルの合成 SaaS 企業であり、実務の巨大 ERP とは複雑度が異なる。(5) 両公開 Split は監査可能性のため完全公開しており、将来のリーダーボード運用には物理隔離された非公開 Split の併設が望ましい。
- **Ethics（倫理）**: 全データ・社員名・55 カオス文書は 100% 合成データであり実 PII を一切含まない。非公開正解キーや認証情報も一切存在しない。
- **Licensing（ライセンス）**: MIT License（[`LICENSE`](../LICENSE)）。フルモードで用いる `onyx-dot-app/EnterpriseRAG-Bench`（`69916e31c68a`）の MIT 帰属を [`NOTICE`](../NOTICE) に明記。

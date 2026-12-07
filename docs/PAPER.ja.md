# Enterprise2SQL-Bench: 組織コンテキスト・カオス下におけるデータ分析 AI エージェントの評価ベンチマーク

**仕様バージョン**: v4.1（強化 Red-Team 検証済み） | **パッケージ版**: `v0.0.1` | **ライセンス**: MIT | **LaTeX ソース**: [`paper/main.tex`](../paper/main.tex) | **English Version**: [`docs/PAPER.md`](./PAPER.md)

---

## 概要（Abstract）

Spider や BIRD に代表される従来の Text-to-SQL ベンチマークは、意味が自明なカラム名とデータベース内で完結する正解を前提としている。しかし実企業のデータ分析現場では、**(i) 固定効果計量経済回帰（DiD OLS）ですら復元不能な不透明スキーマ**、**(ii) 質問文と非ストップワード語幹重複が完全にゼロの「未知の未知（Unknown-Unknowns）」**（ドメインスコープ化された M&A 売却、エスクロー免除、遡及 FX カラー、シンガポール GST コネクタグロスアップ、リプレイ障害等）、**(iii) 最新文書が未承認の一般社員ノートである一方、上位役員の正式裁定が旧暫定案を上書きするコントロールも併設された時間・権限の非単調性**、**(iv) 多様なチャネルにまたがる同格 VP 間の未決裁対立（`clarify` 必須）と解決済み対立コントロール**という 4 軸の **Organizational Context Chaos（組織コンテキスト・カオス）** により、従来手法が構造的に破綻する。

本論文では、15 テーブル不透明 DuckDB DWH（**23,043 行**、地域×月別マクロ季節性付き重尾 Log-Normal 分布および DB 単体識別不能な非インシデント加算 `seq_tag=2` 3,497 行）と、匿名 **SHA-256** 企業文書 **53 件**（SQL 構文・物理テーブル名・インライン役職表記ゼロ）を 5,000 文書オフライン／50,000 文書 `EnterpriseRAG-Bench`（MIT ライセンス・コミット `69916e31c68a` 固定）へ埋め込んだ完全公開・決定論的再現ベンチマーク **Enterprise2SQL-Bench v4.1（パッケージ `v0.0.1`）** を提案する。24 独立ポリシークラスタ（`dev` 12 クラスタ 240 問＋完全分離 `test_ood_public` 12 クラスタ 240 問、400/400 ユニーク `gold_sql`）は 5 種の強化 Red-Team 攻撃者により CI で常時検証される。

ステップ上限を公平に統一した（`max_steps=8`・OOD ヒントゼロ・`EMP_020` 事前注入ゼロ）6 参照構成 × 3 モデル階層（**Gemini Flash-Lite / Flash / Pro**）の **計 1,176 問のクリーン実評価** から、以下の 3 つの主要知見が得られた。
1. **静的 Dev コンテキストグラフの壊滅的 OOD 崩壊**: Gemini Flash（Dev $N=60$ vs. OOD $N=60$）において、Static Dev Context Graph は Dev で **93.3%** [84.1, 97.4] を達成する一方、未知 OOD で **25.0%** [15.8, 37.2] へと **$\Delta_{\text{OOD}} = +68.3\text{ pp}$**（Task CI $[+55.0, +80.0]$、Cluster CI $[+40.0, +91.7]$）暴落した。また単発の Naive BM25 RAG と Multi-Query Hybrid RAG はいずれも **50.0%**（公理 2 正答率 **0.0%**）の壁で完全停止した。
2. **公平なマルチターン探索による OOD 回復と残存ヘッドルーム**: 同一 `max_steps=8` 条件で、Flash 上の ReAct は **71.7%**（公理 2 **43.3%**）、Adaptive Context Graph は **80.0%**（公理 2 **60.0%**、Dev **100.0%**）まで到達した一方、部門横断の Unknown-Unknowns（Security & Trust、DevRel、Legal M&A）は **Gemini Pro**（同一 OOD-24 で **75.0%**、公理 2 **50.0%**）でも解けず、**20.0%〜25.0%** の本質的な未飽和余地が残存した。
3. **軽量モデルの能力閾値と `dim_emp` 権限照合ギャップ**: **Flash-Lite** は全 6 構成で公理 2 正答率 **0.0%**（最大 45.0% OOD-60）の明確な能力壁に直面し、さらに本文から役職カッコ書きを排除した結果、単発 BM25 RAG は公理 3 で **33.3%**・解決済み対立で **40.0%** へ低下する一方、`dim_emp` を SQL 照会するマルチターンエージェントは **86.7%〜100.0%** へ回復した。

---

## 1. 定式化：Definition 1（Organizational Context Chaos）

不透明な物理スキーマ $\mathcal{S}(\mathcal{D})$ をもつ企業 DWH $\mathcal{D}$ と、タイムスタンプ $t_i$・組織権限ランク $\alpha_i$（`dim_emp` との結合でのみ確定）・チャネル $s_i \in \{\text{Slack}, \text{Gmail}, \text{Confluence}, \text{HubSpot}, \text{Fireflies}, \text{GitHub}\}$ をもつ企業文書群 $\mathcal{K}$ を考える。

**Definition 1（Organizational Context Chaos）**: 業務分析クエリ $q$ は、正当な実行可能 SQL $\psi^*(q)$ または必須の明確化確認 $a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}$ の決定において以下の 4 公理の 1 つ以上を満たすとき、組織コンテキスト・カオスを呈すると定義する。
- **公理 1（スキーマ非識別性 / Axiom 1）**: スキーマ名・サンプル行・周辺統計比・対数線形固定効果 DiD OLS・DB 単体リプレイ分類器のいずれからも $\psi^*(q)$ を識別できず、忠実なスキーマ単独 SQL は正解から $>0.5\%$ 乖離する。
- **公理 2（語彙的非結合性 / Axiom 2: Unknown-Unknowns）**: 任意 1 ルール欠落で $>0.5\%$ 乖離するドメインスコープ済み隠し文書 $R^*_{\mathrm{hidden}}(q)$ が存在し、厳密な NLTK 179 ストップワード除外＋FTS5 `porter unicode61` トークン化で $\mathrm{Lex}_{\mathrm{FTS5}}(q) \cap \mathrm{Lex}_{\mathrm{FTS5}}(R^*_{\mathrm{hidden}}(q)) = \emptyset$ を満たす（生質問 BM25 / TF-IDF Top-5 ヒット率 0/220）一方、公開 `dim_emp` の役員氏名検索で全クラスタが Top-5 に到達可能。
- **公理 3（時間・権限の非単調性＋正の時間順序コントロール / Axiom 3）**: False Recency 群では最新文書 $d_{\mathrm{latest}}$ が未承認の一般社員ノートであり過去の正式役員ルール $d^*$ が優先される一方、正の時間順序コントロール群では新しい役員正式裁定が古い暫定案を上書きし、「常に最新」「常に最古」の双方のショートカットを破綻させる。
- **公理 4（組織的決定不能性＋解決済みコントロール / Axiom 4）**: 同格 VP 2 名が多様なチャネルで相反する定義を主張したまま未決裁で並存する場合は `action="clarify"` が唯一の正解であり、上位役員裁定で解決済みのコントロールクラスタでは `action="sql"` が厳格に要求される。

---

## 2. 環境設計・24 独立クラスタ・5 種強化 Red-Team CI

- **15 テーブル不透明 DuckDB DWH**（`artifacts/redwood_dwh.duckdb`, 23,043 行, `--seed 42` $\mapsto$ `CANONICAL_DWH_SEED = 20251201`, 合成 SaaS 企業 *Redwood Inference*）：完全シャッフル済み `dim_acct`（160 社）および `dim_emp`（167 名・プレースホルダ 0 件・役員最大番号 `130`）、`SKU_203` の `cls_cd='MLR'` 化、地域×月別マクロ季節性付き重尾 Log-Normal 課金、全 8 ファクトテーブルでの全フラグ `{0,1,2,9}` 活性、`tbl_fin_adj_log` 先頭 2 行 `[10, 90]`、不透明 GPU 障害コード `C01..C05`、および 3,497 行の非インシデント加算 `seq_tag=2` 行を実装。
- **53 件の匿名 SHA-256 カオス文書**（`data/chaos_docs.jsonl`）：SQL 構文・物理テーブル名・インライン役職カッコ書き・`"Binding"` 語句・未解決メタ表現をすべて 0 件に排除し、全コホート型例外へ明示的ドメインスコープを付与。オフライン標準 5,000 文書（`--quick`）および `EnterpriseRAG-Bench` 固定コミット `69916e31c68a` による 50,000 文書フルモード（`--full`）の両方に対応。
- **480 重複ゼロタスク・24 独立ポリシークラスタ**：`dev`（240 問、`dev_c01`–`dev_c12`、ゼロリーク `data/context_graph.json` 収録）と `test_ood_public`（240 問、`ood_c01`–`ood_c12`、ポリシー文書重複 0・OOD トークンリーク 0）。400/400 ユニーク `gold_sql`（`SUM`/`COUNT`/`AVG`/`MAX`/`GROUP BY`/`CASE WHEN` を両 Split に包含）、400/400 実行一致（$\le 10^{-2}$）、400/400 素朴 SQL 乖離（中央値 **56.43%**・最大 **683.73%**）、400/400 アブレーション乖離（中央値 **17.22%**）。
- **5 種強化自動 Red-Team 攻撃者（`e2s-bench redteam`）**：
  1. **Attacker 1a**: 36 統計比（最小誤差 **4.07%**）＋2 種の対数線形固定効果 DiD OLS（誤差 **12.39%〜53.71%**、0 突破）。
  2. **Attacker 1b**: 周期性攻撃精度 **20.0%**、全 8 テーブル全フラグ網羅、`tbl_fin_adj_log` 先頭 `[10, 90]`、シャッフル `dim_emp`、不透明 GPU コード `C01..C05`、DB 単体リプレイ分類器 F1 **0.2065**（日次）・**0.1690**（イベント比）。
  3. **Attacker 2**: 厳密 NLTK 179 Porter 重複 **0/220**、生質問 BM25 / TF-IDF Top-5 ヒット **0/220**、質問コードリーク 0、`dim_emp` 氏名のみによる完全非オラクル発見率 **11/11**。
  4. **Attacker 3**: 最新オラクル正答率 **0.0%**（0/120）、最古オラクル正答率 **0.0%**（0/40）、`"Binding"` 0 件、インライン役職表記 0 件。
  5. **Attacker 4**: リーク語・メタ表現・サフィックス 0 件、キーワード攻撃 F1 **0.000**、Zero-LLM Gmail `Re:` 構造攻撃 F1 **0.000**。

---

## 3. 堅牢評価 SDK・サンドボックス・統計プロトコル

- **`ReadOnlyDWH`**: `read_only=True`・`threads=1` 決定論的浮動小数点集約、DuckDB ネイティブ AST 単一 `SELECT`/`EXPLAIN` 検証、動的 SQL 関数（`QUERY`, `QUERY_TABLE`, `JSON_EXECUTE_SERIALIZED_SQL`）・メタデータ／副作用関数（`WHICH_SECRET`, `TRUNCATE_DUCKDB_LOGS`）・セッション変更文（`PREPARE`, `EXECUTE`, `DEALLOCATE`, `EXPLAIN ANALYZE`）の完全遮断。
- **`RestrictedSearchTool`**: 読取専用 FTS5 Top-5 BM25 上限、大文字小文字 `ALL` ワイルドカード・`sqlite_master`・`docs_fts_*` シャドウテーブル遮断。
- **クラスタ考慮統計プロトコル（$B=10{,}000$, `seed=42`）**: **Wilson Score 95% CI**、Clopper–Pearson 正確二項 CI、タスク＆ポリシークラスタブロック Bootstrap 95% CI（$\Delta_{\text{OOD}}$ のクラスタ CI を含む）、**Holm–Bonferroni 補正付き正確両側 McNemar 検定**、ポリシークラスタ対応符号検定、全 SQL 分母の厳密 `ex_sql_strict_1e4`（常に $\le \mathrm{EX}_{\mathrm{sql}}$）および `sql_exec_rate` を採用。

---

## 4. 実験結果（1,176 問のクリーン実評価）

6 参照構成はすべて OOD ヒントゼロ・`EMP_020` 事前注入ゼロ・`max_steps=8` 統一で実行され、全 22 ランで API エラー 0・空 SQL 違反 0 を確認した。

![Dev vs. 未知 OOD 汎化性能および 3 階層モデルスケーリング](../assets/fig_main_dev_vs_ood_6way.png)

### 4.1 分布内 Dev-60 vs. Public OOD-60（Gemini Flash）

| アーキテクチャ（Gemini Flash） | Dev 正答率 (95% Wilson CI) | OOD 正答率 (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (Task CI) | $\Delta_{\text{OOD}}$ Cluster CI | OOD 公理 2 | OOD 誤差中央値 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 1.7% [0.3, 8.9] | [0.0, 5.0] | -1.7 [-5.0, +0.0] | [-5.0, +0.0] | 0.0% | 70.4% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+55.0, +80.0] | [+40.0, +91.7] | 0.0% | 9.0% |
| Naive BM25 RAG + SQL | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-11.7, +25.0] | [-33.3, +46.7] | 0.0% | 20.8% |
| Multi-Query Hybrid RAG | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-11.7, +25.0] | [-33.3, +46.7] | 0.0% | 20.7% |
| ReAct Multi-Hop Agent | 83.3% [72.0, 90.7] | 71.7% [59.2, 81.5] | [46.7, 93.3] | +11.7 [-3.3, +26.7] | [-18.3, +45.0] | 43.3% | 9.0% |
| **Adaptive Context Graph** | **100.0%** [94.0, 100.0] | **80.0%** [68.2, 88.2] | [58.3, 100.0] | +20.0 [+10.0, +30.0] | [+0.0, +41.7] | **60.0%** | 41.1% |

主要な統計検定結果（Flash OOD-60）：
- **Adaptive vs. Static Dev Graph**: $+55.0\text{ pp}$、Holm $p < 10^{-6}$、クラスタ符号検定 $p = 0.0078$（8 勝 0 敗）。
- **ReAct vs. Static Dev Graph**: $+46.7\text{ pp}$、Holm $p < 10^{-6}$、クラスタ符号検定 $p = 0.031$（6 勝 0 敗）。
- **Adaptive vs. BM25 / Hybrid RAG**: $+30.0\text{ pp}$、Holm $p = 7.2 \times 10^{-5}$、クラスタ符号検定 $p = 0.0625$（5 勝 0 敗）。
- **ReAct vs. BM25 / Hybrid RAG**: $+21.7\text{ pp}$、Holm $p = 0.0010$、クラスタ符号検定 $p = 0.250$（3 勝 0 敗）。
- **Adaptive vs. 公平条件 ReAct**: $+8.3\text{ pp}$（公理 2 で $+16.7\text{ pp}$、5 勝 0 敗）であり改善傾向を示すものの、$\alpha=0.05$ では有意差未達（正確 McNemar $p = 0.0625$、Holm $p = 0.125$、クラスタ符号検定 $p = 0.250$）。

### 4.2 3 階層モデルスケーリング × コンテキスト構成（同一 OOD-24 & Flash-Lite OOD-60）

| アーキテクチャ | Flash-Lite OOD-24 (Wilson CI / 公理 2) | Flash OOD-24 (Wilson CI / 公理 2) | Pro OOD-24 (Wilson CI / 公理 2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% |
| Naive BM25 RAG + SQL | 25.0% [12.0, 44.9] / 0.0% | 50.0% [31.4, 68.6] / 0.0% | 50.0% [31.4, 68.6] / 0.0% |
| ReAct Multi-Hop Agent | 37.5% [21.2, 57.3] / 0.0% | 70.8% [50.8, 85.1] / 41.7% | **75.0%** [55.1, 88.0] / **50.0%** |
| **Adaptive Context Graph** | 45.8% [27.9, 64.9] / 0.0% | **79.2%** [59.5, 90.8] / **58.3%** | **75.0%** [55.1, 88.0] / **50.0%** |

- **Flash-Lite OOD-60**: 全 6 構成で公理 2 は **0.0%**（Adaptive 45.0%, ReAct 40.0%, BM25/Hybrid/Static 26.7%, Pure 6.7%）。Flash vs. Flash-Lite（Adaptive OOD-60）は $+35.0\text{ pp}$（Holm $p = 4.7 \times 10^{-5}$、クラスタ符号検定 $p = 0.0078$）。また本文中の役職表記排除により、単発 BM25 RAG は公理 3 で **33.3%**・解決済み対立で **40.0%** へ低下する一方、`dim_emp` を SQL 照会するマルチターン構成は **86.7%〜100.0%** を回復した。
- **Pro OOD-24**: Pro ReAct と Pro Adaptive は **75.0%**（公理 2 **50.0%**）で同率（双方とも Pro Static に $+50.0\text{ pp}$、Holm $p = 0.0029$、クラスタ符号検定 $p = 0.0078 / 0.0156$；Pro BM25 比 $+25.0\text{ pp}$、生 $p = 0.031$、Holm $p = 0.125$）。

![全 12 未知 OOD クラスタ別正答率ヒートマップ](../assets/fig_ood_cluster_heatmap.png)

### 4.3 実ログに基づくエラー分類（v4.1 Error Taxonomy）

1. **部門横断の組織的盲点（最大ボトルネック）**: Flash Adaptive の OOD-60 誤答 12 問は **100%（12/12）が公理 2 クラスタ内**（`ood_c06` 0%, `ood_c03` 20%, `ood_c01` 40%）に集中した。サポートチケット分析で Customer Success 部門のみを検索し、負荷テスト用サンドボックスを発行した **Security & Trust 責任者（`Owen Park`）** や DevRel 責任者（`Maya Lin`）を探索対象に含めない盲点が主因である。
2. **検索クエリにおける Dev 事前知識へのアンカリング**: `ood_c01` / `ood_c03` において、Adaptive は Q2 調査時に Dev 由来の語彙（`"escrow hold"`, `"territory segment rebalancing"`）をクエリへ混入させ、未知文書を Top-5 BM25 から押し出す現象が観察された。
3. **無指示スキーマフィルタと文書横断セマンティック・ドリフト**: `ood_c06` では未指示の `t.sts = 'CLOSED'` フィルタが頻発し、誤答 12 問の条件付き誤差中央値を 41.1% に押し上げた。また `ood_0018`（`ood_c04`）では Gemini Pro が**両方の隠し OOD ポリシー（東京リプレイ＋財務 JPY カラー）を発見し数式も完全実装**したにもかかわらず、`dev_c05` の 5 SKU カタログ（`CMP`+`CLU`）へ引っ張られて `cls_cd='CMP'` を過大包含したことが、OOD-24 における Flash（79.2%）との 1 問差の直接原因となった。

---

## 5. 限界・倫理・ライセンス（Limitations, Ethics, and Licensing）

- **Limitations（限界）**: (1) 参照評価は Gemini ファミリー 3 階層（Flash-Lite / Flash / Pro）であり、`e2s-bench run-agent` を用いた他社モデル（Claude / GPT / DeepSeek・Qwen 等）の横断評価が次の優先課題である。(2) 未知 OOD は 12 独立クラスタのため大規模差（Static 崩壊・Lite→Flash 跳躍）はクラスタ検定でも強く有意（$p < 0.02$）だが、強いマルチターン同士の微差（$+8.3\text{ pp}$）の検出力向上には 30+ クラスタへの拡張が望ましい。(3) 参照評価は再現速度のため 5,000 文書オフライン環境で実施しており、50,000 文書 `--mode full` では検索ノイズ耐性がさらに厳しくなる。(4) Redwood Inference は 15 テーブルの合成 SaaS 企業であり、実務の巨大 ERP とは複雑度が異なる。(5) 両公開 Split は監査可能性のため完全公開しており、将来のリーダーボード運用には物理隔離された非公開 Split の併設が望ましい。
- **Ethics（倫理）**: 全データ・社員名・53 カオス文書は 100% 合成データであり実 PII を一切含まない。非公開正解キーや認証情報も一切存在しない。
- **Licensing（ライセンス）**: MIT License（[`LICENSE`](../LICENSE)）。フルモードで用いる `onyx-dot-app/EnterpriseRAG-Bench`（`69916e31c68a`）の MIT 帰属を [`NOTICE`](../NOTICE) に明記。

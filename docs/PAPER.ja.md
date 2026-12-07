# Enterprise2SQL-Bench: 組織コンテキスト・カオス環境下におけるデータ分析 AI エージェントの評価ベンチマーク

**ベンチマーク仕様:** v4.0（Red-Team 検証済み・完全公開 Policy-Disjoint OOD Edition）  
**パッケージリリース:** `enterprise2sql-bench==0.0.1`  
**著者:** Kaito Hiruta (`miketako3/enterprise2sql-bench`)  
**Zenodo DOI:** `10.5281/zenodo.PENDING`（`v0.0.1` リリース確定後に反映）  
**LaTeX 論文ソース（通常版 / 匿名査読版）:** [`paper/main.tex`](../paper/main.tex) | **英語 Markdown 版:** [`docs/PAPER.md`](./PAPER.md)

---

## 要旨（Abstract）

Spider や BIRD などの従来の Text-to-SQL ベンチマークは、意味が自明なスキーマとデータベース単体で完結する正解を前提としている。しかし現実の企業データウェアハウス（DWH）における分析精度は、次の 4 つの結合した次元からなる **組織コンテキスト・カオス（Organizational Context Chaos）** によって破綻する：(i) 統計分布からも復元不能な不透明レガシースキーマ、(ii) 質問文と非ストップワード語幹の重複が一切ない **未知の未知（Unknown-Unknowns）**（M&A 売却除外・エスクロー免除・遡及 FX カラー・VAT リベート・課金リプレイ等）、(iii) 最新タイムスタンプ文書が未承認・却下提案である時間・権限の逆転、(iv) 同格役員間の未決裁対立に対する構造化棄却（`clarify`）と解決済み対立の精度コントロール。

本論文では、15 テーブルの不透明 DuckDB DWH（20,610 行、重尾対数正規分布＋月次季節性＋正当な加算 `seq_tag=2` 970 行）と、51 件の匿名企業文書（本文に SQL 構文・物理テーブル名ゼロ）を 5,000 文書の決定論的オフラインノイズ（または MIT ライセンス `EnterpriseRAG-Bench` 固定コミット `69916e31c68a` による 50,000 文書オーバーレイ）に埋め込んだ完全公開・決定論的再現可能ベンチマーク **Enterprise2SQL-Bench v4.0**（パッケージ `v0.0.1`）を提案する。全 **480 問の重複排除・アブレーション検証済みタスク** は **12 個の `dev` ポリシークラスタ（240 問）** と **12 個の完全非交差 `test_ood_public` ポリシークラスタ（240 問・400/400 ユニーク `gold_sql`）** に分割され、CI 上で 5 種の自動 Red-Team 攻撃者によりショートカット耐性が機械検証される。

6 種のオープンソース参照アーキテクチャと 3 モデルティア（`Gemini Flash-Lite`, `Gemini Flash`, `Gemini Pro`）にわたる **1,176 回のゼロ汚染実測評価** により、2 つの核心的知見を明らかにした：
1. **Gemini Flash**（`dev` $N=60$ vs `test_ood_public` $N=60$）において、**Static Dev Context Graph** は Dev を **98.3%** [91.1, 99.7] で記憶する一方、未知クラスタ OOD では **25.0%** [15.8, 37.2] へ **$\Delta_{\text{OOD}} = +73.3\text{ pp}$** 崩壊する。また **Naive BM25 RAG**（50.0%）および **Multi-Query Hybrid RAG**（51.7%）はいずれも Axiom 2（Unknown-Unknowns）の壁に阻まれる（**0.0%** / **3.3%**）。
2. **Flash-Lite → Flash → Pro** の 3 ティア比較により、鋭い **アーキテクチャ × モデル能力の相乗効果** が露呈した：単発 BM25 RAG と静的グラフは全 3 ティアを通じて Axiom 2 が **0.0%** に張り付くのに対し、**Adaptive Context Graph + Discovery** は **0.0%**（Flash-Lite）→ **53.3%**（Flash、OOD-60 全体 **73.3%**）→ **75.0%**（Pro、OOD-24 全体 **83.3%**）へと単調に立ち上がりつつ、なお十分な非飽和の伸びしろを残している。

---

## 1. はじめに

Spider（Yu et al., 2018）、BIRD（Li et al., 2023）、Spider 2.0（Lei et al., 2025）の進展にもかかわらず、実企業の DWH 上で自律データ分析エージェントを運用する際の最大の障壁は SQL 構文生成そのものではなく、Slack・メール・議事録・GitHub・CRM に散在する**非構造化ガバナンス知識の発見と調停**にある。Enterprise2SQL-Bench v4.0 は、この実務課題を 4 公理として形式化し、5 種の自動 Red-Team 攻撃者でショートカットを封じた上で、6 アーキテクチャ × 3 モデルティアの 1,176 回実測評価を提供する。

---

## 2. 組織コンテキスト・カオスの形式定義（Definition 1）

不透明な物理スキーマ $\mathcal{S}(\mathcal{D})$ を持つ DWH $\mathcal{D}$ と、タイムスタンプ $t_i$・組織権限ランク $\alpha_i$（`dim_emp` 由来）・チャネル $s_i$ を持つ企業文書コーパス $\mathcal{K}$ において、クエリ $q$ の正解 SQL $\psi^*(q)$ または必須アクション $a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}$ の決定が以下の 4 公理の 1 つ以上を満たすとき、**Organizational Context Chaos** を呈すると定義する：

1. **公理 1（スキーマ非識別性 / Schema Non-Identifiability）**: スキーマ名およびテーブル統計分布のみからは $P(\psi^*(q) \mid q, \mathcal{D})$ を識別できず、忠実な素朴 SQL は正解と $>0.5\%$ 乖離する。
2. **公理 2（語彙的非結合性 / Lexical Disjointness: Unknown-Unknowns）**: 任意 1 ルールを欠落させると $>0.5\%$ 誤差が生じる必須隠れ文書集合 $R^*_{\text{hidden}}(q)$ が存在し、標準 NLTK 179 英語ストップワード除外後の SQLite FTS5 `porter unicode61` トークン集合において
   $$\text{Lex}_{\text{FTS5}}(q) \cap \text{Lex}_{\text{FTS5}}\!\left(R^*_{\text{hidden}}(q)\right) = \emptyset$$
   が成立し、生質問による Top-5 BM25・Top-5 TF-IDF のヒット率が 0 でありながら、DWH 検査と組織情報を通じた現実的な多段発見経路が存在する。
3. **公理 3（時間・権限の非単調性 / Temporal-Authority Non-Monotonicity）**: 対象指標に触れる最新文書 $d_{\text{latest}}$ が未承認・却下提案であり、より古い正式承認ルール $d^*$（$t(d^*) < t(d_{\text{latest}})$ かつ上位権限 $\alpha(d^*) > \alpha(d_{\text{latest}})$）が優先される。
4. **公理 4（組織的決定不能性 / Organizational Undecidability）＋解決済み対立コントロール**: 同格 VP 2 名の相反する定義が未決裁で並存する場合は `action="clarify"` のみが正解となる一方、上位役員（CFO/COO）の裁定で解決済みの対立コントロールでは `action="sql"` が厳格に要求される。

---

## 3. 環境構築・24 独立ポリシークラスタ・5 種自動 Red-Team CI

- **15 テーブル不透明 DWH（`artifacts/redwood_dwh.duckdb`・20,610 行・`--seed 42`）**: 重尾対数正規分布＋月次季節性、シャッフル済み 160 顧客（`US/EU/JP/APAC`）、全フラグ活性（`acct_type_flg` $\in \{0,1,2,9\}$、`wf_state` $\in \{10,20,30,90\}$）、不透明メモ、および**非インシデント加算 `seq_tag=2` 行 970 件**。
- **企業文書コーパス（`artifacts/corpus_v2_fts.sqlite`）**: 匿名 SHA-1 ID（`doc_<12-hex>`）・SQL/テーブル名ゼロの 51 カオス文書。標準オフラインモード（`--quick`、約 3 秒）は決定論的 5,000 文書、`--full` モードは `onyx-dot-app/EnterpriseRAG-Bench`（MIT・固定コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`・Parquet SHA-256 `6b0747bf...` 検証）と結合した 50,000 文書を構築。
- **480 問・24 独立クラスタ（完全重複ゼロ）**:
  - `dev`（240 問：`dev_c01`–`dev_c12`、Dev 専用 `data/context_graph.json` 収録）
  - `test_ood_public`（240 問：`ood_c01`–`ood_c12`、Dev とポリシー文書重複 0、`context_graph.json` への OOD リーク 0）
  - **400/400 ユニーク `gold_sql`**、テンプレートサフィックス 0、**400/400 正解一致**、**400/400 素朴 SQL 乖離 $>0.5\%$**（中央値 **65.76%** / 最大 **1,235.70%**）、**400/400 Leave-One-Rule-Out アブレーション $>0.5\%$**（中央値 **16.25%**）。
- **5 種自動 Red-Team CI（`e2s-bench redteam`）**:
  1. DB 統計倍率推定（36 通り全失敗・最小誤差 **1.38%**）
  2. ID 周期性攻撃（精度 **20.0%** $\le 35\%$）・全フラグ活性・加算 `seq_tag=2` 970 行
  3. 厳密 Axiom 2 検索攻撃（標準 NLTK ストップワード FTS5 重複 **0/220**・BM25/TF-IDF Top-5 ヒット **0/220**・全クラスタ到達可能）
  4. 最新文書オラクル攻撃（Axiom 3 全 120 問で正答率 **0.0%**）
  5. キーワード Clarify 攻撃（プロンプトリーク 0・サフィックス 0・Clarify F1 = **0.000**）

---

## 4. 評価 SDK と統計プロトコル

`enterprise2sql` SDK は DuckDB ネイティブ AST 検証付き `ReadOnlyDWH` と Top-5 BM25 `RestrictedSearchTool` を強制し、クラスタ内相関を考慮した統計指標（**Wilson 95% 信頼区間**、**Clopper–Pearson 厳密 CI**、**Policy-Cluster Block Bootstrap 95% CI** [$B=10{,}000$, `seed=42`]、**Holm–Bonferroni 補正 Exact McNemar 検定**、および**クラスタ単位 Exact Paired Sign 検定**）を算出する。

---

## 5. 実証実験（1,176 回のゼロ汚染 Gemini 実測評価）

ゼロファイルツール隔離環境において、OOD 固有語を一切含まない汎用プロンプト（`src/enterprise2sql/prompts.py`）で 6 参照アーキテクチャ × 3 モデルティアを評価した。

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](../assets/fig_main_dev_vs_ood_6way.png)

### 5.1 Dev-60 vs. Public OOD-60 汎化性能（Gemini Flash、各 $N=60$）

| アーキテクチャ（Gemini Flash） | Dev 精度 (95% Wilson CI) | OOD 精度 (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (pp, 95% Boot CI) | OOD Ax.2 | OOD Clarify F1 | OOD 誤差中央値 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 8.3% [3.6, 18.1] | 8.3% [3.6, 18.1] | [0.0, 25.0] | +0.0 [-10.0, +10.0] | 0.0% | 0.000 | 66.3% |
| Static Dev Context Graph | **98.3%** [91.1, 99.7] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+73.3** [+61.7, +85.0] | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG | 58.3% [45.7, 69.9] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +8.3 [-10.0, +26.7] | 0.0% | 1.000 | 23.9% |
| Multi-Query Hybrid RAG | 58.3% [45.7, 69.9] | 51.7% [39.3, 63.8] | [25.0, 76.7] | +6.7 [-11.7, +25.0] | 3.3% | 1.000 | 26.4% |
| ReAct Multi-Hop Agent | 85.0% [73.9, 91.9] | 65.0% [52.4, 75.8] | [40.0, 88.3] | +20.0 [+5.0, +35.0] | 33.3% | 1.000 | 9.0% |
| **Adaptive Context Graph** | 90.0% [79.8, 95.3] | **73.3%** [61.0, 82.9] | [56.7, 88.3] | +16.7 [+3.3, +30.0] | **53.3%** | **1.000** | **8.4%** |

*OOD-60 における Holm–Bonferroni 補正 Exact McNemar 検定:* Adaptive Context Graph は Pure NL2SQL（$p < 10^{-6}$、クラスタ符号検定 $p = 0.0063$）、Static Dev Graph（$p < 10^{-6}$、クラスタ $p = 0.0654$）、Naive BM25 RAG（$p = 0.0092$）、および Multi-Query Hybrid RAG（$p = 0.0118$）を有意に上回った。一方、ReAct と Adaptive の +8.3 pp 差は $N=60$ 時点では統計的有意ではない（$p_{\text{Holm}} = 0.5337$）。

### 5.2 3 ティアモデルスケーリング × アーキテクチャ相乗効果（同一 OOD-24 ＆ Flash-Lite OOD-60）

| アーキテクチャ | Flash-Lite OOD-24 (Ax.2) | Flash OOD-24 (Ax.2) | Pro OOD-24 (Ax.2) | Flash-Lite OOD-60 (Ax.2) |
|---|---:|---:|---:|---:|
| Static Dev Context Graph | 25.0% (0.0%) | 25.0% (0.0%) | 33.3% (0.0%) | 21.7% (0.0%) |
| Naive BM25 RAG + SQL | 37.5% (0.0%) | 50.0% (0.0%) | 50.0% (0.0%) | 40.0% (0.0%) |
| ReAct Multi-Hop Agent | 41.7% (0.0%) | 62.5% (33.3%) | 70.8% (50.0%) | 38.3% (0.0%) |
| **Adaptive Context Graph** | 41.7% (0.0%) | 70.8% (50.0%) | **83.3%** (**75.0%**) | 43.3% (0.0%) |

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](../assets/fig_ood_cluster_heatmap.png)

**中核的発見:** 組織コンテキスト・カオス（特に Axiom 2）の突破には、**探索型アーキテクチャ** と **推論能力の高い基盤モデル** の**双方**が不可欠である。単発 BM25 RAG と静的グラフは Pro へスケールしても Axiom 2 が **0.0%** のまま変化せず、逆に Flash-Lite へ多段探索を与えても Axiom 2 は **0.0%** のまま Clarify F1 が低下する（0.952 → 0.706）。さらに、多段探索では過剰探索により隣接四半期文書や加算 `seq_tag=2` 行の誤重複排除が生じる**過剰探索トレードオフ**（Axiom 3 で BM25 100.0% に対し Adaptive 86.7%）も観察された。

---

## 6. 関連研究との比較

Spider / BIRD / Spider 2.0、曖昧性対話ベンチマーク（CoSQL, AmbiQT, AMBROSIA, PRACTIQ, BIRD-Interact）、知識衝突ベンチマーク（ConflictQA, FreshQA, ClashEval）、および企業データエージェントベンチマーク（DABstep, DAB, EnterpriseRAG-Bench, AvalancheBench, Era by Eon, Living Context Graphs）と比較し、Enterprise2SQL-Bench v4.0 は **不透明スキーマ（Ax.1）・厳密語彙非交差 OOD（Ax.2）・時間権限逆転（Ax.3）・未決裁対立＋解決済みコントロール（Ax.4）の 4 公理すべてを 5 種自動 Red-Team CI で機械保証する実行可能ベンチマーク** として独自の位置を占める。

---

## 7. 限界・倫理・ライセンス（Limitations, Ethics, and Licensing）

- **限界（Limitations）**: (1) 参照評価は Gemini ファミリーの 3 ティア（Flash-Lite / Flash / Pro）を対象とし、隔離サブエージェントハーネスで実施したためツール呼出数・実測レイテンシは完全記録される一方 API 生トークン数は `None` となる（直接 API を叩く `e2s-bench run-agent` ではトークン数も自動記録）。Claude / GPT / オープン重みモデルでのクロスベンダー評価は公開 SDK により今後拡張可能である。(2) OOD 独立クラスタ数は 12 のため、近接する多段エージェント間（ReAct vs Adaptive）のクラスタ単位検出力は保守的である。(3) 参照実験は再現速度を優先した 5,000 文書オフラインコーパス上で実施しており、50,000 文書 `--full` モードでは検索ノイズの影響がさらに強まる可能性がある。(4) Redwood Cloud AI は 15 テーブルの合成企業ワールドである。(5) `dev` と `test_ood_public` は完全公開であるため、将来的なリーダーボード運用では物理的に隔離された非公開テストセットの併用が推奨される。
- **倫理（Ethics）**: 全データ・社員名・財務数値・51 カオス文書は 100% 合成であり、実在個人情報（PII）や企業機密を一切含まない。非公開鍵やシークレットもリポジトリ内に存在しない。
- **ライセンス（Licensing）**: **MIT License**。`onyx-dot-app/EnterpriseRAG-Bench`（コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`）の MIT 帰属を [`NOTICE`](../NOTICE) に明記。

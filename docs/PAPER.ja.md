# Enterprise2SQL-Bench: 組織コンテキスト欠落・未知のカオス環境下における企業データ分析エージェント評価ベンチマーク

> **ベンチマーク仕様**: v3.1 (Strict Axiom-2 OOD) | **パッケージバージョン**: v0.1.0 | [English Paper (`docs/PAPER.md`)](./PAPER.md) | [評価指標定義 (`docs/METRICS.md`)](./METRICS.md) | [仕様書 (`docs/BENCHMARK_SPEC.md`)](./BENCHMARK_SPEC.md) | [再現手順 (`../REPRODUCIBILITY.md`)](../REPRODUCIBILITY.md)

## 1. Abstract（要旨）

従来の Text-to-SQL ベンチマーク（Spider, BIRD 等）は、意味が自明な英語スキーマとデータベース単体で完結する正解を前提としてきた。しかし実企業のデータウェアハウス（DWH）では、①不透明なレガシー命名（`amt_a`, `acct_type_flg`, `seq_tag`, `wf_state`）、②質問文と内容語重複が一切ない「未知の未知（Unknown-Unknowns）」（特定顧客の個別免除、DWH 未反映の組織再編、事業売却、上流インフラ事故）、③ガバナンス権限と時間軸が交錯する非構造化文書群（Slack, 会議議事録, メール, GitHub, HubSpot）が同時に発生する。本研究では、実企業コーパス [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1)（MIT ライセンス・固定コミット `69916e31c68a`・匿名 SHA-1 ID・実行可能 SQL 構文および物理テーブル名ゼロ）に基づく **50,040 文書**と、15 テーブルの不透明レガシー DuckDB DWH（**14,686 行**、`--seed 42` で決定論的再現）を統合した 1,000 タスク規模（公開 Dev 700 問＋非公開 Entity-Disjoint Test 300 問）のオープンベンチマーク **Enterprise2SQL-Bench** を定義・構築する。同一フロンティア LLM（Gemini）による層化抽出 30 問（**$N=30$: Dev 18 問＋Test 12 問、重複除去後 27 ユニーク質問**）の統制評価（v2.1 コーパス）では、Pure NL2SQL が 10.0% `[0.0, 20.0]`、Naive Search が 30.0% `[13.3, 46.7]`（$\text{EX}_{\text{sql}}$ 16.0%）、静的 Dev グラフが 60.0% `[43.3, 76.7]`（Dev 100% / Test 0%, $\Delta_{\text{OOD}} = +100.0\text{ pt}$）、Adaptive Graph + Live Search が 100.0% であった。さらに Private Test へ FTS5 Porter 語幹重複ゼロ（厳密公理 2）を機械検証した新種分布外（OOD）カオス 3 クラスを導入した v3.1 評価では、Adaptive Graph + Live Search も **全体 80.0% `[63.3, 93.3]`（Dev 100.0% / 未知 OOD Test 50.0% `[25.0, 75.0]`、$\Delta_{\text{OOD}} = +50.0\text{ pt}$ `[+25.0, +75.0]`）** へ未飽和化し、継続更新される組織コンテキスト層の必要性を示す。

---

## 2. 問題定式化（Formal Problem Formulation）

関係データウェアハウスを $\mathcal{D} = (S, I)$（スキーマ $S$・データインスタンス $I$）、スカラー SQL 実行を $\mathrm{Exec}(\mathcal{D}, s) \in \mathbb{R} \cup \{\bot\}$、企業文書コーパスを $\mathcal{C}$（時刻関数 $t: \mathcal{C} \to \mathbb{R}$、組織承認権限の前順序 $(\mathcal{A}, \preceq)$ に基づく $\mathrm{Auth}: \mathcal{C} \to \mathcal{A}$）とする。また SQLite FTS5 `porter unicode61` によるストップワード除去後の内容語集合を $\mathrm{Lex}(x)$（集合に対しては $\mathrm{Lex}(R) := \bigcup_{d \in R} \mathrm{Lex}(d)$）と定義する。

### Definition 1: 組織的コンテキスト・カオス（Organizational Context Chaos の 4 公理）

環境 $(\mathcal{D}, \mathcal{C})$ と自然言語クエリ $q$ に対する正解写像を $\Phi: (\mathcal{D}, \mathcal{C}, q) \mapsto (a^*, s^*)$（$a^* \in \{\texttt{sql}, \texttt{clarify}\}$、$s^* \in \mathcal{S}_{\text{SQL}} \cup \{\bot\}$、$a^* = \texttt{clarify} \iff s^* = \bot$、$a^* = \texttt{sql}$ のとき $y^* = \mathrm{Exec}(\mathcal{D}, s^*) \in \mathbb{R}$）とする。タスク $\tau$ が以下の **4 つの構造的公理** のうち少なくとも 1 つ以上を満たすとき、$\tau$ は「組織的コンテキスト・カオス下にある」と定義する：

1. **公理 1（スキーマ非識別性 / Schema Non-Identifiability）**: $a^* = \texttt{sql}$ のとき、$(S, I)$ のみから構成される素朴参照 SQL $s_{\text{naive}}$ がハイブリッド許容誤差 $(\tau_{\text{rel}}, \tau_{\text{abs}})$ を超えて乖離し（$|\mathrm{Exec}(\mathcal{D}, s_{\text{naive}}) - y^*| > \max(\tau_{\text{abs}}, \tau_{\text{rel}} |y^*|)$）、一般世界知識のみでは $s^*$ を復元できない。
2. **公理 2（語彙的非結合性 / Lexical Disjointness）**: 非空の必須隠れ制約文書集合 $\emptyset \neq R^*_{\text{hidden}} \subseteq R^* \subset \mathcal{C}$ が存在し、質問文 $q$ との FTS5 Porter 語幹内容語積集合が空である（$\mathrm{Lex}(q) \cap \mathrm{Lex}(R^*_{\text{hidden}}) = \emptyset$）。
3. **公理 3（時間・権限の非単調性 / False Recency）**: 同一指標 $m$ に関して罠文書 $d_{\text{new}} \in P^*$ と公式承認文書 $d_{\text{old}} \in R^*$ が競合し、時刻順序と組織権限順序が逆転する（$t(d_{\text{new}}) > t(d_{\text{old}}) \land \mathrm{Auth}(d_{\text{new}}) \prec \mathrm{Auth}(d_{\text{old}})$）。
4. **公理 4（組織的決定不能性 / Organizational Undecidability）**: 複数部門の競合定義 $d_A, d_B \in R^*$ に対し上位決裁 $d_{\text{exec}} \in \mathcal{C}$（$\mathrm{Auth}(d_{\text{exec}}) \succ \mathrm{Auth}(d_A), \mathrm{Auth}(d_B)$）が存在せず、単一真値 $y^*$ が定まらないため $a^* = \texttt{clarify}$ が唯一の正解となる。

### 2.1 エンタープライズ環境 $\mathcal{E}$ と構造的 OOD シフト
環境は 3 つ組 $\mathcal{E} = (\mathcal{D}, \mathcal{C}, \mathcal{G}_{\text{dev}})$ として定義される。

1. **不透明レガシー DWH $\mathcal{D} = (S, I)$**: 15 テーブル・**14,686 行**（`--seed 42` で決定論的再現）。全 136 社にリアルな合成社名を付与し、調整ログ `memo` も不透明チケット ID 化。エージェントは `ReadOnlyDWH` 経由でのみ読み取り可能。
2. **高ノイズ企業文書コーパス $\mathcal{C}$（50,040 文書）**: $\mathcal{C} = \mathcal{C}_{\text{bg}} \cup \mathcal{C}_{\text{shared}} \cup \mathcal{C}_{\text{dev}} \cup \mathcal{C}_{\text{test}} \cup \mathcal{C}_{\text{dist}}$ として分割され、49,997 件の背景文書と 43 件のドメイン／罠文書（匿名 SHA-1 ID `doc_<12-hex>`、本文中に実行可能 SQL 構文・物理テーブル名ゼロ）で構成。エージェントは `RestrictedSearchTool`（Top-5 BM25 キャップ）のみ利用可能。
3. **Dev 専用静的コンテキストグラフ $\mathcal{G}_{\text{dev}}$**: $\mathcal{C}_{\text{shared}} \cup \mathcal{C}_{\text{dev}}$ のみから構築され、$\mathrm{Source}(\mathcal{G}_{\text{dev}}) \cap \mathcal{C}_{\text{test}} = \emptyset$ を CI で保証。

Dev と Test に出現するカオス種別集合を $\mathcal{K}_{\text{dev}}, \mathcal{K}_{\text{test}}$ とするとき、本ベンチマークは **構造的 OOD カオスシフト（$\mathcal{K}_{\text{test}} \setminus \mathcal{K}_{\text{dev}} \neq \emptyset$）** を課し、Private Test にのみ新種 3 クラス（`MA_Divestiture_ASC_205_20`, `Retroactive_Treasury_FX_Hedge_Restatement`, `DevRel_Hackathon_Promotional_Cohort`）を配置する。

---

## 3. 組織カオス分類体系（Taxonomy of Organizational Chaos）

| 軸 | カテゴリ名 | 定義・失敗メカニズム | Dev (700問) の具体例 | Private Test (300問・OOD) の具体例 |
|---|---|---|---|---|
| **1** | `1_unknown_side_letter` | 質問文に現れない特定顧客がオフ DWH 文書により除外 | HubSpot 商談メモの Q3 エスクロー免除（3社） | **【新種 OOD】M&A 子会社売却（ASC 205-20 非継続事業除外）** |
| **2** | `2_unsynced_reorg_multihop` | DWH 未反映のセグメント変更＋多段コードネーム解決 | Sales Ops の `MID→ENT` 再編＋社内コードネーム | **【新種 OOD】DevRel ハッカソン特例コホート＋API 別名** |
| **3** | `3_false_recency_diff_chain` | 日付が最新の未承認 Slack 提案が公式承認ルールを汚染 | CFO 却下済みの 9/28 提案 vs 6/28 会議口頭合意 | Q2 ボーナス引当金控除の未承認提案 vs 5/29 会議合意 |
| **4** | `4_hidden_exec_conflict` | DWH 上は計算可能に見える指標に未決裁対立（`clarify`） | Qualified Pipeline ARR（営業 vs 経理の S1 対立） | Active Subscription MRR（CS vs 経理の猶予期間対立） |
| **5** | `5_silent_infra_drift` | 非外れ値のレート／手数料混入＋`seq_tag` Upsert 重複 | EU 13.5% リセラー手数料＋8月 Kafka リワインド | **【新種 OOD】財務部の遡及 FX カラー改定＋リプレイ重複** |
| **6** | `6_compound_unknown_unknowns` | 上記 2〜4 軸が単一クエリ内で同時発火 | コードネーム＋EU 13.5%＋再編＋Upsert | API 別名＋遡及 FX カラー＋リプレイ重複 |

---

## 4. 評価指標と 7 段階の自動妥当性監査

### 4.1 評価指標（詳細は `docs/METRICS.md`）
- **$\text{EX}_{\text{sql}}$**: 標準許容誤差 $|\hat{y} - y^*| \le \max(0.01, 0.005 |y^*|)$（SDK は生数値予測が記録される新規実行で厳格許容 $\tau_{\text{rel}} = 10^{-4}$ も算出）。
- **$\text{Clarify\_F1}$ (Precision / Recall)**: `clarify` を正例とする適合率・再現率・F1。
- **OOD 汎化ギャップ ($\Delta_{\text{OOD}}$)**: $\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{Test}}$（パーセントポイント）。
- **誤答致命度**: 誤答数値 SQL における相対誤差中央値（Median）および P90 相対誤差。
- **統計検定**: Non-parametric Bootstrap 95% 信頼区間（$B=10{,}000$, `seed=42`）および同一コーパス上の Exact Binomial McNemar 検定。

### 4.2 7 段階自動監査（CI により毎回機械検証）
1. **Audit 1（SQL 実行可能性）**: 850/850 実行可能（公開 CI では Dev 600/600 の $\le 10^{-6}$ 完全一致を毎回ライブ検証）。
2. **Audit 2（非自明乖離保証）**: 850/850 で素朴 SQL が $>0.5\%$ 乖離（中央値 37.85% / 最大 10,714.36%、Dev 600/600 ライブ検証）。
3. **Audit 3（Dev/Test ポリシー文書ゼロ重複）**: `overlap = 0`。
4. **Audit 4（匿名 ID & クリーン本文）**: 全 43 文書が匿名 SHA-1 ID を持ち、実行可能 SQL 構文および物理 DWH テーブル名を含まないこと。
5. **Audit 5（コンテキストグラフ・ゼロ Test リーク）**: $\mathcal{G}_{\text{dev}}$ に Private Test 固有エンティティ・OOD 文書 ID が 0 件。
6. **Audit 6（構造的 OOD カオス保証）**: Private Test に Dev 未出の新種カオス 3 類を隔離配置。
7. **Audit 7（FTS5 Porter 語幹による厳密公理 2 検証）**: SQLite `fts5vocab`（`porter unicode61`）により、新種 OOD 3 文書と対象ブラインドテスト 250 問の非ストップワード重複が **0 件** であることをライブ検証。

---

## 5. 先行研究との構造的比較

| ベンチマーク | DB＋非構造化文書 | 不透明スキーマ | 公理 2 OOD | False Recency / `clarify` | ゼロリーク Graph 分離 |
|---|---|---|---|---|---|
| [Spider](https://arxiv.org/abs/1809.08887) / [BIRD](https://arxiv.org/abs/2305.03111) | なし | 部分的 | なし | なし | なし |
| [Spider 2.0](https://openreview.net/forum?id=XmProj9cPs) | 部分的 | あり（多 DBMS） | なし | なし | なし |
| [DABstep](https://arxiv.org/html/2506.23719v1) | マニュアル | 部分的 | なし | なし | なし |
| [DAB](https://arxiv.org/abs/2603.20576) | あり | あり | 部分的 | なし | なし |
| [AvalancheBench](https://arxiv.org/abs/2605.24183) | マルチモーダル | あり | 部分的 | なし | なし |
| [Era by Eon](https://arxiv.org/html/2609.09853v1) | SaaS ツイン | あり | 部分的 | 部分的 | なし |
| [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) | 文書のみ | N/A | なし | 部分的 | なし |
| **Enterprise2SQL-Bench (Ours)** | **あり（50,040文書）** | **あり（15テーブル）** | **CI 検証済** | **両方を評価** | **CI 検証済** |

先行研究は多 DBMS 実規模（Spider 2.0 / DAB）、実決済ログ（DABstep）、マルチモーダル潜在状態復元（AvalancheBench）、対話型 SaaS ツイン（Era）等の補完的強みを持つ。本研究はそれらと補完関係にあり、厳密公理 2（語彙重複ゼロ）と Dev/Test ゼロリーク分離に焦点を当てる。

---

## 6. 実測結果（層化抽出 $N=30$：Dev 18 問＋Test 12 問、27 ユニーク質問）

異なるコーパス版間の混在を避けるため、同一コーパス上の 4 アーキテクチャ統制比較（v2.1）と v3.1 厳密公理 2 OOD 評価を分離して報告する。

### 6.1 同一コーパス上の統制比較（v2.1 分布内・$N=30$）

| アーキテクチャ（同一 LLM: Gemini, v2.1 コーパス） | 全体 (95% CI) | Dev (18問) | Test (12問) | $\Delta_{\text{OOD}}$ (pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | 誤答 Med / P90 誤差 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1. Pure NL2SQL**（DBのみ） | 10.0% `[0.0, 20.0]` | 16.7% | 0.0% | +16.7 | 0.0% | 0.316 | 22.6% / 25.0% |
| **2. Naive LLM + Search**（Top-5 検索） | 30.0% `[13.3, 46.7]` | 16.7% | 50.0% | -33.3 | 16.0% | 1.000 | 6.6% / 21.9% |
| **3. Static Dev-Only Context Graph** | 60.0% `[43.3, 76.7]` | **100.0%** | **0.0%** | **+100.0** | 60.0% | 0.500 | 4.4% / 8.2% |
| **4. Adaptive Graph + Live Search (v2.1)** | **100.0%** `[100.0, 100.0]` | **100.0%** | **100.0%** | 0.0 | **100.0%** | **1.000** | — |

- 同一コーパス上の Exact McNemar 検定により、Adaptive Graph は Pure NL2SQL（$p = 1.49 \times 10^{-8}$）、Naive Search（$p = 9.54 \times 10^{-7}$）、Static Dev Graph（$p = 4.88 \times 10^{-4}$）を有意に上回る。またフル Context Graph 上限比較でも同一 LLM が SQL 16.0% → 100.0%（+84.0 pt）に到達し、ボトルネックが SQL 生成ではなく組織コンテキスト取得にあることを裏付けた。

### 6.2 v3.1 厳密公理 2 OOD 評価（$N=30$）

![Enterprise2SQL-Bench OOD Evaluation Results](../assets/e2s_v3_1_final_ood_results.png)

| システム（v3.1 厳密公理 2 OOD コーパス） | 全体 (95% CI) | Dev (18問) | 未知 OOD Test (12問) | $\Delta_{\text{OOD}}$ (95% CI, pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | 誤答 Med / P90 誤差 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Adaptive Graph + Live Search (v3.1)** | **80.0%** `[63.3, 93.3]` | **100.0%** | **50.0%** `[25.0, 75.0]` | **+50.0** `[+25.0, +75.0]` | **76.0%** | **1.000** | 4.4% / 9.8% |

- **OOD 3 クラス別内訳**: `Retroactive_Treasury_FX_Hedge_Restatement` は 100.0%（4/4）だったが、**`MA_Divestiture_ASC_205_20` は 0/4（全4問失敗・誤差 4.4%）**、**`DevRel_Hackathon_Promotional_Cohort` は 0/2（全2問失敗・誤差 9.7%〜10.0%）** となった。厳密公理 2 の下では都度検索だけでは未知の組織イベントに到達できず、**継続的に自動更新される組織コンテキスト基盤（Living Context Graph）** が不可欠である。

---

## 7. 限界・倫理・ライセンス（Limitations, Ethics & Licensing）

### 7.1 限界（Limitations）
1. **層化サンプルサイズ（$N=30$）とテンプレート重複**: 初期 LLM 比較は層化抽出 30 問（Dev 18＋Test 12、重複カウンター除去後 27 ユニーク質問）で実施した。Test 12 問の 95% CI は `[25.0, 75.0]` と広く、v2.1 → v3.1 の不一致ペアは $d=6$（$p=0.03125$）だが重複ペア除去後は $d=4$（$p=0.125$）となる。全 1,000 問中のユニーク質問テンプレート数は Dev 390 件・Test 174 件である。
2. **単一 LLM 系統・コーパス版差・効率ログ未保存**: 初期スナップショットは単一フロンティア LLM（Gemini）で実行されており、トークン数／レイテンシおよび正答時の生予測値（厳格 `1e-4` 評価用）は未保存であり、Naive Search の v3.1 コーパス再実行は未実施である。公開 SDK（`enterprise2sql`）により複数モデル系統での全 700 Dev / 300 Test 評価と効率計測が可能。
3. **単一企業合成 DWH**: 15 テーブルの DuckDB DWH は単一の架空 B2B 企業を想定している。また `tbl_chg_ev_v2` の一様分布レンジは v0.1.0 では Dev 600 問の完全再現性維持のため保持しており、v0.2.0 で重尾分布へ移行予定。
4. **単一ターン Clarify 評価**: 公理 4 は二値エスカレーション判定のみを評価対象とする。

### 7.2 倫理・データガバナンス・ライセンス
- **実 PII・機密データゼロ**: すべてのレコード・文書は MIT ライセンスの [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench)（固定コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`）に基づく架空企業データ。
- **非公開テストの厳密隔離**: 非公開テスト 300 問の正解キーは公開リポジトリ・HF Dataset・Docker イメージ・論文付録のいずれにも一切収録せず、`e2s-bench audit` と `pytest` CI によりゼロリークを自動保証する。
- **ライセンス**: コード・DWH 生成器・タスク定義は **MIT License**（[`LICENSE`](../LICENSE)）、背景コーパス帰属は [`NOTICE`](../NOTICE) に従う。

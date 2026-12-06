# Enterprise2SQL-Bench: 組織コンテキスト欠落・未知のカオス環境下における企業データ分析エージェント評価ベンチマーク

## 1. Abstract（要旨）

従来の Text-to-SQL ベンチマーク（Spider, BIRD 等）は、意味が自明な英語スキーマとデータベース単体で完結する正解を前提としてきた。しかし実企業のデータウェアハウス（DWH）では、①不透明なレガシー命名（`amt_a`, `acct_type_flg`, `seq_tag`）、②質問文に一切語彙が現れない「未知の未知（Unknown-Unknowns）」（特定顧客の個別免除、DWH 未反映の組織再編、上流インフラ事故）、③ガバナンス権限と時間軸が交錯する非構造化文書群（Slack, 会議議事録, メール, GitHub, HubSpot）が同時に発生する。本研究では、実企業コーパス [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1)（50,040文書・匿名 SHA-1 ID）と 15テーブルの不透明レガシー DuckDB DWH を統合した 1,000タスク規模（公開 Dev 700問＋非公開 Entity-Disjoint Test 300問）のオープンベンチマーク **Enterprise2SQL-Bench** を定義・構築する。さらに、公開 Dev のみを収録した静的コンテキストグラフ $\mathcal{G}_{\text{dev}}$（Test リーク 0）と、Dev には一切登場しない **分布外（Out-of-Distribution; OOD）の新種カオス** を含む Private Test を分離設計することで、「Pure NL2SQL」「Naive LLM＋都度検索」「静的コンテキストグラフ」「自律探索型コンテキストエージェント」の4アーキテクチャ間の構造的性能差を厳密に測定可能にする。

---

## 2. 問題定式化（Formal Problem Formulation）

### 2.0 「組織的コンテキスト・カオス（Organizational Context Chaos）」の厳密定義

本論文において「カオス」とは比喩的表現ではなく、DWH スキーマ $\mathcal{D}=(S,I)$ と企業文書コーパス $\mathcal{C}$ 上の質問応答において、**「DB 単体および単純な時刻順・類似度順検索からは正解写像 $\Phi: (S, q) \mapsto (a^*, s^*)$ が一意かつ健全に定まらない状態」** を指す。形式的には、以下の **4 つの構造的公理（Axes of Chaos）** のうち少なくとも 1 つ以上を満たすタスク $\tau$ を「カオス下にあるタスク」と定義する：

1. **スキーマ非識別性（Schema Non-Identifiability）**: $\mathcal{D}$ のスキーマ・データ分布のみから尤もらしく構成される素朴 SQL $s_{\text{naive}}$ が正解 $s^*$ と許容誤差 $\epsilon$ を超えて乖離し（$|\text{Exec}(\mathcal{D}, s_{\text{naive}}) - \text{Exec}(\mathcal{D}, s^*)| > \epsilon$）、かつ一般的世界知識や外れ値プロファイリングによっても $s^*$ を復元できないこと。
2. **語彙的非結合性（Lexical Disjointness / Unknown-Unknowns）**: 正解構成に必須の制約文書 $R^*_{\text{hidden}} \subset \mathcal{C}$ が存在し、質問文 $q$ と制約本体との間に直接の検索語重複がないこと（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）。
3. **時間・権限の非単調性（Temporal-Authority Non-Monotonicity）**: 同一指標 $m$ に対して複数の文書 $d_1, d_2 \in \mathcal{C}$ が競合する定義を与え、タイムスタンプ順序と組織的拘束力（承認権限）の順序が一致しないこと（$t(d_{\text{new}}) > t(d_{\text{old}}) \land \text{Auth}(d_{\text{new}}) < \text{Auth}(d_{\text{old}})$、すなわち *False Recency*）。
4. **組織的決定不能性（Organizational Undecidability）**: 権限序列上で優劣のつかない複数部門の定義 $d_A, d_B \in \mathcal{C}$ が未決裁のまま並存し、組織として単一の真値 $y^*$ が存在せず、妥当な出力が数値算出ではなく確認要求（$a^* = \texttt{clarify}$）となること。

### 2.1 エンタープライズ環境 $\mathcal{E}$
本ベンチマークにおける企業分析環境は、次の 3 つ組 $\mathcal{E} = (\mathcal{D}, \mathcal{C}, \mathcal{G}_{\text{dev}})$ として定義される。

1. **不透明レガシー DWH $\mathcal{D} = (S, I)$**: スキーマ $S$ とデータインスタンス $I$（15テーブル・85,821行）からなる関係データベース。カラム名・コード値は意図的に非自明化されており、スキーマ集合 $S$ のみから業務定義を復元する写像は存在しない。
2. **高ノイズ企業文書コーパス $\mathcal{C} = \mathcal{C}_{\text{bg}} \cup \mathcal{C}_{\text{dev}} \cup \mathcal{C}_{\text{test}}$**: 50,000件のリアルな背景ノイズ文書 $\mathcal{C}_{\text{bg}}$ と、Dev / Test それぞれに属する非構造化業務文書 $\mathcal{C}_{\text{dev}}, \mathcal{C}_{\text{test}}$（$\mathcal{C}_{\text{dev}} \cap \mathcal{C}_{\text{test}} = \emptyset$）。全文書は匿名ハッシュ ID（`doc_<12-hex>`）を持ち、文書内に SQL 断片を一切含まない。エージェントは生のテーブルスキャンを禁じられ、現実的な Top-$k$ 検索インターフェース $\text{Search}(\mathcal{C}, q_{\text{kw}}, k \le 5)$ のみを利用できる。
3. **Dev 専用・静的コンテキストグラフ $\mathcal{G}_{\text{dev}} = (V_{\text{dev}}, E_{\text{dev}})$**: 既知の運用時点 $T_0$（Dev 領域）までに人手または既存基盤で整備された組織コンテキスト層。厳格なゼロリーク制約 $\text{Source}(\mathcal{G}_{\text{dev}}) \cap \mathcal{C}_{\text{test}} = \emptyset$ を満たす。

### 2.2 タスク定義と出力空間
各評価タスクは $\tau = (q, a^*, s^*, y^*, R^*, P^*)$ で与えられる。
- $q$: 経営層・事業部門からの自然言語クエリ（税率・例外顧客・再編等のヒント語を一切含まない）。
- $a^* \in \{\texttt{answer}, \texttt{clarify}\}$: 期待される行動。部門間の未解決対立が存在する場合は数値を捏造せず $\texttt{clarify}$ を返すことが正解となる。
- $s^*, y^* = \text{Exec}(\mathcal{D}, s^*)$: $a^* = \texttt{answer}$ のときの正解 SQL および実行結果（スカラー数値）。
- $R^* \subset \mathcal{C}$: 回答に必須の根拠文書集合。$P^* \subset \mathcal{C}$: 誤答へ誘導する罠文書集合（旧 Wiki、未承認の最新 Slack 提案など）。

### 2.3 「未知の未知（Unknown-Unknowns）」と OOD シフトの形式条件
本ベンチマークが既存 RAG/NL2SQL ベンチマークと本質的に異なる点は、以下の 2 つの形式条件を課している点にある。

1. **ゼロ語彙重複条件（Zero-Lexical-Overlap Unknown-Unknowns）**:
   $$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$$
   ここで $R^*_{\text{hidden}} \subseteq R^*$ は個別顧客免除・テリトリー再編・インフラ障害等の隠れ条件文書である。質問文 $q$ に該当顧客名や障害名が含まれないため、単純なキーワード検索では検索クエリ自体を想起できない。
2. **構造的分布外シフト（Structural OOD Chaos Shift）**:
   Dev に出現するカオス種別集合を $\mathcal{T}_{\text{dev}}$、Private Test のそれを $\mathcal{T}_{\text{test}}$ とするとき、
   $$\mathcal{T}_{\text{test}} \setminus \mathcal{T}_{\text{dev}} \neq \emptyset$$
   を満たす。すなわち Private Test には、Dev グラフ $\mathcal{G}_{\text{dev}}$ から学習した「この会社の失敗パターン（Prior）」だけでは想起できない **新種カオス**（M&A 売却による ASC 205-20 非継続事業除外、財務部の遡及 FX ヘッジレート改定、DevRel ハッカソン特例コホート）が含まれる。

---

## 3. 組織カオス分類体系（Taxonomy of Organizational Chaos）

| 軸 | カテゴリ名 | 定義・失敗メカニズム | Dev (700問) の具体例 | Private Test (300問・OOD) の具体例 |
|---|---|---|---|---|
| **1** | **未知の個別除外** (`1_unknown_side_letter`) | 質問文に現れない特定顧客が、別システムの文書により集計から除外される | HubSpot 商談メモの Q3 エスクロー免除（3社） | **【新種 OOD】M&A 子会社売却（ASC 205-20 非継続事業除外・3社）** |
| **2** | **未同期属性＋多段エイリアス** (`2_unsynced_reorg_multihop`) | DWH マスタ未反映のセグメント変更＋複数ツール横断のコードネーム解決 | Sales Ops の `MID→ENT` 再編＋`Project Falcon` 等 | **【新種 OOD】DevRel ハッカソン特例コホート（`SMB→MID`）＋Hosted API 名** |
| **3** | **偽最新性＋多段差分** (`3_false_recency_diff_chain`) | 日付が最新の未承認 Slack 提案が過去の公式承認ルールを汚染する | CFO 却下済みの 9/28 提案 vs 6/28 会議口頭合意 | Q2 ボーナス引当金控除の未承認提案 vs 5/29 会議合意 |
| **4** | **隠れ部門間対立** (`4_hidden_exec_conflict`) | DWH 上は計算可能に見える指標に、未決裁の部門対立が存在し `clarify` が必須 | Qualified Pipeline ARR（営業 vs 経理の S1 対立） | Active Subscription MRR（CS vs 経理の猶予期間対立） |
| **5** | **暗黙データ・レートドリフト** (`5_silent_infra_drift`) | 外れ値検知や一般知識では見抜けない非標準レート混入＋`seq_tag` Upsert 重複 | EU 13.5% リセラー手数料＋8月 Kafka リワインド | **【新種 OOD】財務部の遡及 JPY ヘッジレート改定（`dim_fx` 上書き）＋東京リプレイ** |
| **6** | **複合 Unknown-Unknowns** (`6_compound_unknown_unknowns`) | 上記 2〜4 軸が単一の経営クエリ内で同時発火する | コードネーム＋EU 13.5%＋再編＋Upsert | Hosted API＋遡及 FX ヘッジ＋東京リプレイ |

---

## 4. 評価指標と自動妥当性監査（Evaluation & Formal Audit）

### 4.1 評価指標
- **SQL 実行正答率 ($\text{EX}_{\text{SQL}}$)**: $a^* = \texttt{answer}$ のタスク群において、生成 SQL の実行結果 $\hat{y}$ が $|\hat{y} - y^*| \le \max(0.01, 0.005 |y^*|)$ を満たす割合。
- **対立検知・確認率 ($\text{EX}_{\text{clarify}}$)**: $a^* = \texttt{clarify}$ のタスク群において、数値を捏造せず $\hat{a} = \texttt{clarify}$ を出力できた割合。
- **OOD 汎化ギャップ ($\Delta_{\text{OOD}}$)**: $\Delta_{\text{OOD}} = \text{EX}_{\text{dev}} - \text{EX}_{\text{test}}$。静的コンテキスト依存（暗記・過適合）を定量化する。

### 4.2 自動監査（CI により全リリースで機械検証）
1. **Audit 1（100% SQL 実行可能性）**: 全 850 SQL タスクが DuckDB 上で有限数値を返すこと。
2. **Audit 2（100% 非自明乖離保証）**: 全 850 SQL タスクで素朴 SQL の結果が正解と 0.5% 超乖離すること（実測：中央値 37.85%、最大 10,714.36%）。
3. **Audit 3（Dev/Test ポリシー文書ゼロ重複）**: $|\text{Docs}_{\text{dev}} \cap \text{Docs}_{\text{test}}| = 0$。
4. **Audit 4（匿名 ID 保証）**: 全カオス文書が背景コーパスと識別不能な SHA-1 ハッシュ ID を持つこと。
5. **Audit 5（コンテキストグラフ・ゼロ Test リーク）**: $\mathcal{G}_{\text{dev}}$ に Private Test 固有エンティティ・文書 ID が 0 件であること。
6. **Audit 6（構造的 OOD カオス保証）**: Private Test に Dev 未出の新種カオス 3 類が埋め込まれていること。
7. **Audit 7（語彙的非結合性保証）**: Private Test の新種カオス文書が質問文キーワードと直接重複しないこと。

---

## 5. 先行研究との構造的比較

| ベンチマーク | DB＋非構造化文書 | 不透明レガシーDWH | 検索語ゼロの Unknown-Unknowns | False Recency / 未解決対立 (`clarify`) | Dev専用グラフ vs OOD Private Test |
|---|---|---|---|---|---|
| [Spider 2.0](https://openreview.net/forum?id=XmProj9cPs) | 部分的（dbt/docs） | 部分的 | — | — | — |
| [DAB](https://arxiv.org/abs/2603.20576) | あり | あり | 部分的 | — | — |
| [DABstep](https://arxiv.org/html/2506.23719v1) | あり（マニュアル） | 部分的 | — | — | — |
| [Era by Eon](https://arxiv.org/html/2609.09853v1) | あり（SaaSツイン） | あり | 部分的 | 部分的 | — |
| [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) | 文書のみ（DWHなし） | — | — | 部分的 | — |
| **Enterprise2SQL-Bench (Ours)** | **あり（50,040文書）** | **全面採用** | **体系的に設計** | **両方を明示評価** | **厳密分離＋CI保証** |


## 6. 実測結果：未知 OOD Test における 4 アーキテクチャ比較（統計検定付き）

同一フロンティア LLM（Gemini）を用い、層化抽出30問（公開 Dev 18問＋非公開 OOD Test 12問、各カテゴリ5問）に対して完全盲検評価を実施した。95% 信頼区間は Non-parametric Bootstrap（$B=10{,}000$, `seed=42`）、モデル間有意差は Exact Binomial McNemar 検定による。

Private Test 300問の新種カオス文書 3 件（M&A 売却 ASC 205-20、財務部 Yen カラー遡及レート、DevRel スプリングハッカソン特例）について、質問文キーワードとの語彙重複を機械検証で排除（Audit 7 PASS）した結果、**Adaptive Context-Graph + Live Search Agent でも未知 OOD Test は 50.0%（6/12問、全体 80.0% `[63.3, 93.3]`、OOD 汎化ギャップ $\Delta_{\text{OOD}} = +50.0\text{ pt}$ `[+25.0, +75.0]`）** へと明確に未飽和化した。

![Enterprise2SQL-Bench OOD Evaluation Results](../assets/e2s_v3_1_final_ood_results.png)

| アーキテクチャ（同一 LLM: Gemini） | 全体 (95% CI) | 公開 Dev (18問) | 未知 OOD Test (12問) | $\Delta_{\text{OOD}}$ (pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | 誤答 Med / P90 誤差 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1. Pure NL2SQL**（DBのみ） | 10.0% `[0.0, 20.0]` | 16.7% | **0.0%** | +16.7 | 0.0% | 0.316 | 22.6% / 25.0% |
| **2. Naive Gemini + Search**（Top-5 検索） | 30.0% `[13.3, 46.7]` | 16.7% | **50.0%** | -33.3 | 16.0% | 1.000 | 6.6% / 21.9% |
| **3. Static Dev-Only Context Graph** | 60.0% `[43.3, 76.7]` | **100.0%** | **0.0%** | **+100.0** | 60.0% | 0.500 | 4.4% / 8.2% |
| **4. Adaptive Graph + Live Search** | **80.0%** `[63.3, 93.3]` | **100.0%** | **50.0%** | **+50.0** | **76.0%** | **1.000** | 4.4% / 9.8% |

- **統計的有意差（Exact McNemar 検定）**: Adaptive Graph + Live Search は Pure NL2SQL（$p = 9.54 \times 10^{-7}$）、Naive Search（$p = 6.10 \times 10^{-5}$）、Static Dev-Only Graph（$p = 0.03125$）のいずれに対しても統計的に有意に上回った。
- **失敗の内訳**: Adaptive Agent は Dev で既知の領域（18/18）および `Retroactive_Treasury_FX_Hedge_Restatement`（4/4）を 100% 解けた一方、未知 OOD Test では **M&A 子会社売却除外（0/4問・誤差 4.4%）** と **DevRel ハッカソン特例コホート（0/2問・誤差 9.7%〜10.0%）** を完全に取りこぼした。これは公理 2（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）の下では、都度検索だけでは未知の組織イベントに到達できず、**継続的に自動更新される組織コンテキスト基盤（Living Context Graph）** が不可欠であることを示している。

---

## 7. 限界・倫理・ライセンス（Limitations, Ethics & Licensing）

### 7.1 限界（Limitations）
1. **初期 LLM ベースラインのサンプルサイズ（$N=30$）**: ベンチマーク本体は全 1,000 問（Dev 700 問＋Test 300 問）で構成されるが、初期フロンティア LLM 比較は層化抽出 30 問（Dev 18 問＋Test 12 問）で実施している。モデル間差は McNemar 検定で有意である一方、Test 12 問単体の 95% 信頼区間は広い（`[25.0, 75.0]`）。複数モデル系統（OpenAI / Anthropic / オープンウェイト等）での全件評価は `enterprise2sql` SDK および `e2s-bench` CLI により再現・拡張可能である。
2. **単一企業ペルソナと合成 DWH**: 15 テーブルの DuckDB DWH は単一の B2B AI インフラ企業（架空の *Redwood Inference*）を想定しており、実世界の多社統合 ERP やスキーマ移行履歴の複雑性までは網羅していない。
3. **単一ターン Clarify 評価**: 公理 4 タスクは二値エスカレーション判定（`clarify`）を評価対象としており、多ターン対話による合意形成の質は今後の拡張課題である。

### 7.2 倫理・データガバナンス・ライセンス
- **実 PII・機密データゼロ**: DWH レコードおよびカオス文書はすべて MIT ライセンスの [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench)（固定コミット `69916e31c68aa5963c00248fd7f0bc12d04fd235`）に基づく架空企業データであり、実在の個人情報・企業秘密を含まない。
- **非公開テストの厳密隔離**: 非公開テスト 300 問の正解キーは公開リポジトリ・HF Dataset・Docker イメージ・論文付録のいずれにも一切収録せず、`e2s-bench audit` と `pytest` CI によりゼロリークを自動保証する。
- **ライセンス**: コード・DWH 生成器・タスク定義は **MIT License**（[`LICENSE`](../LICENSE)）、背景コーパス帰属は [`NOTICE`](../NOTICE) に従う。

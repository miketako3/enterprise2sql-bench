# Enterprise2SQL-Bench v2.0 (Unknown-Unknowns & Context-Graph Edition)

[English README](./README.md) | [論文形式レポート (`docs/PAPER.md`)](./docs/PAPER.md) | [ベンチマーク仕様・構築手法・5段階監査 (`docs/BENCHMARK_SPEC.md`)](./docs/BENCHMARK_SPEC.md)

**Enterprise2SQL-Bench v2.0（Unknown-Unknowns & Context-Graph Edition）** は、「**Pure NL2SQL だけでなく、ナイーブな LLM＋検索（RAG）も現実の企業カオスでは破綻し、構造化された組織コンテキスト層（Context Graph）が不可欠である**」ことを実証するための **1,000タスク規模（公開 Dev 700問 + 非公開 Entity-Disjoint Test 300問）** のオープンベンチマークです。

Onyx 社公開の [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench)（MIT ライセンス）から抽出した **50,043文書**（完全匿名 SHA-1 ID 化・文書内 SQL 断片ゼロ）と、15テーブルの不透明レガシー DuckDB DWH を統合しています。

![Enterprise2SQL-Bench v2.0 3-Way Architectural Comparison](./assets/e2s_v2_3way_comparison.png)

## 主な実験結果（同一のフロンティア LLM＝Gemini による3アーキテクチャ完全盲検比較）

| アーキテクチャ（同一 LLM: Gemini） | SQL実行タスク (25問) | 全タスク (Clarify含 30問) | 未知の個別免除 | 未同期テリトリー再編 | 偽最新性＋多段差分 | 暗黙インフラ事故 |
|---|---:|---:|---:|---:|---:|---:|
| **1. Gemini Pure NL2SQL**（DBのみ） | **0.0%** (0/25) | **10.0%** (3/30) | 0% | 0% | 0% | 0% |
| **2. Naive Gemini + Search Tool**（都度Top-5検索） | **16.0%** (4/25) | **30.0%** (9/30) | **0%** | **0%** | **0%** | 40% |
| **3. Gemini + Organizational Context Graph** | **100.0%** (25/25) | **100.0%** (30/30) | **100%** | **100%** | **100%** | **100%** |

- **なぜ「ナイーブな Gemini＋検索」が SQL タスクで 16.0% に沈むのか**: 質問文に一切出てこない **Unknown-Unknowns（未知の未知）**——HubSpot 商談メモに埋もれた特定3社の個別免除（Side-Letter）、DWH 未反映のテリトリー再編（`MID→ENT`）、`#eng-platform` の Kafka リワインド事故——に対して、単純な都度検索では **「何を検索すればいいか」自体が分からず**、3カテゴリすべて **0.0%** に沈みます。
- **組織コンテキスト層（Context Graph）の効果**: テーブル↔障害、顧客ID↔個別免除・再編、指標↔承認系譜を事前構造化することで、**まったく同じ Gemini のまま SQL 正答率が 16.0% → 100.0%（+84.0pt）** へ跳ね上がります。

## クイックスタート & GitHub 公開手順

```bash
pip install -e ".[dev]"
pytest -v
```

```bash
git init && git add . && git commit -m "Release Enterprise2SQL-Bench v2.0 (Unknown-Unknowns & Context-Graph Edition)"
gh repo create miketako3/enterprise2sql-bench --public --source=. --remote=origin --push
```


## v2.1 追試：Dev専用 Context Graph（Test リーク 0）における「静的グラフ vs 自律探索」比較

`context_graph.json` から Private Test 300問の情報（Q2・JP・Hosted API・MRR対立）を100%削除し（CI でゼロリーク自動検証）、**既知領域（Dev 18問）vs 未知領域（Test 12問）** を4方式で比較した結果は以下の通りです。

![v2.1 4-Way Dev vs Unseen Test](./assets/e2s_v2_1_4way_dev_vs_test.png)

| アーキテクチャ（同一 LLM: Gemini） | 全体 (30問) | 公開 Dev (18問) | 未知の Test (12問) | 示唆 |
|---|---:|---:|---:|---|
| **1. Pure NL2SQL** | 10.0% | 16.7% | **0.0%** | スキーマだけでは未知領域も完全破綻 |
| **2. Naive Gemini + Search** | 30.0% | 16.7% | **50.0%** | 個別免除・再編など検索語のない例外で 0% |
| **3. Static Dev-Only Context Graph** | 60.0% | **100.0%** | **0.0%** | 事前整理だけでは未知・ドリフト領域で 0% に暴落 |
| **4. Adaptive Graph + Live Search** | **100.0%** | **100.0%** | **100.0%** | Devの失敗パターンを事前知識（Prior）として未知領域を自律探索 |

> **正直な限界と v3.0 への課題**: 4番が未知 Test でも 100% に達したのは、Test が「Dev と同じ種類のカオス（エスクロー免除・テリトリー再編・決済手数料）」の別期間・別地域版であり、エージェントが Dev グラフから「この会社には免除や再編がある」という事前知識（Prior）を得て的確な検索語を打てたためです。今後は **Dev に一切登場しない全く新しい種類のカオス** を Test に導入することで、Adaptive Agent すら未飽和（50〜70%）に留まる設計へ拡張可能です。


## 6. v3.1 実測結果：公理 2（語彙的非結合性）厳密化による未飽和 OOD 評価

Private Test 300問の新種カオス文書 3 件（M&A 売却 ASC 205-20、財務部 Yen カラー遡及レート、DevRel スプリングハッカソン特例）から質問文キーワードを 1 語残らず機械検証で排除（Audit 7 PASS）した結果、**Adaptive Context-Graph + Live Search Agent でも未知 OOD Test は 50.0%（6/12問、全体 80.0%、OOD 汎化ギャップ $\Delta_{\text{OOD}} = +50.0\text{ pt}$）** へと明確に未飽和化した。

![Enterprise2SQL-Bench v3.1 Final OOD Results](./assets/e2s_v3_1_final_ood_results.png)

| アーキテクチャ（同一 LLM: Gemini） | 全体 (30問) | 公開 Dev (18問) | 未知 OOD Test (12問) | $\Delta_{\text{OOD}}$ |
|---|---:|---:|---:|---:|
| **1. Pure NL2SQL**（DBのみ） | 10.0% | 16.7% | **0.0%** | +16.7 pt |
| **2. Naive Gemini + Search**（Top-5 検索） | 30.0% | 16.7% | **50.0%** | — |
| **3. Static Dev-Only Context Graph** | 60.0% | **100.0%** | **0.0%** | **+100.0 pt** |
| **4. Adaptive Graph + Live Search (v3.1)** | **80.0%** | **100.0%** | **50.0%** | **+50.0 pt** |

- **失敗の内訳**: Adaptive Agent は Dev で既知の領域（18/18）は 100% 解けた一方、未知 OOD Test では **M&A 子会社売却除外（0/4問・誤差 4.4%）** と **DevRel ハッカソン特例コホート（0/2問・誤差 9.7%〜10.0%）** を完全に取りこぼした。これは公理 2（$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$）の下では、都度検索だけでは未知の組織イベントに到達できず、**継続的に自動更新される組織コンテキスト基盤（Living Context Graph）** が不可欠であることを示している。

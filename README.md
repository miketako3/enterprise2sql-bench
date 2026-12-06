# Enterprise2SQL-Bench

[日本語版 README はこちら (README.ja.md)](./README.ja.md) | [Technical Paper (EN: `docs/PAPER.md`)](./docs/PAPER.md) | [論文形式レポート (JA: `docs/PAPER.ja.md`)](./docs/PAPER.ja.md) | [Benchmark Spec (`docs/BENCHMARK_SPEC.md`)](./docs/BENCHMARK_SPEC.md)

**Enterprise2SQL-Bench** (`v0.1.0`, benchmark spec v3.1) is an open, **1,000-task** benchmark (**700 public `dev`** + **300 strictly entity-disjoint blind `test`**) for evaluating data analysis AI agents under realistic enterprise chaos—where both **Pure NL2SQL** and **Naive LLM + Search (RAG)** fail without a structured **Organizational Context Layer (Context Graph)**.

Built atop **50,040 anonymous corporate documents** (49,997 background docs from [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) @ `69916e31c68a`, MIT License + 43 domain/distractor docs) paired with a deterministic 15-table opaque legacy DuckDB DWH (**14,686 rows**, `--seed 42`) and zero executable SQL queries or physical table names in prose.

## Key Empirical Results (Stratified Blind Evaluation, $N=30$: 18 Dev + 12 Test)

With Private Test knowledge completely excluded from `context_graph.json` (enforced by `pytest` CI) and three novel out-of-distribution (OOD) organizational events embedded in Private Test with zero FTS5 Porter-stemmed keyword overlap against target questions (Audit 7 PASS):

![Enterprise2SQL-Bench OOD Evaluation Results](./assets/e2s_v3_1_final_ood_results.png)

| Architecture (Frontier LLM: Gemini, $N=30$) | Corpus | Overall (95% CI) | Public Dev (18) | Unseen Test (12) | $\Delta_{\text{OOD}}$ (pt) |
|---|---|---:|---:|---:|---:|
| **1. Pure NL2SQL** (DB Only) | v2.0/v2.1 | 10.0% `[0.0, 20.0]` | 16.7% | **0.0%** | +16.7 |
| **2. Naive LLM + Search** (Top-5 BM25) | v2.0/v2.1 | 30.0% `[13.3, 46.7]` | 16.7% | 50.0% | -33.3 |
| **3. Static Dev-Only Context Graph** | v2.1 | 60.0% `[43.3, 76.7]` | **100.0%** | **0.0%** | **+100.0** |
| **4. Adaptive Graph + Live Search (v3.1 OOD)** | **v3.1 OOD** | **80.0%** `[63.3, 93.3]` | **100.0%** | **50.0%** `[25.0, 75.0]` | **+50.0** |

> **Transparency Note**: In the initial snapshot ($N=30$, 27 unique stripped questions), baselines 1–3 were evaluated on the pre-OOD v2.0/v2.1 corpus while Adaptive Graph + Live Search was evaluated on v3.1 Strict Axiom-2 OOD (see [`docs/PAPER.md`](./docs/PAPER.md) §5 & §7 for separated controlled tables and statistical caveats). Full 700-Dev / 300-Test evaluation across any LLM family is supported via the `enterprise2sql` SDK.

- **Why Naive Gemini + Search struggles**: In real enterprises, critical exceptions share **zero keywords** with the user's question (*Unknown-Unknowns*)—such as silent escrow side-letters on unnamed accounts, unsynced territory realignments, or M&A divestiture exclusions. A stateless search tool does not know what to search for.
- **Why Static Graphs alone collapse on unseen shifts**: A static Dev-only Context Graph reaches **100.0%** on known Dev domains (18/18) but drops to **0.0%** on unseen Test shifts.
- **Why OOD Test remains unsaturated even for Adaptive Agents**: While Adaptive Graph + Live Search solves 100% of Dev (18/18), it still misses novel unseen OOD events (50.0% on Test, $\Delta_{\text{OOD}} = +50.0\text{ pt}$), highlighting the need for continuously updated organizational context layers.

## Reference Ablations

### 3-Way Architectural Comparison (Full Context Graph Upper Bound)

![Enterprise2SQL-Bench 3-Way Architectural Comparison](./assets/e2s_v2_3way_comparison.png)

| Architecture (Same Frontier LLM) | SQL Execution Tasks (25) | All Tasks incl. Clarify (30) | Unknown Side-Letters | Unsynced Reorg | False Recency Chain | Silent Infra Drift |
|---|---:|---:|---:|---:|---:|---:|
| **1. Gemini Pure NL2SQL** (DB Only) | **0.0%** (0/25) | **10.0%** (3/30) | 0% | 0% | 0% | 0% |
| **2. Naive Gemini + Search Tool** (Top-5 BM25 API) | **16.0%** (4/25) | **30.0%** (9/30) | **0%** | **0%** | **0%** | 40% |
| **3. Gemini + Organizational Context Graph** | **100.0%** (25/25) | **100.0%** (30/30) | **100%** | **100%** | **100%** | **100%** |

### Dev-Only Context Graph (In-Distribution Chaos Classes)

When Test shares the same structural chaos classes as Dev (escrow holds, territory reorgs, settlement fees) on unseen periods/regions, Adaptive Graph + Live Search uses Dev priors to reach 100% across both splits—motivating the inclusion of novel OOD chaos classes in the main benchmark above:

![Dev-Only 4-Way Comparison](./assets/e2s_v2_1_4way_dev_vs_test.png)

## Quickstart & Integrity CI

```bash
pip install -e ".[dev]"
pytest -v
```

## License & Attribution

MIT License ([`LICENSE`](./LICENSE)). Corporate corpus derived from [onyx-dot-app/EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) (MIT License; see [`NOTICE`](./NOTICE)).

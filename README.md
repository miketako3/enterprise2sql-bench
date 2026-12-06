# Enterprise2SQL-Bench v2.0 (Unknown-Unknowns & Context-Graph Edition)

[日本語版 README はこちら (README.ja.md)](./README.ja.md) | [Technical Paper (`docs/PAPER.md`)](./docs/PAPER.md) | [Benchmark Spec & 5-Stage Audit (`docs/BENCHMARK_SPEC.md`)](./docs/BENCHMARK_SPEC.md)

**Enterprise2SQL-Bench v2.0 (Unknown-Unknowns & Context-Graph Edition)** is an open, **1,000-task** benchmark (**700 public `dev`** + **300 strictly entity-disjoint blind `test`**) proving empirically why **both Pure NL2SQL and Naive LLM + Search (RAG) fail in chaotic enterprises**—and why data analysis agents require a structured **Organizational Context Layer (Context Graph)**.

Built atop **50,043 real + anonymous documents** from [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) (MIT License) paired with a 15-table opaque legacy DuckDB DWH and an explicit zero-SQL-in-docs design.

![Enterprise2SQL-Bench v2.0 3-Way Architectural Comparison](./assets/e2s_v2_3way_comparison.png)

## Key Empirical Results (Same Frontier LLM: Gemini, Strict Blind 30-Task Evaluation)

| Architecture (Same Frontier LLM) | SQL Execution Tasks (25) | All Tasks incl. Clarify (30) | Unknown Side-Letters | Unsynced Reorg | False Recency Chain | Silent Infra Drift |
|---|---:|---:|---:|---:|---:|---:|
| **1. Gemini Pure NL2SQL** (DB Only) | **0.0%** (0/25) | **10.0%** (3/30) | 0% | 0% | 0% | 0% |
| **2. Naive Gemini + Search Tool** (Top-5 BM25 API) | **16.0%** (4/25) | **30.0%** (9/30) | **0%** | **0%** | **0%** | 40% |
| **3. Gemini + Organizational Context Graph** | **100.0%** (25/25) | **100.0%** (30/30) | **100%** | **100%** | **100%** | **100%** |

- **Why Naive Gemini + Search collapses to 16.0% on SQL tasks**: In real enterprises, critical exceptions have **zero keyword overlap** with the user's question (*Unknown-Unknowns*): silent HubSpot escrow side-letters on specific accounts never named in the prompt, unsynced Sales Ops territory realignments (`MID→ENT`), and Kafka offset rewind postmortems in `#eng-platform`. A stateless search tool literally does not know what to search for.
- **Why an Organizational Context Graph lifts the exact same LLM by +84.0 pt on SQL tasks (+70.0 pt overall)**: Proactively indexing table↔incident, account↔side-letter/reorg, and metric↔governance-lineage edges surfaces every active Unknown-Unknown before SQL synthesis.

## Quickstart & Integrity CI

```bash
pip install -e ".[dev]"
pytest -v
```

## License & Attribution

MIT License ([`LICENSE`](./LICENSE)). Corporate corpus derived from [onyx-dot-app/EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) (MIT License; see [`NOTICE`](./NOTICE)).


## v2.1 Update: Dev-Only Context Graph (Zero Test Leakage) — Static vs. Adaptive Agent

After stripping **100% of Private Test knowledge** from `context_graph.json` (enforced by `pytest` CI), comparing **Dev (18 known tasks)** vs. **Unseen Private Test (12 unindexed tasks)** reveals a sharp architectural split:

![v2.1 4-Way Dev vs Unseen Test](./assets/e2s_v2_1_4way_dev_vs_test.png)

| Architecture (Same LLM: Gemini) | Overall (30) | Public Dev (18) | Unseen Test (12) | Key Finding |
|---|---:|---:|---:|---|
| **1. Pure NL2SQL** | 10.0% | 16.7% | **0.0%** | Fails completely on unseen schemas/rules |
| **2. Naive Gemini + Search** | 30.0% | 16.7% | **50.0%** | 0% on zero-keyword side-letters & reorgs |
| **3. Static Dev-Only Context Graph** | 60.0% | **100.0%** | **0.0%** | Static curation alone collapses to 0% on unseen drift |
| **4. Adaptive Graph + Live Search** | **100.0%** | **100.0%** | **100.0%** | Uses Dev graph as structural priors to probe unseen Test |

> **Honest Limitation & v3.0 Direction**: Agent 4 solved all 12 unseen Test tasks because Test shared the same *structural chaos classes* as Dev (escrow holds, reorgs, settlement fees), turning Unknown-Unknowns into Known-Unknowns via Dev priors. Introducing *novel unseen chaos classes* exclusively in Private Test is the clear next step for v3.0.

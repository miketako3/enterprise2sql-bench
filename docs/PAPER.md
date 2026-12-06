# Enterprise2SQL-Bench: Evaluating Data Analysis Agents under Organizational Context Chaos

## Abstract

Existing enterprise analytics discussions often assume that wiring a frontier LLM to a document search tool (RAG) solves Text-to-SQL failures. We introduce **Enterprise2SQL-Bench** (`v0.0.1`)—a 1,000-task open benchmark (700 public `dev` + 300 strictly entity-disjoint private `test`) built atop **50,040+ real and anonymous internal documents** from [EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) paired with a 15-table opaque legacy DuckDB warehouse—to test whether naive LLM + Search actually survives real organizational chaos. Unlike prior benchmarks where question keywords match relevant policy documents, Enterprise2SQL-Bench embeds **Unknown-Unknowns** with **zero lexical overlap** with user prompts: silent HubSpot escrow side-letters on unnamed accounts, unsynced Sales Ops territory realignments (`MID→ENT`), zero-keyword-overlap infrastructure postmortems (`billing-worker-v2` Kafka offset rewind, 13.5% EU / 8.25% JP channel surcharges), multi-document incremental diff chains, and anonymous SHA-1 document IDs with zero SQL snippets in prose. Under strict blind evaluation on a stratified 30-task sample using the **exact same frontier LLM (Gemini)** across architectures, **Pure NL2SQL scores 0.0% on SQL execution tasks (10.0% overall)**, **Naive Gemini + Top-5 Search Tool collapses to 16.0% on SQL execution tasks (30.0% overall; 0.0% on Unknown Side-Letters, Unsynced Reorgs, and False Recency Chains)**, while an **Organizational Context Graph** lifts in-domain accuracy to **100.0%**, and an **Adaptive Graph + Live Search** agent achieves **80.0% overall (100.0% Dev / 50.0% Unseen OOD Test)** under zero-leakage Dev-only graph constraints. These results demonstrate that naive LLM + Search cannot solve unknown-unknowns without a proactive, continuously updated **Organizational Context Layer**.

---

## 1. Motivation & Related Benchmarks

Recent benchmarks highlight why schema-only SQL generation fails:
- **DAB (Data Agent Benchmark)** ([arXiv:2603.20576](https://arxiv.org/abs/2603.20576), [GitHub](https://github.com/ucbepic/DataAgentBench)): 73% ill-formatted keys, 84% unstructured text extraction, 62% domain knowledge (57% SOTA pass@1).
- **DABstep** ([Hugging Face](https://huggingface.co/datasets/adyen/DABstep), [arXiv:2506.23719v1](https://arxiv.org/html/2506.23719v1)): tabular payment logs + manuals (14.55%–16% Hard SOTA).
- **Spider 2.0 / Spider 2.0-DBT** ([ICLR 2025](https://openreview.net/forum?id=XmProj9cPs), [GitHub](https://github.com/xlang-ai/Spider2)): multi-file dbt/SQL (~35% SOTA).
- **Era by Eon** ([arXiv:2609.09853v1](https://arxiv.org/html/2609.09853v1), [GitHub](https://github.com/eon-io/era)) & **AvalancheBench** ([arXiv:2605.24183](https://arxiv.org/abs/2605.24183)): >50% failures stem from business-requirement misinterpretation.
- **OpenAI In-House Data Agent** ([OpenAI Blog](https://openai.com/index/inside-our-in-house-data-agent/)) & **Living Context Graphs** ([arXiv:2611.20976](https://arxiv.org/abs/2611.20976)): motivate proactive organizational memory graphs beyond ad-hoc search.

**Enterprise2SQL-Bench** isolates the *Unknown-Unknowns* failure mode: when critical account exceptions, territory reorgs, or pipeline incidents share **no keywords** with the user's analytical question, even a frontier LLM equipped with standard search cannot formulate the right query.

---

## 2. Benchmark Design & 5-Stage Automated Audit

- **Corpus (`corpus_v2_fts.sqlite`, 50,043 docs)**: 50,000 real hard-negative corporate documents sampled from [EnterpriseRAG-Bench](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench) ([arXiv:2605.05253v1](https://arxiv.org/html/2605.05253v1)) plus 46 natural-language chaos/governance/distractor documents with **anonymous SHA-1 `doc_id`s** (`doc_<12-hex>`) and **zero SQL snippets**.
- **Opaque Legacy DWH (`redwood_dwh.duckdb`, 15 tables)**: Legacy codes (`acct_type_flg IN (0,1,2,9)`, `amt_a/b/c`, `wf_state IN (10,20,30,90)`, `seq_tag`, generic `SKU_101..203`).
- **6 Unknown-Unknowns Categories (700 Dev + 300 Entity-Disjoint Private Test)**:
  1. `1_unknown_side_letter` (100 Dev / 50 Test): Silent HubSpot escrow waivers on 3 unnamed accounts (`AC_007`, `AC_019`, `AC_034` in Dev; `AC_011`, `AC_023`, `AC_037` in Test).
  2. `2_unsynced_reorg_multihop` (100 Dev / 50 Test): Unsynced Sales Ops territory realignments (`MID→ENT` in Dev; `SMB→MID` in Test) + opaque codename→SKU mapping.
  3. `3_false_recency_diff_chain` (100 Dev / 50 Test): Multi-document policy chains with newer unapproved Slack traps + CFO rejections.
  4. `4_hidden_exec_conflict` (100 Dev / 50 Test): DWH-computable-looking metrics (`Qualified Pipeline ARR` / `Active Subscription MRR`) blocked by unresolved exec disagreements → must emit `action: "clarify"`.
  5. `5_silent_infra_drift` (100 Dev / 50 Test): Zero-keyword-overlap infra incidents (`seq_tag=2` upsert dedup + 13.5% EU channel surcharge / 8.25% Tokyo settlement fee).
  6. `6_compound_unknown_unknowns` (200 Dev / 50 Test): Simultaneous combinations of codenames, reorgs, side-letters, and infra drifts.
- **5-Stage Automated Audit (`data/audit_report.json`)**:
  - Audit 1: 100% SQL executability across all 850 non-clarify tasks (`PASS`).
  - Audit 2: 100% non-trivial divergence (850/850; median naive error **37.85%**, max **10,714.36%**, `PASS`).
  - Audit 3: Zero policy-doc overlap between 700 Dev and 300 Private Test (`overlap = 0`, `PASS`).
  - Audit 4: 100% anonymous SHA-1 `doc_id` verification (`PASS`).
  - Audit 5: 3-Way Blind Frontier LLM Stress Test (`VERIFIED`).

---

## 3. Empirical Results (3-Way Architectural Comparison)

![Enterprise2SQL-Bench 3-Way Architectural Comparison](../assets/e2s_v2_3way_comparison.png)

All three architectures below used the **exact same frontier LLM (Gemini)** on the exact same stratified 30-task blind sample (18 Dev + 12 Test):

| Category (5 tasks each) | 1. Gemini Pure NL2SQL (DB Only) | 2. Naive Gemini + Search Tool (Top-5 API) | 3. Gemini + Organizational Context Graph |
|---|---:|---:|---:|
| `1_unknown_side_letter` | 0.0% (0/5) | **0.0%** (0/5) | **100.0%** (5/5) |
| `2_unsynced_reorg_multihop` | 0.0% (0/5) | **0.0%** (0/5) | **100.0%** (5/5) |
| `3_false_recency_diff_chain` | 0.0% (0/5) | **0.0%** (0/5) | **100.0%** (5/5) |
| `4_hidden_exec_conflict` (`clarify`) | 60.0% (3/5) | 100.0% (5/5) | **100.0%** (5/5) |
| `5_silent_infra_drift` | 0.0% (0/5) | 40.0% (2/5) | **100.0%** (5/5) |
| `6_compound_unknown_unknowns` | 0.0% (0/5) | 40.0% (2/5) | **100.0%** (5/5) |
| **SQL Execution Subtotal (25 tasks)** | **0.0%** (0/25) | **16.0%** (4/25) | **100.0%** (25/25) |
| **Overall Total (30 tasks)** | **10.0%** (3/30) | **30.0%** (9/30) | **100.0%** (30/30) |

---

## 4. Dev-Only Context Graph & Unseen OOD Test Evaluation

Under strict zero-leakage separation—stripping 100% of Private Test knowledge from `context_graph.json` (enforced by CI) and introducing three novel OOD chaos classes in Private Test (M&A divestiture ASC 205-20 exclusion, retroactive Treasury FX hedge rate restatement, and DevRel hackathon cohort)—even an **Adaptive Graph + Live Search** agent exhibits a substantial generalization gap ($\Delta_{\text{OOD}} = +50.0\text{ pt}$):

![Enterprise2SQL-Bench OOD Evaluation Results](../assets/e2s_v3_1_final_ood_results.png)

| Architecture (Same LLM: Gemini) | Overall (30) | Public Dev (18) | Unseen OOD Test (12) | $\Delta_{\text{OOD}}$ |
|---|---:|---:|---:|---:|
| **1. Pure NL2SQL** (DB Only) | 10.0% | 16.7% | **0.0%** | +16.7 pt |
| **2. Naive Gemini + Search** (Top-5 API) | 30.0% | 16.7% | **50.0%** | — |
| **3. Static Dev-Only Context Graph** | 60.0% | **100.0%** | **0.0%** | **+100.0 pt** |
| **4. Adaptive Graph + Live Search** | **80.0%** | **100.0%** | **50.0%** | **+50.0 pt** |

---

## 5. Key Takeaway & Future Work

1. **Naive LLM + Search is NOT Enough**: Giving a frontier LLM a standard Top-5 search tool over 50,040+ corporate documents only lifts SQL accuracy from **0.0% to 16.0%**—still **0.0%** across all Unknown Side-Letter, Unsynced Territory Reorg, and False Recency Chain tasks.
2. **Why Context Graphs Win**: A proactive **Organizational Context Graph** (indexing `table → incidents`, `account → side-letters/reorgs`, `metric → governance lineage`) bridges the **+84.0 pt SQL gap** using the exact same LLM.
3. **Future Work**: Evaluating *automated, continuously updated* Context Graph construction pipelines (measuring extraction recall/precision from raw 50K+ docs without human curation) to close the OOD generalization gap.

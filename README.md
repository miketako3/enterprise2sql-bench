# Enterprise2SQL-Bench

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Spec: v4.0](https://img.shields.io/badge/Spec-v4.0%20Red--Team%20Verified-059669.svg)](./docs/BENCHMARK_SPEC.md)
[![Version: 0.0.1](https://img.shields.io/badge/Release-v0.0.1-2563EB.svg)](./pyproject.toml)
[![Zenodo DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.PENDING-64748B.svg)](https://zenodo.org)

**[English README](./README.md)** | **[日本語 README](./README.ja.md)** | **[Paper (EN)](./docs/PAPER.md)** | **[論文 (JA)](./docs/PAPER.ja.md)** | **[LaTeX Source](./paper/main.tex)** | **[Reproducibility](./REPRODUCIBILITY.md)**

> **Benchmarking Data Analysis AI Agents under Organizational Context Chaos** — 15 opaque DuckDB warehouse tables (20,610 rows), 51 anonymous corporate documents embedded in a 5,000-doc offline / 50,000-doc full haystack, **480 deduplicated tasks across 24 policy-disjoint clusters** (`dev` 12 clusters + `test_ood_public` 12 unseen clusters), **5 automated Red-Team attackers in CI**, and **1,176 real zero-contamination evaluations** across 6 architectures and 3 model tiers.

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](./assets/fig_main_dev_vs_ood_6way.png)

---

## Why Enterprise2SQL-Bench v4.0?

Conventional Text-to-SQL benchmarks (Spider, BIRD) assume self-explanatory schemas and database-contained truth. Real enterprise analytics fail simultaneously across **four formal axioms of Organizational Context Chaos** (Definition 1 in [`docs/PAPER.md`](./docs/PAPER.md)):

1. **Axiom 1 — Schema Non-Identifiability**: Opaque legacy fields (`amt_a/b/c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd`, `seq_tag`) with heavy-tailed Log-Normal seasonality and 970 non-incident additive `seq_tag=2` rows cannot be reverse-engineered from schema names or table statistics (all 36 statistical multiplier attacks fail; min error **1.38%**).
2. **Axiom 2 — Lexical Disjointness (*Unknown-Unknowns*)**: Mandatory hidden corporate exceptions (M&A divestitures, escrow carve-outs, Treasury FX collars, DevRel promo cohorts, APAC GST rebates, gateway replays, load-test purges) share **0/220 non-stopword FTS5 Porter stems** (exact NLTK 179 stopwords) with the user question—producing **0/220 raw-question Top-5 BM25 and TF-IDF hits** while remaining genuinely discoverable via multi-hop DWH & org exploration.
3. **Axiom 3 — Temporal-Authority Non-Monotonicity (*False Recency*)**: The newest document is an unapproved/rejected Slack proposal while an earlier formally approved executive ruling governs ground truth (**0.0%** accuracy for a naive recency oracle across all 120 Axiom-3 tasks).
4. **Axiom 4 — Organizational Undecidability + Precision Controls**: Irreconcilable peer-VP disputes require structured abstention (`action="clarify"`), paired with **Resolved-Conflict Control** clusters where a C-suite ruling supersedes a VP dispute so keyword-triggered abstention is penalized (`0.000` Clarify F1 for keyword attackers).

---

## Headline Empirical Results (1,176 Real Gemini Evaluations)

All 6 open-source reference architectures (`src/enterprise2sql/agents.py`) use unified, domain-agnostic prompts (`src/enterprise2sql/prompts.py`) with zero OOD hints, evaluated in an isolated zero-filesystem-tool workspace under strict `ReadOnlyDWH` + Top-5 BM25 `RestrictedSearchTool` sandboxing (`B=10,000`, `seed=42`).

### 1. In-Distribution Dev-60 vs. Policy-Disjoint Public OOD-60 (Gemini Flash)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (pp) | OOD Ax.2 | OOD Clarify F1 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 8.3% [3.6, 18.1] | 8.3% [3.6, 18.1] | [0.0, 25.0] | +0.0 | 0.0% | 0.000 | 66.3% |
| Static Dev Context Graph | **98.3%** [91.1, 99.7] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+73.3** | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG + SQL | 58.3% [45.7, 69.9] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +8.3 | 0.0% | 1.000 | 23.9% |
| Multi-Query Hybrid RAG | 58.3% [45.7, 69.9] | 51.7% [39.3, 63.8] | [25.0, 76.7] | +6.7 | 3.3% | 1.000 | 26.4% |
| ReAct Multi-Hop Agent | 85.0% [73.9, 91.9] | 65.0% [52.4, 75.8] | [40.0, 88.3] | +20.0 | 33.3% | 1.000 | 9.0% |
| **Adaptive Context Graph** | 90.0% [79.8, 95.3] | **73.3%** [61.0, 82.9] | [56.7, 88.3] | +16.7 | **53.3%** | **1.000** | **8.4%** |

### 2. Three-Tier Model Scaling × Architecture Synergy (Matched OOD-24)

| Architecture | Flash-Lite (Overall / Ax.2) | Flash (Overall / Ax.2) | Pro (Overall / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 25.0% / **0.0%** | 25.0% / **0.0%** | 33.3% / **0.0%** |
| Naive BM25 RAG + SQL | 37.5% / **0.0%** | 50.0% / **0.0%** | 50.0% / **0.0%** |
| ReAct Multi-Hop Agent | 41.7% / **0.0%** | 62.5% / **33.3%** | 70.8% / **50.0%** |
| **Adaptive Context Graph** | 41.7% / **0.0%** | 70.8% / **50.0%** | **83.3%** / **75.0%** |

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](./assets/fig_ood_cluster_heatmap.png)

Full per-task predictions, reports, Wilson/Cluster CIs, and Holm–Bonferroni McNemar / Cluster Sign tests are archived in [`data/eval_v4/EVALUATION_REPORT.md`](./data/eval_v4/EVALUATION_REPORT.md).

---

## Quickstart: Install, Reproduce & Evaluate Your Agent

```bash
# 1. Install pinned environment
pip install -r requirements-lock.txt
pip install --no-deps --no-build-isolation -e .

# 2. Deterministically rebuild DWH + 5,000-doc haystack + run Audits + 5 Red-Team Attackers (~3s)
make reproduce-quick
make audit
pytest -v

# 3. (Optional) Full 50,000-doc pinned EnterpriseRAG-Bench corpus overlay
make reproduce
```

### Evaluate a Custom Agent in 10 Lines of Python

```python
from enterprise2sql import BaseAgent, BenchmarkEnv, Evaluator, Prediction

class MyAgent(BaseAgent):
    def solve(self, task, env: BenchmarkEnv) -> Prediction:
        docs = env.search.search(task["question_en"], top_k=5)
        # ... inspect schema via env.dwh.execute_query(...) and synthesize SQL or clarify ...
        return Prediction(task_id=task["task_id"], action="sql", sql="SELECT 0.0")

ev = Evaluator(db_path="artifacts/redwood_dwh.duckdb", data_dir="data")
report = ev.run_agent(MyAgent(), split="test_ood_public", max_tasks=24)
print(report["metrics"]["overall_acc"])
```

### Run Any of the 6 Reference LLM Agents via CLI

```bash
export GEMINI_API_KEY="your-key"
e2s-bench run-agent --arch adaptive_graph --split test_ood_public --provider gemini --model gemini-2.5-flash --per-cluster 5 --output /tmp/preds.jsonl
e2s-bench eval /tmp/preds.jsonl --split test_ood_public --subset-only --output /tmp/report.json
e2s-bench report /tmp/report.json --format markdown
```

---

## Citation

```bibtex
@misc{hiruta2026enterprise2sql,
  title        = {Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos},
  author       = {Hiruta, Kaito},
  year         = {2026},
  version      = {0.0.1},
  doi          = {10.5281/zenodo.PENDING},
  howpublished = {\url{https://github.com/miketako3/enterprise2sql-bench}}
}
```

## License & Attribution

Released under the **MIT License** ([`LICENSE`](./LICENSE)). Full-corpus mode (`--full`) overlays MIT-licensed background documents from [`onyx-dot-app/EnterpriseRAG-Bench`](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench) (pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`; see [`NOTICE`](./NOTICE)).

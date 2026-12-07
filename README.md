# Enterprise2SQL-Bench

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Spec: v4.1](https://img.shields.io/badge/Spec-v4.1%20Red--Team%20Verified-059669.svg)](./docs/BENCHMARK_SPEC.md)
[![Version: 0.0.1](https://img.shields.io/badge/Release-v0.0.1-2563EB.svg)](./pyproject.toml)
[![Zenodo DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.PENDING-64748B.svg)](https://zenodo.org)

**[English README](./README.md)** | **[日本語 README](./README.ja.md)** | **[Paper (EN)](./docs/PAPER.md)** | **[論文 (JA)](./docs/PAPER.ja.md)** | **[LaTeX Source](./paper/main.tex)** | **[Reproducibility](./REPRODUCIBILITY.md)**

> **Benchmarking Data Analysis AI Agents under Organizational Context Chaos** — 15 opaque DuckDB warehouse tables (23,043 rows), 53 anonymous SHA-256 corporate documents (zero inline role labels) embedded in a 5,000-doc offline / 50,000-doc full haystack, **480 deduplicated tasks across 24 policy-disjoint clusters** (`dev` 12 clusters + `test_ood_public` 12 unseen clusters), **5 upgraded automated Red-Team attackers in CI**, and **1,176 real zero-contamination evaluations** across 6 fair architectures (`max_steps=8`) and 3 model tiers.

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](./assets/fig_main_dev_vs_ood_6way.png)

---

## Why Enterprise2SQL-Bench v4.1?

Conventional Text-to-SQL benchmarks (Spider, BIRD) assume self-explanatory schemas and database-contained truth. Real enterprise analytics fail simultaneously across **four formal axioms of Organizational Context Chaos** (Definition 1 in [`docs/PAPER.md`](./docs/PAPER.md)):

1. **Axiom 1 — Schema Non-Identifiability**: Opaque legacy fields (`amt_a/b/c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd`, `cause_cd IN ('C01'..'C05')`, `seq_tag`) with heavy-tailed Log-Normal region-by-month seasonality, all-8-table flag activity, non-shortcut sample rows (`[10, 90]`), and 3,497 indistinguishable non-incident additive `seq_tag=2` rows resist every DB-only attack (all 36 statistical ratios fail by $\ge 4.07\%$; both Log-Linear Fixed-Effects DiD OLS specs fail by **12.39%–53.71%**; DB-only replay classifier F1 = **0.2065** day / **0.1690** event).
2. **Axiom 2 — Lexical Disjointness (*Unknown-Unknowns*)**: Mandatory, explicitly domain-scoped corporate exceptions (M&A divestitures, escrow carve-outs, Treasury FX collars, DevRel promo cohorts, Singapore GST connector gross-ups, gateway replays, load-test sandbox purges) share **0/220 non-stopword FTS5 Porter stems** (exact NLTK 179 stopwords) with the user question—producing **0/220 raw-question Top-5 BM25 and TF-IDF hits** while remaining 100% constructively discoverable purely via public `dim_emp` executive-name queries.
3. **Axiom 3 — Temporal-Authority Non-Monotonicity + Positive-Recency Supersession**: False-recency tasks defeat an *Always-Newest* oracle (**0.0%**, 0/120), while Positive-Recency Executive Supersession controls defeat an *Always-Oldest* oracle (**0.0%**, 0/40). Zero `"Binding"` giveaways and zero inline role parentheticals force genuine joins against shuffled `dim_emp`.
4. **Axiom 4 — Organizational Undecidability + Precision Controls**: Irreconcilable peer-VP disputes across diverse channels (with zero meta-resolution cues and zero `Re:` threads) require structured abstention (`action="clarify"`), paired with **Resolved-Conflict Controls** where a C-suite ruling supersedes a VP dispute (Keyword Attacker Clarify F1 = **0.000**; Zero-LLM Structural Gmail-`Re:` Attacker Clarify F1 = **0.000**).

---

## Headline Empirical Results (1,176 Real Gemini Evaluations)

All 6 open-source reference architectures (`src/enterprise2sql/agents.py`) share unified, domain-agnostic prompts (`src/enterprise2sql/prompts.py`) with zero OOD keywords, zero pre-injected `dim_emp` dumps, and an **equalized `max_steps=8` budget** for both multi-turn agents, evaluated in an isolated zero-filesystem-tool workspace under strict `ReadOnlyDWH` (`threads=1`) + Top-5 BM25 `RestrictedSearchTool` sandboxing (`B=10,000`, `seed=42`).

### 1. In-Distribution Dev-60 vs. Policy-Disjoint Public OOD-60 (Gemini Flash)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (pp, Cluster CI) | OOD Ax.2 | OOD Clarify F1 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 1.7% [0.3, 8.9] | [0.0, 5.0] | -1.7 [-5.0, +0.0] | 0.0% | 0.000 | 70.4% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+40.0, +91.7] | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG + SQL | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-33.3, +46.7] | 0.0% | 1.000 | 20.8% |
| Multi-Query Hybrid RAG | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-33.3, +46.7] | 0.0% | 1.000 | 20.7% |
| ReAct Multi-Hop Agent (`max_steps=8`) | 83.3% [72.0, 90.7] | 71.7% [59.2, 81.5] | [46.7, 93.3] | +11.7 [-18.3, +45.0] | 43.3% | 1.000 | 9.0% |
| **Adaptive Context Graph (`max_steps=8`)** | **100.0%** [94.0, 100.0] | **80.0%** [68.2, 88.2] | [58.3, 100.0] | +20.0 [+0.0, +41.7] | **60.0%** | **1.000** | 41.1% |

### 2. Three-Tier Model Scaling × Architecture Interaction (Matched Public OOD-24)

| Architecture | Flash-Lite (Overall / Ax.2) | Flash (Overall / Ax.2) | Pro (Overall / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 25.0% / **0.0%** | 25.0% / **0.0%** | 25.0% / **0.0%** |
| Naive BM25 RAG + SQL | 25.0% / **0.0%** | 50.0% / **0.0%** | 50.0% / **0.0%** |
| ReAct Multi-Hop Agent (`max_steps=8`) | 37.5% / **0.0%** | 70.8% / **41.7%** | **75.0%** / **50.0%** |
| **Adaptive Context Graph (`max_steps=8`)** | 45.8% / **0.0%** | **79.2%** / **58.3%** | **75.0%** / **50.0%** |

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

### Evaluate a Custom Agent in 12 Lines of Python

```python
from enterprise2sql import BaseAgent, BenchmarkEnv, Evaluator, Prediction

class MyAgent(BaseAgent):
    def solve(self, task, env: BenchmarkEnv) -> Prediction:
        docs = env.search.search(task["question_en"], top_k=5)
        _preview = env.dwh.execute("SELECT COUNT(*) FROM dim_acct")
        return Prediction(task_id=task["task_id"], action="sql", sql="SELECT 0.0")

ev = Evaluator(db_path="artifacts/redwood_dwh.duckdb", data_dir="data")
with BenchmarkEnv.from_paths(
    db_path="artifacts/redwood_dwh.duckdb",
    fts_path="artifacts/corpus_v2_fts.sqlite",
    split="test_ood_public",
) as env:
    preds = ev.run_agent(MyAgent(), env=env, split="test_ood_public", limit=24)
report = ev.evaluate(preds, split="test_ood_public", subset_only=True)
print(report["metrics"]["overall_acc"])
```

### Run Any of the 6 Reference LLM Agents via CLI

```bash
export GEMINI_API_KEY="your-key"
e2s-bench run-agent --arch adaptive_graph --split test_ood_public --provider gemini --model gemini-2.5-flash --limit 60 --predictions-out /tmp/preds.jsonl
e2s-bench eval --predictions /tmp/preds.jsonl --db artifacts/redwood_dwh.duckdb --split test_ood_public --subset --output /tmp/report.json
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

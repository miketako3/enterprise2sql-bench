# Enterprise2SQL-Bench

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Spec: v4.2](https://img.shields.io/badge/Spec-v4.2%20Red--Team%20Verified-059669.svg)](./docs/BENCHMARK_SPEC.md)
[![Version: 0.0.1](https://img.shields.io/badge/Release-v0.0.1-2563EB.svg)](https://github.com/miketako3/enterprise2sql-bench/releases/tag/v0.0.1)
[![Leaderboard](https://img.shields.io/badge/Leaderboard-GitHub%20Pages-C23B22.svg)](https://miketako3.github.io/enterprise2sql-bench/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24940151.svg)](https://doi.org/10.5281/zenodo.24940151)

**[Live Leaderboard](https://miketako3.github.io/enterprise2sql-bench/)** | **[English README](./README.md)** | **[日本語 README](./README.ja.md)** | **[Paper (EN)](./docs/PAPER.md)** | **[論文 (JA)](./docs/PAPER.ja.md)** | **[LaTeX Source](./paper/main.tex)** | **[Reproducibility](./REPRODUCIBILITY.md)** | **[Audit Log](./docs/REVIEW_REPORT.md)**

> **Benchmarking Data Analysis AI Agents under Organizational Context Chaos** — 15 opaque DuckDB warehouse tables (23,043 rows), 55 anonymous SHA-256 corporate documents (zero inline role labels, balanced lexical cues) embedded in a 5,000-doc offline / 50,000-doc full haystack, **480 deduplicated tasks across 24 policy-disjoint clusters** (`dev` 12 clusters + `test_ood_public` 12 unseen clusters), **5 hardened automated Red-Team attackers in CI**, and **1,176 real zero-contamination evaluations** across 6 fair architectures (`max_steps=8`) and 3 model tiers.

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](./assets/fig_main_dev_vs_ood_6way.png)

---

## Why Enterprise2SQL-Bench v4.2?

Conventional Text-to-SQL benchmarks (Spider, BIRD) assume self-explanatory schemas and database-contained truth. Real enterprise analytics fail simultaneously across **four formal axioms of Organizational Context Chaos** (Definition 1 in [`docs/PAPER.md`](./docs/PAPER.md)):

1. **Axiom 1 — Schema Non-Identifiability**: Opaque legacy fields (`amt_a/b/c`, `acct_type_flg IN (0,1,2,9)`, `wf_state IN (10,20,30,90)`, `end_rsn_cd`, `cause_cd IN ('C01'..'C05')`, `seq_tag`) with heavy-tailed Log-Normal region-by-month seasonality, all-8-table flag activity, non-shortcut sample rows (`[10, 90]`), and 3,497 indistinguishable non-incident additive `seq_tag=2` rows resist every DB-only attack (all 36 statistical ratios fail by $`\ge 4.07\%`$; both Log-Linear Fixed-Effects DiD OLS specs fail by **12.39%–53.71%**; DB-only replay classifier F1 = **0.2065** day / **0.1690** event).
2. **Axiom 2 — Lexical Disjointness (*Unknown-Unknowns*)**: Mandatory, explicitly domain-scoped corporate exceptions (M&A divestitures, escrow carve-outs, Treasury FX collars, DevRel promo cohorts, Singapore GST connector gross-ups, gateway replays, load-test sandbox purges) share **0/220 non-stopword FTS5 Porter stems** (canonical 153-stem apostrophe-stripped NLTK stopwords) with the user question—producing **0/220 raw-question Top-5 BM25, TF-IDF, and `MM/DD` date-expansion BM25 hits** while remaining 100% constructively discoverable purely via public `dim_emp` executive-name queries.
3. **Axiom 3 — Temporal-Authority Non-Monotonicity + Positive-Recency Supersession**: False-recency tasks defeat an *Always-Newest* oracle (**0.0%**, 0/120), Positive-Recency Executive Supersession controls defeat an *Always-Oldest* oracle (**0.0%**, 0/40), and balanced 3/6 vs. 3/6 neutral lexical cues cap a Zero-DB lexical title/body authority selector at **56.25%** ($`\le 70\%`$). Zero `"Binding"`/`"Official"` giveaways and zero inline role parentheticals force genuine joins against shuffled `dim_emp`.
4. **Axiom 4 — Organizational Undecidability + Precision Controls**: Irreconcilable peer-VP disputes across diverse channels (with zero meta-resolution cues, zero `Re:` threads, and overlapping `{n_docs, |Δt|}` against SQL clusters) require structured abstention (`action="clarify"`), paired with **Resolved-Conflict Controls** where a C-suite ruling supersedes a VP dispute (Keyword F1 = **0.000**; Gmail-`Re:` F1 = **0.000**; Zero-LLM Structural `{n_docs, |Δt|}` + Title-Filter Sweep max F1 = **0.5270** ALL / **0.4762** OOD; Clarify both-VP Top-5 recall = **100%** [80/80]).

---

## Headline Empirical Results (1,176 Real Gemini Evaluations)

All 6 open-source reference architectures (`src/enterprise2sql/agents.py`) share unified, domain-agnostic prompts (`src/enterprise2sql/prompts.py`) with zero OOD keywords, zero pre-injected `dim_emp` dumps, and an **equalized `max_steps=8` budget** for both multi-turn agents, evaluated in an isolated zero-filesystem-tool workspace under strict `ReadOnlyDWH` (`threads=1`) + Top-5 BM25 `RestrictedSearchTool` sandboxing (`B=10,000`, `seed=42`).

### 1. In-Distribution Dev-60 vs. Policy-Disjoint Public OOD-60 (Gemini Flash)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $`\Delta_{\text{OOD}}`$ (pp, Cluster CI) | OOD Ax.2 | OOD Clarify F1 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 0.0% [0.0, 6.0] | [0.0, 0.0] | +0.0 [+0.0, +0.0] | 0.0% | 0.000 | 71.5% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+40.0, +91.7] | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG + SQL | 41.7% [30.1, 54.3] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +0.0 [-40.0, +38.3] | 0.0% | 0.800 | 22.5% |
| Multi-Query Hybrid RAG | 46.7% [34.6, 59.1] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +5.0 [-33.3, +41.7] | 0.0% | 0.800 | 19.8% |
| ReAct Multi-Hop Agent (`max_steps=8`) | 80.0% [68.2, 88.2] | 76.7% [64.6, 85.6] | [53.3, 96.7] | +3.3 [-25.0, +33.3] | 56.7% | 0.952 | 9.1% |
| **Adaptive Context Graph (`max_steps=8`)** | **98.3%** [91.1, 99.7] | **83.3%** [72.0, 90.7] | [63.3, 100.0] | +15.0 [-1.7, +35.0] | **66.7%** | **1.000** | 11.0% |

### 2. Three-Tier Model Scaling × Architecture Interaction (Matched Public OOD-24)

| Architecture | Flash-Lite (Overall / Ax.2) | Flash (Overall / Ax.2) | Pro (Overall / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 20.8% / **0.0%** | 25.0% / **0.0%** | 25.0% / **0.0%** |
| Naive BM25 RAG + SQL | 20.8% / **0.0%** | 41.7% / **0.0%** | 41.7% / **0.0%** |
| ReAct Multi-Hop Agent (`max_steps=8`) | 41.7% / **0.0%** | 75.0% / **50.0%** | **83.3%** / **66.7%** |
| **Adaptive Context Graph (`max_steps=8`)** | 33.3% / **0.0%** | 83.3% / **66.7%** | **87.5%** / **75.0%** |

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

### Evaluate a Custom Agent in 15 Lines of Python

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

## Leaderboard & Held-Out Private Evaluation

- **Interactive Web Leaderboard**: **[miketako3.github.io/enterprise2sql-bench](https://miketako3.github.io/enterprise2sql-bench/)** (Markdown mirror: [`LEADERBOARD.md`](./LEADERBOARD.md)).
- **Public OOD Track (`public_ood60` / `public_ood24`)**: Open, reproducible evaluation — submit a JSON entry under [`leaderboard/submissions/`](./leaderboard/submissions/) matching [`leaderboard/schema.json`](./leaderboard/schema.json) via PR (see [`CONTRIBUTING.md`](./CONTRIBUTING.md)).
- **Held-Out Private Track (`heldout_ood`)**: To eliminate web contamination and corpus inspection, a physically isolated held-out test suite (separate warehouse seed, unseen policy clusters, unseen chaos documents, and private ground-truth keys) is maintained in a separate private GitHub repository (`miketako3/enterprise2sql-bench-private`). Open a [Leaderboard Submission Issue](https://github.com/miketako3/enterprise2sql-bench/issues/new?template=leaderboard_submission.yml) to submit an open-source `BaseAgent` adapter for verified maintainer scoring.

## Repository Structure

| Path | Description |
|---|---|
| `src/enterprise2sql/` | Core Python SDK: deterministic DWH/FTS5 builder, hardened `ReadOnlyDWH` & `RestrictedSearchTool`, 6 zero-oracle reference agents, metrics/stats, Red-Team suite, and `e2s-bench` CLI |
| `data/` | Public benchmark splits (`dev_questions.jsonl`, `test_ood_questions.jsonl`), 55 anonymous `chaos_docs.jsonl`, `context_graph.json` (Dev-only), `audit_report.json`, and 22 archived v4.2 runs (`data/eval_v4/`) |
| `leaderboard/` & `site/` | Submission JSON schema, community submissions directory, and GitHub Pages interactive web leaderboard |
| `paper/` & `docs/` | Camera-ready LaTeX paper (`paper/main.tex`), EN/JA Markdown papers, benchmark/metrics specs, and Rounds 1–5 adversarial `REVIEW_REPORT.md` |
| `scripts/` & `tests/` | Deterministic reproduction (`reproduce.py`), suite completeness gate (`eval_suite_status.py`), leaderboard generator (`build_leaderboard.py`), checksum verification, and 37 `pytest` checks |

---

## Citation

```bibtex
@misc{hiruta2026enterprise2sql,
  title        = {Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos},
  author       = {Hiruta, Kaito},
  year         = {2026},
  version      = {0.0.1},
  doi          = {10.5281/zenodo.24940152},
  howpublished = {\url{https://github.com/miketako3/enterprise2sql-bench}}
}
```

## License & Attribution

Released under the **MIT License** ([`LICENSE`](./LICENSE)). Full-corpus mode (`--full`) overlays MIT-licensed background documents from [`onyx-dot-app/EnterpriseRAG-Bench`](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench) (pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`; see [`NOTICE`](./NOTICE)).

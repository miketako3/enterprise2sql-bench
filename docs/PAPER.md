# Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos

**Specification:** v4.0 (Red-Team-Verified Public Policy-Disjoint OOD Edition)  
**Package Release:** `enterprise2sql-bench==0.0.1`  
**Author:** Kaito Hiruta (`miketako3/enterprise2sql-bench`)  
**Zenodo DOI:** `10.5281/zenodo.PENDING` (assigned upon clean `v0.0.1` release)  
**LaTeX Source (Camera-Ready & Double-Blind Anonymous):** [`paper/main.tex`](../paper/main.tex)

---

## Abstract

Conventional Text-to-SQL benchmarks such as Spider and BIRD assume self-explanatory schemas and database-contained ground truth. In real enterprises, analytical accuracy fails under **Organizational Context Chaos** across four coupled dimensions: (i) opaque legacy schemas whose statistical distributions resist inference, (ii) lexically disjoint *Unknown-Unknowns*—account-level divestitures, escrow carve-outs, retroactive FX hedges, VAT rebates, and ingestion replays sharing zero non-stopword stems with the user query, (iii) temporal-authority inversion where the newest document is an unapproved or rejected proposal, and (iv) irreconcilable peer-executive disputes demanding abstention (`clarify`) alongside resolved-conflict precision controls.

We introduce **Enterprise2SQL-Bench** (specification v4.0, package `v0.0.1`), a fully open, deterministically reproducible benchmark coupling a 15-table opaque DuckDB warehouse (20,610 rows with heavy-tailed Log-Normal seasonality and non-incident additive `seq_tag=2` records) with 51 anonymous corporate documents (zero SQL syntax or table names in prose) embedded in a 5,000-document offline haystack (or 50,000-document pinned `EnterpriseRAG-Bench` overlay, MIT License, commit `69916e31c68a`). The benchmark comprises **480 deduplicated, ablation-verified tasks** partitioned cleanly into **12 `dev` policy clusters (240 tasks)** and **12 strictly disjoint `test_ood_public` policy clusters (240 tasks; 400/400 unique `gold_sql`)**, mechanically audited by five automated Red-Team attackers in CI.

Across **1,176 zero-contamination Gemini evaluations** spanning six open-source reference architectures and three model tiers (`Gemini Flash-Lite`, `Gemini Flash`, `Gemini Pro`), we uncover two central findings:
1. On **Gemini Flash** ($N=60$ `dev` vs. $N=60$ `test_ood_public`), **Static Dev Context Graph** memorizes Dev at **98.3%** [91.1, 99.7] but collapses by **$\Delta_{\text{OOD}} = +73.3\text{ pp}$** to **25.0%** [15.8, 37.2] on unseen policy clusters, while both **Naive BM25 RAG** (50.0%) and **Multi-Query Hybrid RAG** (51.7%) hit a near-total Axiom-2 wall (**0.0%** and **3.3%**).
2. Scaling across **Flash-Lite → Flash → Pro** reveals a sharp **architecture × model-capability interaction**: single-shot BM25 RAG and Static Dev Graphs remain stuck at **0.0% Axiom-2** across all three tiers, whereas **Adaptive Context Graph + Discovery** scales monotonically from **0.0%** (Flash-Lite) to **53.3%** (Flash, **73.3%** overall OOD-60) and **75.0%** (Pro, **83.3%** overall OOD-24), leaving substantial unsaturated headroom for future continual context-discovery agents.

---

## 1. Introduction

Despite rapid progress on Spider (Yu et al., 2018), BIRD (Li et al., 2023), and Spider 2.0 (Lei et al., 2025), deploying autonomous analytics agents against production corporate data warehouses (DWHs) remains notoriously brittle. Writing syntactically valid SQL is rarely the primary bottleneck; analytical correctness depends on discovering and reconciling unstructured institutional knowledge scattered across Slack, email, meeting notes, issue trackers, and CRM records—often months after a warehouse schema froze.

Enterprise2SQL-Bench v4.0 formalizes and mechanically enforces four structural failure modes that co-occur in real enterprise reporting, backed by five automated CI Red-Team attackers and 1,176 real evaluations across six reference architectures and three model tiers.

---

## 2. Formalizing Organizational Context Chaos

Let $\mathcal{D}$ be a relational data warehouse with opaque physical schema $\mathcal{S}(\mathcal{D})$, and let $\mathcal{K} = \{(d_i, t_i, \alpha_i, s_i)\}_{i=1}^M$ be an unstructured enterprise corpus where each document $d_i$ carries timestamp $t_i$, organizational author authority rank $\alpha_i$ (derived from `dim_emp`), and channel $s_i \in \{\text{Slack}, \text{Gmail}, \text{Confluence}, \text{HubSpot}, \text{Fireflies}, \text{GitHub}\}$.

### Definition 1 (Organizational Context Chaos)
A business analytical query $q$ over $(\mathcal{D}, \mathcal{K})$ exhibits *Organizational Context Chaos* if determining its valid executable SQL $\psi^*(q)$ or mandatory clarification action $a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}$ satisfies one or more of the following four axioms:

1. **Axiom 1 (Schema Non-Identifiability)**: $P(\psi^*(q) \mid q, \mathcal{D})$ is non-identifiable from schema metadata and marginal table statistics alone; faithful schema-only SQL diverges from gold by $>0.5\%$.
2. **Axiom 2 (Lexical Disjointness / Unknown-Unknowns)**: There exists a non-empty subset of mandatory hidden constraint documents $R^*_{\text{hidden}}(q) \subset \mathcal{K}$ such that removing any single rule shifts the scalar answer by $>0.5\%$, yet under standard English stopwords (NLTK 179-word list) and SQLite FTS5 `porter unicode61` tokenization:
   $$\text{Lex}_{\text{FTS5}}(q) \cap \text{Lex}_{\text{FTS5}}\!\left(R^*_{\text{hidden}}(q)\right) = \emptyset$$
   and neither raw-question Top-5 BM25 nor Top-5 TF-IDF retrieves any document in $R^*_{\text{hidden}}(q)$, while a legitimate multi-hop discovery trajectory via $\mathcal{D}$ and organizational roles in $\mathcal{K}$ exists.
3. **Axiom 3 (Temporal-Authority Non-Monotonicity)**: Among documents $\mathcal{K}_q \subset \mathcal{K}$ addressing metric $q$, the maximum-timestamp document $d_{\text{latest}}$ is unapproved, superseded, or explicitly rejected, whereas the governing rule $d^*$ satisfies $t(d^*) < t(d_{\text{latest}})$ and $\alpha(d^*) > \alpha(d_{\text{latest}})$ (or formal executive ratification).
4. **Axiom 4 (Organizational Undecidability) + Resolved-Conflict Controls**: Two active documents authored by equal-authority peer executives ($\alpha(d_1) = \alpha(d_2)$) assert mutually incompatible definitions with no superseding ruling, making $a^*(q) = \texttt{clarify}$ the unique valid action. Conversely, when a higher-authority C-suite ruling resolves a prior VP dispute (*Resolved-Conflict Control*), $a^*(q) = \texttt{sql}$ is strictly required.

---

## 3. Environment Construction, 24 Policy Clusters & 5-Attacker Red-Team CI

- **15-Table Opaque Legacy DWH (`artifacts/redwood_dwh.duckdb`, 20,610 rows, `--seed 42`)**: Heavy-tailed Log-Normal event amounts with monthly macro seasonality, uniformly shuffled `dim_acct` (160 accounts across `US/EU/JP/APAC`), all `acct_type_flg` $\in \{0,1,2,9\}$ and `wf_state` $\in \{10,20,30,90\}$ populated, opaque ticket memos, and **970 non-incident additive `seq_tag=2` rows** coexisting with incident-replay duplicates.
- **Corporate Document Haystack (`artifacts/corpus_v2_fts.sqlite`)**: 51 anonymous SHA-1 (`doc_<12-hex>`) chaos documents containing zero SQL clauses and zero physical table names. Default offline `--quick` mode embeds them in a deterministic **5,000-document** corporate haystack (~3s rebuild); `--full` mode overlays them onto 49,949 documents deterministically sampled from `onyx-dot-app/EnterpriseRAG-Bench` (MIT, pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`, verified Parquet SHA-256 `6b0747bf...`) for **50,000 total documents**.
- **480 Deduplicated Tasks Across 24 Independent Policy Clusters**:
  - `dev` (`data/dev_questions.jsonl`): **240 tasks** (200 SQL + 40 Clarify) across 12 policy clusters `dev_c01`–`dev_c12`, compiled into the Dev-only static context graph (`data/context_graph.json`).
  - `test_ood_public` (`data/test_ood_questions.jsonl`): **240 tasks** (200 SQL + 40 Clarify) across 12 unseen OOD clusters `ood_c01`–`ood_c12` (six Axiom-2 clusters: M&A divestiture ASC 205-20, Treasury FX collar $0.0068/1.080=0.006296296$, DevRel partner promotion, Tokyo gateway replay, APAC 9% GST rebate, load-test tenant purge; three Axiom-3 clusters; one resolved-conflict control; two Axiom-4 disputes). Zero policy-doc overlap with `dev`; zero OOD tokens in `data/context_graph.json`.
  - **400/400 unique `gold_sql`**, **0 template suffixes**, **400/400 exact gold execution**, **400/400 faithful naive divergence $>0.5\%$** (median **65.76%**, max **1,235.70%**), and **400/400 leave-one-rule-out ablation $>0.5\%$** (median **16.25%**).
- **Automated 5-Attacker Red-Team CI (`e2s-bench redteam`)**:
  1. *DB Multiplier Statistics*: 0/36 breaches (min relative error **1.38%**).
  2. *Schema Periodicity & Flag Activity*: periodicity precision **20.0%** ($\le 35\%$), full flag coverage, 970 additive `seq_tag=2` rows.
  3. *Strict Axiom-2 Raw-Question Retrieval*: **0/220** NLTK-stopword FTS5 Porter overlaps, **0/220** Top-5 BM25 hits, **0/220** Top-5 TF-IDF hits, 100% cluster discoverability.
  4. *Naive Recency Oracle*: **0.0%** accuracy across all 120 Axiom-3 tasks.
  5. *Keyword Clarify Attacker*: **0** prompt leaks, **0** suffix fingerprints, **0.000** Clarify F1.

---

## 4. Evaluation SDK & Statistical Protocol

`enterprise2sql` enforces native DuckDB AST single-`SELECT`/`EXPLAIN` sandboxing (`ReadOnlyDWH`), Top-5 BM25 search caps (`RestrictedSearchTool`), and cluster-aware statistics (`src/enterprise2sql/metrics.py`): **Wilson Score 95% CIs**, **Clopper–Pearson Exact CIs**, **Policy-Cluster Block Bootstrap 95% CIs** ($B=10{,}000$, `seed=42`), **Exact Two-Sided McNemar Tests** with **Holm–Bonferroni correction**, and **Policy-Cluster Paired Exact Sign Tests**.

---

## 5. Experiments (1,176 Real Zero-Contamination Gemini Evaluations)

We evaluate six zero-oracle open-source reference architectures (`src/enterprise2sql/agents.py`, domain-agnostic prompts in `prompts.py`) across three Gemini model tiers (`Flash-Lite`, `Flash`, `Pro`) in an isolated zero-filesystem-tool workspace.

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](../assets/fig_main_dev_vs_ood_6way.png)

### 5.1 Dev-60 vs. Public OOD-60 Generalization (Gemini Flash, $N=60$ each)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (pp, 95% Boot CI) | OOD Ax.2 | OOD Clarify F1 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 8.3% [3.6, 18.1] | 8.3% [3.6, 18.1] | [0.0, 25.0] | +0.0 [-10.0, +10.0] | 0.0% | 0.000 | 66.3% |
| Static Dev Context Graph | **98.3%** [91.1, 99.7] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+73.3** [+61.7, +85.0] | 0.0% | 0.000 | 9.0% |
| Naive BM25 RAG | 58.3% [45.7, 69.9] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +8.3 [-10.0, +26.7] | 0.0% | 1.000 | 23.9% |
| Multi-Query Hybrid RAG | 58.3% [45.7, 69.9] | 51.7% [39.3, 63.8] | [25.0, 76.7] | +6.7 [-11.7, +25.0] | 3.3% | 1.000 | 26.4% |
| ReAct Multi-Hop Agent | 85.0% [73.9, 91.9] | 65.0% [52.4, 75.8] | [40.0, 88.3] | +20.0 [+5.0, +35.0] | 33.3% | 1.000 | 9.0% |
| **Adaptive Context Graph** | 90.0% [79.8, 95.3] | **73.3%** [61.0, 82.9] | [56.7, 88.3] | +16.7 [+3.3, +30.0] | **53.3%** | **1.000** | **8.4%** |

*Holm–Bonferroni adjusted Exact McNemar on OOD-60:* Adaptive Context Graph significantly outperforms Pure NL2SQL ($p < 10^{-6}$, cluster sign $p = 0.0063$), Static Dev Graph ($p < 10^{-6}$, cluster sign $p = 0.0654$), Naive BM25 RAG ($p = 0.0092$), and Multi-Query Hybrid RAG ($p = 0.0118$); ReAct vs. Adaptive (+8.3 pp) is not statistically significant at $N=60$ ($p_{\text{Holm}} = 0.5337$).

### 5.2 Three-Tier Model Scaling × Architecture Synergy (Matched OOD-24 & Flash-Lite OOD-60)

| Architecture | Flash-Lite OOD-24 (Ax.2) | Flash OOD-24 (Ax.2) | Pro OOD-24 (Ax.2) | Flash-Lite OOD-60 (Ax.2) |
|---|---:|---:|---:|---:|
| Static Dev Context Graph | 25.0% (0.0%) | 25.0% (0.0%) | 33.3% (0.0%) | 21.7% (0.0%) |
| Naive BM25 RAG + SQL | 37.5% (0.0%) | 50.0% (0.0%) | 50.0% (0.0%) | 40.0% (0.0%) |
| ReAct Multi-Hop Agent | 41.7% (0.0%) | 62.5% (33.3%) | 70.8% (50.0%) | 38.3% (0.0%) |
| **Adaptive Context Graph** | 41.7% (0.0%) | 70.8% (50.0%) | **83.3%** (**75.0%**) | 43.3% (0.0%) |

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](../assets/fig_ood_cluster_heatmap.png)

**Key Insight:** Overcoming Organizational Context Chaos requires **both** iterative discovery architecture **and** sufficient reasoning capability. Scaling base models alone leaves Static Graph and BM25 RAG frozen at **0.0% Axiom-2** from Flash-Lite through Pro; conversely, adding multi-hop orchestration to Flash-Lite still yields **0.0% Axiom-2** and drops Clarify F1 from 0.952 to 0.706. Only combining multi-hop discovery with Flash/Pro unlocks Axiom-2 (0.0% → 50.0% → 75.0% on OOD-24), while still leaving **16.7%–26.7% overall OOD headroom** and exposing an **over-exploration trade-off** where extra searches occasionally pull adjacent-quarter noise into Axiom-3 queries.

---

## 6. Related Work

| Benchmark | Executable DWH | Opaque Schema (Ax.1) | Strict Lex-Disjoint OOD (Ax.2) | False Recency (Ax.3) | Undecidable + Control (Ax.4) | CI Red-Team |
|---|---|---|---|---|---|---|
| Spider / BIRD | Yes | No | No | No | No | No |
| CoSQL / AmbiQT / AMBROSIA / PRACTIQ | Yes | No | No | No | Linguistic / Unans. | No |
| Spider 2.0 / BIRD-Interact | Yes | Partial | No | No | Interactive | No |
| ConflictQA / FreshQA / ClashEval | No | No | No | Partial | Knowledge conflict | No |
| DABstep / Data Agent Benchmark | Yes | Partial | No | No | No | No |
| EnterpriseRAG-Bench | No | No | No | No | No | No |
| AvalancheBench / Era by Eon | Yes | No / Partial | Partial | No / Partial | No | No |
| **Enterprise2SQL-Bench v4.0 (Ours)** | **Yes** | **Yes (CI-tested)** | **Yes (0/220 overlap)** | **Yes (0% recency)** | **Yes (+ Resolved Ctrl)** | **5 Attackers** |

---

## 7. Limitations, Ethics, and Licensing

- **Limitations**: (1) Reference evaluations cover three tiers within a single vendor family (Gemini Flash-Lite, Flash, Pro) executed via an isolated subagent harness (which logs exact tool calls and wall-clock latency, leaving raw API token fields `None`; direct token counts are automatically logged when users run `e2s-bench run-agent` against Gemini or OpenAI-compatible APIs); cross-vendor evaluations (Claude, GPT, open-weights DeepSeek/Qwen) are invited via the public SDK. (2) With 12 independent OOD policy clusters, cluster-level sign tests have conservative power for narrow gaps between multi-hop agents (e.g., ReAct vs. Adaptive on Flash OOD-60). (3) Reference runs use the deterministic 5,000-document offline haystack rather than the 50,000-document `--full` overlay. (4) Redwood Cloud AI is a 15-table synthetic SaaS world. (5) Because both `dev` and `test_ood_public` are fully open for auditability, any future public leaderboard should maintain a physically separated held-out private split.
- **Ethics**: 100% synthetic enterprise entities, financials, and documents; zero real PII or proprietary corporate secrets; zero private ground-truth files in the repository.
- **Licensing**: Released under the **MIT License** with full upstream MIT attribution to `onyx-dot-app/EnterpriseRAG-Bench` (`69916e31c68aa5963c00248fd7f0bc12d04fd235`) in [`NOTICE`](../NOTICE).

# Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos

> **Benchmark Specification**: v3.1 (Strict Axiom-2 OOD) | **Package Release**: v0.1.0 | [Japanese Version (`docs/PAPER.ja.md`)](./PAPER.ja.md) | [Metrics Protocol (`docs/METRICS.md`)](./METRICS.md) | [Reproducibility Guide (`../REPRODUCIBILITY.md`)](../REPRODUCIBILITY.md)

## 1. Abstract

Conventional Text-to-SQL benchmarks (e.g., Spider, BIRD) assume self-explanatory English database schemas and self-contained ground truth derivable from database structure alone. In real enterprises, however, analytical correctness fails simultaneously along three dimensions: (i) **opaque legacy schemas** (`amt_a`, `acct_type_flg`, `seq_tag`, `wf_state`), (ii) **lexically disjoint "Unknown-Unknowns"**—critical business exceptions such as account-level escrow exclusions, un-synced territory realignments, divestitures, or upstream pipeline incidents that share *zero keywords* with the user's question, and (iii) **fragmented unstructured governance documents** across Slack, meeting transcripts, email, GitHub, and CRM where recency conflicts with organizational authority. We introduce **Enterprise2SQL-Bench**, a 1,000-task open benchmark (**700 public `dev`** + **300 strictly entity-disjoint blind `test`**) integrating a 15-table opaque legacy DuckDB data warehouse with **50,040 anonymous corporate documents** derived from [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) (MIT License, pinned commit `69916e31c68a`, SHA-1 anonymized IDs, zero SQL snippets in prose). By separating a strictly zero-leakage Dev-only Context Graph ($\mathcal{G}_{\text{dev}}$) from novel **out-of-distribution (OOD)** chaos classes in Private Test—mechanically audited for strict Axiom-2 lexical disjointness—we quantify structural gaps across four agent architectures using the same frontier LLM (Gemini): **Pure NL2SQL** achieves **10.0%** `[0.0, 20.0]`, **Naive LLM + Top-5 Search** reaches **30.0%** `[13.3, 46.7]` (16.0% $\text{EX}_{\text{sql}}$), **Static Dev-Only Context Graph** attains **60.0%** `[43.3, 76.7]` (100.0% Dev / 0.0% Test, $\Delta_{\text{OOD}} = +100.0\text{ pt}$), and **Adaptive Graph + Live Search** reaches **80.0%** `[63.3, 93.3]` (100.0% Dev / 50.0% OOD Test, $\Delta_{\text{OOD}} = +50.0\text{ pt}$, exact McNemar $p = 6.10 \times 10^{-5}$ vs. Naive Search). These results establish an unsaturated OOD frontier demonstrating the necessity of continuously maintained organizational context layers.

---

## 2. Formal Problem Formulation

### Definition 1: Organizational Context Chaos (Four Structural Axioms)

In this work, *chaos* is not a metaphor: it denotes any enterprise analytical environment $(\mathcal{D}, \mathcal{C})$ in which the ground-truth mapping $\Phi: (S, q) \mapsto (a^*, s^*)$ cannot be uniquely or soundly determined from database schema $S$ and standard similarity/recency retrieval alone. Formally, a task $\tau$ exhibits **Organizational Context Chaos** if it satisfies at least one of the following four structural axioms:

1. **Axiom 1 — Schema Non-Identifiability**: Any plausible naive SQL query $s_{\text{naive}}$ constructed from database schema $S$ and empirical data distributions alone diverges from the binding gold SQL $s^*$ beyond numerical tolerance $\epsilon$ ($|\text{Exec}(\mathcal{D}, s_{\text{naive}}) - \text{Exec}(\mathcal{D}, s^*)| > \epsilon$), and $s^*$ cannot be recovered via general world knowledge or statistical outlier profiling.
2. **Axiom 2 — Lexical Disjointness (Unknown-Unknowns)**: There exists a required hidden constraint document set $R^*_{\text{hidden}} \subset \mathcal{C}$ whose lexical vocabulary is disjoint from the analytical question $q$:
   $$\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$$
   Consequently, stateless keyword search cannot directly formulate queries that surface $R^*_{\text{hidden}}$.
3. **Axiom 3 — Temporal-Authority Non-Monotonicity (False Recency)**: Multiple documents $d_1, d_2 \in \mathcal{C}$ specify conflicting definitions for the same metric $m$, where timestamp order contradicts organizational approval authority:
   $$t(d_{\text{new}}) > t(d_{\text{old}}) \;\land\; \text{Auth}(d_{\text{new}}) < \text{Auth}(d_{\text{old}})$$
4. **Axiom 4 — Organizational Undecidability**: Competing definitions $d_A, d_B \in \mathcal{C}$ from equal-rank departments remain unresolved without executive sign-off, so no single binding scalar $y^*$ exists and the sole valid output is an escalation/clarification action ($a^* = \texttt{clarify}$).

### 2.1 Enterprise Environment $\mathcal{E}$

The benchmark environment is defined as a triple $\mathcal{E} = (\mathcal{D}, \mathcal{C}, \mathcal{G}_{\text{dev}})$:

1. **Opaque Legacy DWH $\mathcal{D} = (S, I)$**: A 15-table DuckDB warehouse (`dim_acct`, `tbl_inv_hdr`, `tbl_chg_ev_v2`, `tbl_fin_adj_log`, `tbl_sub_hist`, `tbl_tok_log`, etc.) with intentionally opaque legacy column names and integer/alphanumeric codes (`acct_type_flg IN (0,1,2,9)`, `amt_a`/`amt_b`/`amt_c`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')`, generic `SKU_101..203`). Agents access $\mathcal{D}$ exclusively through `ReadOnlyDWH` (`read_only=True`, query timeout, row cap, no external file I/O).
2. **High-Noise Corporate Corpus $\mathcal{C} = \mathcal{C}_{\text{bg}} \cup \mathcal{C}_{\text{dev}} \cup \mathcal{C}_{\text{test}}$**: Background hard-negative corporate documents $\mathcal{C}_{\text{bg}}$ sampled deterministically from `onyx-dot-app/EnterpriseRAG-Bench` (pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`) combined with domain governance/incident documents (`50,040` total documents in FTS5). Every document carries an indistinguishable anonymous SHA-1 hash ID (`doc_<12-hex>`) and contains **zero SQL fragments**. Agents interact solely through `RestrictedSearchTool` (BM25 capped at $k \le 5$, no raw SQLite scans).
3. **Dev-Only Static Context Graph $\mathcal{G}_{\text{dev}} = (V_{\text{dev}}, E_{\text{dev}})$**: Structured organizational memory constructed exclusively from known Dev operations up to cutoff $T_0$, enforcing strict zero test leakage:
   $$\text{Source}(\mathcal{G}_{\text{dev}}) \cap \mathcal{C}_{\text{test}} = \emptyset$$

### 2.2 Task Formulation & Structural OOD Chaos Shift

Each task is a tuple $\tau = (q, a^*, s^*, y^*, R^*, P^*)$, where $q$ is a hint-free natural-language executive query, $a^* \in \{\texttt{sql}, \texttt{clarify}\}$, $(s^*, y^*)$ are the gold SQL and scalar result when $a^* = \texttt{sql}$, $R^* \subset \mathcal{C}$ are required grounding documents, and $P^* \subset \mathcal{C}$ are adversarial distractors (outdated wikis, unapproved recent Slack brainstorms).

Let $\mathcal{T}_{\text{dev}}$ and $\mathcal{T}_{\text{test}}$ denote the sets of organizational chaos classes occurring in Dev and Private Test, respectively. Enterprise2SQL-Bench enforces a **Structural OOD Chaos Shift**:

$$\mathcal{T}_{\text{test}} \setminus \mathcal{T}_{\text{dev}} \neq \emptyset$$

Specifically, Private Test embeds three novel chaos classes that never appear in Dev—so priors extracted from $\mathcal{G}_{\text{dev}}$ cannot predict their vocabulary or governance domain:
1. **`MA_Divestiture_ASC_205_20`**: Discontinued-operations carve-out of divested EU subsidiary contracts under ASC 205-20.
2. **`Retroactive_Treasury_FX_Hedge_Restatement`**: Executed corporate treasury currency collar overriding static `dim_fx` spot rates for fiscal period translations.
3. **`DevRel_Hackathon_Promotional_Cohort`**: Un-synced segment promotion for featured hackathon partners absent from legacy CRM tables.

---

## 3. Taxonomy of Organizational Chaos (1,000 Tasks)

| Axis | Category | Failure Mechanism | Dev (700 tasks) | Private Test (300 tasks, OOD) |
|---|---|---|---|---|
| **1** | `1_unknown_side_letter` | Specific unnamed accounts excluded by off-DWH memos | HubSpot Q3 escrow side-letters (3 accounts) | **[Novel OOD]** M&A divestiture carve-out (ASC 205-20) |
| **2** | `2_unsynced_reorg_multihop` | Un-synced segment change + cross-tool codename→SKU resolution | Sales Ops `MID→ENT` realignment + internal codenames | **[Novel OOD]** DevRel hackathon partner promotion + API aliases |
| **3** | `3_false_recency_diff_chain` | Newer unapproved Slack proposal corrupts older binding rule | Rejected Sept 28 proposal vs. June 28 Finance Alignment | Rejected Q2 bonus-accrual proposal vs. May 29 Close rule |
| **4** | `4_hidden_exec_conflict` | DWH-computable metric blocked by unresolved exec dispute (`clarify`) | Qualified Pipeline ARR (Sales vs. Finance on stage S1) | Active Subscription MRR (CS vs. Finance on renewal grace) |
| **5** | `5_silent_infra_drift` | Non-outlier rate gross-up + `seq_tag=2` upsert duplicates | EU 13.5% channel fee + Aug Kafka offset rewind | **[Novel OOD]** Retroactive Treasury FX collar + replay dedup |
| **6** | `6_compound_unknown_unknowns` | Simultaneous firing of 2–4 chaos axes in one query | Codename + EU 13.5% + reorg + upsert dedup | API alias + retroactive FX collar + replay dedup |

---

## 4. Evaluation Metrics & Seven-Stage Automated Audit

### 4.1 Metrics & Statistical Protocol (see `docs/METRICS.md`)
- **$\text{EX}_{\text{sql}}$**: Fraction of SQL tasks whose executed output $\hat{y}$ satisfies $|\hat{y} - y^*| \le \max(\tau_{\text{abs}}, \tau_{\text{rel}}|y^*|)$, reporting both standard benchmark tolerance ($\tau_{\text{rel}} = 5\times 10^{-3}, \tau_{\text{abs}} = 10^{-2}$) and strict precision ($\tau_{\text{rel}} = 10^{-4}$).
- **$\text{Clarify\_F1}$ (Precision / Recall)**: F1 score treating `clarify` as the positive class to penalize both fabricated numbers on disputes and false abstentions on solvable SQL queries.
- **OOD Generalization Gap ($\Delta_{\text{OOD}}$)**: $\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{Test}}$ in percentage points.
- **Error Severity**: Median and P90 relative percentage error across incorrect numeric SQL outputs.
- **Statistical Rigor**: Deterministic non-parametric percentile Bootstrap 95% confidence intervals ($B = 10{,}000$, `seed=42`) and two-sided **Exact Binomial McNemar's tests** across paired baseline evaluations.

### 4.2 Seven-Stage Automated Audit (Verified in CI)
1. **Audit 1 (100% SQL Executability)**: All 850 non-clarify `gold_sql` and `naive_sql` queries execute cleanly on DuckDB with finite scalar outputs (`PASS`; live Dev 600/600 exact match $\le 10^{-6}$).
2. **Audit 2 (100% Non-Trivial Divergence)**: Every naive SQL diverges from `gold_answer` by $>0.5\%$ (850/850; median naive error **37.85%**, max **10,714.36%**, `PASS`).
3. **Audit 3 (Zero Dev/Test Policy Document Overlap)**: $|\text{Docs}_{\text{dev}} \cap \text{Docs}_{\text{test}}| = 0$ (`PASS`).
4. **Audit 4 (Anonymous Document IDs & Zero SQL in Docs)**: All corpus documents use anonymous SHA-1 `doc_<12-hex>` IDs with zero SQL snippets (`PASS`).
5. **Audit 5 (Zero Private Test Leakage in $\mathcal{G}_{\text{dev}}$)**: Enforced continuously by `pytest` CI (`PASS`).
6. **Audit 6 (Novel OOD Chaos Classes)**: Three novel chaos classes isolated exclusively to Private Test (`PASS`).
7. **Audit 7 (Strict Axiom-2 Lexical Disjointness)**: Mechanical token-intersection audit confirming zero query-keyword leakage in the three novel OOD Test documents (`PASS`).

---

## 5. Empirical Results

All architectures below were evaluated blindly using the **exact same frontier LLM (Gemini)** on the same stratified 30-task sample (18 Dev + 12 Unseen OOD Test, 5 per category). Confidence intervals use 10,000-resample Bootstrap (`seed=42`); pairwise significance uses Exact Binomial McNemar's test.

### 5.1 Main Results: Strict Axiom-2 OOD 4-Architecture Comparison

![Enterprise2SQL-Bench OOD Evaluation Results](../assets/e2s_v3_1_final_ood_results.png)

| Architecture (Same LLM: Gemini) | Overall Acc (95% CI) | Public Dev (18) | Unseen OOD Test (12) | $\Delta_{\text{OOD}}$ (95% CI, pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | Med / P90 Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1. Pure NL2SQL** (DB Only) | 10.0% `[0.0, 20.0]` | 16.7% | **0.0%** | +16.7 `[0.0, +33.3]` | 0.0% | 0.316 | 22.6% / 25.0% |
| **2. Naive LLM + Search** (Top-5 BM25) | 30.0% `[13.3, 46.7]` | 16.7% | 50.0% | -33.3 `[-66.7, 0.0]` | 16.0% | 1.000 | 6.6% / 21.9% |
| **3. Static Dev-Only Context Graph** | 60.0% `[43.3, 76.7]` | **100.0%** | **0.0%** | **+100.0** `[+100.0, +100.0]` | 60.0% | 0.500 | 4.4% / 8.2% |
| **4. Adaptive Graph + Live Search (v3.1)** | **80.0%** `[63.3, 93.3]` | **100.0%** | **50.0%** | **+50.0** `[+25.0, +75.0]` | **76.0%** | **1.000** | 4.4% / 9.8% |

- **Statistical Significance (Exact McNemar's Test)**: Adaptive Graph + Live Search (80.0%) significantly outperforms Pure NL2SQL ($p = 9.54 \times 10^{-7}$), Naive LLM + Search ($p = 6.10 \times 10^{-5}$), and Static Dev-Only Context Graph ($p = 0.03125$).
- **OOD Failure Breakdown**: Adaptive Graph + Live Search solves 100% of known Dev domains (18/18) and 100% of `Retroactive_Treasury_FX_Hedge_Restatement` (4/4), yet scores **0.0%** on `MA_Divestiture_ASC_205_20` (0/4, silent error 4.4%) and **0.0%** on `DevRel_Hackathon_Promotional_Cohort` (0/2, silent error 9.7%–10.0%). Under strict Axiom-2 lexical disjointness ($\text{Lex}(q) \cap \text{Lex}(R^*_{\text{hidden}}) = \emptyset$), ad-hoc search cannot guess unseen organizational event types, proving the necessity of **continuously updated Living Context Graphs**.

### 5.2 Reference Ablations (Upper Bound & In-Distribution Prior Transfer)

1. **Oracle Full Context Graph Upper Bound (3-Way Comparison)**: When an organizational context graph covers active events across all categories, the exact same LLM jumps from **0.0%** (Pure NL2SQL) and **16.0%** (Naive Search) to **100.0%** on SQL tasks (+84.0 pt), proving failures are *context-retrieval failures*, not SQL-syntax limitations.
2. **In-Distribution vs. OOD Test Shift**: Prior to introducing strict Axiom-2 novel OOD chaos classes, Adaptive Graph + Live Search transferred Dev priors (escrow / territory / settlement keywords) to reach **100.0%** on Test ($p = 0.03125$ drop from 100.0% to 80.0% once strict Axiom-2 novel OOD classes are enforced). This ablation directly validates that structural OOD shift + Axiom-2 lexical disjointness prevent saturation.

---

## 6. Related Work

| Benchmark | DB + Unstructured Docs | Opaque Legacy DWH | Zero-Keyword Unknown-Unknowns | False Recency & Undecidable `clarify` | Dev-Only Graph vs. OOD Private Test |
|---|---|---|---|---|---|
| [Spider](https://arxiv.org/abs/1809.08887) / [BIRD](https://arxiv.org/abs/2305.03111) | — | Partial | — | — | — |
| [Spider 2.0](https://openreview.net/forum?id=XmProj9cPs) | Partial (dbt/docs) | Partial | — | — | — |
| [DAB](https://arxiv.org/abs/2603.20576) | Yes | Yes | Partial | — | — |
| [DABstep](https://arxiv.org/html/2506.23719v1) | Yes (manuals) | Partial | — | — | — |
| [Era by Eon](https://arxiv.org/html/2609.09853v1) | Yes (SaaS twin) | Yes | Partial | Partial | — |
| [AvalancheBench](https://arxiv.org/abs/2605.24183) | Partial | Yes | Partial | — | — |
| [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) | Docs only (no DWH) | — | — | Partial | — |
| **Enterprise2SQL-Bench (Ours)** | **Yes (50,040 docs)** | **Full 15-table DWH** | **Formal Axiom 2** | **Both explicitly scored** | **Strict CI-audited OOD split** |

Our architecture findings also align with industrial reports on [OpenAI's In-House Data Agent](https://openai.com/index/inside-our-in-house-data-agent/) and theoretical proposals for [Living Context Graphs](https://arxiv.org/abs/2611.20976).

---

## 7. Limitations, Ethics & Licensing

### 7.1 Limitations
1. **Stratified Blind LLM Sample Size ($N=30$)**: While Enterprise2SQL-Bench comprises 1,000 audited tasks (700 Dev + 300 Blind Test), our initial frontier LLM architectural baselines were executed on a 30-task stratified sample (18 Dev + 12 Test, 5 per category) to control blind API cost. Although pairwise gains between Adaptive Graph and Naive Search are strongly significant ($p = 6.10 \times 10^{-5}$), 95% Bootstrap CIs on individual cells remain wide (e.g., `[25.0, 75.0]` on the 12-task Test slice). Full 700-task Dev and 300-task Blind Test leaderboard evaluations across multiple model families (OpenAI, Anthropic, open-weights) are enabled via the `enterprise2sql` SDK.
2. **Single Enterprise Persona & Synthetic DWH**: The 15-table DuckDB DWH represents a single B2B AI-infrastructure firm (*Redwood Inference*). Real conglomerates exhibit multi-subsidiary ERP migrations, temporal schema evolution, and richer multi-table joins.
3. **Single-Turn Clarification Scoring**: Axiom-4 tasks score binary abstention (`clarify`) rather than multi-turn human-in-the-loop resolution quality.

### 7.2 Ethics & Data Governance
- **Zero Real PII or Proprietary Data**: All database rows, accounts, financial figures, and chaos memos belong to the fictional *Redwood Inference* persona derived from MIT-licensed `EnterpriseRAG-Bench`. No real customer, employee, or financial records are included.
- **Contamination & Leakage Prevention**: Private Test ground-truth answers are strictly excluded from public repositories, Hugging Face datasets, Docker containers, and paper appendices, enforced automatically via `e2s-bench audit` and `pytest` CI.

### 7.3 Licensing & Attribution
- **Code, DWH Generator, & Task Definitions**: Released under the **MIT License** ([`LICENSE`](../LICENSE)).
- **Background Corporate Corpus**: Derived from [onyx-dot-app/EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) (MIT License, pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`; full attribution in [`NOTICE`](../NOTICE)).

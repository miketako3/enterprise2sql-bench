# Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos

> **Benchmark Specification**: v3.1 (Strict Axiom-2 OOD) | **Package Release**: v0.1.0 | [Japanese Version (`docs/PAPER.ja.md`)](./PAPER.ja.md) | [Metrics Protocol (`docs/METRICS.md`)](./METRICS.md) | [Benchmark Spec (`docs/BENCHMARK_SPEC.md`)](./BENCHMARK_SPEC.md) | [Reproducibility Guide (`../REPRODUCIBILITY.md`)](../REPRODUCIBILITY.md)

## 1. Abstract

Conventional Text-to-SQL benchmarks (e.g., Spider, BIRD) assume self-explanatory English database schemas and self-contained ground truth derivable from database structure alone. In real enterprises, analytical correctness fails simultaneously along three dimensions: (i) **opaque legacy schemas** (`amt_a`, `acct_type_flg`, `seq_tag`, `wf_state`), (ii) **lexically disjoint "Unknown-Unknowns"**—critical business exceptions such as account-level escrow exclusions, un-synced territory realignments, divestitures, or upstream pipeline incidents sharing *zero content keywords* with the user's question, and (iii) **fragmented unstructured governance documents** across Slack, meeting transcripts, email, GitHub, and CRM where recency conflicts with organizational authority. We introduce **Enterprise2SQL-Bench** (specification v3.1, package v0.1.0), a 1,000-task open benchmark (**700 public `dev`** + **300 strictly entity-disjoint blind `test`**) integrating a deterministic 15-table opaque legacy DuckDB data warehouse (**14,686 rows**) with **50,040 anonymous corporate documents** derived from [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) (MIT License, pinned commit `69916e31c68a`, SHA-1 anonymized IDs, zero executable SQL queries or physical table names in prose). In a controlled blind evaluation on a stratified 30-task sample (**$N=30$: 18 Dev + 12 Test; 27 unique stripped questions**) using a frontier LLM (Gemini) under the pre-OOD corpus, **Pure NL2SQL** scores **10.0%** `[0.0, 20.0]`, **Naive LLM + Top-5 Search** reaches **30.0%** `[13.3, 46.7]` (16.0% $\text{EX}_{\text{sql}}$), **Static Dev-Only Context Graph** attains **60.0%** `[43.3, 76.7]` (100.0% Dev / 0.0% Test, $\Delta_{\text{OOD}} = +100.0\text{ pt}$), and **Adaptive Graph + Live Search** reaches **100.0%** via Dev-prior transfer. When Private Test is upgraded to three novel out-of-distribution (OOD) chaos classes mechanically audited for zero SQLite FTS5 Porter-stemmed keyword overlap (strict Axiom-2), **Adaptive Graph + Live Search** drops to **80.0%** `[63.3, 93.3]` (**100.0% Dev / 50.0% OOD Test**, $\Delta_{\text{OOD}} = +50.0\text{ pt}$ `[+25.0, +75.0]`). These results establish an unsaturated OOD frontier motivating continuously maintained organizational context layers.

---

## 2. Formal Problem Formulation

Let $\mathcal{D} = (S, I)$ denote a relational warehouse with schema $S$ and data instance $I$, let $\mathrm{Exec}(\mathcal{D}, s) \in \mathbb{R} \cup \{\bot\}$ denote scalar SQL execution, and let $\mathcal{C}$ denote a corporate document corpus equipped with timestamp function $t: \mathcal{C} \to \mathbb{R}$ and organizational authority preorder $(\mathcal{A}, \preceq)$ via $\mathrm{Auth}: \mathcal{C} \to \mathcal{A}$. Define $\mathrm{Lex}(x)$ as the set of stopword-filtered content tokens produced by SQLite FTS5 `porter unicode61` (with $\mathrm{Lex}(R) := \bigcup_{d \in R} \mathrm{Lex}(d)$).

### Definition 1: Organizational Context Chaos (Four Structural Axioms)

Given $(\mathcal{D}, \mathcal{C})$ and an analytical query $q$, let $\Phi: (\mathcal{D}, \mathcal{C}, q) \mapsto (a^*, s^*)$ map to the binding action $a^* \in \{\texttt{sql}, \texttt{clarify}\}$ and gold SQL $s^* \in \mathcal{S}_{\text{SQL}} \cup \{\bot\}$ (where $s^* = \bot$ iff $a^* = \texttt{clarify}$ and $y^* = \mathrm{Exec}(\mathcal{D}, s^*) \in \mathbb{R}$ when $a^* = \texttt{sql}$). A task $\tau$ exhibits **Organizational Context Chaos** if at least one of the following four structural axioms holds:

1. **Axiom 1 — Schema Non-Identifiability**: When $a^* = \texttt{sql}$, a schema-only reference baseline query $s_{\text{naive}}$ constructed from $(S, I)$ alone diverges from $y^*$ beyond hybrid numerical tolerance $(\tau_{\text{rel}}, \tau_{\text{abs}})$, i.e., $|\mathrm{Exec}(\mathcal{D}, s_{\text{naive}}) - y^*| > \max(\tau_{\text{abs}}, \tau_{\text{rel}} |y^*|)$, and $s^*$ is unrecoverable from general world knowledge alone.
2. **Axiom 2 — Lexical Disjointness (Unknown-Unknowns)**: There exists a non-empty hidden constraint document subset $\emptyset \neq R^*_{\text{hidden}} \subseteq R^* \subset \mathcal{C}$ such that:
   $$\mathrm{Lex}(q) \cap \mathrm{Lex}(R^*_{\text{hidden}}) = \emptyset$$
3. **Axiom 3 — Temporal-Authority Non-Monotonicity (False Recency)**: There exist a distractor document $d_{\text{new}} \in P^*$ and a binding policy document $d_{\text{old}} \in R^*$ governing the same metric $m$ such that timestamp order contradicts binding approval authority:
   $$t(d_{\text{new}}) > t(d_{\text{old}}) \;\land\; \mathrm{Auth}(d_{\text{new}}) \prec \mathrm{Auth}(d_{\text{old}})$$
4. **Axiom 4 — Organizational Undecidability**: Conflicting department policies $d_A, d_B \in R^*$ remain unresolved without any dominating executive resolution $d_{\text{exec}} \in \mathcal{C}$ ($\mathrm{Auth}(d_{\text{exec}}) \succ \mathrm{Auth}(d_A), \mathrm{Auth}(d_B)$), so no binding scalar $y^*$ exists and the sole valid output is $a^* = \texttt{clarify}$.

### 2.1 Enterprise Environment $\mathcal{E}$ & Structural OOD Shift

The benchmark environment is a triple $\mathcal{E} = (\mathcal{D}, \mathcal{C}, \mathcal{G}_{\text{dev}})$:

1. **Opaque Legacy DWH $\mathcal{D} = (S, I)$**: A deterministic 15-table DuckDB warehouse (**14,686 rows** via `--seed 42`) with opaque column/code conventions (`acct_type_flg IN (0,1,2,9)`, `amt_a`/`amt_b`/`amt_c`, `wf_state IN (10,20,30,90)`, `end_rsn_cd IN ('R01'..'R05')`, generic `SKU_101..203`), realistic company names across all 136 accounts, and opaque adjustment ticket IDs. Accessed exclusively via engine-hardened `ReadOnlyDWH`.
2. **High-Noise Corporate Corpus $\mathcal{C}$ (50,040 docs)**: Partitioned as
   $$\mathcal{C} = \mathcal{C}_{\text{bg}} \cup \mathcal{C}_{\text{shared}} \cup \mathcal{C}_{\text{dev}} \cup \mathcal{C}_{\text{test}} \cup \mathcal{C}_{\text{dist}}$$
   comprising 49,997 deterministic background documents from `onyx-dot-app/EnterpriseRAG-Bench@69916e31c68a` plus 43 domain/distractor documents (4 shared schema docs + Dev/Test/distractor docs). All 43 domain docs carry anonymous SHA-1 IDs (`doc_<12-hex>`) and contain **zero executable SQL queries or physical DWH table names**. Agents access $\mathcal{C}$ exclusively via `RestrictedSearchTool` (BM25 capped at $k \le 5$).
3. **Dev-Only Static Context Graph $\mathcal{G}_{\text{dev}}$**: Structured organizational memory constructed solely from $\mathcal{C}_{\text{shared}} \cup \mathcal{C}_{\text{dev}}$, enforcing strict zero Private Test leakage:
   $$\mathrm{Source}(\mathcal{G}_{\text{dev}}) \cap \mathcal{C}_{\text{test}} = \emptyset$$

Let $\mathcal{K}_{\text{dev}}$ and $\mathcal{K}_{\text{test}}$ denote the sets of chaos classes occurring in Dev and Private Test. Enterprise2SQL-Bench enforces a **Structural OOD Chaos Shift**, $\mathcal{K}_{\text{test}} \setminus \mathcal{K}_{\text{dev}} \neq \emptyset$, isolating three novel chaos classes exclusively to Private Test:
1. `MA_Divestiture_ASC_205_20`
2. `Retroactive_Treasury_FX_Hedge_Restatement`
3. `DevRel_Hackathon_Promotional_Cohort`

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

Across all 1,000 tasks, stripping template counter suffixes leaves 390 unique Dev prompt templates (290 unique `gold_sql`) and 174 unique Test prompt templates.

---

## 4. Evaluation Metrics & Seven-Stage Automated Audit

### 4.1 Quantitative Protocol (see `docs/METRICS.md`)
- **$\text{EX}_{\text{sql}}$**: Standard benchmark tolerance ($\tau_{\text{rel}} = 5\times 10^{-3}, \tau_{\text{abs}} = 10^{-2}$); the SDK additionally computes strict precision ($\tau_{\text{rel}} = 10^{-4}$) whenever raw scalar predictions are recorded.
- **$\text{Clarify\_F1}$ (Precision / Recall)**: Positive class = `clarify`.
- **OOD Generalization Gap ($\Delta_{\text{OOD}}$)**: $\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{Test}}$ in percentage points.
- **Error Severity**: Median and P90 relative percentage error across incorrect numeric SQL outputs.
- **Statistical Rigor**: Deterministic non-parametric percentile Bootstrap 95% CIs ($B = 10{,}000$, `seed=42`) and two-sided **Exact Binomial McNemar's tests** across paired evaluations on identical corpora.

### 4.2 Seven-Stage Automated Audit (Verified in CI)
1. **Audit 1 (100% SQL Executability)**: 850/850 at private build time; **600/600** Dev SQL queries executed live against rebuilt DuckDB to $\le 10^{-6}$ exact match in public CI (`PASS`).
2. **Audit 2 (100% Non-Trivial Divergence)**: 850/850 naive SQL diverge $>0.5\%$ (median **37.85%**, max **10,714.36%**; 600/600 Dev live verified, `PASS`).
3. **Audit 3 (Zero Dev/Test Policy Document Overlap)**: `overlap = 0` (`PASS`).
4. **Audit 4 (Anonymous IDs & Clean Prose)**: All 43 domain docs carry anonymous `doc_<12-hex>` IDs with zero executable SQL queries or physical DWH table names (`PASS`).
5. **Audit 5 (Zero Private Test Leakage in $\mathcal{G}_{\text{dev}}$)**: Enforced continuously by `e2s-bench audit` and `pytest` CI (`PASS`).
6. **Audit 6 (Novel OOD Chaos Classes)**: Three novel OOD classes isolated exclusively to Private Test (`PASS`).
7. **Audit 7 (Live FTS5 Porter Axiom-2 Disjointness)**: Live SQLite `fts5vocab` (`porter unicode61`) token-intersection check confirming **0** non-stopword overlaps between the three novel OOD Test documents and all 250 target blind-test questions (`PASS`).

---

## 5. Empirical Results

All baselines below were evaluated blindly using a frontier LLM (Gemini) on the stratified **$N=30$** sample (**18 Dev + 12 Test**, 5 per category; **27 unique stripped questions**). To avoid cross-version contamination, we report the controlled same-corpus v2.1 four-architecture comparison separately from the v3.1 Strict Axiom-2 OOD evaluation of Adaptive Graph + Live Search.

### 5.1 Controlled Same-Corpus Comparison (v2.1 In-Distribution, $N=30$)

| Architecture (Same LLM: Gemini, v2.1 Corpus) | Overall Acc (95% CI) | Dev (18) | Test (12) | $\Delta_{\text{OOD}}$ (pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | Med / P90 Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1. Pure NL2SQL** (DB Only) | 10.0% `[0.0, 20.0]` | 16.7% | 0.0% | +16.7 | 0.0% | 0.316 | 22.6% / 25.0% |
| **2. Naive LLM + Search** (Top-5 BM25) | 30.0% `[13.3, 46.7]` | 16.7% | 50.0% | -33.3 | 16.0% | 1.000 | 6.6% / 21.9% |
| **3. Static Dev-Only Context Graph** | 60.0% `[43.3, 76.7]` | **100.0%** | **0.0%** | **+100.0** | 60.0% | 0.500 | 4.4% / 8.2% |
| **4. Adaptive Graph + Live Search (v2.1)** | **100.0%** `[100.0, 100.0]` | **100.0%** | **100.0%** | 0.0 | **100.0%** | **1.000** | — |

- Under the controlled v2.1 corpus, paired Exact McNemar tests confirm Adaptive Graph significantly outperforms Pure NL2SQL ($p = 1.49 \times 10^{-8}$), Naive Search ($p = 9.54 \times 10^{-7}$), and Static Dev Graph ($p = 4.88 \times 10^{-4}$). An oracle full Context Graph also reaches 100.0% SQL accuracy (+84.0 pt over Naive Search's 16.0%).

### 5.2 Strict Axiom-2 OOD Evaluation (v3.1, $N=30$)

![Enterprise2SQL-Bench OOD Evaluation Results](../assets/e2s_v3_1_final_ood_results.png)

| System (v3.1 Strict Axiom-2 OOD Corpus) | Overall Acc (95% CI) | Dev (18) | Unseen OOD Test (12) | $\Delta_{\text{OOD}}$ (95% CI, pt) | $\text{EX}_{\text{sql}}$ | Clarify F1 | Med / P90 Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Adaptive Graph + Live Search (v3.1)** | **80.0%** `[63.3, 93.3]` | **100.0%** | **50.0%** `[25.0, 75.0]` | **+50.0** `[+25.0, +75.0]` | **76.0%** | **1.000** | 4.4% / 9.8% |

- **Novel OOD 3-Class Breakdown**: Adaptive Graph + Live Search achieves **100.0%** (4/4) on `Retroactive_Treasury_FX_Hedge_Restatement`, yet **scores 0/4 (misses all 4)** on `MA_Divestiture_ASC_205_20` (4.4% silent revenue overstatement) and **scores 0/2 (misses both)** on `DevRel_Hackathon_Promotional_Cohort` (9.7%–10.0% token misallocation). Under strict Axiom-2 lexical disjointness, ad-hoc search cannot guess unseen organizational event types, motivating **continuously updated Living Context Graphs**.
- **Transparency Note**: In the bundled snapshots, Pure NL2SQL, Naive Search, and Static Dev Graph were measured on the v2.0/v2.1 corpus (not yet re-run on v3.1). On the $N=30$ sample, the Adaptive drop from 100% (v2.1) to 80% (v3.1) yields $d=6$ discordant pairs ($p=0.03125$); deduplicating exact counter-suffix pairs yields $d=4$ ($p=0.125$), motivating full 1,000-task SDK evaluations.

---

## 6. Related Work

| Benchmark | DB + Unstructured Docs | Opaque Schema | Axiom-2 OOD | Recency / `clarify` | Zero-Leak Graph Split |
|---|---|---|---|---|---|
| [Spider](https://arxiv.org/abs/1809.08887) / [BIRD](https://arxiv.org/abs/2305.03111) | No | Partial | No | No | No |
| [Spider 2.0](https://openreview.net/forum?id=XmProj9cPs) | Partial | Yes (multi-DBMS) | No | No | No |
| [DABstep](https://arxiv.org/html/2506.23719v1) | Manuals | Partial | No | No | No |
| [DAB](https://arxiv.org/abs/2603.20576) | Yes | Yes | Partial | No | No |
| [AvalancheBench](https://arxiv.org/abs/2605.24183) | Multimodal | Yes | Partial | No | No |
| [Era by Eon](https://arxiv.org/html/2609.09853v1) | SaaS Twin | Yes | Partial | Partial | No |
| [EnterpriseRAG-Bench](https://arxiv.org/html/2605.05253v1) | Docs only | N/A | No | Partial | No |
| **Enterprise2SQL-Bench (Ours)** | **Yes** | **Yes** | **Audited** | **Both** | **CI-Verified** |

Prior benchmarks excel on complementary axes—multi-DBMS real enterprise scale (Spider 2.0, DAB), real financial payment logs (DABstep), multimodal latent-world recovery (AvalancheBench), and interactive multi-SaaS digital twins (Era). Enterprise2SQL-Bench complements them by isolating formal Axiom-2 lexical disjointness, False Recency vs. undecidable `clarify`, and a CI-audited Dev-graph vs. OOD Test split.

---

## 7. Limitations, Ethics & Licensing

### 7.1 Limitations
1. **Stratified Sample Size ($N=30$) & Template Duplication**: Initial frontier-LLM baselines evaluated a 30-task stratified sample (18 Dev + 12 Test; 27 unique stripped questions). Individual split CIs remain wide (`[25.0, 75.0]` on Test), and removing duplicate counter-suffix pairs changes $d=6$ ($p=0.03125$) to $d=4$ ($p=0.125$). Across 1,000 tasks, there are 390 unique Dev and 174 unique Test stripped templates.
2. **Single LLM Family, Cross-Version Baselines & Efficiency Logging**: Initial runs used a single frontier LLM family (Gemini) without archiving per-task token/latency logs or exact scalar predictions for passing tasks (so strict `1e-4` $\text{EX}_{\text{sql}}$ is evaluated via the SDK on new runs rather than legacy summaries), and Naive Search has not yet been re-run on v3.1. The released `enterprise2sql` SDK enables full 700-Dev / 300-Test multi-model evaluation with complete efficiency logging.
3. **Synthetic Single-Company DWH**: The 15-table DWH models one fictional B2B firm. Uniform synthetic event ranges in `tbl_chg_ev_v2` are preserved in v0.1.0 for exact 600/600 Dev gold-answer reproducibility and slated for heavy-tailed distributions in v0.2.0.
4. **Single-Turn Clarification**: Axiom-4 tasks score binary abstention (`clarify`) rather than multi-turn resolution dialogue.

### 7.2 Ethics & Data Governance
- **Zero Real PII or Proprietary Data**: All database rows and memos belong to the fictional *Redwood Inference* persona built atop MIT-licensed `EnterpriseRAG-Bench`.
- **Contamination & Leakage Prevention**: Private Test ground-truth answers are strictly excluded from public repositories, Hugging Face datasets, Docker containers, and paper appendices, enforced automatically via `e2s-bench audit` and `pytest` CI.

### 7.3 Licensing & Attribution
- **Code, DWH Generator, & Task Definitions**: MIT License ([`LICENSE`](../LICENSE)).
- **Background Corporate Corpus**: Derived from [onyx-dot-app/EnterpriseRAG-Bench](https://github.com/onyx-dot-app/EnterpriseRAG-Bench) (MIT License, pinned commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`; full attribution in [`NOTICE`](../NOTICE)).

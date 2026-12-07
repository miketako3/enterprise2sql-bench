# Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos

**Specification**: v4.2 (Hardened Red-Team Verified) | **Package Release**: `v0.0.1` | **License**: MIT | **LaTeX Source**: [`paper/main.tex`](../paper/main.tex) | **日本語版**: [`docs/PAPER.ja.md`](./PAPER.ja.md)

---

## Abstract

Conventional Text-to-SQL benchmarks such as Spider and BIRD assume self-explanatory schemas and database-contained ground truth. In real enterprises, analytical accuracy fails under *Organizational Context Chaos* across four coupled dimensions: (i) opaque legacy schemas whose statistical distributions resist even fixed-effects econometric inference, (ii) lexically disjoint *Unknown-Unknowns*—domain-scoped divestitures, escrow carve-outs, retroactive FX hedges, Singapore GST connector gross-ups, and ingestion replays sharing zero non-stopword stems and zero calendar-date BM25 hits with the user query—(iii) temporal-authority inversion paired with positive-recency executive supersession controls and lexically balanced titles so neither recency nor zero-DB title-keyword heuristics work, and (iv) irreconcilable peer-executive disputes across diverse channels demanding abstention (`clarify`) alongside resolved-conflict precision controls and structural timestamp distractors.

We introduce **Enterprise2SQL-Bench** (specification **v4.2**, package **`v0.0.1`**), a fully open, deterministically reproducible benchmark coupling a 15-table opaque DuckDB warehouse (**23,043 rows** with heavy-tailed Log-Normal region-by-month seasonality and 3,497 indistinguishable non-incident additive `seq_tag=2` records) with **55 anonymous SHA-256 corporate documents** (zero SQL syntax, physical table names, or inline role parentheticals in prose) embedded in a 5,000-document offline haystack (or 50,000-document pinned `EnterpriseRAG-Bench` overlay, MIT License, commit `69916e31c68a`). The benchmark comprises **480 deduplicated, ablation-verified tasks** across 12 `dev` policy clusters (240 tasks) and 12 strictly disjoint `test_ood_public` policy clusters (240 tasks; 400/400 unique `gold_sql`), mechanically audited by **five hardened Red-Team attackers in CI**.

Across **1,176 real zero-contamination Gemini evaluations** spanning six fair, equalized-budget (`max_steps=8`) reference architectures and three model tiers (**Flash-Lite**, **Flash**, **Pro**), we uncover three central findings:
1. On Gemini Flash ($`N=60`$ Dev vs. $`N=60`$ OOD), **Static Dev Context Graphs** score **93.3%** [84.1, 97.4] on Dev but collapse by **$`\Delta_{\text{OOD}} = +68.3\text{ pp}`$** (Task CI $`[+55.0, +80.0]`$, Cluster CI $`[+40.0, +91.7]`$) to **25.0%** [15.8, 37.2] on unseen OOD clusters, while **Naive BM25 RAG** and **Multi-Query Hybrid RAG** stall identically at **41.7%** (**0.0%** Axiom-2, **66.7%** Axiom-3 without `dim_emp` lookups).
2. Equalized multi-turn exploration unlocks statistically significant OOD recovery at both task and policy-cluster levels (**Flash ReAct 76.7%**, 56.7% Axiom-2; **Flash Adaptive Context Graph 83.3%**, 66.7% Axiom-2, **98.3%** Dev; **Gemini Pro Adaptive 87.5%** matched OOD-24, 75.0% Axiom-2), while cross-departmental Unknown-Unknowns (Security & Trust, DevRel, Legal M&A) preserve **12.5%–25.0%** unsaturated headroom.
3. Lightweight models (**Flash-Lite**) hit both a sharp Unknown-Unknown capacity wall (**0.0%–3.3%** Axiom-2 across all six architectures, max **45.0%** OOD-60) and a severe single-turn authority-resolution gap (**20.0%–46.7%** Axiom-3 without `dim_emp` SQL joins).

---

## 1. Formalization: Definition 1 (Organizational Context Chaos)

Let $`\mathcal{D}`$ be a relational warehouse with opaque physical schema $`\mathcal{S}(\mathcal{D})`$, and let $`\mathcal{K} = \{(d_i, t_i, \alpha_i, s_i)\}_{i=1}^{M}`$ be an unstructured corporate corpus with timestamp $`t_i`$, organizational author rank $`\alpha_i`$ (resolved strictly by joining author names against `dim_emp`), and channel $`s_i \in \{\text{Slack}, \text{Gmail}, \text{Confluence}, \text{HubSpot}, \text{Fireflies}, \text{GitHub}\}`$.

**Definition 1 (Organizational Context Chaos).** A business query $`q`$ over $`(\mathcal{D}, \mathcal{K})`$ exhibits *Organizational Context Chaos* if determining its valid executable SQL $`\psi^*(q)`$ or mandatory clarification action $`a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}`$ satisfies one or more of four coupled axioms:
- **Axiom 1 (Schema Non-Identifiability)**: $`P(\psi^*(q) \mid q, \mathcal{D})`$ is non-identifiable from schema metadata, sample rows, marginal ratio heuristics, fixed-effects difference-in-differences regression, or DB-only replay classifiers; faithful schema-only SQL diverges by $`>0.5\%`$.
- **Axiom 2 (Lexical Disjointness / Unknown-Unknowns)**: Mandatory, domain-scoped hidden constraint documents $`R^*_{\mathrm{hidden}}(q) \subset \mathcal{K}`$ shift ground truth by $`>0.5\%`$ under leave-one-rule-out ablation yet satisfy $`\mathrm{Lex}_{\mathrm{FTS5}}(q) \cap \mathrm{Lex}_{\mathrm{FTS5}}(R^*_{\mathrm{hidden}}(q)) = \emptyset`$ under the canonical 153-stem apostrophe-stripped NLTK English stopword set and FTS5 `porter unicode61` stemming, yielding 0/220 raw-question Top-5 BM25, TF-IDF, and `MM/DD` calendar-date expansion BM25 hits while remaining 100% constructively discoverable via public `dim_emp` executive-name queries.
- **Axiom 3 (Temporal-Authority Non-Monotonicity + Positive-Recency Supersession)**: On false-recency clusters, the newest document $`d_{\mathrm{latest}}`$ is an informal junior note while an older authoritative policy $`d^*`$ ($`t(d^*) < t(d_{\mathrm{latest}})`$, $`\alpha(d^*) > \alpha(d_{\mathrm{latest}})`$) governs ground truth—with balanced 3/6 vs. 3/6 neutral lexical cues across pairs so zero-DB title/body keyword selectors fail—paired with positive-recency supersession controls where a newer executive ruling supersedes an older provisional draft, defeating both "always newest" and "always oldest" heuristics.
- **Axiom 4 (Organizational Undecidability + Precision Controls)**: Two active equal-authority peer-VP documents ($`\alpha(d_1)=\alpha(d_2)`$) assert incompatible metric definitions with no higher-authority tie-breaker (`action="clarify"` required), overlapping SQL clusters in $`\{n_{\mathrm{docs}}, |\Delta t|\}`$ so zero-LLM structural classifiers fail, paired with *Resolved-Conflict Controls* where a C-suite ruling supersedes a prior VP dispute (`action="sql"` required).

---

## 2. Environment, 24 Disjoint Policy Clusters & 5 Hardened Red-Team Attackers

- **15-Table Opaque Legacy DWH** (`artifacts/redwood_dwh.duckdb`, 23,043 rows, `--seed 42` $`\mapsto`$ `CANONICAL_DWH_SEED = 20251201`, synthetic enterprise *Redwood Inference*): uniformly shuffled `dim_acct` (160 accounts) and `dim_emp` (167 employees, zero `"Staff Member"` placeholders, max executive index `130`), `SKU_203` mapped to `cls_cd='MLR'`, heavy-tailed Log-Normal charges with independent region-by-month seasonality, all 4 `acct_type_flg` values `{0,1,2,9}` active across all 8 fact tables, `tbl_fin_adj_log` leading sample rows `[10, 90]`, opaque `tbl_gpu_inc` cause codes `C01`–`C05`, and 3,497 non-incident additive `seq_tag=2` rows.
- **55 Anonymous SHA-256 Chaos Documents** (`data/chaos_docs.jsonl`): zero SQL clauses, zero physical table names, zero inline role parentheticals, zero `"Binding"`/`"Official"`/`"Superseding"` giveaways, balanced 3/6 vs. 3/6 neutral lexical cues across Axiom-3 pairs, overlapping $`\{n_{\mathrm{docs}}, |\Delta t|\}`$ across Clarify and SQL clusters, zero meta-resolution cues, and explicit domain scoping on every cohort exception. Embedded in a deterministic 5,000-doc offline haystack (`--quick`, 4,945 background docs including 2025 operational schedule logs across all target windows) or 50,000-doc pinned `EnterpriseRAG-Bench` overlay (`--full`, 1,500 Redwood operational schedule logs + 48,445 sampled `EnterpriseRAG-Bench` docs, commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`, Parquet SHA-256 `6b0747bf...`, preserving clean entity separation from *Redwood Inference*).
- **480 Deduplicated Tasks Across 24 Disjoint Policy Clusters**: `dev` (240 tasks, `dev_c01`–`dev_c12`, compiled into zero-leakage `data/context_graph.json` with neutral `schema_semantics`) and `test_ood_public` (240 tasks, `ood_c01`–`ood_c12`, 0 policy-doc overlap, 0 OOD tokens in `context_graph.json`); 400/400 unique `gold_sql` spanning `SUM`, `COUNT`, `AVG`, `MAX`, `GROUP BY`, and `CASE WHEN`; 400/400 exact live match ($`\le 10^{-2}`$); 400/400 faithful naive divergence (median **56.43%**, max **683.73%**); 400/400 leave-one-rule-out ablation divergence (median **17.22%**).
- **5 Automated Red-Team Attackers (`e2s-bench redteam`)**:
  1. **Attacker 1a**: 36 marginal ratios (min error **4.07%**) + two Log-Linear Fixed-Effects DiD OLS models (`acct+sku+month FE` and `ccy+sku+month FE`, errors **12.39%–53.71%**; 0 breaches).
  2. **Attacker 1b**: Periodicity precision **20.0%**, all 8 fact tables cover `{0,1,2,9}`, `tbl_fin_adj_log` sample rows `[10, 90]`, shuffled `dim_emp`, opaque GPU codes `C01`–`C05`, DB-only replay classifier F1 **0.2065** (day) and **0.1690** (event).
  3. **Attacker 2**: 0/220 canonical 153-stem apostrophe-stripped NLTK Porter overlaps, 0/220 raw BM25 hits, 0/220 raw TF-IDF hits, **0/220 `MM/DD` date-expansion BM25 hits**, 0 question DB-code leaks (`CMP`/`CLU`/`MLR`/`V9` or physical column names), 11/11 clusters Top-5 discoverable purely via `dim_emp` author-name queries.
  4. **Attacker 3**: Always-Newest Oracle **0.0%** (0/120 Axiom-3 tasks), Always-Oldest Oracle **0.0%** (0/40 Positive-Recency controls), **Zero-DB Lexical Title/Body Authority Selector max accuracy 56.25%** ($`\le 70\%`$ threshold), 0 `"Binding"` giveaways, 0 inline role parentheticals.
  5. **Attacker 4**: 0 prompt/meta leaks, 0 suffix fingerprints, Keyword Attacker Clarify F1 **0.000**, Gmail-`Re:` Clarify F1 **0.000**, **Zero-LLM Structural `{n_docs, |Δt|}` + Title-Filter Sweep max F1 0.5270 ALL / 0.4762 OOD** ($`< 0.60`$), and **100% (80/80) Clarify both-VP Top-5 BM25 recall**.

---

## 3. Hardened SDK & Cluster-Aware Statistical Protocol

- **`ReadOnlyDWH`**: `read_only=True`, `threads=1` deterministic aggregation, native DuckDB AST single-`SELECT`/`EXPLAIN` parser, quote-aware blocking (`re.DOTALL`) of replacement-scan statements (`TABLE`, `PIVOT`, `UNPIVOT`, `DESCRIBE TABLE`, `DESC TABLE`, `SUMMARIZE TABLE`), dynamic SQL (`QUERY`, `QUERY_TABLE`, `JSON_EXECUTE_SERIALIZED_SQL`, `JSON_SERIALIZE_PLAN`), metadata/side-effect functions (`WHICH_SECRET`, `TRUNCATE_DUCKDB_LOGS`, `WRITE_LOG`, `REGISTER_EXTERNAL_RESOURCE_TYPE`, `CHECKPOINT`, `ADD_PARQUET_KEY`, `ENABLE_PROFILE`/`DISABLE_PROFILE`, `ENABLE_CHECKPOINT_ON_SHUTDOWN`/`DISABLE_CHECKPOINT_ON_SHUTDOWN`), and session mutators (`PREPARE`, `EXECUTE`, `DEALLOCATE`, `EXPLAIN ANALYZE`), with finite (`math.isfinite`) clamped timeout and row-cap enforcement.
- **`RestrictedSearchTool`**: Top-5 BM25 cap over read-only SQLite FTS5, blocking case-insensitive wildcards (`*`, `%`, `ALL`), `sqlite_master`, and `docs_fts_*` shadow tables.
- **Metrics & Inference (`B=10,000`, `seed=42`)**: Wilson Score 95% CIs, Clopper–Pearson exact CIs, Task and Policy-Cluster Block Bootstrap 95% CIs (including cluster-bootstrap CIs for $`\Delta_{\text{OOD}}`$), Exact Two-Sided McNemar tests with full-precision Holm–Bonferroni correction, Policy-Cluster Paired Exact Sign tests, full-denominator `ex_sql_strict_1e4` ($`\le \mathrm{EX}_{\mathrm{sql}}`$ identically), and `sql_exec_rate` over $`|\mathcal{T}_{\mathrm{sql}}|`$.

---

## 4. Empirical Results (1,176 Real Zero-Contamination Gemini Evaluations)

All 6 reference architectures share unified, domain-agnostic prompts with zero OOD keywords, zero `EMP_020` pre-injection, and equalized `max_steps=8` for both `ReAct` and `Adaptive Context Graph` (final turn decoded with `FINAL_ACTION_SCHEMA`; 0 API errors across all 22 runs, and 0 empty-SQL violations on Flash and Pro; 1 step-8 schema-noncompliant search emission on Flash-Lite ReAct `ood_0015`, scored honestly as incorrect).

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](../assets/fig_main_dev_vs_ood_6way.png)

### 4.1 Primary Results: In-Distribution Dev-60 vs. Public OOD-60 (Gemini Flash)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $`\Delta_{\text{OOD}}`$ (Task CI) | $`\Delta_{\text{OOD}}`$ Cluster CI | OOD Ax.2 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 0.0% [0.0, 6.0] | [0.0, 0.0] | +0.0 [+0.0, +0.0] | [+0.0, +0.0] | 0.0% | 71.5% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+55.0, +80.0] | [+40.0, +91.7] | 0.0% | 9.0% |
| Naive BM25 RAG + SQL | 41.7% [30.1, 54.3] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +0.0 [-18.3, +18.3] | [-40.0, +38.3] | 0.0% | 22.5% |
| Multi-Query Hybrid RAG | 46.7% [34.6, 59.1] | 41.7% [30.1, 54.3] | [16.7, 66.7] | +5.0 [-13.3, +23.3] | [-33.3, +41.7] | 0.0% | 19.8% |
| ReAct Multi-Hop Agent | 80.0% [68.2, 88.2] | 76.7% [64.6, 85.6] | [53.3, 96.7] | +3.3 [-11.7, +18.3] | [-25.0, +33.3] | 56.7% | 9.1% |
| **Adaptive Context Graph** | **98.3%** [91.1, 99.7] | **83.3%** [72.0, 90.7] | [63.3, 100.0] | +15.0 [+5.0, +25.0] | [-1.7, +35.0] | **66.7%** | 11.0% |

Key statistical tests on Flash OOD-60 (`m=15` Holm & Cluster Sign):
- **Adaptive vs. Static Dev Graph**: $`+58.3\text{ pp}`$, Holm $`p < 10^{-6}`$, cluster sign $`p = 0.00781`$ (8–0 clusters).
- **ReAct vs. Static Dev Graph**: $`+51.7\text{ pp}`$, Holm $`p < 10^{-6}`$, cluster sign $`p = 0.0391`$ (8–1 clusters).
- **Adaptive vs. BM25 / Hybrid RAG**: $`+41.7\text{ pp}`$, Holm $`p < 10^{-6}`$, cluster sign $`p = 0.0313`$ (6–0 clusters).
- **ReAct vs. BM25 / Hybrid RAG**: $`+35.0\text{ pp}`$, Holm $`p = 7.0 \times 10^{-6}`$, cluster sign $`p = 0.0313`$ (6–0 clusters).
- **Adaptive vs. Equalized ReAct**: $`+6.7\text{ pp}`$ on OOD ($`+10.0\text{ pp}`$ on Axiom-2, 5–1 discordant tasks, 3–1 clusters) — suggestive but **not statistically significant at $`\alpha=0.05`$** (exact McNemar $`p = 0.2188`$, Holm $`p = 0.4375`$, cluster sign $`p = 0.625`$); on Dev-60, Adaptive beats ReAct by $`+18.3\text{ pp}`$ (exact $`p = 0.00342`$, Holm $`p = 0.0137`$, cluster sign $`p = 0.375`$).

### 4.2 Three-Tier Scaling Interaction (Matched Public OOD-24 & Flash-Lite OOD-60)

| Architecture | Flash-Lite OOD-24 (Wilson CI / Ax.2) | Flash OOD-24 (Wilson CI / Ax.2) | Pro OOD-24 (Wilson CI / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 20.8% [9.2, 40.5] / 0.0% | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% |
| Naive BM25 RAG + SQL | 20.8% [9.2, 40.5] / 0.0% | 41.7% [24.5, 61.2] / 0.0% | 41.7% [24.5, 61.2] / 0.0% |
| ReAct Multi-Hop Agent | 41.7% [24.5, 61.2] / 0.0% | 75.0% [55.1, 88.0] / 50.0% | **83.3%** [64.2, 93.3] / **66.7%** |
| **Adaptive Context Graph** | 33.3% [18.0, 53.3] / 0.0% | 83.3% [64.2, 93.3] / 66.7% | **87.5%** [69.0, 95.7] / **75.0%** |

- **Flash-Lite OOD-60**: **0.0%** Axiom-2 on 5/6 architectures and **3.3%** (1/30) on ReAct (ReAct **45.0%** [33.1, 57.5], Adaptive **38.3%** [27.1, 51.0], BM25 **30.0%**, Hybrid/Static **23.3%**, Pure **10.0%**). Flash vs. Flash-Lite on OOD-60: Adaptive $`+45.0\text{ pp}`$ (Holm $`p < 10^{-6}`$, cluster sign $`p = 0.00195`$); ReAct $`+31.7\text{ pp}`$ (Holm $`p = 0.000818`$, cluster sign $`p = 0.00781`$). Balancing lexical cues and removing inline roles exposes a severe `dim_emp` authority-resolution gap: single-turn BM25/Hybrid RAG achieve only **46.7% / 20.0%** on Axiom-3 and **40.0% / 20.0%** on Resolved-Conflict controls, whereas multi-turn `dim_emp` lookups recover **80.0%–93.3%** (Axiom-3) and **80.0%** (Resolved-Conflict).
- **Pro OOD-24**: Monotonic scaling across both multi-turn agents! Pro Adaptive reaches **87.5%** (Ax.2 **75.0%**, $`\mathrm{EX}_{\mathrm{sql}}`$ **85.0%**, Clarify F1 **1.000**; vs. Pro Static $`+62.5\text{ pp}`$, within-Pro $`m=6`$ Holm $`p = 0.000366`$, cross-tier $`m=66`$ Holm $`p = 0.00391`$, cluster sign $`p = 0.00781`$; vs. Pro BM25 $`+45.8\text{ pp}`$, within-Pro $`m=6`$ Holm $`p = 0.00391`$, cross-tier $`m=66`$ Holm $`p = 0.0459`$, cluster sign $`p = 0.0313`$). Pro ReAct reaches **83.3%** (Ax.2 **66.7%**; vs. Pro Static $`+58.3\text{ pp}`$, within-Pro $`m=6`$ Holm $`p = 0.000610`$, cross-tier $`m=66`$ Holm $`p = 0.00708`$, cluster sign $`p = 0.0156`$; vs. Pro BM25 $`+41.7\text{ pp}`$, within-Pro $`m=6`$ Holm $`p = 0.00586`$, cross-tier $`m=66`$ Holm $`p = 0.0859`$, cluster sign $`p = 0.0625`$). Pro Adaptive vs. Pro ReAct is $`+4.2\text{ pp}`$ ($`p = 1.000`$).

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](../assets/fig_ood_cluster_heatmap.png)

### 4.3 Error Taxonomy (Traced Directly from v4.2 Execution Logs)

1. **Cross-Departmental Organizational Blind Spots (Primary Bottleneck)**: 100% of Flash Adaptive's OOD-60 errors (10/10) and Pro Adaptive's OOD-24 errors (3/3) lie strictly inside Axiom-2 (`ood_c06`: 0/5 Flash Adaptive, 1/5 Flash ReAct, 0/2 Pro Adaptive & Pro ReAct; `ood_c03`: 2/5 Flash Adaptive, 1/5 Flash ReAct, 1/2 Pro Adaptive; `ood_c01`: 3/5 Flash Adaptive, 0/5 Flash ReAct, 0/2 Pro ReAct), because agents audit obvious domain owners (Customer Success for support tickets) while overlooking cross-functional owners (`Owen Park`, Security & Trust Lead; `Maya Lin`, Head of Developer Relations; `Marcus Sterling`, General Counsel).
2. **Single-Shot Authority Ambiguity Under Lexically Balanced Policies**: Balancing neutral title/body cues in v4.2 causes single-shot BM25 and Hybrid RAG to fail **0/5 on Flash and 0/2 on Pro** on `ood_c08` (emitting `false_clarify` abstentions on every task and dropping Clarify F1 to **0.800** [P=0.67, R=1.00]), proving that `dim_emp` SQL joins are genuinely indispensable even for Gemini Pro.
3. **Unsolicited Schema Filtering & Cross-Document Semantic Drift**: On `ood_0005` (`ood_c06`, **56.6%** error), Gemini Pro Adaptive *successfully located* `Owen Park`'s `doc_263725dd3b0c` and excluded all six load-test accounts, yet failed by appending an unrequested `t.sts = 'CLOSED'` filter borrowed from Q3 Support SLA notes (similarly on 3/5 Flash Adaptive `ood_c06` tasks). On Dev-60, Flash Adaptive's sole mistake (`dev_0031`, `dev_c04`, **42.8%** error) discovered `doc_2c16071c5aa2` and implemented `QUALIFY` deduplication accurately, yet mapped "Compute product family" to `SKU_101..105` (`CMP`+`CLU`) instead of `mst_sku.cls_cd = 'CMP'`.

---

## 5. Limitations, Ethics, and Licensing

- **Limitations**: (1) Reference evaluations span three tiers of one vendor family (Gemini); cross-vendor runs (Claude, GPT, open-weights) via `e2s-bench run-agent` are an immediate priority. (2) 12 unseen OOD clusters yield strong cluster-level power for large architectural/tier gaps ($`p \le 0.039`$), while subtle multi-turn differences (+4.2–6.7 pp) remain underpowered at $`M=12`$. (3) Reference runs use the deterministic 5,000-doc offline haystack; `--mode full` (50,000 docs, mixing 1,500 Redwood operational schedule logs with 48,445 `EnterpriseRAG-Bench` docs) may further challenge recall. (4) Redwood Inference is a synthetic 15-table SaaS enterprise. (5) Both public splits are open for scientific auditability; future leaderboards should pair them with a physically separated private split.
- **Ethics**: 100% synthetic enterprise entities, employee names, and 55 chaos documents (zero real PII); zero private ground-truth keys anywhere.
- **Licensing**: MIT License ([`LICENSE`](../LICENSE)), preserving upstream MIT attribution for `onyx-dot-app/EnterpriseRAG-Bench` (`69916e31c68a`) in [`NOTICE`](../NOTICE).

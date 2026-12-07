# Enterprise2SQL-Bench: Benchmarking Data Analysis AI Agents under Organizational Context Chaos

**Specification**: v4.1 (Hardened Red-Team Verified) | **Package Release**: `v0.0.1` | **License**: MIT | **LaTeX Source**: [`paper/main.tex`](../paper/main.tex) | **日本語版**: [`docs/PAPER.ja.md`](./PAPER.ja.md)

---

## Abstract

Conventional Text-to-SQL benchmarks such as Spider and BIRD assume self-explanatory schemas and database-contained ground truth. In real enterprises, analytical accuracy fails under *Organizational Context Chaos* across four coupled dimensions: (i) opaque legacy schemas whose statistical distributions resist even fixed-effects econometric inference, (ii) lexically disjoint *Unknown-Unknowns*—domain-scoped divestitures, escrow carve-outs, retroactive FX hedges, Singapore GST connector gross-ups, and ingestion replays sharing zero non-stopword stems with the user query—(iii) temporal-authority inversion paired with positive-recency executive supersession controls so neither "always newest" nor "always oldest" shortcuts work, and (iv) irreconcilable peer-executive disputes across diverse channels demanding abstention (`clarify`) alongside resolved-conflict precision controls.

We introduce **Enterprise2SQL-Bench** (specification **v4.1**, package **`v0.0.1`**), a fully open, deterministically reproducible benchmark coupling a 15-table opaque DuckDB warehouse (**23,043 rows** with heavy-tailed Log-Normal region-by-month seasonality and 3,497 indistinguishable non-incident additive `seq_tag=2` records) with **53 anonymous SHA-256 corporate documents** (zero SQL syntax, physical table names, or inline role parentheticals in prose) embedded in a 5,000-document offline haystack (or 50,000-document pinned `EnterpriseRAG-Bench` overlay, MIT License, commit `69916e31c68a`). The benchmark comprises **480 deduplicated, ablation-verified tasks** across 12 `dev` policy clusters (240 tasks) and 12 strictly disjoint `test_ood_public` policy clusters (240 tasks; 400/400 unique `gold_sql`), mechanically audited by **five upgraded Red-Team attackers in CI**.

Across **1,176 real zero-contamination Gemini evaluations** spanning six fair, equalized-budget (`max_steps=8`) reference architectures and three model tiers (**Flash-Lite**, **Flash**, **Pro**), we uncover three central findings:
1. On Gemini Flash ($N=60$ Dev vs. $N=60$ OOD), **Static Dev Context Graphs** score **93.3%** [84.1, 97.4] on Dev but collapse by **$\Delta_{\text{OOD}} = +68.3\text{ pp}$** (Task CI $[+55.0, +80.0]$, Cluster CI $[+40.0, +91.7]$) to **25.0%** [15.8, 37.2] on unseen OOD clusters, while **Naive BM25 RAG** and **Multi-Query Hybrid RAG** stall identically at **50.0%** (**0.0%** Axiom-2).
2. Equalized multi-turn exploration unlocks substantial OOD recovery on Flash (**ReAct 71.7%**, 43.3% Axiom-2; **Adaptive Context Graph 80.0%**, 60.0% Axiom-2, **100.0%** Dev), while cross-departmental Unknown-Unknowns (Security & Trust, DevRel, Legal M&A) preserve **20.0%–25.0%** unsaturated headroom even on **Gemini Pro** (**75.0%** matched OOD-24, 50.0% Axiom-2).
3. Lightweight models (**Flash-Lite**) suffer both a sharp capacity wall (**0.0%** Axiom-2 across all six architectures, max **45.0%** OOD-60) and a stark `dim_emp` authority-resolution gap on single-turn RAG (**33.3%** Axiom-3 without employee-table lookups).

---

## 1. Formalization: Definition 1 (Organizational Context Chaos)

Let $\mathcal{D}$ be a relational warehouse with opaque physical schema $\mathcal{S}(\mathcal{D})$, and let $\mathcal{K} = \{(d_i, t_i, \alpha_i, s_i)\}_{i=1}^{M}$ be an unstructured corporate corpus with timestamp $t_i$, organizational author rank $\alpha_i$ (resolved strictly by joining author names against `dim_emp`), and channel $s_i \in \{\text{Slack}, \text{Gmail}, \text{Confluence}, \text{HubSpot}, \text{Fireflies}, \text{GitHub}\}$.

**Definition 1 (Organizational Context Chaos).** A business query $q$ over $(\mathcal{D}, \mathcal{K})$ exhibits *Organizational Context Chaos* if determining its valid executable SQL $\psi^*(q)$ or mandatory clarification action $a^*(q) \in \{\texttt{sql}, \texttt{clarify}\}$ satisfies one or more of four coupled axioms:
- **Axiom 1 (Schema Non-Identifiability)**: $P(\psi^*(q) \mid q, \mathcal{D})$ is non-identifiable from schema metadata, sample rows, marginal ratio heuristics, fixed-effects difference-in-differences regression, or DB-only replay classifiers; faithful schema-only SQL diverges by $>0.5\%$.
- **Axiom 2 (Lexical Disjointness / Unknown-Unknowns)**: Mandatory, domain-scoped hidden constraint documents $R^*_{\mathrm{hidden}}(q) \subset \mathcal{K}$ shift ground truth by $>0.5\%$ under leave-one-rule-out ablation yet satisfy $\mathrm{Lex}_{\mathrm{FTS5}}(q) \cap \mathrm{Lex}_{\mathrm{FTS5}}(R^*_{\mathrm{hidden}}(q)) = \emptyset$ under exact NLTK 179 English stopwords and FTS5 `porter unicode61` stemming, yielding 0/220 raw-question Top-5 BM25 and TF-IDF hits while remaining 100% constructively discoverable via public `dim_emp` executive-name queries.
- **Axiom 3 (Temporal-Authority Non-Monotonicity + Positive-Recency Supersession)**: On false-recency clusters, the newest document $d_{\mathrm{latest}}$ is an informal junior note while an older authoritative policy $d^*$ ($t(d^*) < t(d_{\mathrm{latest}})$, $\alpha(d^*) > \alpha(d_{\mathrm{latest}})$) governs ground truth—balanced by positive-recency supersession controls where a newer executive ruling supersedes an older provisional draft, defeating both "always newest" and "always oldest" heuristics.
- **Axiom 4 (Organizational Undecidability + Precision Controls)**: Two active equal-authority peer-VP documents ($\alpha(d_1)=\alpha(d_2)$) assert incompatible metric definitions with no higher-authority tie-breaker (`action="clarify"` required), paired with *Resolved-Conflict Controls* where a C-suite ruling supersedes a prior VP dispute (`action="sql"` required).

---

## 2. Environment, 24 Disjoint Policy Clusters & 5 Upgraded Red-Team Attackers

- **15-Table Opaque Legacy DWH** (`artifacts/redwood_dwh.duckdb`, 23,043 rows, `--seed 42` $\mapsto$ `CANONICAL_DWH_SEED = 20251201`, synthetic enterprise *Redwood Inference*): uniformly shuffled `dim_acct` (160 accounts) and `dim_emp` (167 employees, zero `"Staff Member"` placeholders, max executive index `130`), `SKU_203` mapped to `cls_cd='MLR'`, heavy-tailed Log-Normal charges with independent region-by-month seasonality, all 4 `acct_type_flg` values `{0,1,2,9}` active across all 8 fact tables, `tbl_fin_adj_log` leading sample rows `[10, 90]`, opaque `tbl_gpu_inc` cause codes `C01`–`C05`, and 3,497 non-incident additive `seq_tag=2` rows.
- **53 Anonymous SHA-256 Chaos Documents** (`data/chaos_docs.jsonl`): zero SQL clauses, zero physical table names, zero inline role parentheticals, zero `"Binding"` giveaways, zero meta-resolution cues, and explicit domain scoping on every cohort exception. Embedded in a deterministic 5,000-doc offline haystack (`--quick`, 4,947 background docs) or 50,000-doc pinned `EnterpriseRAG-Bench` overlay (`--full`, commit `69916e31c68aa5963c00248fd7f0bc12d04fd235`, Parquet SHA-256 `6b0747bf...`).
- **480 Deduplicated Tasks Across 24 Disjoint Policy Clusters**: `dev` (240 tasks, `dev_c01`–`dev_c12`, compiled into zero-leakage `data/context_graph.json` with neutral `schema_semantics`) and `test_ood_public` (240 tasks, `ood_c01`–`ood_c12`, 0 policy-doc overlap, 0 OOD tokens in `context_graph.json`); 400/400 unique `gold_sql` spanning `SUM`, `COUNT`, `AVG`, `MAX`, `GROUP BY`, and `CASE WHEN`; 400/400 exact live match ($\le 10^{-2}$); 400/400 faithful naive divergence (median **56.43%**, max **683.73%**); 400/400 leave-one-rule-out ablation divergence (median **17.22%**).
- **5 Automated Red-Team Attackers (`e2s-bench redteam`)**:
  1. **Attacker 1a**: 36 marginal ratios (min error **4.07%**) + two Log-Linear Fixed-Effects DiD OLS models (`acct+sku+month FE` and `ccy+sku+month FE`, errors **12.39%–53.71%**; 0 breaches).
  2. **Attacker 1b**: Periodicity precision **20.0%**, all 8 fact tables cover `{0,1,2,9}`, `tbl_fin_adj_log` sample rows `[10, 90]`, shuffled `dim_emp`, opaque GPU codes `C01`–`C05`, DB-only replay classifier F1 **0.2065** (day) and **0.1690** (event).
  3. **Attacker 2**: 0/220 NLTK-179 Porter stem overlaps, 0/220 raw BM25 hits, 0/220 raw TF-IDF hits, 0 question DB-code leaks, 11/11 clusters Top-5 discoverable purely via `dim_emp` author-name queries.
  4. **Attacker 3**: Always-Newest Oracle **0.0%** (0/120 Axiom-3 tasks), Always-Oldest Oracle **0.0%** (0/40 Positive-Recency controls), 0 `"Binding"` giveaways, 0 inline role parentheticals.
  5. **Attacker 4**: 0 prompt/meta leaks, 0 suffix fingerprints, Keyword Attacker Clarify F1 **0.000**, Zero-LLM Structural Gmail-`Re:` Clarify F1 **0.000**.

---

## 3. Hardened SDK & Cluster-Aware Statistical Protocol

- **`ReadOnlyDWH`**: `read_only=True`, `threads=1` deterministic aggregation, native DuckDB AST single-`SELECT`/`EXPLAIN` parser, quote-aware blocking of replacement scans, dynamic SQL (`QUERY`, `QUERY_TABLE`, `JSON_EXECUTE_SERIALIZED_SQL`), metadata/side-effect functions (`WHICH_SECRET`, `TRUNCATE_DUCKDB_LOGS`), and session mutators (`PREPARE`, `EXECUTE`, `DEALLOCATE`, `EXPLAIN ANALYZE`).
- **`RestrictedSearchTool`**: Top-5 BM25 cap over read-only SQLite FTS5, blocking case-insensitive wildcards (`*`, `%`, `ALL`), `sqlite_master`, and `docs_fts_*` shadow tables.
- **Metrics & Inference (`B=10,000`, `seed=42`)**: Wilson Score 95% CIs, Clopper–Pearson exact CIs, Task and Policy-Cluster Block Bootstrap 95% CIs (including cluster-bootstrap CIs for $\Delta_{\text{OOD}}$), Exact Two-Sided McNemar tests with Holm–Bonferroni correction, Policy-Cluster Paired Exact Sign tests, full-denominator `ex_sql_strict_1e4` ($\le \mathrm{EX}_{\mathrm{sql}}$ identically), and `sql_exec_rate` over $|\mathcal{T}_{\mathrm{sql}}|$.

---

## 4. Empirical Results (1,176 Real Zero-Contamination Gemini Evaluations)

All 6 reference architectures share unified, domain-agnostic prompts with zero OOD keywords, zero `EMP_020` pre-injection, and equalized `max_steps=8` for both `ReAct` and `Adaptive Context Graph` (final turn decoded with `FINAL_ACTION_SCHEMA`; 0 API errors and 0 empty-SQL violations across all 22 runs).

![Dev vs. Unseen OOD Generalization and 3-Tier Scaling](../assets/fig_main_dev_vs_ood_6way.png)

### 4.1 Primary Results: In-Distribution Dev-60 vs. Public OOD-60 (Gemini Flash)

| Architecture (Gemini Flash) | Dev Acc (95% Wilson CI) | OOD Acc (95% Wilson CI) | OOD Cluster CI | $\Delta_{\text{OOD}}$ (Task CI) | $\Delta_{\text{OOD}}$ Cluster CI | OOD Ax.2 | OOD Med Err % |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pure Schema NL2SQL | 0.0% [0.0, 6.0] | 1.7% [0.3, 8.9] | [0.0, 5.0] | -1.7 [-5.0, +0.0] | [-5.0, +0.0] | 0.0% | 70.4% |
| Static Dev Context Graph | 93.3% [84.1, 97.4] | 25.0% [15.8, 37.2] | [0.0, 50.0] | **+68.3** [+55.0, +80.0] | [+40.0, +91.7] | 0.0% | 9.0% |
| Naive BM25 RAG + SQL | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-11.7, +25.0] | [-33.3, +46.7] | 0.0% | 20.8% |
| Multi-Query Hybrid RAG | 56.7% [44.1, 68.4] | 50.0% [37.7, 62.3] | [25.0, 75.0] | +6.7 [-11.7, +25.0] | [-33.3, +46.7] | 0.0% | 20.7% |
| ReAct Multi-Hop Agent | 83.3% [72.0, 90.7] | 71.7% [59.2, 81.5] | [46.7, 93.3] | +11.7 [-3.3, +26.7] | [-18.3, +45.0] | 43.3% | 9.0% |
| **Adaptive Context Graph** | **100.0%** [94.0, 100.0] | **80.0%** [68.2, 88.2] | [58.3, 100.0] | +20.0 [+10.0, +30.0] | [+0.0, +41.7] | **60.0%** | 41.1% |

Key statistical tests on Flash OOD-60:
- **Adaptive vs. Static Dev Graph**: $+55.0\text{ pp}$, Holm $p < 10^{-6}$, cluster sign $p = 0.0078$ (8–0 clusters).
- **ReAct vs. Static Dev Graph**: $+46.7\text{ pp}$, Holm $p < 10^{-6}$, cluster sign $p = 0.031$ (6–0 clusters).
- **Adaptive vs. BM25 / Hybrid RAG**: $+30.0\text{ pp}$, Holm $p = 7.2 \times 10^{-5}$, cluster sign $p = 0.0625$ (5–0 clusters).
- **ReAct vs. BM25 / Hybrid RAG**: $+21.7\text{ pp}$, Holm $p = 0.0010$, cluster sign $p = 0.250$ (3–0 clusters).
- **Adaptive vs. Equalized ReAct**: $+8.3\text{ pp}$ ($+16.7\text{ pp}$ on Axiom-2, 5–0 discordant tasks) — suggestive but **not statistically significant at $\alpha=0.05$** (exact McNemar $p = 0.0625$, Holm $p = 0.125$, cluster sign $p = 0.250$).

### 4.2 Three-Tier Scaling Interaction (Matched Public OOD-24 & Flash-Lite OOD-60)

| Architecture | Flash-Lite OOD-24 (Wilson CI / Ax.2) | Flash OOD-24 (Wilson CI / Ax.2) | Pro OOD-24 (Wilson CI / Ax.2) |
|---|---:|---:|---:|
| Static Dev Context Graph | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% | 25.0% [12.0, 44.9] / 0.0% |
| Naive BM25 RAG + SQL | 25.0% [12.0, 44.9] / 0.0% | 50.0% [31.4, 68.6] / 0.0% | 50.0% [31.4, 68.6] / 0.0% |
| ReAct Multi-Hop Agent | 37.5% [21.2, 57.3] / 0.0% | 70.8% [50.8, 85.1] / 41.7% | **75.0%** [55.1, 88.0] / **50.0%** |
| **Adaptive Context Graph** | 45.8% [27.9, 64.9] / 0.0% | **79.2%** [59.5, 90.8] / **58.3%** | **75.0%** [55.1, 88.0] / **50.0%** |

- **Flash-Lite OOD-60**: **0.0%** Axiom-2 across all 6 architectures (Adaptive 45.0%, ReAct 40.0%, BM25/Hybrid/Static 26.7%, Pure 6.7%). Flash vs. Flash-Lite Adaptive OOD-60: $+35.0\text{ pp}$, Holm $p = 4.7 \times 10^{-5}$, cluster sign $p = 0.0078$. Removing inline roles exposes a stark `dim_emp` authority-resolution gap on Flash-Lite: single-turn BM25 RAG falls to **33.3%** on Axiom-3 and **40.0%** on Resolved-Conflict controls, whereas multi-turn `dim_emp` lookups recover **86.7%–93.3%** (Axiom-3) and **100.0%** (Resolved-Conflict).
- **Pro OOD-24**: Pro ReAct and Pro Adaptive tie at **75.0%** (Ax.2 **50.0%**; both beat Pro Static by $+50.0\text{ pp}$, Holm $p = 0.0029$, cluster sign $p = 0.0078$ / $0.0156$; vs. Pro BM25 $+25.0\text{ pp}$, raw $p = 0.031$, Holm $p = 0.125$).

![Per-Cluster Accuracy Across All 12 Unseen OOD Clusters](../assets/fig_ood_cluster_heatmap.png)

### 4.3 Error Taxonomy (Traced Directly from v4.1 Execution Logs)

1. **Cross-Departmental Organizational Blind Spots**: 100% (12/12) of Flash Adaptive's OOD-60 errors lie strictly inside Axiom-2 (`ood_c06` 0%, `ood_c03` 20%, `ood_c01` 40%), because agents audit obvious domain owners (e.g., Customer Success for support tickets) while overlooking cross-functional owners (`Owen Park`, Head of Security & Trust; `Maya Lin`, Head of Developer Relations).
2. **Dev-Prior Anchoring in Search Queries**: On `ood_c01` and `ood_c03`, Adaptive frequently carries Dev terminology (`"escrow hold"`, `"territory segment rebalancing"`) into Q2 BM25 queries, crowding out unseen notices from the Top-5 window.
3. **Unsolicited Schema Filtering & Cross-Document Semantic Drift**: On `ood_c06`, agents frequently add an unrequested `t.sts = 'CLOSED'` predicate (driving Flash Adaptive's 41.1% conditional Median Relative Error on its 12 mistakes). On `ood_0018` (`ood_c04`), Pro discovered *both* hidden OOD policies (Tokyo replay and Treasury JPY collar) and implemented both formulas accurately, yet failed by 60.4% due to pulling `dev_c05`'s 5-SKU telemetry catalog (`CMP`+`CLU`) instead of `mst_sku.cls_cd='CMP'`.

---

## 5. Limitations, Ethics, and Licensing

- **Limitations**: (1) Reference evaluations span three tiers of one vendor family (Gemini); cross-vendor runs (Claude, GPT, open-weights) via `e2s-bench run-agent` are an immediate priority. (2) 12 unseen OOD clusters yield strong cluster-level power for large architectural/tier gaps ($p < 0.02$), while subtle multi-turn differences ($+8.3\text{ pp}$) remain underpowered at $M=12$. (3) Reference runs use the deterministic 5,000-doc offline haystack; `--mode full` (50,000 docs) may further challenge recall. (4) Redwood Inference is a synthetic 15-table SaaS enterprise. (5) Both public splits are open for scientific auditability; future leaderboards should pair them with a physically separated private split.
- **Ethics**: 100% synthetic enterprise entities, employee names, and 53 chaos documents (zero real PII); zero private ground-truth keys anywhere.
- **Licensing**: MIT License ([`LICENSE`](../LICENSE)), preserving upstream MIT attribution for `onyx-dot-app/EnterpriseRAG-Bench` (`69916e31c68a`) in [`NOTICE`](../NOTICE).

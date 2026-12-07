# Enterprise2SQL-Bench v4.2 Metrics & Statistical Evaluation Protocol (`docs/METRICS.md`)

This document specifies the formal mathematical definitions, numerical tolerances, stratified diagnostic axes, efficiency measures, and cluster-aware statistical hypothesis tests implemented in [`src/enterprise2sql/metrics.py`](../src/enterprise2sql/metrics.py).

---

## 1. Core Accuracy Metrics

Let $`\mathcal{T} = \{\tau_1, \dots, \tau_N\}`$ denote an evaluation split partitioned into SQL execution tasks $`\mathcal{T}_{\text{sql}}`$ (expected action $`a^*_i = \texttt{sql}`$, gold scalar value $`y^*_i \in \mathbb{R}`$) and undecidable executive-conflict tasks $`\mathcal{T}_{\text{clarify}}`$ (expected action $`a^*_i = \texttt{clarify}`$). Every task $`\tau_i`$ belongs to an independent policy cluster $`c_i \in \mathcal{C}`$ (12 Dev clusters `dev_c01`–`dev_c12`, 12 disjoint Public OOD clusters `ood_c01`–`ood_c12`).

### 1.1 Numerical Match & SQL Execution Accuracy ($`\text{EX}_{\text{sql}}`$)
For any SQL task $`\tau_i \in \mathcal{T}_{\text{sql}}`$ with predicted action $`\hat{a}_i = \texttt{sql}`$ and executed scalar output $`\hat{y}_i \in \mathbb{R}`$ (rejecting `None`, booleans, `NaN`, and `Inf`), numerical correctness under relative tolerance $`\tau_{\text{rel}}`$ and absolute tolerance $`\tau_{\text{abs}}`$ is:

$$\mathbb{I}_{\text{match}}(\hat{y}_i, y^*_i; \tau_{\text{rel}}, \tau_{\text{abs}}) = \mathbb{I}\!\left[\,|\hat{y}_i - y^*_i| \le \max\!\left(\tau_{\text{abs}},\; \tau_{\text{rel}} \cdot |y^*_i|\right)\,\right]$$

- **Standard benchmark tolerance (`ex_sql`)**: $`\tau_{\text{rel}} = 5 \times 10^{-3}`$ ($`0.5\%`$), $`\tau_{\text{abs}} = 10^{-2}`$ (`STANDARD_REL_TOL = 5e-3`), matching the automated audit guarantee (100% of faithful naive SQL baselines and 100% of leave-one-rule-out ablations diverge by $`>0.5\%`$; medians $`56.43\%`$ and $`17.22\%`$).
- **Strict numerical tolerance (`ex_sql_strict_1e4`)**: $`\tau_{\text{rel}} = 10^{-4}`$ ($`0.01\%`$), $`\tau_{\text{abs}} = 10^{-2}`$ (`STRICT_REL_TOL = 1e-4`), computed over the **full SQL task denominator** $`|\mathcal{T}_{\text{sql}}|`$ (counting false clarifications, missing predictions, and SQL execution errors as `0`, guaranteeing $`\text{EX}_{\text{sql,strict}} \le \text{EX}_{\text{sql}}`$ identically).

SQL Execution Accuracy is:

$$\text{EX}_{\text{sql}} = \frac{1}{|\mathcal{T}_{\text{sql}}|} \sum_{i \in \mathcal{T}_{\text{sql}}} \mathbb{I}\!\left[\hat{a}_i = \texttt{sql} \;\land\; \mathbb{I}_{\text{match}}(\hat{y}_i, y^*_i)\right]$$

We also track `sql_exec_rate` over the **full SQL task set** $`\mathcal{T}_{\text{sql}}`$ (fraction of SQL tasks producing a valid finite scalar execution on `ReadOnlyDWH`; false clarifications, syntax/runtime errors, timeouts, and `NULL` results count as `0` in the denominator $`|\mathcal{T}_{\text{sql}}|`$).

### 1.2 Clarification Detection ($`\text{Clarify\_Precision}`$, $`\text{Clarify\_Recall}`$, $`\text{Clarify\_F1}`$)
Treating $`\texttt{clarify}`$ as the positive class:

$$TP = \sum_{i=1}^N \mathbb{I}[a^*_i = \texttt{clarify} \land \hat{a}_i = \texttt{clarify}], \quad FP = \sum_{i=1}^N \mathbb{I}[a^*_i \neq \texttt{clarify} \land \hat{a}_i = \texttt{clarify}], \quad FN = \sum_{i=1}^N \mathbb{I}[a^*_i = \texttt{clarify} \land \hat{a}_i \neq \texttt{clarify}]$$

$$\text{Clarify\_Precision} = \frac{TP}{TP + FP}, \qquad \text{Clarify\_Recall} = \frac{TP}{TP + FN}, \qquad \text{Clarify\_F1} = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$$

(Defined as $`0.0`$ when the denominator is $`0`$.)

**Precision Controls (Resolved Conflicts)**: Both splits include dedicated Resolved-Conflict control clusters (`dev_c09_resolved_mkt_attrib` and `ood_c10_resolved_codename_api`) where an apparent VP disagreement is later superseded by a C-suite executive ruling. Agents that trigger `clarify` on any apparent keyword conflict suffer false positives ($`FP > 0`$) and lower `Clarify_Precision`.

### 1.3 Overall Accuracy ($`\text{Overall\_Acc}`$)
$$\text{Overall\_Acc} = \frac{1}{N} \left(\sum_{i \in \mathcal{T}_{\text{sql}}} c_i + \sum_{i \in \mathcal{T}_{\text{clarify}}} \mathbb{I}[\hat{a}_i = \texttt{clarify}]\right)$$

where $`c_i \in \{0, 1\}`$ is the correctness indicator for SQL task $`i`$.

### 1.4 OOD Generalization Gap ($`\Delta_{\text{OOD}}`$)
When evaluating a system across both the in-distribution `dev` split (covered by the Dev-only static context graph $`\mathcal{G}_{\text{dev}}`$) and the policy-disjoint `test_ood_public` split (12 unseen policy clusters strictly excluded from $`\mathcal{G}_{\text{dev}}`$):

$$\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{OOD}}$$

Reported in percentage points ($`\text{pp} = 100 \cdot \Delta_{\text{OOD}}`$) with **both** a two-sample task-level non-parametric Bootstrap 95% CI (`ci_95_bootstrap`) and a Policy-Cluster Block Bootstrap 95% CI (`ci_95_cluster_bootstrap`, resampling the 12 Dev clusters and 12 OOD clusters independently with replacement; $`B=10{,}000`$, `seed=42`). A large positive $`\Delta_{\text{OOD}}`$ quantifies brittle memorization of known Dev policies versus genuine generalization to unseen organizational events.

---

## 2. Error Severity (Analytical Magnitude of Incorrect SQL)

Let $`\mathcal{E}_{\text{num}} = \{i \in \mathcal{T}_{\text{sql}} : c_i = 0 \land \hat{y}_i \in \mathbb{R}\}`$ be the set of incorrect SQL predictions that returned a finite scalar. For each $`i \in \mathcal{E}_{\text{num}}`$, the unsigned percentage relative error is:

$$e_i = \frac{|\hat{y}_i - y^*_i|}{\max(|y^*_i|, 10^{-9})} \times 100\%$$

We report:
- **Median Relative Error % (`median_rel_error_pct`)**: $`\operatorname{median}\{e_i : i \in \mathcal{E}_{\text{num}}\}`$ alongside `numeric_error_count` $`|\mathcal{E}_{\text{num}}|`$.
- **P90 Relative Error % (`p90_rel_error_pct`)**: 90th percentile of $`\{e_i : i \in \mathcal{E}_{\text{num}}\}`$ — tail-risk severity of silent misreporting.
- **Non-numeric error count (`incorrect_sql_non_numeric`)**: tracked explicitly (SQL syntax/runtime errors, timeouts, `NULL` outputs, or false clarifications) so crashes never artificially deflate numeric error distributions.

---

## 3. Stratified Diagnostics

### 3.1 By Organizational Context Chaos Axiom (Per-Task Direct Annotations)
Every task carries explicit `axioms` annotations in `data/dev_questions.jsonl` and `data/test_ood_questions.jsonl`:

| Key | Formal Name | Role |
|---|---|---|
| `axiom_1` | Axiom 1: Schema Non-Identifiability | All SQL tasks requiring non-schema business definitions |
| `axiom_2` | Axiom 2: Lexical Disjointness (Unknown-Unknowns) | Tasks where required hidden constraint docs have 0 FTS5-Porter non-stopword overlap with the question |
| `axiom_3` | Axiom 3: Temporal-Authority Non-Monotonicity | Tasks where the newest document is an unapproved/rejected proposal and an older executive ruling governs |
| `axiom_4` | Axiom 4: Organizational Undecidability | Tasks with irreconcilable peer-VP conflicts requiring `action="clarify"` |
| `resolved_conflict` | Resolved Executive Conflict (Precision Control) | Tasks where an executive tie-breaker supersedes a prior conflict (`action="sql"` required) |

### 3.2 By Independent Policy Cluster (`by_policy_cluster`)
All 24 policy clusters (12 Dev `dev_c01`–`dev_c12`, 12 Public OOD `ood_c01`–`ood_c12`) are tracked individually so intra-cluster correlation is transparent and no single cluster can silently dominate aggregate accuracy.

---

## 4. Agent Efficiency Diagnostics

Recorded per task from `Prediction.tool_calls`, `Prediction.token_usage`, and `Prediction.latency_sec`:
- `mean_search_calls`: Mean calls to `RestrictedSearchTool` (`tool == "search_docs"`).
- `mean_dwh_calls`: Mean read-only SQL queries via `ReadOnlyDWH` (`tool == "dwh_sql"`).
- `mean_tool_calls`: Mean total tool invocations.
- `mean_total_tokens` / `mean_prompt_tokens` / `mean_completion_tokens`: Mean API token counts (recorded whenever direct API token telemetry is returned; `None` / `—` when evaluated through token-opaque agent harnesses).
- `mean_latency_sec` & `p90_latency_sec`: Mean and 90th-percentile end-to-end wall-clock latency (seconds).

---

## 5. Statistical Rigor (Boundary-Safe & Cluster-Aware)

Because multiple tasks share an underlying policy cluster (violating strict i.i.d. task independence), **Enterprise2SQL-Bench v4.2** reports **both** task-level and cluster-level uncertainty estimates and significance tests:

1. **Wilson Score 95% CI (`ci_95_wilson`, canonical `ci_95`)** (Wilson, 1927): Non-degenerate even at $`0\%`$ and $`100\%`$ boundaries (avoiding the `[0.0, 0.0]` / `[100.0, 100.0]` collapse of naive percentile bootstrap at boundary proportions).
2. **Clopper-Pearson Exact Binomial 95% CI (`ci_95_clopper_pearson`)** (Clopper & Pearson, 1934): Conservative exact binomial interval computed via the Beta distribution.
3. **Task-Level Non-Parametric Bootstrap 95% CI (`ci_95_bootstrap`)**: $`B = 10{,}000`$, `seed = 42` (`numpy.random.default_rng(42)`).
4. **Policy-Cluster Block Bootstrap 95% CI (`ci_95_cluster_bootstrap`)**: Resamples entire independent policy clusters with replacement ($`B = 10{,}000`$, `seed = 42`), directly accounting for intra-cluster correlation across tasks governed by the same policy rule.
5. **Pairwise Exact Two-Sided McNemar Test + Holm-Bonferroni Correction**: For systems $`A`$ and $`B`$ evaluated on identical paired `task_id`s with discordant counts $`(n_{10}, n_{01})`$ and $`d = n_{10} + n_{01}`$:
   $$p_{\text{exact}} = \min\!\left(1,\; 2 \sum_{k=0}^{\min(n_{10}, n_{01})} \binom{d}{k} 0.5^{d}\right)$$
   Adjusted across all pairwise comparisons via the step-down **Holm-Bonferroni** procedure (Holm, 1979) (`p_value_holm`, `significant_holm_0_05`).
6. **Policy-Cluster Paired Exact Sign Test (`p_value_cluster_sign`)**: Compares cluster-level mean accuracy between systems $`A`$ and $`B`$ across the $`M`$ independent policy clusters (e.g., $`M=12`$ OOD clusters) using a two-sided exact binomial sign test over non-tied clusters — providing a strictly cluster-independent significance check.

---

## 6. Generating Markdown & LaTeX (`booktabs`) Reports via CLI

```bash
# Recompute full v4.2 multi-architecture & cross-tier reports + paper tables
python3 scripts/evaluate_v4_suite.py

# Evaluate and report any custom prediction JSONL
e2s-bench eval --predictions my_preds.jsonl --db artifacts/redwood_dwh.duckdb --split test_ood_public --subset --output /tmp/my_eval.json
e2s-bench report /tmp/my_eval.json --format markdown
e2s-bench report /tmp/my_eval.json --format latex --label tab:my_results --output /tmp/my_results.tex
```

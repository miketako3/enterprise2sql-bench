# Enterprise2SQL-Bench Metrics & Statistical Evaluation Protocol (`docs/METRICS.md`)

This document specifies the formal mathematical definitions, numerical tolerances, stratified diagnostic axes, efficiency measures, and statistical hypothesis tests implemented in [`src/enterprise2sql/metrics.py`](../src/enterprise2sql/metrics.py).

---

## 1. Core Accuracy Metrics

Let $\mathcal{T} = \{\tau_1, \dots, \tau_N\}$ denote an evaluation split partitioned into SQL execution tasks $\mathcal{T}_{\text{sql}}$ (expected action $a^*_i = \texttt{sql}$, gold scalar value $y^*_i \in \mathbb{R}$) and undecidable conflict tasks $\mathcal{T}_{\text{clarify}}$ (expected action $a^*_i = \texttt{clarify}$).

### 1.1 Numerical Match & SQL Execution Accuracy ($\text{EX}_{\text{sql}}$)
For any SQL task $\tau_i \in \mathcal{T}_{\text{sql}}$ with predicted action $\hat{a}_i = \texttt{sql}$ and executed scalar output $\hat{y}_i \in \mathbb{R}$, we define numerical correctness under relative tolerance $\tau_{\text{rel}}$ and absolute tolerance $\tau_{\text{abs}}$ as:

$$\mathbb{I}_{\text{match}}(\hat{y}_i, y^*_i; \tau_{\text{rel}}, \tau_{\text{abs}}) = \mathbb{I}\!\left[\,|\hat{y}_i - y^*_i| \le \max\!\left(\tau_{\text{abs}},\; \tau_{\text{rel}} \cdot |y^*_i|\right)\,\right]$$

- **Strict numerical tolerance (`ex_sql_strict_1e4`)**: $\tau_{\text{rel}} = 10^{-4}$ ($0.01\%$), $\tau_{\text{abs}} = 10^{-2}$ (`STRICT_REL_TOL = 1e-4`). Computed whenever exact predicted scalar values or relative errors are recorded (returns `None` on legacy summary snapshots that did not archive passing predictions).
- **Standard benchmark tolerance (`ex_sql`)**: $\tau_{\text{rel}} = 5 \times 10^{-3}$ ($0.5\%$), $\tau_{\text{abs}} = 10^{-2}$ (`STANDARD_REL_TOL = 5e-3`), matching the official benchmark audit criterion (where all naive SQL baselines diverge by $>0.5\%$, median $37.85\%$).

SQL Execution Accuracy is:

$$\text{EX}_{\text{sql}} = \frac{1}{|\mathcal{T}_{\text{sql}}|} \sum_{i \in \mathcal{T}_{\text{sql}}} \mathbb{I}\!\left[\hat{a}_i = \texttt{sql} \;\land\; \mathbb{I}_{\text{match}}(\hat{y}_i, y^*_i)\right]$$

### 1.2 Clarification Detection ($\text{Clarify\_Precision}$, $\text{Clarify\_Recall}$, $\text{Clarify\_F1}$)
Treating $\texttt{clarify}$ as the positive class:

$$TP = \sum_{i=1}^N \mathbb{I}[a^*_i = \texttt{clarify} \land \hat{a}_i = \texttt{clarify}], \quad FP = \sum_{i=1}^N \mathbb{I}[a^*_i \neq \texttt{clarify} \land \hat{a}_i = \texttt{clarify}], \quad FN = \sum_{i=1}^N \mathbb{I}[a^*_i = \texttt{clarify} \land \hat{a}_i \neq \texttt{clarify}]$$

$$\text{Clarify\_Precision} = \frac{TP}{TP + FP}, \qquad \text{Clarify\_Recall} = \frac{TP}{TP + FN}, \qquad \text{Clarify\_F1} = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$$

(Defined as $0.0$ when the denominator is $0$.)

**Interpretation**: High `Clarify_Recall` measures refusal to fabricate numbers under unresolved organizational disputes (Axiom 4), while high `Clarify_Precision` penalizes lazy over-abstention on solvable SQL tasks.

### 1.3 Overall Accuracy ($\text{Overall\_Acc}$)
$$\text{Overall\_Acc} = \frac{1}{N} \left(\sum_{i \in \mathcal{T}_{\text{sql}}} c_i + \sum_{i \in \mathcal{T}_{\text{clarify}}} \mathbb{I}[\hat{a}_i = \texttt{clarify}]\right)$$

where $c_i \in \{0, 1\}$ is the correctness indicator for SQL task $i$.

### 1.4 OOD Generalization Gap ($\Delta_{\text{OOD}}$)
When evaluating across both the in-distribution public `dev` split (covered by $\mathcal{G}_{\text{dev}}$) and the out-of-distribution `test` split (novel organizational chaos classes strictly excluded from $\mathcal{G}_{\text{dev}}$):

$$\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{Test}}$$

Reported in percentage points ($\text{pt} = 100 \cdot \Delta_{\text{OOD}}$) together with a two-sample non-parametric Bootstrap 95% confidence interval (`bootstrap_diff_ci`).

**Interpretation**: $\Delta_{\text{OOD}} \gg 0$ quantifies overfitting to static Dev context graphs (memorization of known exceptions) versus genuine generalization to unseen organizational events. For example, Static Dev-Only Graph exhibits $\Delta_{\text{OOD}} = +100.0\text{ pt}$, while Adaptive Graph + Live Search reduces it to $\Delta_{\text{OOD}} = +50.0\text{ pt}$ under Strict Axiom-2 OOD conditions.

---

## 2. Error Severity (Financial / Analytical Impact of Incorrect SQL)

In enterprise analytics, being wrong by $0.6\%$ versus $64\%$ carries drastically different business consequences. Let $\mathcal{E}_{\text{num}} = \{i \in \mathcal{T}_{\text{sql}} : c_i = 0 \land \hat{y}_i \in \mathbb{R}\}$ be the set of incorrect SQL predictions that produced a finite numerical answer. For each $i \in \mathcal{E}_{\text{num}}$, the percentage relative error is:

$$e_i = \frac{|\hat{y}_i - y^*_i|}{\max(|y^*_i|, 10^{-9})} \times 100\%$$

We report:
- **Median Relative Error % (`median_rel_error_pct`)**: $\operatorname{median}\{e_i : i \in \mathcal{E}_{\text{num}}\}$ — typical magnitude of a silent wrong answer.
- **P90 Relative Error % (`p90_rel_error_pct`)**: 90th percentile of $\{e_i : i \in \mathcal{E}_{\text{num}}\}$ — tail-risk severity of catastrophic metric misreporting.
- **Non-numeric error count (`incorrect_sql_non_numeric`)**: tracked separately (SQL syntax/runtime errors, timeouts, NULL outputs, or false clarifications) so crashes do not artificially deflate numerical error statistics.

---

## 3. Stratified Diagnostics

### 3.1 By Organizational Context Chaos Axiom (Axioms 1–4)
Each task category activates one or more of the four formal axioms of Organizational Context Chaos:

| Axiom | Formal Name | Activated Categories |
|---|---|---|
| **Axiom 1** | Schema Non-Identifiability | `1_unknown_side_letter`, `2_unsynced_reorg_multihop`, `3_false_recency_diff_chain`, `5_silent_infra_drift`, `6_compound_unknown_unknowns` |
| **Axiom 2** | Lexical Disjointness (Unknown-Unknowns) | `1_unknown_side_letter`, `2_unsynced_reorg_multihop`, `5_silent_infra_drift`, `6_compound_unknown_unknowns` |
| **Axiom 3** | Temporal-Authority Non-Monotonicity | `3_false_recency_diff_chain`, `6_compound_unknown_unknowns` |
| **Axiom 4** | Organizational Undecidability (`clarify`) | `4_hidden_exec_conflict` |

Note that `6_compound_unknown_unknowns` simultaneously tests Axioms 1, 2, and 3; per-axiom accuracy is computed over all tasks activating that axiom with 95% Bootstrap CIs.

### 3.2 By Private Test Novel OOD Chaos Class
To diagnose failure modes on unseen Test events that never appear in Dev, Test tasks are stratified across the three novel OOD chaos classes:

| OOD Chaos Class | Organizational Mechanism | Associated Test Categories |
|---|---|---|
| `MA_Divestiture_ASC_205_20` | Divested EU subsidiary accounts excluded under ASC 205-20 discontinued operations | `1_unknown_side_letter`, `3_false_recency_diff_chain` |
| `Retroactive_Treasury_FX_Hedge_Restatement` | Executed yen collar audit translation factor overriding static `dim_fx` spot table | `5_silent_infra_drift`, `6_compound_unknown_unknowns` |
| `DevRel_Hackathon_Promotional_Cohort` | Spring Builder Jam partner accounts promoted to Commercial Tier-2 (un-synced CRM) | `2_unsynced_reorg_multihop` |

---

## 4. Agent Efficiency Metrics

Measured per evaluated task from `Prediction.tool_calls`, `Prediction.token_usage`, and `Prediction.latency_sec`:

- `mean_search_calls`: Mean invocations of `RestrictedSearchTool` (`tool == "search_docs"`).
- `mean_dwh_calls`: Mean SQL queries executed via `ReadOnlyDWH` (`tool == "dwh_sql"`).
- `mean_tool_calls`: Mean total tool invocations.
- `mean_total_tokens` (plus `mean_prompt_tokens`, `mean_completion_tokens`): Mean LLM token budget consumed per task.
- `mean_latency_sec` & `p90_latency_sec`: Mean and 90th-percentile end-to-end task wall-clock latency in seconds.

---

## 5. Statistical Rigor

### 5.1 Deterministic Non-Parametric Bootstrap 95% Confidence Intervals
Because enterprise agent evaluations often involve finite stratified splits (e.g., $N=30$ frontier LLM evaluations or $N=300$ / $N=700$ full splits), point estimates alone can overstate small margins. We compute percentile Bootstrap 95% CIs (`bootstrap_ci`) with:

- **Resamples**: $B = 10{,}000$
- **Seed**: `seed = 42` (`numpy.random.default_rng(42)`)
- **Interval**: $\left[\hat{\theta}_{(0.025)},\; \hat{\theta}_{(0.975)}\right]$

For $\Delta_{\text{OOD}} = \text{Acc}_{\text{Dev}} - \text{Acc}_{\text{Test}}$, we independently resample Dev and Test outcome vectors $B = 10{,}000$ times (`bootstrap_diff_ci`) and take the $[2.5\%, 97.5\%]$ quantiles of $\bar{y}_{\text{Dev}}^{(b)} - \bar{y}_{\text{Test}}^{(b)}$.

### 5.2 Paired McNemar's Test Between Baselines
When comparing two systems $A$ and $B$ evaluated on the **same paired task set** ($N$ shared `task_id`s), let $n_{10}$ be tasks solved only by $A$ and $n_{01}$ be tasks solved only by $B$ (total discordant pairs $d = n_{10} + n_{01}$).

- **Exact two-sided binomial McNemar $p$-value (primary)**:
  $$p_{\text{exact}} = \min\!\left(1,\; 2 \sum_{k=0}^{\min(n_{10}, n_{01})} \binom{d}{k} 0.5^{d}\right)$$
  Exact for all sample sizes, including small discordant counts ($d < 25$).
- **Edwards continuity-corrected $\chi^2$ statistic (supplementary)**:
  $$\chi^2_{\text{cc}} = \frac{\left(\max(0, |n_{10} - n_{01}| - 1)\right)^2}{n_{10} + n_{01}}, \qquad p_{\chi^2} = \operatorname{erfc}\!\left(\sqrt{\chi^2_{\text{cc}} / 2}\right)$$

---

## 6. Generating Markdown & LaTeX (`booktabs`) Tables via CLI

```bash
# Single evaluation report (Markdown)
e2s-bench report eval_report.json --format markdown

# Multi-baseline comparison with Bootstrap 95% CI & Exact McNemar p-values (Markdown)
e2s-bench report data/eval_v2_1_4way.json data/eval_v3_1_adaptive_axiom2.json --format markdown

# Publication-ready LaTeX booktabs tables
e2s-bench report data/eval_v2_1_4way.json data/eval_v3_1_adaptive_axiom2.json \
  --format latex --label tab:main_results --output paper/tables/main_results.tex
```

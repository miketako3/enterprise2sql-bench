# Multi-Round Adversarial Peer Review & Redesign Audit Log (`docs/REVIEW_REPORT.md`)

This document maintains a completely transparent engineering and peer-review history for **Enterprise2SQL-Bench**, recording every Critical, Major, and Minor flaw identified across **5 rounds of independent adversarial review** and the exact architectural, mathematical, and empirical remediations verified in code and CI.

---

## Summary of Review Rounds

| Round | Scope / Spec | Independent Reviewers | Outcome |
|---|---|---|---|
| **Round 1** | Legacy v3.1 (`release/v0.1.0` initial) | 4 personas (Red-Teamer, Academic, SDK/Repro, Security) | Surfaced sandbox, stopword, BibTeX, and documentation gaps; partially patched in `efeb5e1`. |
| **Round 2** | Legacy v3.1 (`efeb5e1`) — Critical TMLR / Formal Methods / AEC Audit | 3 independent critical reviewers (TMLR Claims & Stats, Formal Methods & Construct Validity, Artifact Evaluation Chair) | **UNANIMOUS REJECT / AEC FAIL** — exposed fundamental scientific, construct-validity, statistical, and reproducibility flaws. Triggered full **v4.0 Redesign** (re-issued cleanly as `v0.0.1`). |
| **Round 3** | **Spec v4.0 Redesign** | 3 fresh independent critical reviewers (Claims/Stats, Formal Methods/Red-Team, AEC Chair) | **MAJOR REVISION** — exposed Fixed-Effects DiD multiplier recovery, `tbl_fin_adj_log` `[10,90]` leak, `dim_emp` ID ordering, GPU cluster leak, `max_steps` asymmetry (`6` vs `8`), and missing Positive-Recency controls. Remediated in **Spec v4.1**. |
| **Round 4** | **Spec v4.1** | 3 fresh independent critical reviewers (Claims/Stats, Formal Methods/Red-Team, AEC Chair) | **MAJOR REVISION** — exposed DuckDB replacement-scan/`write_log`/`NaN` sandbox edge cases, `MM/DD` date-query expansion bypassing Axiom 2 (`80/220`), unbalanced Axiom-3 lexical authority cues (`100%` zero-DB classifier), and `{n_docs, \|Δt\|}` structural classifier on Axiom 4 (`0.9032` F1). Remediated in **Spec v4.2**. |
| **Round 5** | **Spec v4.2 (`8e28b1a` → `v0.0.1`)** | 3 fresh independent critical reviewers (Claims/Stats, Formal Methods/Red-Team, AEC Chair) | **Claims & Stats: `ACCEPT`** (0 Critical, 0 Major; 22/22 live bit-exact re-eval, 183/183 tests & 23/23 citations verified); **AEC Chair: `ACCEPT` (`Functional: PASS`, `Reproducible: PASS`)** (0 Critical, 0 Major; byte-exact rebuild, standalone wheel + `E2S_DATA_DIR`, `--mode full`, 70/70 `SHA256SUMS`); **Formal Methods / Red-Team: `MAJOR REVISION`** (0 Critical, 0 live sandbox escapes, 0 OOD leakage into `context_graph.json`; 4 data/corpus-level second-order attacks + 2 minor sandbox hardening items). All non-data-breaking SDK/sandbox/CLI/guardrail fixes were ported directly into `v0.0.1`; the 4 data-level hardening fixes are already implemented and CI-verified on branch `wip/v4.3-hardening` for a future data release. |

---

## Round 2 Critical Findings & Fundamental v4.0 Remediations

Every Critical and Major flaw from Round 2 was remediated from first principles rather than patched superficially:

### 1. Construct Validity & Mathematical Anti-Shortcut Engineering (Formal Methods Reviewer)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Mechanical Verification |
|---|---|---|---|
| **FM-C1** | **DB Statistical Multiplier Leak**: Uniform event generation allowed `AVG`/`MEDIAN`/`MAX` ratios on `tbl_chg_ev_v2` to recover hidden channel fees and FX multipliers without reading any documents. | Rebuilt `builder.py` with heavy-tailed Log-Normal event amounts + monthly macro seasonality; derived exact FX collar factor (`0.0068 / 1.080 = 0.006296296`) cleanly from formula. | **Red-Team Attacker 1a** tests `(pair, stat)` estimators. |
| **FM-C2** | **Account-ID Periodicity, Inactive Flags & Blanket `seq_tag=2` Deduplication**: `dim_acct` periodicity leaked chaos cohorts; several `acct_type_flg`/`wf_state` values were unpopulated; all `seq_tag=2` rows were overwrite duplicates. | Uniformly shuffled all 160 `dim_acct` IDs; populated all `acct_type_flg` `{0,1,2,9}` and `wf_state` `{10,20,30,90}`; injected non-incident additive `seq_tag=2` rows alongside incident replays. | **Red-Team Attacker 1b** verifies periodicity precision $`\le 35\%`$, full flag activity, and additive `seq_tag=2` rows. |
| **FM-C3** | **Custom Domain-Word Stopword Stripping in Axiom 2**: Stripping domain words (`report`, `calculate`, `per`, `across`) overstated lexical disjointness. | Replaced with exact official 179-word NLTK English stopwords stemmed via SQLite FTS5 `porter unicode61`. Verified **0/220 overlaps**, **0/220 Top-5 BM25 hits**, **0/220 Top-5 TF-IDF hits**, plus multi-hop discoverability. | **Red-Team Attacker 2** runs in `e2s-bench redteam` and `pytest`. |
| **FM-C4** | **Axiom-3 Timestamp Tie / No True Inversion & Axiom-4 Keyword Abstention**: Axiom-3 lacked strict timestamp inversion; Axiom-4 lacked resolved-conflict precision controls and used `(ref #k)` template suffixes. | Enforced strict timestamp inversion (`t_poison > t_gold`) with **0.0%** recency-oracle accuracy across 120 Axiom-3 tasks; added **Resolved-Conflict Controls** (`dev_c09`, `ood_c10`) in both splits; eliminated all `(ref #k)` suffixes and enforced 400/400 unique `gold_sql` + 100% leave-one-rule-out ablation ($`>0.5\%`$). | **Red-Team Attackers 3 & 4** + `tests/test_redteam_axioms.py`. |

### 2. Experimental Rigor, Statistical Validity & Literature Accuracy (TMLR Claims Reviewer)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Verification |
|---|---|---|---|
| **CL-C1** | **Unverifiable Legacy $`N=30`$ Results & Missing Reference Agent Code**: Legacy v2.1/v3.1 numbers relied on unarchived external runs, opaque prompts, and $`n=12`$ Test tasks spanning only 3 OOD classes with degenerate bootstrap CIs. | Deleted all legacy v1–v3 evaluation JSONs & hardcoded plots. Built **6 open-source zero-oracle LLM agents** (`src/enterprise2sql/agents.py`, domain-agnostic `prompts.py`) and executed **1,176 real zero-contamination Gemini evaluations** across 3 tiers (`Flash-Lite`, `Flash`, `Pro`) and all 24 independent policy clusters (`dev` + `test_ood_public`), archiving every prediction JSONL & report in `data/eval_v4/`. | `scripts/evaluate_v4_suite.py`, `data/eval_v4/EVALUATION_REPORT.md`. |
| **CL-C2** | **Non-i.i.d. Intra-Cluster Correlation & Multiple Comparisons**: Task-level bootstrap ignored clustering; unadjusted pairwise McNemar tests inflated Type-I error. | Added **Wilson Score 95% CI**, **Clopper–Pearson Exact CI**, **Policy-Cluster Block Bootstrap 95% CI** ($`B=10{,}000`$, seed=42), **Holm–Bonferroni** step-down correction, and **Policy-Cluster Paired Exact Sign Tests** to `src/enterprise2sql/metrics.py`. | `tests/test_metrics.py`, `paper/tables/*.tex`. |
| **CL-M1** | **Stale / Inaccurate Related Work & Opaque Token Reporting**: Missing conversational/ambiguity SQL (CoSQL, AmbiQT, AMBROSIA, PRACTIQ, BIRD-Interact) and knowledge-conflict (ConflictQA, FreshQA, ClashEval) literature; mischaracterized AvalancheBench. | Updated `paper/references.bib` (23 verified full-author entries), `paper/main.tex`, `docs/PAPER.md`, and `docs/PAPER.ja.md` with accurate comparisons and explicit limitations. | `python3 paper/check_latex.py` (23/23 citations verified). |

### 3. Artifact Evaluation, Security Sandboxing & Portability (AEC Chair)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Verification |
|---|---|---|---|
| **AE-C1** | **`ReadOnlyDWH` SQL Sandbox Bypass & macOS `/private/tmp` Regression**: Regex-only guards could be bypassed via DuckDB replacement scans (`read_csv`, `E'...'`, comma joins, multi-statement); `/private/tmp` triggered false-positive private-file errors. | Hardened `src/enterprise2sql/env.py` with quote-aware lexer + prefix blocklist (`READ_*`, `PARQUET_*`, `DUCKDB_*`, `PRAGMA_*`) + native `duckdb.extract_statements()` single-`SELECT`/`EXPLAIN` AST enforcement; fixed symlink prefix resolution. | `tests/test_sdk.py` (tested inside `/private/tmp` clean copy). |
| **AE-C2** | **Outside-Repo Wheel Portability, Unpinned Parquet Digest, Incomplete `SHA256SUMS` & Hardcoded Plots**: Wheel install failed outside repo; parquet lacked SHA-256 verification; `SHA256SUMS` ignored untracked files; plots had hardcoded numbers and visual overlaps. | Added `E2S_DATA_DIR` wheel support; pinned `ERB_PARQUET_SHA256`; enforced strict untracked/deleted completeness in `scripts/verify_checksums.py` (covering `data/eval_v4/` too); replaced plot scripts with 100% dynamic `paper/generate_figures.py`; fixed `Dockerfile` (`fonts-noto-cjk`, `--no-build-isolation`), `requirements-lock.txt`, and `paper/Makefile`. | `make audit`, `pytest -v`, clean `/tmp` wheel smoke test. |

---

## Round 3 Findings (v4.0) & Spec v4.1 Remediations

Three fresh independent critical reviewers audited v4.0 and surfaced second-order statistical, schema, and experimental fairness exploits, all resolved in **Spec v4.1**:

1. **Fixed-Effects Difference-in-Differences (DiD) Multiplier Recovery (Axiom 1)**: Controlling for `acct_cd` + `cal_dt` fixed effects recovered hidden FX/channel multipliers. **Fix**: Applied multiplicative Log-Normal variance ($`\sigma=0.22`$) plus zero-mean per-pair macro drift in `builder.py`; added **Fixed-Effects DiD OLS check** to Red-Team Attacker 1a (`min_error = 6.69% > 1.0%`).
2. **`tbl_fin_adj_log` Sample-Row Shortcut & `dim_emp` / GPU ID Leaks (Axiom 1)**: `tbl_fin_adj_log` had rows restricted to `{10, 90}` (allowing Pure NL2SQL to guess the `wf_state` filter from schema samples); `dim_emp` executive IDs were monotonically ordered; GPU cluster labels leaked domain names; `seq_tag=2` non-incident ratio was low. **Fix**: Populated `tbl_fin_adj_log` across all `{10, 20, 30, 90}` states (driving Pure NL2SQL to **0.0%** Dev / **0.0%** OOD); uniformly shuffled `dim_emp` employee IDs and opaque GPU cluster IDs (`C01..C05`); raised non-incident additive `seq_tag=2` count to 970+ rows.
3. **Experimental Step-Budget Asymmetry & Authority Controls (Axioms 3 & 4)**: Equalized multi-turn budget (`max_steps=8`) across both `ReActMultiHopAgent` and `AdaptiveContextGraphAgent`; removed inline role parentheticals from all Axiom-3 chaos docs so agents must query `dim_emp`; added **Positive-Recency Controls** (`dev_c10`, `ood_c11`) alongside False-Recency tasks so a naive "always pick oldest" heuristic fails (`40%`–`50%`).

---

## Round 4 Findings (v4.1) & Spec v4.2 Remediations

Three fresh independent critical reviewers audited v4.1 and surfaced four deeper exploits plus metric/sandbox refinements, all resolved in **Spec v4.2** and empirically re-evaluated across all **22 runs (1,176 real zero-contamination Gemini evaluations, 0 API errors)**:

1. **DuckDB Sandbox Replacement-Scan & Timeout Edge Cases**: Hardened `env.py` against `FROM tbl, '/etc/hosts'` comma-join replacement scans at arbitrary parenthesis depth, blocked `WRITE_LOG` and file-reading table functions, disabled external access at the DuckDB connection level (`enable_external_access=false`, `allow_unsigned_extensions=false`), and rejected `NaN`/`inf` timeouts.
2. **Axiom-2 `MM/DD` Date-Query Expansion (`80/220` Leak)**: Searching for calendar dates mentioned in questions surfaced hidden incident memos. **Fix**: Injected **1,500 Redwood 2025 operational schedule/shift logs** (in both `--mode quick` and `--mode full`) containing dense calendar timestamps, driving the Date-Query Expansion attacker to **0/220 (0.0%)** Top-5 hits.
3. **Axiom-3 Unbalanced Lexical Authority Cues (`100%` Zero-DB Classifier)**: Title/body cue words (`Policy`, `Approved`, `Draft`, `WIP`) correlated with executive vs. junior authors. **Fix**: Strictly balanced neutral lexical cues **3/6 vs. 3/6** across executive and junior document pairs, reducing the zero-DB lexical authority classifier to **56.25%** ($`\le 65\%`$) and causing single-shot BM25/Hybrid RAG on `ood_c08` to collapse to **0/5 (Flash)** and **0/2 (Pro)** without `dim_emp` SQL joins.
4. **Axiom-4 `{n_docs, |Δt|}` Structural Abstention Classifier (`0.9032` F1)**: Undecidable peer-conflict pairs had distinct document counts and tighter timestamp gaps than resolved controls. **Fix**: Matched document cardinality and inter-document timestamp intervals across Axiom-4 and Resolved-Conflict controls, lowering the structural classifier to **0.5270 F1** ($`\le 0.70`$) while maintaining 100% VP recall.
5. **Exact Full-Precision Holm–Bonferroni & `--mode full` Mixing**: Computed Holm step-down adjustments on unrounded exact p-values before formatting; verified `--mode full` mixes the 1,500 operational schedule logs with 48,445 `EnterpriseRAG-Bench` docs (exact 50,000-doc corpus with NULL-`doc_id` fallback).

---

## Round 5 Independent Verification of Spec v4.2 (`8e28b1a` → Release `v0.0.1`)

Three fresh independent read-only reviewers evaluated the frozen Spec v4.2 suite (`8e28b1a`):

### Verdicts Summary
- **Claims, Statistics & Experimental Fairness Reviewer**: **`ACCEPT`** (0 Critical, 0 Major). Independently verified 22/22 prediction suites bit-for-bit against DuckDB, 183/183 exact McNemar / Holm–Bonferroni / cluster sign p-values via `math.comb`, 156/156 cluster heatmap cells, and 23/23 BibTeX citations.
- **Artifact Evaluation Committee (AEC) Chair**: **`ACCEPT` (`AEC Functional: PASS`, `AEC Reproducible: PASS`)** (0 Critical, 0 Major). Independently verified byte-exact deterministic rebuild, standalone wheel install + `E2S_DATA_DIR` outside the repo, `--mode full` 50,000-doc ERB + NULL `doc_id` handling, verbatim README Quickstart execution, 70/70 bit-exact `SHA256SUMS`, and all pytest suites.
- **Formal Methods / Security Red-Team Reviewer**: **`MAJOR REVISION`** (0 Critical, **0 live sandbox escapes**, **0 OOD leakage into `context_graph.json`**), identifying 4 deeper second-order data/corpus exploits on v4.2 plus 2 minor sandbox/validation polish items.

### Round 5 Fixes Included Directly in Release `v0.0.1` (Zero Impact on Frozen v4.2 Data/Evals)
Every non-data-breaking fix surfaced across all three Round 5 reviewers was ported directly into `v0.0.1`:
1. **Standalone SQL Validator & Input Hardening (`src/enterprise2sql/env.py`, `scripts/eval_tool_bridge.py`)**: Closed a dot-qualified identifier edge case (`b.where, '/etc/hosts'`) in standalone `validate_readonly_sql`, rejected `bool`/`inf`/`nan` on `max_rows` and `top_k`, and capped `eval_tool_bridge.py --max-rows` to `[1, 100]`.
2. **REST Structured-Output Forwarding (`src/enterprise2sql/agents.py`)**: Forwarded `json_schema` into Gemini `generationConfig.responseSchema` and OpenAI-compatible `response_format.json_schema`.
3. **Suite Completeness & Runner-Error Guardrail (`scripts/eval_suite_status.py`, `scripts/evaluate_v4_suite.py`, `src/enterprise2sql/evaluator.py`, `src/enterprise2sql/metrics.py`)**: Added an automated pre-flight completeness gate (`assert_suite_complete`) and explicit `runner_error` tagging so interrupted/quota-limited evaluation runs can never be silently scored as model failures.
4. **Statistical Formatting & CLI/Doc Polish (`src/enterprise2sql/metrics.py`, `src/enterprise2sql/cli.py`, `CITATION.cff`, papers & READMEs)**: Formatted sub-$`10^{-6}`$ exact/Holm p-values cleanly as `<1e-6`, unified OOD cluster bootstrap seed (`seed`), added `e2s-bench --version`, aligned `Owen Park`'s title (`Security & Trust Lead`) with `dim_emp`, corrected README Quickstart line count (`15`), updated stale `v4.0` docstrings to `v4.2`, and added `CITATION.cff`.

### Known Data-Level Red-Team Findings & Staged `v4.3` Roadmap (`wip/v4.3-hardening`)
In full scientific transparency, we document the four second-order data/corpus-level attacks identified by the Round 5 Formal Methods Red-Teamer on Spec v4.2:

| # | Round 5 Data-Level Exploit Found on v4.2 | Observed Score on v4.2 | Remediation Status |
|---|---|---|---|
| **R5-1** | **Ax.1 Unsupervised FE `seq_tag=2` Replay Window Scan**: Scanning `(cal_dt, chnl_id)` cells for anomalous `seq_tag=2` spikes identified incident replay dates without reading docs. | F1 = `0.9778` | Fixed & CI-verified on local branch `wip/v4.3-hardening` (rebalanced additive `seq_tag=2` baseline across all dates/channels). |
| **R5-2** | **Ax.2 Offline 5k Currency-Term Dilution**: In the 5k offline corpus, querying currency tokens (`EUR`, `USD`) surfaced hidden FX policy memos due to sparse currency mentions in distractors. | `100/220` Top-5 hits (5k offline) | Fixed & CI-verified on `wip/v4.3-hardening` (added multi-currency operational distractors). |
| **R5-3** | **Ax.3 Zero-DB Structural/Lexical Authority Classifier**: Document length, punctuation, and sentence-structure features separated executive vs. junior memos without querying `dim_emp`. | Up to `100%` (structural ML) | Fixed & CI-verified on `wip/v4.3-hardening` (length- and style-matched executive/junior doc templates). |
| **R5-4** | **Ax.4 Title-Overlap `t2` Structural & Question-Template Classifiers**: Higher title token overlap on second documents (`t2`) and subtle question phrasings separated Axiom-4 from Resolved Controls. | F1 = `0.8602` / `0.9357` | Fixed & CI-verified on `wip/v4.3-hardening` (matched title overlap and unified question phrasings). |

Because remediating **R5-1..R5-4** modifies DWH row counts (`23,043 → 22,984`) and OOD tasks/documents, it requires a full fresh 22-run (1,176-task) multi-tier LLM re-evaluation. Release **`v0.0.1`** therefore ships the **100% empirically complete, 0-error Spec v4.2 suite** (Claims `ACCEPT`, AEC `Functional PASS` & `Reproducible PASS`), while preserving all four v4.3 exploit fixes on `wip/v4.3-hardening` for the next major dataset version once fresh multi-tier evaluation runs complete.

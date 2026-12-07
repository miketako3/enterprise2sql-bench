# Multi-Round Adversarial Peer Review & Redesign Audit Log (`docs/REVIEW_REPORT.md`)

This document maintains a completely transparent engineering and peer-review history for **Enterprise2SQL-Bench**, recording every Critical/Major flaw identified across independent adversarial reviews and the exact architectural, mathematical, and empirical remediations verified in code and CI.

---

## Summary of Review Rounds

| Round | Scope / Commit | Independent Reviewers | Outcome |
|---|---|---|---|
| **Round 1** | Legacy v3.1 (`release/v0.1.0` initial) | 4 personas (Red-Teamer, Academic, SDK/Repro, Security) | Surfaced sandbox, stopword, BibTeX, and documentation gaps; partially patched in `efeb5e1`. |
| **Round 2** | Legacy v3.1 (`efeb5e1`) — Critical TMLR / Formal Methods / AEC Audit | 3 independent critical reviewers (TMLR Claims & Stats, Formal Methods & Construct Validity, Artifact Evaluation Chair) | **UNANIMOUS REJECT / AEC FAIL** — exposed fundamental scientific, construct-validity, statistical, and reproducibility flaws. Triggered full **v4.0 Redesign** (re-issued cleanly as `v0.0.1`). |
| **Round 3** | **v4.0 Redesign (`redesign/v0.0.1`)** | 3 fresh independent critical reviewers (Claims/Stats, Formal Methods/Red-Team, AEC Chair) | _Pending execution in Milestone 6._ |

---

## Round 2 Critical Findings & Fundamental v4.0 Remediations

Every Critical and Major flaw from Round 2 was remediated from first principles rather than patched superficially:

### 1. Construct Validity & Mathematical Anti-Shortcut Engineering (Formal Methods Reviewer)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Mechanical Verification |
|---|---|---|---|
| **FM-C1** | **DB Statistical Multiplier Leak**: Uniform event generation allowed `AVG`/`MEDIAN`/`MAX` ratios on `tbl_chg_ev_v2` to recover hidden channel fees and FX multipliers without reading any documents. | Rebuilt `builder.py` with heavy-tailed Log-Normal event amounts + monthly macro seasonality; derived exact FX collar factor (`0.0068 / 1.080 = 0.006296296`) cleanly from formula. | **Red-Team Attacker 1a** tests 36 `(pair, stat)` estimators; **0/36 breaches**, min error **1.38%**. |
| **FM-C2** | **Account-ID Periodicity, Inactive Flags & Blanket `seq_tag=2` Deduplication**: `dim_acct` periodicity leaked chaos cohorts; several `acct_type_flg`/`wf_state` values were unpopulated; all `seq_tag=2` rows were overwrite duplicates. | Uniformly shuffled all 160 `dim_acct` IDs; populated all `acct_type_flg` `{0,1,2,9}` and `wf_state` `{10,20,30,90}`; injected **970 non-incident additive `seq_tag=2` rows** alongside incident replays. | **Red-Team Attacker 1b** verifies periodicity precision **20.0%** ($\le 35\%$), full flag activity, and 970 additive `seq_tag=2` rows. |
| **FM-C3** | **Custom Domain-Word Stopword Stripping in Axiom 2**: Stripping domain words (`report`, `calculate`, `per`, `across`) overstated lexical disjointness. | Replaced with exact official 179-word NLTK English stopwords stemmed via SQLite FTS5 `porter unicode61`. Verified **0/220 overlaps**, **0/220 Top-5 BM25 hits**, **0/220 Top-5 TF-IDF hits**, plus multi-hop discoverability. | **Red-Team Attacker 2** runs in `e2s-bench redteam` and `pytest`. |
| **FM-C4** | **Axiom-3 Timestamp Tie / No True Inversion & Axiom-4 Keyword Abstention**: Axiom-3 lacked strict timestamp inversion; Axiom-4 lacked resolved-conflict precision controls and used `(ref #k)` template suffixes. | Enforced strict timestamp inversion (`t_poison > t_gold`) with **0.0%** recency-oracle accuracy across 120 Axiom-3 tasks; added **Resolved-Conflict Controls** (`dev_c09`, `ood_c10`) in both splits; eliminated all `(ref #k)` suffixes and enforced 400/400 unique `gold_sql` + 100% leave-one-rule-out ablation ($>0.5\%$, median 16.25%). | **Red-Team Attackers 3 & 4** + `tests/test_redteam_axioms.py`. |

### 2. Experimental Rigor, Statistical Validity & Literature Accuracy (TMLR Claims Reviewer)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Verification |
|---|---|---|---|
| **CL-C1** | **Unverifiable Legacy $N=30$ Results & Missing Reference Agent Code**: Legacy v2.1/v3.1 numbers relied on unarchived external runs, opaque prompts, and $n=12$ Test tasks spanning only 3 OOD classes with degenerate `[0,0]`/`[100,100]` bootstrap CIs. | Deleted all legacy v1–v3 evaluation JSONs & hardcoded plots. Built **6 open-source zero-oracle LLM agents** (`src/enterprise2sql/agents.py`, domain-agnostic `prompts.py`) and executed **1,176 real zero-contamination Gemini evaluations** across 3 tiers (`Flash-Lite`, `Flash`, `Pro`) and all 24 independent policy clusters (`dev` + `test_ood_public`), archiving every prediction JSONL & report in `data/eval_v4/`. | `scripts/evaluate_v4_suite.py`, `data/eval_v4/EVALUATION_REPORT.md`. |
| **CL-C2** | **Non-i.i.d. Intra-Cluster Correlation & Multiple Comparisons**: Task-level bootstrap ignored clustering; unadjusted pairwise McNemar tests inflated Type-I error. | Added **Wilson Score 95% CI**, **Clopper–Pearson Exact CI**, **Policy-Cluster Block Bootstrap 95% CI** ($B=10{,}000$, seed=42), **Holm–Bonferroni** step-down correction, and **Policy-Cluster Paired Exact Sign Tests** to `src/enterprise2sql/metrics.py`. | `tests/test_metrics.py`, `paper/tables/*.tex`. |
| **CL-M1** | **Stale / Inaccurate Related Work & Opaque Token Reporting**: Missing conversational/ambiguity SQL (CoSQL, AmbiQT, AMBROSIA, PRACTIQ, BIRD-Interact) and knowledge-conflict (ConflictQA, FreshQA, ClashEval) literature; mischaracterized AvalancheBench. | Updated `paper/references.bib` (23 verified full-author entries), `paper/main.tex`, `docs/PAPER.md`, and `docs/PAPER.ja.md` with accurate comparisons and explicit limitations (including honest single-vendor Gemini family scope and subagent token-telemetry note). | `python3 paper/check_latex.py` (23/23 citations verified). |

### 3. Artifact Evaluation, Security Sandboxing & Portability (AEC Chair)
| # | Round 2 Critical / Major Finding | Root-Cause v4.0 Remediation | Verification |
|---|---|---|---|
| **AE-C1** | **`ReadOnlyDWH` SQL Sandbox Bypass & macOS `/private/tmp` Regression**: Regex-only guards could be bypassed via DuckDB replacement scans (`read_csv`, `E'...'`, comma joins, multi-statement); `/private/tmp` triggered false-positive private-file errors. | Hardened `src/enterprise2sql/env.py` with quote-aware lexer + prefix blocklist (`READ_*`, `PARQUET_*`, `DUCKDB_*`, `PRAGMA_*`) + native `duckdb.extract_statements()` single-`SELECT`/`EXPLAIN` AST enforcement; fixed symlink prefix resolution. | `tests/test_sdk.py` (tested inside `/private/tmp` clean copy). |
| **AE-C2** | **Outside-Repo Wheel Portability, Unpinned Parquet Digest, Incomplete `SHA256SUMS` & Hardcoded Plots**: Wheel install failed outside repo; parquet lacked SHA-256 verification; `SHA256SUMS` ignored untracked files; plots had hardcoded numbers and visual overlaps. | Added `E2S_DATA_DIR` wheel support; pinned `ERB_PARQUET_SHA256`; enforced strict untracked/deleted completeness in `scripts/verify_checksums.py` (covering `data/eval_v4/` too); deleted hardcoded plot scripts; replaced with 100% dynamic `paper/generate_figures.py` visually verified for zero collisions; fixed `Dockerfile` (`fonts-noto-cjk`, `--no-build-isolation`), `requirements-lock.txt`, and `paper/Makefile` (`-jobname`). | `make audit`, `pytest -v`, clean `/tmp` wheel smoke test. |

---

## Round 3 Independent Verification
_To be appended immediately following Milestone 6 Round 3 independent audit by 3 fresh read-only reviewers._

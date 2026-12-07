# Reproducibility Guide (`REPRODUCIBILITY.md`)

This document describes how to deterministically reproduce the **Enterprise2SQL-Bench v4.2** environment, 15-table opaque legacy DuckDB DWH (23,043 rows), 5,000-document offline corporate haystack (and optional 50,000-document pinned `EnterpriseRAG-Bench` overlay), automated 5-attacker Red-Team suite, Integrity Audits, statistical evaluation tables, and deterministic figures from a clean machine or container.

---

## 1. Pinned External Data & Deterministic Seeds

| Component | Exact Pin / Value | Notes |
|---|---|---|
| Package Release | `enterprise2sql-bench==0.0.1` | Benchmark Spec **v4.2** (Public Policy-Disjoint OOD Edition) |
| Upstream Corpus (`--full` mode) | `onyx-dot-app/EnterpriseRAG-Bench` (MIT) | Hugging Face Dataset (`data/documents/test.parquet`, schema `doc_id, source_type, title, content`) |
| Pinned Commit SHA | `69916e31c68aa5963c00248fd7f0bc12d04fd235` | Immutable HF resolve URL |
| Pinned Parquet SHA-256 | `6b0747bf160af9427b12101537d53056ac592ada9831c1a98ae01fa50a8d2a9f` | Verified before ingestion in `builder.py` |
| Default Offline Corpus (`--quick` mode) | 5,000 documents (`55` chaos + `4,945` synthetic corporate haystack) | Deterministic, ~2s build, passes all 5 upgraded Red-Team attackers |
| Primary CLI / Reproduce Seed | `--seed 42` | Canonical default across CLI, DWH builder, task generator, and Bootstrap CIs |
| Canonical DWH Materialization Seed | `20251201` (mapped automatically from `--seed 42`) | Guarantees 400/400 exact (`<= 1e-2`) match across `dev` (200 SQL + 40 Clarify = 240) and `test_ood_public` (200 SQL + 40 Clarify = 240); `threads=1` deterministic aggregation |
| FTS5 Sampling Determinism | `ORDER BY md5(COALESCE(CAST(doc_id AS VARCHAR), '') \|\| '_42')` | Invariant to CPU core / DuckDB thread count |
| Statistical CIs & Resampling | `n_resamples=10000`, `seed=42` | Wilson Score, Clopper-Pearson, Task & Policy-Cluster Block Bootstrap (`numpy.random.default_rng(42)`) |
| Python Lockfile | [`requirements-lock.txt`](./requirements-lock.txt) | Pinned Python 3.11+ dependencies (including build deps for offline `--no-build-isolation`) |
| Artifact Digests | [`SHA256SUMS`](./SHA256SUMS) | Complete manifest checked by `scripts/verify_checksums.py` (rejects modified, missing, or untracked files) |

---

## 2. One-Command Reproduction

### Option A: Fast Offline Reproduction (`make reproduce-quick`, ~3 seconds)
Rebuilds the exact 15-table DuckDB DWH (`artifacts/redwood_dwh.duckdb`, 23,043 rows) and the deterministic 5,000-document SQLite FTS5 haystack (`artifacts/corpus_v2_fts.sqlite`), runs the full Integrity Audit (including live execution of all 400 SQL tasks across `dev` and `test_ood_public` confirming 400/400 unique `gold_sql`, 100% exact gold match, 100% faithful naive divergence $>0.5\%$, and 100% leave-one-rule-out ablation $>0.5\%$), runs all 5 automated Red-Team attackers, and writes `artifacts/reproduce_manifest.json`:

```bash
pip install -r requirements-lock.txt
pip install --no-deps --no-build-isolation -e .
make reproduce-quick
```

### Option B: Full 50,000-Document Corpus Reproduction (`make reproduce`)
Downloads the pinned `onyx-dot-app/EnterpriseRAG-Bench@69916e31c68aa5963c00248fd7f0bc12d04fd235` parquet (~1.4 GB, SHA-256 verified and cached in `.cache/enterprise2sql/`), overlays all 55 chaos documents onto 1,500 Redwood operational schedule logs + 48,445 real enterprise documents (`50,000` total FTS5 documents), runs all Integrity Audits and Red-Team checks, and writes `artifacts/reproduce_manifest.json`:

```bash
make reproduce
# Equivalent direct CLI commands:
e2s-bench build --full --seed 42 --revision 69916e31c68aa5963c00248fd7f0bc12d04fd235
python3 scripts/reproduce.py --mode full --seed 42
```

If you already have `test.parquet` cached locally, pass `--erb-parquet /path/to/test.parquet` to skip downloading.

---

## 3. Wheel-Install Portability (`E2S_DATA_DIR`)

The package runs cleanly outside the repository checkout (for example, from an installed wheel inside a clean temporary directory):

```bash
pip wheel --no-deps --no-build-isolation -w /tmp/dist .
pip install /tmp/dist/enterprise2sql_bench-*.whl
export E2S_DATA_DIR=/path/to/enterprise2sql-bench/data
cd /tmp && e2s-bench audit && e2s-bench build --quick --seed 42 --work-dir /tmp/e2s_artifacts
```

---

## 4. Checksum, Integrity, Red-Team & Zero-Leakage Verification

Verify tracked public artifacts against [`SHA256SUMS`](./SHA256SUMS), execute the benchmark Integrity Audit and 5-attacker Red-Team suite, verify LaTeX syntax & double-blind anonymity, and run the complete test suite:

```bash
python3 scripts/verify_checksums.py
make audit
e2s-bench redteam --work-dir artifacts --seed 42
python3 paper/check_latex.py
pytest -v
```

Zero-leakage filesystem guardrail (must produce empty output):

```bash
find . -maxdepth 4 \( -iname "*private*" -o -iname "*ground_truth*" \)
```

---

## 5. Reproducible Container Execution (Docker / Python 3.11)

Build and verify the self-contained `python:3.11-slim` image defined in [`Dockerfile`](./Dockerfile) (includes `fonts-noto-cjk` for clean Unicode rendering and pinned offline build tools):

```bash
make docker-build
make docker-test
docker run --rm enterprise2sql-bench:0.0.1 python3 scripts/reproduce.py --mode quick --seed 42
```

---

## 6. Reproducing Reference LLM Evaluations, Tables & Figures

All reference predictions evaluated for the paper are archived verbatim under `data/eval_v4/preds/*.jsonl`.

### Recompute All Metrics, CIs, Significance Tests & Paper Tables/Figures (Zero API Cost)
```bash
python3 scripts/evaluate_v4_suite.py
python3 paper/generate_figures.py
```

### Run Live Reference Agents Against Any Gemini or OpenAI-Compatible Endpoint
```bash
export GEMINI_API_KEY="your-key"
e2s-bench run-agent \
  --arch adaptive_graph \
  --split test_ood_public \
  --provider gemini \
  --model gemini-2.5-flash \
  --limit 60 \
  --predictions-out /tmp/my_adaptive_ood60.jsonl

e2s-bench eval \
  --predictions /tmp/my_adaptive_ood60.jsonl \
  --db artifacts/redwood_dwh.duckdb \
  --split test_ood_public \
  --subset \
  --output /tmp/my_report.json
e2s-bench report /tmp/my_report.json --format markdown
```

---

## 7. Public vs. Future Held-Out Evaluation Splits

This public release contains two completely open, reproducible, policy-disjoint splits:
- **`dev`** (`data/dev_questions.jsonl`, 240 tasks across 12 policy clusters `dev_c01`–`dev_c12`): covered by the Dev-only static context graph (`data/context_graph.json`).
- **`test_ood_public`** (`data/test_ood_questions.jsonl`, 240 tasks across 12 strictly unseen OOD policy clusters `ood_c01`–`ood_c12`): zero policy overlap with `dev` and zero leakage into `data/context_graph.json`.

Any future blind leaderboard (`test_private`) split is kept physically isolated outside this public repository, `SHA256SUMS`, Docker images, and Hugging Face releases.

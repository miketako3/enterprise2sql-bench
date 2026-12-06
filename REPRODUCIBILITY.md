# Reproducibility Guide (`REPRODUCIBILITY.md`)

This document describes how to deterministically reproduce the **Enterprise2SQL-Bench** environment, 15-table opaque legacy DuckDB DWH, 50,040-document FTS5 corporate corpus, Audits 1–7, statistical evaluation tables, and figures from a clean machine or container.

---

## 1. Pinned External Data & Deterministic Seeds

| Component | Exact Pin / Value | Notes |
|---|---|---|
| Upstream Corpus | `onyx-dot-app/EnterpriseRAG-Bench` (MIT) | Hugging Face Dataset |
| Pinned Commit SHA | `69916e31c68aa5963c00248fd7f0bc12d04fd235` | Immutable resolve URL (`data/documents/test.parquet`) |
| Primary CLI / Reproduce Seed | `--seed 42` | Canonical default across CLI, Bootstrap CI, and builder |
| Canonical DWH Materialization Seed | `20250930` (mapped automatically from `--seed 42`) | Guarantees 600/600 exact (`<= 1e-6`) match to `data/dev_questions.jsonl` (14,686 rows; synthetic `dim_emp` 10 executives + 157 members; realistic names across all 136 `dim_acct` rows) |
| FTS5 Sampling Determinism | `ORDER BY md5(CAST(doc_id AS VARCHAR) \|\| '_42')` | Invariant to CPU core / DuckDB thread count |
| Bootstrap Statistical CI | `n_resamples=10000`, `seed=42` | `numpy.random.default_rng(42)` |
| Python Lockfile | [`requirements-lock.txt`](./requirements-lock.txt) | Pinned Python 3.11–compatible transitive dependencies |
| Artifact Digests | [`SHA256SUMS`](./SHA256SUMS) | Covers all tracked `data/`, `assets/`, `LICENSE`, `NOTICE` |

---

## 2. One-Command Reproduction

### Option A: Fast Offline Reproduction (`make reproduce-quick`, ~2 seconds)
Rebuilds the exact 15-table DuckDB DWH (`artifacts/redwood_dwh.duckdb`), builds the local FTS5 index from `data/chaos_docs.jsonl`, executes **live Audits 1–7** (including executing all 600 Dev SQL queries against the rebuilt DWH to confirm 600/600 exact `gold_answer` match and 600/600 $>0.5\%$ naive divergence), and regenerates the figures into `artifacts/assets/`:

```bash
pip install -r requirements-lock.txt
pip install --no-deps -e .
make reproduce-quick
```

### Option B: Full 50,040-Document Corpus Reproduction (`make reproduce`)
Downloads the pinned `onyx-dot-app/EnterpriseRAG-Bench@69916e31c68aa5963c00248fd7f0bc12d04fd235` parquet (~1.4 GB, cached in `.cache/enterprise2sql/`), rebuilds the 15-table DuckDB DWH and exact 50,040-document SQLite FTS5 corpus (`artifacts/corpus_v2_fts.sqlite`), runs live Audits 1–7, regenerates figures, and writes `artifacts/reproduce_manifest.json`:

```bash
make reproduce
# Equivalent direct CLI commands:
e2s-bench build --full --seed 42 --revision 69916e31c68aa5963c00248fd7f0bc12d04fd235
python3 scripts/reproduce.py --mode full --seed 42
```

If you already have `test.parquet` downloaded locally, pass `--erb-parquet /path/to/test.parquet` to skip downloading.

---

## 3. Checksum, Integrity & Zero-Leakage Verification

Verify tracked public artifacts against [`SHA256SUMS`](./SHA256SUMS), run the benchmark integrity audit, and confirm zero private files:

```bash
python3 scripts/verify_checksums.py
make audit
pytest -v
```

Expected outputs:
- `Checksum verification: PASS (15 files checked)`
- `Enterprise2SQL-Bench Integrity Audit: PASS`
- `Zero-leakage filesystem check: PASS` (empty `find` output for `*private*` / `*ground_truth*`)
- `pytest -v`: all integrity, SDK, metrics, and reproducibility tests pass.

---

## 4. Reproducible Container Execution (Docker / Python 3.11)

Build and run the self-contained `python:3.11-slim` image defined in [`Dockerfile`](./Dockerfile):

```bash
make docker-build
make docker-test
# Run fast offline reproduction inside the container:
docker run --rm enterprise2sql-bench:0.1.0 python3 scripts/reproduce.py --mode quick --seed 42
```

---

## 5. Reproducing Statistical Tables (Markdown & LaTeX `booktabs`)

Reproduce the 95% Bootstrap CIs (`n=10000, seed=42`), $\Delta_{\text{OOD}}$, error severity (Median / P90 Relative Error), Axiom 1–4 / Test OOD 3-class diagnostics, and pairwise Exact McNemar $p$-values from the bundled evaluation artifacts:

```bash
# Controlled v2.1 same-corpus 4-architecture table (Markdown & LaTeX)
e2s-bench report data/eval_v2_1_4way.json --format markdown
e2s-bench report data/eval_v2_1_4way.json --format latex

# v3.1 Strict Axiom-2 OOD evaluation table (Markdown & LaTeX)
e2s-bench report data/eval_v3_1_adaptive_axiom2.json --format markdown
e2s-bench report data/eval_v3_1_adaptive_axiom2.json --format latex
```

---

## 6. Note on Private Test Ground Truth

To preserve zero-leakage blind evaluation integrity, Private Test ground truth (`test_ground_truth_PRIVATE.jsonl`, 300 tasks) is intentionally excluded from this public repository, `SHA256SUMS`, Docker images, and Hugging Face datasets. Use `e2s-bench validate-submission <predictions.jsonl>` to validate blind test submissions prior to official scoring.

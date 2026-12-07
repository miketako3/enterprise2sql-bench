# Contributing to Enterprise2SQL-Bench

Thank you for contributing to **Enterprise2SQL-Bench**!

## Development Setup

```bash
git clone https://github.com/miketako3/enterprise2sql-bench.git
cd enterprise2sql-bench
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make reproduce-quick
make audit
pytest -v
```

## Submitting a Model / Agent to the Leaderboard

Enterprise2SQL-Bench maintains two Leaderboard tracks on [miketako3.github.io/enterprise2sql-bench](https://miketako3.github.io/enterprise2sql-bench/):

### 1. Public OOD Track (`public_ood60` / `public_ood24` / `public_dev60`)

1. Run your zero-oracle agent strictly inside `BenchmarkEnv` (read-only DuckDB + restricted Top-5 FTS5 search, zero access to ground-truth files):
   ```bash
   e2s-bench run-agent \
     --arch adaptive_graph \
     --split test_ood_public \
     --provider openai \
     --model your-model-id \
     --limit 60 \
     --predictions-out preds_my_agent_ood60.jsonl \
     --report-out report_my_agent_ood60.json
   ```
   Or evaluate a custom `BaseAgent` subclass via `Evaluator.run_agent(...)` and `Evaluator.evaluate(..., subset_only=True)`.
2. Create a JSON entry under `leaderboard/submissions/<org>_<system>.json` conforming to [`leaderboard/schema.json`](./leaderboard/schema.json).
3. Validate and rebuild the leaderboard artifacts locally:
   ```bash
   python3 scripts/build_leaderboard.py --validate-only
   python3 scripts/build_leaderboard.py
   pytest -v
   ```
4. Open a Pull Request (or open a **Leaderboard Submission** GitHub Issue attaching your report & prediction JSONL). Automated CI verifies schema validity, CI consistency, and zero-leakage rules before merging and redeploying GitHub Pages.

### 2. Held-Out Private Track (`heldout_ood`)

To prevent web contamination and corpus inspection, the held-out evaluation split (distinct warehouse seed, unseen policy clusters, unseen chaos documents, and private ground-truth keys) lives in a **physically isolated private repository** (`miketako3/enterprise2sql-bench-private`).

- Open a **Leaderboard Submission** GitHub Issue selecting `Held-Out Private Track`, linking your open-source `BaseAgent` adapter (or containerized runner) and model identifier.
- Maintainers execute your agent inside the isolated held-out sandbox and publish the verified aggregate metrics (never raw keys or prompts) to the Leaderboard.

## Repository Rules & Quality Gates

- **Zero-Leakage Iron Rule**: Never commit files containing `*private*`, `*ground_truth*`, `.env`, or API keys to this public repository. `make audit` enforces this automatically.
- **Deterministic Artifacts**: Any change affecting tracked data, reports, tables, or figures must update `SHA256SUMS` via `python3 scripts/verify_checksums.py --generate`.
- **Verification**: All PRs must pass `make audit`, `python3 scripts/build_leaderboard.py --validate-only`, and `pytest -v`.

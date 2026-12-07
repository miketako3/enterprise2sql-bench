# Leaderboard Community Submissions

Add a JSON file named `<org>_<system>_<track>.json` in this directory conforming to [`../schema.json`](../schema.json), then run:

```bash
python3 scripts/build_leaderboard.py --validate-only
python3 scripts/build_leaderboard.py
```

The 22 canonical Enterprise2SQL-Bench v4.2 reference runs are loaded automatically from `data/eval_v4/` (so they never drift from the archived evaluation reports). Any JSON file added here is validated by CI and merged into `site/data/leaderboard.json` and `LEADERBOARD.md`.

For the **Held-Out Private Track (`heldout_ood`)**, submissions are scored inside the physically isolated repository `miketako3/enterprise2sql-bench-private`, which emits a signed JSON file ready to drop into this folder.

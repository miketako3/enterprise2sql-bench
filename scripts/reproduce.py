#!/usr/bin/env python3
"""One-command reproducible build, live Audits 1-7 + 5 Red-Team attacker verification, and figure regeneration.

Usage:
    python3 scripts/reproduce.py --mode full --seed 42
    python3 scripts/reproduce.py --mode quick --seed 42
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"

from enterprise2sql.builder import (  # noqa: E402
    DEFAULT_SEED,
    ERB_HF_REVISION,
    TARGET_FULL_FTS_DOCS,
    TARGET_OFFLINE_FTS_DOCS,
    build_benchmark,
    generate_shuffled_accounts,
    sha256_file,
)
from enterprise2sql.corpus_gen import generate_chaos_corpus_and_graph  # noqa: E402
from enterprise2sql.evaluator import load_jsonl, run_integrity_audit  # noqa: E402
from enterprise2sql.redteam import run_all_redteam_attacks  # noqa: E402


def verify_live_audits(
    db_path: Path,
    fts_path: Path,
    fts_total_docs: int,
    full_mode: bool,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Execute live Audits 1-7 AND all 5 automated Red-Team attackers against rebuilt DWH & FTS5 index."""
    dev_rows = load_jsonl(DATA_DIR / "dev_questions.jsonl")
    ood_rows = load_jsonl(DATA_DIR / "test_ood_questions.jsonl")
    all_rows = dev_rows + ood_rows
    chaos_rows = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    stored_audit = json.loads((DATA_DIR / "audit_report.json").read_text(encoding="utf-8"))

    # Audits 1 & 2: Live SQL execution + exact gold_answer match + >0.5% faithful naive divergence on ALL 400 SQL tasks
    con = duckdb.connect(str(db_path), read_only=True)
    sql_tasks = [r for r in all_rows if r.get("task_type") == "sql"]
    exec_ok = 0
    gold_exact = 0
    divergent = 0
    try:
        for task in sql_tasks:
            g_val = float(con.execute(task["gold_sql"]).fetchone()[0])
            n_val = float(con.execute(task["naive_sql"]).fetchone()[0])
            exec_ok += 1
            if abs(g_val - float(task["gold_answer"])) <= 1e-2:
                gold_exact += 1
            if abs(n_val - g_val) > max(0.01, abs(g_val) * 0.005):
                divergent += 1
    finally:
        con.close()

    # Audit 3: Live Dev vs OOD policy doc disjointness
    _docs, _cg, meta = generate_chaos_corpus_and_graph(seed=seed)
    policy_overlap = sorted(set(meta["dev_policy_doc_ids"]) & set(meta["ood_policy_doc_ids"]))

    # Live 5-Attacker Red-Team suite
    _accts, cohorts = generate_shuffled_accounts(seed=seed)
    chaos_acct_codes = {
        a["acct_cd"]
        for k in ("dev_escrow", "dev_rebal_mid_to_ent", "ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants")
        for a in cohorts[k]
    }
    redteam = run_all_redteam_attacks(
        db_path=db_path,
        fts_path=fts_path,
        chaos_docs=chaos_rows,
        tasks=all_rows,
        chaos_acct_codes=chaos_acct_codes,
    )

    repo_audit = run_integrity_audit(root_dir=REPO_ROOT, data_dir=DATA_DIR)
    fts_ok = (fts_total_docs == TARGET_FULL_FTS_DOCS) if full_mode else (fts_total_docs == TARGET_OFFLINE_FTS_DOCS)

    checks = {
        "audit_1_live_sql_exec_100pct": exec_ok == len(sql_tasks) == 400,
        "audit_1_live_gold_exact_match": gold_exact == len(sql_tasks) == 400,
        "audit_2_live_faithful_naive_divergence_100pct": divergent == len(sql_tasks) == 400,
        "audit_3_live_dev_vs_ood_policy_overlap_zero": len(policy_overlap) == 0,
        "audit_4_clean_prose_and_anon_ids": repo_audit["checks"]["chaos_docs_clean_prose"]["passed"],
        "audit_5_repo_integrity_and_zero_leak": repo_audit["passed"],
        "audit_7_and_redteam_5_attackers_passed": redteam["passed"],
        "fts_doc_count_matches_mode": fts_ok,
        "audit_report_json_consistent": (
            stored_audit.get("version") == "4.1_redteam_verified"
            and stored_audit.get("all_audits_passed") is True
            and stored_audit.get("chaos_docs_count") == len(chaos_rows)
        ),
    }

    return {
        "passed": all(checks.values()),
        "sql_tasks_total": len(sql_tasks),
        "sql_exec_ok": exec_ok,
        "gold_exact_match": gold_exact,
        "naive_divergent": divergent,
        "policy_doc_overlap": policy_overlap,
        "redteam": redteam,
        "checks": checks,
    }


def regenerate_figures(output_dir: Path, cache_root: Path) -> list[str]:
    """Regenerate dynamic publication figures from live evaluation JSONs into `output_dir`."""
    gen_script = REPO_ROOT / "paper/generate_figures.py"
    if not gen_script.exists():
        return []
    output_dir.mkdir(parents=True, exist_ok=True)
    mpl_dir = cache_root / ".mplcache"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("MPLCONFIGDIR", str(mpl_dir))
    env["MPLBACKEND"] = "Agg"
    subprocess.check_call([sys.executable, str(gen_script), "--output-dir", str(output_dir)], env=env)
    return [gen_script.name]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproduce Enterprise2SQL-Bench v4.0 artifacts deterministically.")
    parser.add_argument("--mode", choices=["quick", "full"], default="full", help="quick=offline DWH+chaos docs; full=pinned HF 50,000-doc corpus")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic RNG seed (default: 42)")
    parser.add_argument("--revision", default=ERB_HF_REVISION, help="Pinned EnterpriseRAG-Bench HF commit SHA")
    parser.add_argument("--work-dir", default=str(REPO_ROOT / "artifacts"), help="Output directory for rebuilt DB/FTS/manifest")
    parser.add_argument("--cache-dir", default=str(REPO_ROOT / ".cache/enterprise2sql"), help="Cache directory for HF parquet")
    parser.add_argument("--erb-parquet", default=None, help="Optional local path to EnterpriseRAG-Bench test.parquet")
    parser.add_argument("--inplace-assets", action="store_true", help="Write regenerated PNG charts directly to repo assets/")
    parser.add_argument("--skip-figures", action="store_true", help="Skip regenerating matplotlib figures")
    args = parser.parse_args(argv)

    work_dir = Path(args.work_dir)
    full_mode = args.mode == "full" or args.erb_parquet is not None
    effective_mode = "full" if full_mode else "quick"

    print(f"=== Enterprise2SQL-Bench v4.0 Reproduce (mode={effective_mode}, seed={args.seed}, rev={args.revision[:12]}) ===")
    build_info = build_benchmark(
        work_dir=work_dir,
        chaos_docs_path=DATA_DIR / "chaos_docs.jsonl",
        full=full_mode,
        erb_parquet=Path(args.erb_parquet) if args.erb_parquet else None,
        seed=args.seed,
        revision=args.revision,
        cache_dir=Path(args.cache_dir),
    )

    audit_summary = verify_live_audits(
        db_path=Path(build_info["db_path"]),
        fts_path=Path(build_info["fts_path"]),
        fts_total_docs=int(build_info["fts_total_docs"]),
        full_mode=full_mode,
        seed=args.seed,
    )
    print(
        f"Live Audits + 5 Red-Team Attackers: {'PASS' if audit_summary['passed'] else 'FAIL'} "
        f"(SQL exact gold match: {audit_summary['gold_exact_match']}/{audit_summary['sql_tasks_total']}, "
        f"faithful naive divergent: {audit_summary['naive_divergent']}/{audit_summary['sql_tasks_total']})"
    )
    if not audit_summary["passed"]:
        print(json.dumps(audit_summary, indent=2), file=sys.stderr)
        return 1

    figures_run: list[str] = []
    assets_out = (REPO_ROOT / "assets") if args.inplace_assets else (work_dir / "assets")
    if not args.skip_figures:
        figures_run = regenerate_figures(assets_out, cache_root=work_dir)

    manifest = {
        "build": build_info,
        "audits": audit_summary,
        "figures_dir": str(assets_out) if figures_run else None,
        "figures_scripts": figures_run,
        "artifact_sha256": {
            "redwood_dwh.duckdb": sha256_file(Path(build_info["db_path"])),
            "corpus_v2_fts.sqlite": sha256_file(Path(build_info["fts_path"])),
        },
    }
    manifest_path = work_dir / "reproduce_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote reproduction manifest -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

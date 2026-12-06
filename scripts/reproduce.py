#!/usr/bin/env python3
"""One-command reproducible build, live Audits 1-7 verification, and figure regeneration.

Usage:
    python3 scripts/reproduce.py --mode full --seed 42
    python3 scripts/reproduce.py --mode quick --seed 42
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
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
    build_benchmark,
    sha256_file,
)
from enterprise2sql.evaluator import load_jsonl, run_integrity_audit  # noqa: E402

_STOPWORDS: frozenset[str] = frozenset(
    {
        "what", "is", "our", "in", "for", "all", "the", "and", "of", "to", "on", "by",
        "under", "with", "from", "as", "at", "an", "be", "are", "were", "was", "will",
        "not", "no", "how", "many", "did", "during", "report", "calculate", "give",
        "me", "across", "after", "per", "if",
    }
)

# Anonymized doc_id -> (OOD class label, target blind-test question index slice)
_OOD_AUDIT_TARGETS: tuple[tuple[str, str, tuple[slice, ...]], ...] = (
    ("doc_87bf839dbbb5", "MA_Divestiture_ASC_205_20", (slice(0, 50), slice(100, 150))),
    ("doc_6bc898f669d4", "Retroactive_Treasury_FX_Hedge_Restatement", (slice(200, 300),)),
    ("doc_2b2ff6906d2f", "DevRel_Hackathon_Promotional_Cohort", (slice(50, 100),)),
)


def _fts5_porter_content_tokens(text: str) -> set[str]:
    """Extract stopword-filtered content tokens using SQLite FTS5 `porter unicode61`."""
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE VIRTUAL TABLE t USING fts5(body, tokenize='porter unicode61')")
        con.execute("CREATE VIRTUAL TABLE tv USING fts5vocab(t, row)")
        con.execute("INSERT INTO t VALUES (?)", (text,))
        return {
            r[0]
            for r in con.execute("SELECT term FROM tv").fetchall()
            if len(r[0]) > 1 and r[0] not in _STOPWORDS
        }
    finally:
        con.close()


def verify_live_audits(db_path: Path, fts_total_docs: int, full_mode: bool) -> dict[str, Any]:
    """Execute live Audits 1-7 against rebuilt DWH, public corpus, and audit_report.json."""
    dev_rows = load_jsonl(DATA_DIR / "dev_questions.jsonl")
    test_rows = load_jsonl(DATA_DIR / "test_questions_blind.jsonl")
    chaos_rows = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    stored_audit = json.loads((DATA_DIR / "audit_report.json").read_text(encoding="utf-8"))

    # Audits 1 & 2: Live SQL execution + exact gold_answer match + >0.5% naive divergence on all Dev SQL tasks
    con = duckdb.connect(str(db_path), read_only=True)
    sql_tasks = [r for r in dev_rows if r.get("task_type") == "sql"]
    exec_ok = 0
    gold_exact = 0
    divergent = 0
    try:
        for task in sql_tasks:
            g_val = float(con.execute(task["gold_sql"]).fetchone()[0])
            n_val = float(con.execute(task["naive_sql"]).fetchone()[0])
            exec_ok += 1
            if abs(g_val - float(task["gold_answer"])) <= 1e-6:
                gold_exact += 1
            if abs(n_val - g_val) > max(0.01, abs(g_val) * 0.005):
                divergent += 1
    finally:
        con.close()

    # Audit 7: Live FTS5 Porter-stemmed non-stopword lexical disjointness against target blind test questions
    chaos_by_id = {d["doc_id"]: d for d in chaos_rows}
    axiom2_violations: dict[str, list[str]] = {}
    for did, cls_name, slices in _OOD_AUDIT_TARGETS:
        doc = chaos_by_id.get(did)
        if doc is None:
            axiom2_violations[cls_name] = ["MISSING_DOC"]
            continue
        doc_tokens = _fts5_porter_content_tokens(f"{doc['title']} {doc['content']}")
        overlap: set[str] = set()
        for sl in slices:
            for q in test_rows[sl]:
                overlap |= doc_tokens & _fts5_porter_content_tokens(q["question_en"])
        if overlap:
            axiom2_violations[cls_name] = sorted(overlap)

    repo_audit = run_integrity_audit(root_dir=REPO_ROOT, data_dir=DATA_DIR)
    fts_ok = (fts_total_docs == TARGET_FULL_FTS_DOCS) if full_mode else (fts_total_docs == len(chaos_rows))

    checks = {
        "audit_1_live_dev_sql_exec_100pct": exec_ok == len(sql_tasks),
        "audit_1_live_dev_gold_exact_match": gold_exact == len(sql_tasks),
        "audit_2_live_dev_naive_divergence_100pct": divergent == len(sql_tasks),
        "audit_4_clean_prose_and_anon_ids": repo_audit["checks"]["chaos_docs_clean_prose"]["passed"],
        "audit_5_repo_integrity_and_zero_leak": repo_audit["passed"],
        "audit_7_live_fts5_porter_axiom2_disjointness": len(axiom2_violations) == 0,
        "fts_doc_count_matches_mode": fts_ok,
        "audit_report_json_consistent": (
            stored_audit.get("audit_1_sql_exec_100pct") is True
            and stored_audit.get("audit_7_strict_axiom2_lexical_disjointness") is True
            and stored_audit.get("chaos_docs_count") == len(chaos_rows)
            and len(stored_audit.get("audit_6_ood_novel_test_chaos_classes", [])) == 3
        ),
    }

    return {
        "passed": all(checks.values()),
        "dev_sql_tasks": len(sql_tasks),
        "dev_sql_exec_ok": exec_ok,
        "dev_gold_exact_match": gold_exact,
        "dev_naive_divergent": divergent,
        "axiom2_violations": axiom2_violations,
        "checks": checks,
    }


def regenerate_figures(output_dir: Path) -> list[str]:
    """Regenerate benchmark figures headlessly into `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    mpl_dir = output_dir.parent / ".mplcache"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("MPLCONFIGDIR", str(mpl_dir))
    env["MPLBACKEND"] = "Agg"

    plot_scripts = (
        REPO_ROOT / "scripts/plot_v3_1_final.py",
        REPO_ROOT / "scripts/plot_v2_1_4way.py",
        REPO_ROOT / "scripts/plot_v2_3way.py",
    )
    generated: list[str] = []
    for script in plot_scripts:
        subprocess.check_call([sys.executable, str(script), "--output-dir", str(output_dir)], env=env)
        generated.append(script.name)
    return generated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproduce Enterprise2SQL-Bench artifacts deterministically.")
    parser.add_argument("--mode", choices=["quick", "full"], default="full", help="quick=offline DWH+chaos docs; full=pinned HF 50,040-doc corpus")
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

    print(f"=== Enterprise2SQL-Bench Reproduce (mode={effective_mode}, seed={args.seed}, rev={args.revision[:12]}) ===")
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
        fts_total_docs=int(build_info["fts_total_docs"]),
        full_mode=full_mode,
    )
    print(
        f"Live Audits 1-7: {'PASS' if audit_summary['passed'] else 'FAIL'} "
        f"(Dev SQL exact gold match: {audit_summary['dev_gold_exact_match']}/{audit_summary['dev_sql_tasks']}, "
        f"naive divergent: {audit_summary['dev_naive_divergent']}/{audit_summary['dev_sql_tasks']})"
    )
    if not audit_summary["passed"]:
        print(json.dumps(audit_summary, indent=2), file=sys.stderr)
        return 1

    figures_run: list[str] = []
    assets_out = (REPO_ROOT / "assets") if args.inplace_assets else (work_dir / "assets")
    if not args.skip_figures:
        figures_run = regenerate_figures(assets_out)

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

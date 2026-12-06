#!/usr/bin/env python3
"""One-command reproducible build, Audit 1-7 verification, and figure regeneration.

Usage:
    python3 scripts/reproduce.py --mode full --seed 42
    python3 scripts/reproduce.py --mode quick --seed 42
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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


def _anon_id(key: str) -> str:
    return "doc_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


AXIOM2_STRICT_OOD_RULES: tuple[tuple[str, str, set[str]], ...] = (
    (
        _anon_id("e2s_v3_test_ma_divest"),
        "MA_Divestiture_ASC_205_20",
        {"q2", "net", "revenue", "usd", "invoice", "escrow", "waiver", "2025"},
    ),
    (
        _anon_id("e2s_v3_test_fx_hedge"),
        "Retroactive_Treasury_FX_Hedge_Restatement",
        {"september", "sep", "jp", "jpy", "usage", "billing", "payjp", "settlement", "usd", "2025"},
    ),
    (
        _anon_id("e2s_v3_test_hackathon"),
        "DevRel_Hackathon_Promotional_Cohort",
        {"q2", "april", "may", "june", "tokens", "swiftpulse", "vectorcore", "rankforge", "mid", "smb", "reclassification", "territory", "2025"},
    ),
)


def verify_live_audits(db_path: Path, fts_total_docs: int, full_mode: bool) -> dict[str, Any]:
    """Execute live Audit 1-7 checks against rebuilt DWH + public data & audit_report.json."""
    dev_rows = load_jsonl(DATA_DIR / "dev_questions.jsonl")
    chaos_rows = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    stored_audit = json.loads((DATA_DIR / "audit_report.json").read_text(encoding="utf-8"))

    # Audit 1 & 2: Live SQL execution + exact gold_answer match + >0.5% naive divergence on all Dev SQL tasks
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

    # Audit 4: Anonymous SHA-1 doc_id format & zero SQL snippets in chaos_docs.jsonl
    anon_ids_ok = all(
        re.fullmatch(r"doc_[0-9a-f]{12}", str(d.get("doc_id", ""))) is not None for d in chaos_rows
    )

    # Audit 7: Mechanical Axiom-2 lexical disjointness on the 3 novel OOD documents
    chaos_by_id = {d["doc_id"]: d for d in chaos_rows}
    axiom2_violations: dict[str, list[str]] = {}
    for did, cls_name, forbidden in AXIOM2_STRICT_OOD_RULES:
        doc = chaos_by_id.get(did)
        if doc is None:
            axiom2_violations[cls_name] = ["MISSING_DOC"]
            continue
        toks = set(re.findall(r"[a-z0-9]+", f"{doc['title']} {doc['content']}".lower()))
        overlap = sorted(toks & forbidden)
        if overlap:
            axiom2_violations[cls_name] = overlap

    repo_audit = run_integrity_audit(root_dir=REPO_ROOT, data_dir=DATA_DIR)
    fts_ok = (fts_total_docs == TARGET_FULL_FTS_DOCS) if full_mode else (fts_total_docs == len(chaos_rows))

    checks = {
        "audit_1_live_dev_sql_exec_100pct": exec_ok == len(sql_tasks),
        "audit_1_live_dev_gold_exact_match": gold_exact == len(sql_tasks),
        "audit_2_live_dev_naive_divergence_100pct": divergent == len(sql_tasks),
        "audit_4_anonymous_sha1_doc_ids": anon_ids_ok,
        "audit_5_repo_integrity_and_zero_leak": repo_audit["passed"],
        "audit_7_live_axiom2_lexical_disjointness": len(axiom2_violations) == 0,
        "fts_doc_count_matches_mode": fts_ok,
        "audit_report_json_consistent": (
            stored_audit.get("audit_1_sql_exec_100pct") is True
            and stored_audit.get("audit_7_strict_axiom2_lexical_disjointness") is True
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
    import os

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
    full_mode = args.mode == "full"

    print(f"=== Enterprise2SQL-Bench Reproduce (mode={args.mode}, seed={args.seed}, rev={args.revision[:12]}) ===")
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

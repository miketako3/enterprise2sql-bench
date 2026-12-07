"""Reproducibility tests: deterministic DWH build, live Audits 1-7, checksums, and quick reproduce."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import duckdb

from enterprise2sql.baselines import run_all_baselines
from enterprise2sql.builder import (
    DEFAULT_SEED,
    ERB_HF_REVISION,
    ERB_PARQUET_SHA256,
    build_benchmark,
    build_dwh,
    build_fts_corpus,
    erb_parquet_url,
)
from enterprise2sql.evaluator import load_jsonl

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


def test_pinned_hf_revision_and_deterministic_dwh_build(tmp_path: Path):
    assert len(ERB_HF_REVISION) == 40
    assert len(ERB_PARQUET_SHA256) == 64
    assert ERB_HF_REVISION in erb_parquet_url()

    db1 = tmp_path / "run1.duckdb"
    db2 = tmp_path / "run2.duckdb"
    counts1 = build_dwh(db1, seed=DEFAULT_SEED)
    counts2 = build_dwh(db2, seed=DEFAULT_SEED)

    assert len(counts1) == 15
    assert counts1 == counts2
    assert all(v > 0 for v in counts1.values())

    # Verify all 136 accounts have realistic names (no Org_NNN side-channel) and opaque adjustment memos
    con1 = duckdb.connect(str(db1), read_only=True)
    con2 = duckdb.connect(str(db2), read_only=True)
    try:
        org_count = con1.execute("SELECT COUNT(*) FROM dim_acct WHERE acct_nm LIKE 'Org_%'").fetchone()[0]
        assert org_count == 0
        memos = [r[0] for r in con1.execute("SELECT memo FROM tbl_fin_adj_log").fetchall()]
        assert all(m.startswith("FIN-ADJ-") for m in memos)

        # Verify rebuilt DWH matches Dev + OOD SQL gold_answers to 1e-2 across sampled tasks
        all_sql = [
            r
            for r in (load_jsonl(DATA_DIR / "dev_questions.jsonl") + load_jsonl(DATA_DIR / "test_ood_questions.jsonl"))
            if r["task_type"] == "sql"
        ]
        for task in all_sql[::15]:
            v1 = float(con1.execute(task["gold_sql"]).fetchone()[0])
            v2 = float(con2.execute(task["gold_sql"]).fetchone()[0])
            assert v1 == v2
            assert abs(v1 - float(task["gold_answer"])) <= 1e-2
    finally:
        con1.close()
        con2.close()

    # Verify zero-oracle SDK baselines respect custom --questions filename and work cleanly on rebuilt quick artifacts
    work = tmp_path / "quick_build"
    build_benchmark(work, DATA_DIR / "chaos_docs.jsonl", full=False, seed=DEFAULT_SEED)
    custom_q = tmp_path / "custom_subset.jsonl"
    dev_subset = load_jsonl(DATA_DIR / "dev_questions.jsonl")[:3]
    custom_q.write_text("\n".join(json.dumps(r) for r in dev_subset) + "\n", encoding="utf-8")
    summary = run_all_baselines(work, custom_q, limit=None)
    assert "pure_nl2sql" in summary and "flat_bm25_rag" in summary
    assert summary["pure_nl2sql"]["total_tasks"] == 3

    # tools/search_api.py handles FTS5 reserved keyword 'NOT' safely without crashing
    import importlib.util

    spec = importlib.util.spec_from_file_location("search_api", ROOT / "tools/search_api.py")
    assert spec and spec.loader
    smod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smod)
    hits = smod.search_docs("revenue NOT credit", top_k=5, fts_path=work / "corpus_v2_fts.sqlite")
    assert 0 <= len(hits) <= 5


def test_reproduce_quick_pipeline_and_live_redteam(tmp_path: Path):
    work_dir = tmp_path / "repro_out"
    res = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/reproduce.py"),
            "--mode",
            "quick",
            "--seed",
            "42",
            "--work-dir",
            str(work_dir),
            "--skip-figures",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"reproduce.py failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"

    manifest_path = work_dir / "reproduce_manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["build"]["table_count"] == 15
    assert manifest["audits"]["passed"] is True
    assert manifest["audits"]["gold_exact_match"] == 400
    assert manifest["audits"]["naive_divergent"] == 400
    assert manifest["audits"]["redteam"]["passed"] is True


def test_full_mode_erb_parquet_schema_ingestion(tmp_path: Path):
    """Regression test: --mode full ingests exact upstream EnterpriseRAG-Bench schema (doc_id, source_type, title, content)."""
    pq_path = tmp_path / "mock_erb.parquet"
    con = duckdb.connect(":memory:")
    try:
        con.execute(
            """
            CREATE TABLE docs (doc_id VARCHAR, source_type VARCHAR, title VARCHAR, content VARCHAR);
            INSERT INTO docs VALUES
                ('erb_001', 'confluence', 'Quarterly Engineering Architecture Note', 'Detailed engineering notes exceeding forty characters in length for FTS5 indexing.'),
                ('erb_002', 'slack', 'Platform Deployment Update', 'Operational rollout summary exceeding forty characters in length for FTS5 indexing.'),
                ('erb_short', 'slack', 'Tiny', 'too short');
            """
        )
        con.execute(f"COPY docs TO '{pq_path}' (FORMAT PARQUET)")
    finally:
        con.close()

    fts_path = tmp_path / "full_fts.sqlite"
    n_docs = build_fts_corpus(
        fts_path=fts_path,
        chaos_docs_path=DATA_DIR / "chaos_docs.jsonl",
        erb_parquet=pq_path,
        target_total_docs=60,
        seed=DEFAULT_SEED,
    )
    chaos_n = len(load_jsonl(DATA_DIR / "chaos_docs.jsonl"))
    # Must ingest the 2 valid (>40 char) ERB docs + all chaos docs (filtering out the <40 char short row)
    assert n_docs == chaos_n + 2


def test_verify_checksums_pass_and_tamper_detection(tmp_path: Path):
    # Canonical SHA256SUMS passes
    res = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_checksums.py"), "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    payload = json.loads(res.stdout)
    assert payload["passed"] is True
    assert payload["checked"] >= 10

    # Tampered checksum file fails cleanly with non-zero exit
    fake_sums = tmp_path / "BAD_SHA256SUMS"
    fake_sums.write_text("0" * 64 + "  LICENSE\n", encoding="utf-8")
    bad = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_checksums.py"), "--sums-file", str(fake_sums)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 1
    assert "MISMATCH" in bad.stdout

    # Deleting an entry from SHA256SUMS must fail completeness check
    partial_sums = tmp_path / "PARTIAL_SHA256SUMS"
    real_lines = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    partial_sums.write_text("\n".join(real_lines[:-1]) + "\n", encoding="utf-8")
    partial = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_checksums.py"), "--sums-file", str(partial_sums)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert partial.returncode == 1
    assert "UNTRACKED" in partial.stdout

    # Path traversal in SHA256SUMS must be rejected
    trav_sums = tmp_path / "TRAV_SHA256SUMS"
    trav_sums.write_text("0" * 64 + "  ../../etc/passwd\n", encoding="utf-8")
    trav = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_checksums.py"), "--sums-file", str(trav_sums)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert trav.returncode == 1
    assert "traversal" in trav.stdout.lower()

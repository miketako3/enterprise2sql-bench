"""Automated integrity, anti-shortcut, and zero-leakage tests for Enterprise2SQL-Bench v4.0."""

from __future__ import annotations

import json
from pathlib import Path

from enterprise2sql.evaluator import FORBIDDEN_OOD_LEAK_TOKENS, load_jsonl, run_integrity_audit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def test_public_splits_counts_uniqueness_and_disjoint_clusters():
    dev = load_jsonl(DATA / "dev_questions.jsonl")
    ood = load_jsonl(DATA / "test_ood_questions.jsonl")
    assert len(dev) == 240, f"Expected 240 dev tasks, got {len(dev)}"
    assert len(ood) == 240, f"Expected 240 test_ood_public tasks, got {len(ood)}"

    dev_clusters = {r["policy_cluster_id"] for r in dev}
    ood_clusters = {r["policy_cluster_id"] for r in ood}
    assert len(dev_clusters) == 12
    assert len(ood_clusters) == 12
    assert dev_clusters.isdisjoint(ood_clusters), f"Overlapping clusters: {dev_clusters & ood_clusters}"

    sql_tasks = [r for r in (dev + ood) if r["task_type"] == "sql"]
    assert len(sql_tasks) == 400
    assert len({r["gold_sql"] for r in sql_tasks}) == 400


def test_context_graph_zero_ood_leakage():
    cg_text = (DATA / "context_graph.json").read_text(encoding="utf-8").lower()
    leaked = [tok for tok in FORBIDDEN_OOD_LEAK_TOKENS if tok.lower() in cg_text]
    assert not leaked, f"OOD Test leakage detected in data/context_graph.json: {leaked}"


def test_zero_private_files_and_clean_prose():
    res = run_integrity_audit(root_dir=ROOT, data_dir=DATA)
    assert res["passed"] is True, res
    assert res["checks"]["zero_private_files"]["passed"] is True
    assert res["checks"]["chaos_docs_clean_prose"]["passed"] is True
    assert res["checks"]["zero_hardcoded_author_paths"]["passed"] is True


def test_audit_report_v4_and_redteam_verified():
    audit = json.loads((DATA / "audit_report.json").read_text(encoding="utf-8"))
    assert audit["version"] == "4.1_redteam_verified"
    assert audit["all_audits_passed"] is True
    assert audit["audit_1_sql_exec_100pct"] is True
    assert audit["audit_2_faithful_naive_divergence_100pct"] == 400
    assert audit["audit_2b_leave_one_rule_out_ablation_100pct"] == 400
    assert audit["audit_3_dev_vs_ood_policy_doc_overlap"] == 0
    assert audit["audit_4_anonymous_doc_ids_verified"] is True
    assert audit["audit_5_context_graph_zero_ood_leakage"] is True
    assert len(audit["audit_6_ood_novel_policy_clusters"]) == 12
    assert audit["audit_7_strict_axiom2_standard_stopword_disjointness"] is True
    assert audit["redteam_verification"]["passed"] is True

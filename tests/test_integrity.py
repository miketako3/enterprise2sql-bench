"""Automated integrity & zero-leakage tests for Enterprise2SQL-Bench v2.1 (Dev-Only Context Graph)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def test_public_dataset_counts_and_blind_test_sanitization():
    dev_rows = [json.loads(line) for line in (DATA / "dev_questions.jsonl").read_text().splitlines() if line.strip()]
    test_rows = [json.loads(line) for line in (DATA / "test_questions_blind.jsonl").read_text().splitlines() if line.strip()]
    assert len(dev_rows) == 700
    assert len(test_rows) == 300

    forbidden_keys = {"gold_sql", "gold_answer", "naive_sql", "naive_answer", "required_doc_ids", "poison_doc_ids"}
    for row in test_rows:
        assert not forbidden_keys.intersection(row.keys()), f"Leaked key in {row.get('question_id')}"

    for p in ROOT.rglob("*PRIVATE*"):
        raise AssertionError(f"Private file leaked into public repository: {p}")


def test_context_graph_zero_private_test_leakage():
    cg_str = (DATA / "context_graph.json").read_text()
    forbidden_test_tokens = [
        "AC_011", "AC_023", "AC_037", "AC_014", "AC_026", "AC_038",
        "SKU_201", "SKU_202", "SKU_203", "SwiftPulse", "VectorCore", "RankForge",
        "1.0825", "payjp", "Tokyo", "Q2_2025", "Active_Subscription_MRR",
    ]
    for tok in forbidden_test_tokens:
        assert tok not in cg_str, f"Private Test entity leaked into context_graph.json: {tok}"


def test_v2_1_five_stage_audit_and_artifacts():
    audit = json.loads((DATA / "audit_report.json").read_text())
    assert audit["audit_1_sql_exec_100pct"] is True
    assert audit["audit_2_non_clarify_divergence_100pct"] == 850
    assert audit["audit_3_dev_vs_test_policy_doc_overlap"] == 0
    assert audit["audit_4_anonymous_doc_ids_verified"] is True
    assert audit["audit_5_context_graph_zero_test_leakage"] is True
    assert audit["fts_total_docs"] >= 50000
    assert (DATA / "eval_v2_1_4way.json").exists()
    assert (ROOT / "assets/e2s_v2_1_4way_dev_vs_test.png").exists()


def test_v3_1_strict_axiom2_ood_verified():
    audit = json.loads((DATA / "audit_report.json").read_text())
    assert audit["audit_7_strict_axiom2_lexical_disjointness"] is True
    assert len(audit["audit_6_ood_novel_test_chaos_classes"]) == 3
    assert (DATA / "eval_v3_1_adaptive_axiom2.json").exists()
    assert (ROOT / "assets/e2s_v3_1_final_ood_results.png").exists()

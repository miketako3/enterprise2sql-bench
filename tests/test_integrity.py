"""Automated integrity & zero-leakage tests for Enterprise2SQL-Bench (v0.1.0)."""

import json
import re
from pathlib import Path

from enterprise2sql.evaluator import (
    ALLOWED_AGENT_TASK_KEYS,
    FORBIDDEN_PRIVATE_TEST_TOKENS,
    run_integrity_audit,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def test_public_dataset_counts_and_blind_test_sanitization():
    dev_rows = [json.loads(line) for line in (DATA / "dev_questions.jsonl").read_text().splitlines() if line.strip()]
    test_rows = [json.loads(line) for line in (DATA / "test_questions_blind.jsonl").read_text().splitlines() if line.strip()]
    assert len(dev_rows) == 700
    assert len(test_rows) == 300

    for row in test_rows:
        unexpected = set(row.keys()) - ALLOWED_AGENT_TASK_KEYS
        assert not unexpected, f"Unexpected key(s) in blind test row {row.get('question_id')}: {unexpected}"

    # Case-insensitive recursive scan for forbidden private / ground_truth / secret files
    skip = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".cache"}
    for p in ROOT.rglob("*"):
        if any(part in skip for part in p.parts):
            continue
        low = p.name.lower()
        assert not (
            low == ".env"
            or low.startswith(".env.")
            or any(tok in low for tok in ("private", "ground_truth", "sample30_truth", "parent_only"))
        ), f"Private/secret file leaked into public repository: {p}"


def test_context_graph_zero_private_test_leakage():
    cg_str = (DATA / "context_graph.json").read_text(encoding="utf-8")
    for tok in FORBIDDEN_PRIVATE_TEST_TOKENS:
        assert tok not in cg_str, f"Private Test entity/token leaked into context_graph.json: {tok}"


def test_eval_artifacts_redacted_and_no_hardcoded_author_paths():
    for ep in sorted(DATA.glob("eval_*.json")):
        txt = ep.read_text(encoding="utf-8")
        assert "gold=" not in txt, f"Leaked numeric gold= answer in {ep.name}"
        assert not re.search(r"test_\d{4}", txt), f"Leaked raw test_XXXX ID in {ep.name}"

    audit = run_integrity_audit(root_dir=ROOT, data_dir=DATA)
    assert audit["passed"] is True, f"Integrity audit failed: {audit}"


def test_five_stage_audit_and_artifacts():
    audit = json.loads((DATA / "audit_report.json").read_text(encoding="utf-8"))
    assert audit["audit_1_sql_exec_100pct"] is True
    assert audit["audit_2_non_clarify_divergence_100pct"] == 850
    assert audit["audit_3_dev_vs_test_policy_doc_overlap"] == 0
    assert audit["audit_4_anonymous_doc_ids_verified"] is True
    assert audit["audit_5_context_graph_zero_test_leakage"] is True
    assert audit["fts_total_docs"] >= 50000
    assert (DATA / "eval_v2_1_4way.json").exists()
    assert (ROOT / "assets/e2s_v2_1_4way_dev_vs_test.png").exists()


def test_ood_lexical_disjointness_verified():
    audit = json.loads((DATA / "audit_report.json").read_text(encoding="utf-8"))
    assert audit["audit_7_strict_axiom2_lexical_disjointness"] is True
    assert len(audit["audit_6_ood_novel_test_chaos_classes"]) == 3
    assert (DATA / "eval_v3_1_adaptive_axiom2.json").exists()
    assert (ROOT / "assets/e2s_v3_1_final_ood_results.png").exists()

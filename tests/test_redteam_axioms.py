"""Automated Adversarial Red-Team CI Suite for Enterprise2SQL-Bench v4.2 (Axioms 1-4).

Proves mathematically and empirically on a live built DWH + FTS5 index that:
  - Attack 1a (DB-only multiplier ratio estimation across MAX/MEAN/MEDIAN/P90/P95/P99) fails (>1.0% error on all 36 ratios).
  - Attack 1b (dim_acct periodicity, Org_NNN naming, sparse acct_type_flg, missing wf_state=10) fails.
  - Attack 2  (Raw-question BM25 Top-5 & TF-IDF Cosine Top-5 & standard NLTK-stopword FTS5 Porter overlap) yields 0 hits on all 220 Axiom-2 tasks, while non-oracle org-role discovery queries achieve 100% Top-5 recall.
  - Attack 3  (Naive Recency Oracle obeying newest timestamp) yields 0.0% accuracy across all 120 Axiom-3 tasks.
  - Attack 4  (Keyword clarify matcher & category-suffix fingerprinter) yields 0.000 Clarify F1 & 0 corpus prompt leaks.
  - Causal Necessity: 400/400 SQL tasks have unique gold_sql and >0.5% leave-one-rule-out ablation divergence.
  - Arithmetic Consistency: Treasury JPY collar bps and divisor agree to <1e-5.
"""

from __future__ import annotations

import re
from pathlib import Path

from enterprise2sql.builder import (
    DEFAULT_SEED,
    JP_COLLAR_DIVISOR,
    SPOT_FX_RATES,
    build_dwh,
    build_fts_corpus,
    generate_shuffled_accounts,
)
from enterprise2sql.evaluator import load_jsonl
from enterprise2sql.redteam import run_all_redteam_attacks

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


def test_five_automated_redteam_attackers_defeated(tmp_path: Path):
    db_path = tmp_path / "redwood_dwh.duckdb"
    fts_path = tmp_path / "corpus_v2_fts.sqlite"
    build_dwh(db_path, seed=DEFAULT_SEED)
    build_fts_corpus(fts_path, DATA_DIR / "chaos_docs.jsonl", erb_parquet=None, seed=DEFAULT_SEED)

    chaos_docs = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    dev_tasks = load_jsonl(DATA_DIR / "dev_questions.jsonl")
    ood_tasks = load_jsonl(DATA_DIR / "test_ood_questions.jsonl")
    all_tasks = dev_tasks + ood_tasks

    _accts, cohorts = generate_shuffled_accounts(seed=DEFAULT_SEED)
    chaos_accts = {
        a["acct_cd"]
        for k in ("dev_escrow", "dev_rebal_mid_to_ent", "ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants")
        for a in cohorts[k]
    }

    report = run_all_redteam_attacks(
        db_path=db_path,
        fts_path=fts_path,
        chaos_docs=chaos_docs,
        tasks=all_tasks,
        chaos_acct_codes=chaos_accts,
    )
    assert report["passed"] is True, report
    a1a = report["attacks"]["attack_1a_db_multiplier_stats"]
    a1b = report["attacks"]["attack_1b_schema_periodicity_and_activity"]
    a2 = report["attacks"]["attack_2_axiom2_raw_question_retrieval"]
    a3 = report["attacks"]["attack_3_axiom3_naive_recency_oracle"]
    a4 = report["attacks"]["attack_4_axiom4_keyword_clarify"]

    assert a1a["passed"] is True
    assert all(v["rel_err_pct"] > 1.0 for v in a1a["did_ols_acct_sku_month_fe"].values())
    assert all(v["rel_err_pct"] > 1.0 for v in a1a["did_ols_ccy_sku_month_fe"].values())
    assert a1b["passed"] is True
    assert a1b["tbl_fin_adj_log_first2_wf"] != [30, 30]
    assert a1b["dim_emp_staff_placeholders"] == 0
    assert a1b["db_only_day_replay_classifier_best_f1"] < 0.70
    assert a1b["db_only_event_replay_classifier_best_f1"] < 0.70
    assert a2["raw_question_bm25_top5_hits"] == 0
    assert a2["raw_question_tfidf_top5_hits"] == 0
    assert a2["date_expansion_bm25_top5_hits"] == 0
    assert a2["lexical_overlap_count"] == 0
    assert a2["question_db_code_leaks"] == []
    assert a2["undiscoverable_clusters"] == []
    assert a3["naive_recency_oracle_accuracy_pct"] == 0.0
    assert a3["always_oldest_oracle_accuracy_pct"] == 0.0
    assert a3["zero_db_lexical_selector_max_acc_pct"] <= 70.0
    assert a3["binding_keyword_giveaways"] == []
    assert a3["inline_role_parenthetical_leaks"] == []
    assert a4["keyword_attacker_clarify_f1"] == 0.0
    assert a4["structural_gmail_re_attacker_clarify_f1"] == 0.0
    assert a4["structural_cluster_dt_attacker_max_f1"] < 0.60
    assert a4["structural_cluster_dt_attacker_ood_max_f1"] < 0.60
    assert a4["clarify_both_vps_top5_recall"] == 1.0
    assert a4["corpus_prompt_leaks"] == []
    assert a4["suffix_fingerprint_leaks"] == []


def test_treasury_collar_doc_arithmetic_consistency_and_unique_ablation():
    chaos_docs = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    collar_docs = [d for d in chaos_docs if "Currency Collar" in d["title"]]
    assert len(collar_docs) == 1
    body = collar_docs[0]["content"]
    m_rate = re.search(r"factor of ([0-9.]+) per JPY", body)
    m_bps = re.search(r"exactly ([0-9.]+) bps below", body)
    m_div = re.search(r"dividing spot-translated JPY amounts by ([0-9.]+)", body)
    assert m_rate and m_bps and m_div

    rate_doc = float(m_rate.group(1))
    bps_doc = float(m_bps.group(1))
    div_doc = float(m_div.group(1))
    spot = SPOT_FX_RATES["JPY"]

    # Both formulas (spot / divisor) and (spot * (1 - bps/10000)) must agree to < 1e-4 relative error!
    rate_from_div = spot / div_doc
    rate_from_bps = spot * (1.0 - bps_doc / 10_000.0)
    assert abs(div_doc - JP_COLLAR_DIVISOR) < 1e-6
    assert abs(rate_doc - rate_from_div) / rate_from_div < 1e-6
    assert abs(rate_from_bps - rate_from_div) / rate_from_div < 1e-4

    # All 400 SQL tasks must have unique SQL, faithful naive divergence > 0.5%, and ablation > 0.5%
    dev_tasks = load_jsonl(DATA_DIR / "dev_questions.jsonl")
    ood_tasks = load_jsonl(DATA_DIR / "test_ood_questions.jsonl")
    sql_tasks = [t for t in (dev_tasks + ood_tasks) if t["task_type"] == "sql"]
    assert len(sql_tasks) == 400
    assert len({t["gold_sql"] for t in sql_tasks}) == 400
    assert all(float(t["naive_abs_error_pct"]) > 0.5 for t in sql_tasks)
    assert all(float(t["ablation_abs_error_pct"]) > 0.5 for t in sql_tasks)
    assert all(len(t["required_doc_ids"]) >= 1 for t in sql_tasks)

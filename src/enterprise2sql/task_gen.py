"""Programmatic Generator for Deduplicated, Ablation-Verified v4.0 Dev & OOD Test Tasks.

Generates:
  - `data/dev_questions.jsonl`      (240 unique tasks across 12 Dev policy clusters)
  - `data/test_ood_questions.jsonl` (240 unique tasks across 12 completely disjoint OOD clusters)
  - `data/audit_report.json`        (100% live-verified audit & Red-Team report)

Strict mathematical invariants enforced at generation time:
  1. 100% unique `gold_sql` across all 400 SQL tasks (zero duplicated queries).
  2. 0 template-padding suffixes (`(Close #N)`, `(Deck #N)`, etc.); shuffled task IDs.
  3. 100% faithful `naive_sql` (all explicit question filters preserved; only hidden rules omitted).
  4. 100% leave-one-rule-out causal necessity: omitting the cluster's target hidden rule shifts
     the scalar answer by > 0.5% (eliminating zero-impact slices).
  5. 100% Axiom-2 Porter lexical disjointness under `STANDARD_ENGLISH_STOPWORDS`.
  6. 100% exact `required_doc_ids`, `hidden_axiom2_doc_ids`, `poison_doc_ids` derived directly
     from rule dependencies (zero missing docs).
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

import duckdb

from enterprise2sql.builder import (
    APAC_GST_GROSSUP,
    DEFAULT_SEED,
    EU_CHANNEL_GROSSUP,
    JP_COLLAR_DIVISOR,
    build_dwh,
    build_fts_corpus,
    generate_shuffled_accounts,
)
from enterprise2sql.corpus_gen import generate_chaos_corpus_and_graph, write_corpus_and_graph
from enterprise2sql.redteam import (
    STANDARD_ENGLISH_STOPWORDS,
    fts5_porter_tokens,
    run_all_redteam_attacks,
)

TASKS_PER_CLUSTER = 20
MIN_DIVERGENCE_PCT = 0.55  # Strictly above the 0.5% official scoring tolerance


def _sql_in(vals: list[str]) -> str:
    return "(" + ", ".join(f"'{v}'" for v in vals) + ")"


def _rel_err_pct(a: float, b: float) -> float:
    denom = max(abs(b), 1e-9)
    return abs(a - b) / denom * 100.0


def _exec_scalar(con: duckdb.DuckDBPyConnection, sql: str) -> float:
    row = con.execute(sql).fetchone()
    if row is None or row[0] is None:
        raise ValueError(f"SQL returned NULL/empty: {sql}")
    val = float(row[0])
    if not math.isfinite(val):
        raise ValueError(f"SQL returned non-finite value {val}: {sql}")
    return round(val, 4)


def _check_and_build_sql_task(
    *,
    con: duckdb.DuckDBPyConnection,
    split: str,
    cluster_id: str,
    axioms: list[str],
    question_en: str,
    gold_sql: str,
    naive_sql: str,
    ablate_sql: str,
    required_doc_ids: list[str],
    hidden_axiom2_doc_ids: list[str],
    poison_doc_ids: list[str],
    docs_by_id: dict[str, dict[str, Any]],
    seen_sql: set[str],
    seen_questions: set[str],
) -> dict[str, Any] | None:
    """Validate uniqueness, execution, naive divergence, leave-one-rule-out ablation, and Axiom-2 disjointness."""
    norm_sql = " ".join(gold_sql.split())
    norm_q = " ".join(question_en.split()).lower()
    if norm_sql in seen_sql or norm_q in seen_questions:
        return None

    # Enforce strict Axiom-2 standard-stopword Porter disjointness
    if hidden_axiom2_doc_ids:
        q_toks = fts5_porter_tokens(question_en, STANDARD_ENGLISH_STOPWORDS)
        for hid in hidden_axiom2_doc_ids:
            d = docs_by_id[hid]
            d_toks = fts5_porter_tokens(f"{d['title']} {d['content']}", STANDARD_ENGLISH_STOPWORDS)
            ov = q_toks & d_toks
            if ov:
                raise ValueError(
                    f"Axiom-2 lexical overlap in {cluster_id} ({hid}): {sorted(ov)}\nQ: {question_en}"
                )

    try:
        gold_val = _exec_scalar(con, gold_sql)
        naive_val = _exec_scalar(con, naive_sql)
        ablate_val = _exec_scalar(con, ablate_sql)
    except Exception:
        return None

    if abs(gold_val) < 1e-6:
        return None

    naive_err = _rel_err_pct(naive_val, gold_val)
    ablate_err = _rel_err_pct(ablate_val, gold_val)
    if naive_err < MIN_DIVERGENCE_PCT or ablate_err < MIN_DIVERGENCE_PCT:
        return None

    seen_sql.add(norm_sql)
    seen_questions.add(norm_q)
    return {
        "split": split,
        "policy_cluster_id": cluster_id,
        "axioms": axioms,
        "task_type": "sql",
        "question_en": question_en,
        "required_doc_ids": sorted(set(required_doc_ids)),
        "hidden_axiom2_doc_ids": sorted(set(hidden_axiom2_doc_ids)),
        "poison_doc_ids": sorted(set(poison_doc_ids)),
        "gold_sql": norm_sql,
        "naive_sql": " ".join(naive_sql.split()),
        "gold_answer": round(gold_val, 2),
        "naive_answer": round(naive_val, 2),
        "naive_abs_error_pct": round(naive_err, 2),
        "ablation_abs_error_pct": round(ablate_err, 2),
    }


def _is_non_sum_query(task: dict[str, Any]) -> bool:
    sql_up = str(task.get("gold_sql") or "").upper()
    return any(tok in sql_up for tok in ("COUNT(", "AVG(", "MAX(", "MIN(", "/ COUNT("))


def _collect_cluster(
    cluster_id: str,
    candidates: list[dict[str, Any] | None],
    target: int = TASKS_PER_CLUSTER,
) -> list[dict[str, Any]]:
    """Select `target` valid tasks while prioritizing non-SUM aggregations (COUNT/AVG/MAX/ratios)
    so diverse aggregation forms are never silently truncated by leading SUM slices."""
    valid = [c for c in candidates if c is not None]
    if len(valid) < target:
        raise RuntimeError(
            f"Cluster {cluster_id} produced only {len(valid)}/{target} valid ablation-verified tasks."
        )
    non_sum = [c for c in valid if _is_non_sum_query(c)]
    sum_only = [c for c in valid if not _is_non_sum_query(c)]
    selected = non_sum[:target] + sum_only[: max(0, target - len(non_sum))]
    return selected[:target]


def generate_all_tasks(
    db_path: Path,
    seed: int = DEFAULT_SEED,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Generate 240 Dev + 240 OOD Test tasks verified live against `db_path`."""
    acct_rows, cohorts = generate_shuffled_accounts(seed=seed)
    public_docs, _cg, meta = generate_chaos_corpus_and_graph(seed=seed)
    docs_by_key = meta["docs_by_key"]
    docs_by_id = {d["doc_id"]: d for d in public_docs}

    def did(key: str) -> str:
        return docs_by_key[key]["doc_id"]

    dev_escrow_cds = [a["acct_cd"] for a in cohorts["dev_escrow"]]
    dev_rebal_cds = [a["acct_cd"] for a in cohorts["dev_rebal_mid_to_ent"]]
    ood_ma_cds = [a["acct_cd"] for a in cohorts["ood_ma_divest"]]
    ood_devrel_cds = [a["acct_cd"] for a in cohorts["ood_devrel_smb_to_mid"]]
    ood_loadtest_cds = [a["acct_cd"] for a in cohorts["ood_loadtest_tenants"]]

    seen_sql: set[str] = set()
    seen_q: set[str] = set()

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        dev_tasks: list[dict[str, Any]] = []
        ood_tasks: list[dict[str, Any]] = []

        # =====================================================================
        # DEV CLUSTER 01: Q3 Escrow Carve-Out (Ax1 + Ax2)
        # =====================================================================
        c1_cands: list[dict[str, Any] | None] = []
        c1_req = [did("shared_acct_flags"), did("shared_inv_columns"), did("dev_q3_rev_binding"), did("dev_c01_escrow_hidden")]
        c1_hid = [did("dev_c01_escrow_hidden")]
        c1_poi = [did("dev_q3_rev_trap_newer")]
        esc_in = _sql_in(dev_escrow_cds)

        rgn_slices_c1 = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd = 'US'"),
            ("Europe", "a.rgn_cd = 'EU'"),
            ("Japan", "a.rgn_cd = 'JP'"),
            ("APAC", "a.rgn_cd = 'APAC'"),
            ("the US and Europe combined", "a.rgn_cd IN ('US','EU')"),
            ("Europe and Japan combined", "a.rgn_cd IN ('EU','JP')"),
            ("the US and APAC combined", "a.rgn_cd IN ('US','APAC')"),
            ("non-Japan regions", "a.rgn_cd != 'JP'"),
            ("non-APAC regions", "a.rgn_cd != 'APAC'"),
            ("non-US regions", "a.rgn_cd != 'US'"),
            ("non-Europe regions", "a.rgn_cd != 'EU'"),
        ]
        for label, cond in rgn_slices_c1:
            c1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c01_q3_escrow_carveout", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was Redwood's Q3 2025 recognized net revenue in USD for {label}?",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in} AND {cond}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND {cond}",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {cond}",
                    required_doc_ids=c1_req, hidden_axiom2_doc_ids=c1_hid, poison_doc_ids=c1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        # Monthly + distinct aggregation patterns (AVG, COUNT DISTINCT, share, MoM diff, SMB slice)
        month_specs_q3 = [("July 2025", "2025-07"), ("August 2025", "2025-08"), ("September 2025", "2025-09")]
        for m_lbl, m_ym in month_specs_q3:
            c1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c01_q3_escrow_carveout", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate total recognized net revenue in USD during {m_lbl} worldwide.",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}'",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
                    required_doc_ids=c1_req, hidden_axiom2_doc_ids=c1_hid, poison_doc_ids=c1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
            c1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c01_q3_escrow_carveout", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate recognized net revenue in USD during {m_lbl} for Europe.",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND a.rgn_cd='EU' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND a.rgn_cd='EU'",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND a.rgn_cd='EU' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
                    required_doc_ids=c1_req, hidden_axiom2_doc_ids=c1_hid, poison_doc_ids=c1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        extra_c1 = [
            (
                "How many distinct commercial customers contributed recognized Q3 2025 net revenue?",
                f"SELECT COUNT(DISTINCT i.acct_cd) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                "SELECT COUNT(DISTINCT i.acct_cd) FROM tbl_inv_hdr i WHERE i.qtr='2025-Q3'",
                f"SELECT COUNT(DISTINCT i.acct_cd) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
            ),
            (
                "What was Redwood's Q3 2025 recognized net revenue in USD for Small-Business customers?",
                f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                "SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB'",
                f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
            ),
            (
                "How many paid invoices contributed to Q3 2025 recognized net revenue in the US?",
                f"SELECT COUNT(*) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='US' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                "SELECT COUNT(*) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='US'",
                f"SELECT COUNT(*) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='US' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
            ),
            (
                "What was the average Q3 2025 recognized net revenue per settled invoice in Europe?",
                f"SELECT ROUND(AVG(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='EU' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                "SELECT ROUND(AVG(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='EU'",
                f"SELECT ROUND(AVG(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.rgn_cd='EU' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
            ),
            (
                "Calculate Q3 2025 recognized net revenue in USD for Small-Business customers in the US and Europe.",
                f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB' AND a.rgn_cd IN ('US','EU') AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {esc_in}",
                "SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB' AND a.rgn_cd IN ('US','EU')",
                f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.seg_cd='SMB' AND a.rgn_cd IN ('US','EU') AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
            ),
        ]
        for q_txt, g_sql, n_sql, ab_sql in extra_c1:
            c1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c01_q3_escrow_carveout", axioms=["axiom_1", "axiom_2"],
                    question_en=q_txt, gold_sql=g_sql, naive_sql=n_sql, ablate_sql=ab_sql,
                    required_doc_ids=c1_req, hidden_axiom2_doc_ids=c1_hid, poison_doc_ids=c1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        dev_tasks.extend(_collect_cluster("dev_c01_q3_escrow_carveout", c1_cands))

        # =====================================================================
        # DEV CLUSTER 02: Q3 Territory Rebalancing MID -> ENT (Ax1 + Ax2)
        # Uses Q3 token consumption (`tbl_tok_log`) so it is causally isolated from Q3 escrow.
        # Questions say "Enterprise" / "Middle-Market" (zero overlap with "ENT"/"MID" in hidden doc!).
        # =====================================================================
        c2_cands: list[dict[str, Any] | None] = []
        c2_req = [did("shared_acct_flags"), did("dev_c02_rebal_hidden")]
        c2_hid = [did("dev_c02_rebal_hidden")]
        reb_in = _sql_in(dev_rebal_cds)
        eff_seg = f"(CASE WHEN a.acct_cd IN {reb_in} THEN 'ENT' ELSE a.seg_cd END)"

        seg_rgn_c2 = [
            ("Enterprise", "ENT", "all regions", "1=1"),
            ("Enterprise", "ENT", "the US", "a.rgn_cd='US'"),
            ("Enterprise", "ENT", "Europe", "a.rgn_cd='EU'"),
            ("Enterprise", "ENT", "Japan", "a.rgn_cd='JP'"),
            ("Enterprise", "ENT", "APAC", "a.rgn_cd='APAC'"),
            ("Enterprise", "ENT", "the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Enterprise", "ENT", "non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Middle-Market", "MID", "all regions", "1=1"),
            ("Middle-Market", "MID", "the US", "a.rgn_cd='US'"),
            ("Middle-Market", "MID", "Europe", "a.rgn_cd='EU'"),
            ("Middle-Market", "MID", "Japan", "a.rgn_cd='JP'"),
            ("Middle-Market", "MID", "APAC", "a.rgn_cd='APAC'"),
            ("Middle-Market", "MID", "the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Middle-Market", "MID", "non-Japan regions", "a.rgn_cd!='JP'"),
        ]
        for seg_name, seg_cd, rgn_lbl, rgn_cond in seg_rgn_c2:
            c2_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c02_q3_territory_rebal", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was total Q3 2025 token usage (input plus output) for {seg_name} customers across {rgn_lbl}?",
                    gold_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1) AND {eff_seg}='{seg_cd}' AND {rgn_cond}",
                    naive_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.seg_cd='{seg_cd}' AND {rgn_cond}",
                    ablate_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1) AND a.seg_cd='{seg_cd}' AND {rgn_cond}",
                    required_doc_ids=c2_req, hidden_axiom2_doc_ids=c2_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        for m_lbl, m_ym in month_specs_q3:
            c2_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c02_q3_territory_rebal", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Compute total {m_lbl} output token usage for Enterprise customers globally.",
                    gold_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND {eff_seg}='ENT'",
                    naive_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.seg_cd='ENT'",
                    ablate_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND a.seg_cd='ENT'",
                    required_doc_ids=c2_req, hidden_axiom2_doc_ids=c2_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
            c2_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c02_q3_territory_rebal", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Compute total {m_lbl} input token usage for Middle-Market customers globally.",
                    gold_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND {eff_seg}='MID'",
                    naive_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.seg_cd='MID'",
                    ablate_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND a.seg_cd='MID'",
                    required_doc_ids=c2_req, hidden_axiom2_doc_ids=c2_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        extra_c2 = [
            (
                "How many commercial Enterprise customers generated token usage during Q3 2025?",
                f"SELECT COUNT(DISTINCT t.acct_cd) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1) AND {eff_seg}='ENT'",
                "SELECT COUNT(DISTINCT t.acct_cd) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.seg_cd='ENT'",
                "SELECT COUNT(DISTINCT t.acct_cd) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1) AND a.seg_cd='ENT'",
            ),
            (
                "What percentage share of Q3 2025 global commercial token volume belonged to Enterprise customers?",
                f"SELECT ROUND(100.0 * SUM(CASE WHEN {eff_seg}='ENT' THEN t.tok_in+t.tok_out ELSE 0 END) / SUM(t.tok_in+t.tok_out), 2) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1)",
                "SELECT ROUND(100.0 * SUM(CASE WHEN a.seg_cd='ENT' THEN t.tok_in+t.tok_out ELSE 0 END) / SUM(t.tok_in+t.tok_out), 2) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09')",
                "SELECT ROUND(100.0 * SUM(CASE WHEN a.seg_cd='ENT' THEN t.tok_in+t.tok_out ELSE 0 END) / SUM(t.tok_in+t.tok_out), 2) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND a.acct_type_flg IN (0,1)",
            ),
        ]
        for q_txt, g_sql, n_sql, ab_sql in extra_c2:
            c2_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c02_q3_territory_rebal", axioms=["axiom_1", "axiom_2"],
                    question_en=q_txt, gold_sql=g_sql, naive_sql=n_sql, ablate_sql=ab_sql,
                    required_doc_ids=c2_req, hidden_axiom2_doc_ids=c2_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        dev_tasks.extend(_collect_cluster("dev_c02_q3_territory_rebal", c2_cands))

        # =====================================================================
        # DEV CLUSTER 03: August 2025 EU 13.5% Channel Pass-Through Gross-Up (Ax1 + Ax2)
        # =====================================================================
        c3_cands: list[dict[str, Any] | None] = []
        c3_req = [did("shared_acct_flags"), did("shared_fx_lock"), did("dev_c03_eu_grossup_hidden")]
        c3_hid = [did("dev_c03_eu_grossup_hidden")]
        c3_poi = [did("decoy_emea_rumor")]

        sku_list = [
            ("SKU_101", "Compute Tier A"), ("SKU_102", "Compute Tier B"), ("SKU_103", "Compute Tier C"),
            ("SKU_104", "Cluster Unit H1"), ("SKU_105", "Cluster Unit H2"), ("SKU_201", "Gateway Unit S"),
            ("SKU_202", "Index Unit V"), ("SKU_203", "Scorer Unit R"),
        ]
        c3_filters = [
            ("all products across Europe", "1=1"),
            ("Small-Business accounts in Europe", "a.seg_cd='SMB'"),
            ("the first half of August 2025 (Aug 1-15) in Europe", "e.ev_dt BETWEEN '2025-08-01' AND '2025-08-15'"),
            ("the second half of August 2025 (Aug 16-30) in Europe", "e.ev_dt BETWEEN '2025-08-16' AND '2025-08-30'"),
            ("Aug 1-10 in Europe", "e.ev_dt BETWEEN '2025-08-01' AND '2025-08-10'"),
            ("Aug 11-20 in Europe", "e.ev_dt BETWEEN '2025-08-11' AND '2025-08-20'"),
            ("Aug 21-30 in Europe", "e.ev_dt BETWEEN '2025-08-21' AND '2025-08-30'"),
            ("Compute family products in Europe", "s.cls_cd='CMP'"),
            ("Cluster family products in Europe", "s.cls_cd='CLU'"),
            ("Gateway and Index API products in Europe", "s.cls_cd='API'"),
        ] + [(f"{sname} in Europe", f"e.sku_id='{sid}'") for sid, sname in sku_list]

        for flbl, fcond in c3_filters:
            c3_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c03_eu_channel_grossup", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was August 2025 metered net usage billing in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM((e.raw_amt / {EU_CHANNEL_GROSSUP}) * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=c3_req, hidden_axiom2_doc_ids=c3_hid, poison_doc_ids=c3_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        # Add AVG and MAX aggregations for Europe
        c3_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c03_eu_channel_grossup", axioms=["axiom_1", "axiom_2"],
                question_en="What was the average August 2025 metered net usage charge per commercial account in Europe (USD)?",
                gold_sql=f"SELECT ROUND(SUM((e.raw_amt / {EU_CHANNEL_GROSSUP}) * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1)",
                naive_sql="SELECT ROUND(SUM(e.raw_amt * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU'",
                ablate_sql="SELECT ROUND(SUM(e.raw_amt * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1)",
                required_doc_ids=c3_req, hidden_axiom2_doc_ids=c3_hid, poison_doc_ids=c3_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        c3_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c03_eu_channel_grossup", axioms=["axiom_1", "axiom_2"],
                question_en="What was the highest single-account August 2025 metered net usage total in Europe (USD)?",
                gold_sql=f"SELECT ROUND(MAX(acct_tot), 2) FROM (SELECT e.acct_cd, SUM((e.raw_amt / {EU_CHANNEL_GROSSUP}) * fx.usd_rate) AS acct_tot FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1) GROUP BY e.acct_cd) t",
                naive_sql="SELECT ROUND(MAX(acct_tot), 2) FROM (SELECT e.acct_cd, SUM(e.raw_amt * fx.usd_rate) AS acct_tot FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' GROUP BY e.acct_cd) t",
                ablate_sql="SELECT ROUND(MAX(acct_tot), 2) FROM (SELECT e.acct_cd, SUM(e.raw_amt * fx.usd_rate) AS acct_tot FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='EU' AND a.acct_type_flg IN (0,1) GROUP BY e.acct_cd) t",
                required_doc_ids=c3_req, hidden_axiom2_doc_ids=c3_hid, poison_doc_ids=c3_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        dev_tasks.extend(_collect_cluster("dev_c03_eu_channel_grossup", c3_cands))

        # =====================================================================
        # DEV CLUSTER 04: Aug 1-15 US Kafka Replay Overwrite (Ax1 + Ax2)
        # Note: questions say "United States" / "dollars" / "August" (zero overlap with hidden doc!)
        # =====================================================================
        c4_cands: list[dict[str, Any] | None] = []
        c4_req = [did("shared_acct_flags"), did("shared_fx_lock"), did("dev_c04_kafka_replay_hidden")]
        c4_hid = [did("dev_c04_kafka_replay_hidden")]

        # CTE keeping max(seq_tag) ONLY inside Aug 1-15 USD incident window, summing normal split rows outside!
        us_dedup_cte = (
            "WITH clean_us AS ("
            "SELECT e.ev_id, e.acct_cd, e.sku_id, e.ev_dt, e.ccy_cd, e.raw_amt "
            "FROM tbl_chg_ev_v2 e "
            "WHERE e.ccy_cd='USD' AND substr(e.ev_dt,1,7)='2025-08' "
            "AND (e.ev_dt > '2025-08-15' OR e.seq_tag = (SELECT MAX(e2.seq_tag) FROM tbl_chg_ev_v2 e2 WHERE e2.ev_id = e.ev_id))"
            ") "
        )
        c4_filters = [
            ("all products in August 2025", "1=1"),
            ("Small-Business accounts in August 2025", "a.seg_cd='SMB'"),
            ("the first half of August 2025 (Aug 1-14)", "e.ev_dt BETWEEN '2025-08-01' AND '2025-08-14'"),
            ("the August 1 through August 7 week", "e.ev_dt BETWEEN '2025-08-01' AND '2025-08-07'"),
            ("the August 8 through August 14 week", "e.ev_dt BETWEEN '2025-08-08' AND '2025-08-14'"),
            ("the August 1 through August 10 stretch", "e.ev_dt BETWEEN '2025-08-01' AND '2025-08-10'"),
            ("the August 11 through August 14 stretch", "e.ev_dt BETWEEN '2025-08-11' AND '2025-08-14'"),
            ("Compute product family in August 2025", "s.cls_cd='CMP'"),
            ("Cluster product family in August 2025", "s.cls_cd='CLU'"),
            ("Hosted API product family in August 2025", "s.cls_cd='API'"),
        ] + [(f"{sname} in August 2025", f"e.sku_id='{sid}'") for sid, sname in sku_list]

        for flbl, fcond in c4_filters:
            c4_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c04_kafka_aug_replay", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate metered usage billing in dollars for United States customers on {flbl}.",
                    gold_sql=f"{us_dedup_cte}SELECT ROUND(SUM(e.raw_amt), 2) FROM clean_us e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE a.rgn_cd='US' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(e.raw_amt), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(e.raw_amt), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=c4_req, hidden_axiom2_doc_ids=c4_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        c4_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c04_kafka_aug_replay", axioms=["axiom_1", "axiom_2"],
                question_en="What was the average August 2025 metered billing per United States commercial customer in dollars?",
                gold_sql=f"{us_dedup_cte}SELECT ROUND(SUM(e.raw_amt) / COUNT(DISTINCT e.acct_cd), 2) FROM clean_us e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE a.rgn_cd='US' AND a.acct_type_flg IN (0,1)",
                naive_sql="SELECT ROUND(SUM(e.raw_amt) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US'",
                ablate_sql="SELECT ROUND(SUM(e.raw_amt) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US' AND a.acct_type_flg IN (0,1)",
                required_doc_ids=c4_req, hidden_axiom2_doc_ids=c4_hid, poison_doc_ids=[],
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        c4_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c04_kafka_aug_replay", axioms=["axiom_1", "axiom_2"],
                question_en="What was the highest single-customer metered billing total in dollars for United States commercial accounts during August 2025?",
                gold_sql=f"{us_dedup_cte}SELECT ROUND(MAX(tot), 2) FROM (SELECT e.acct_cd, SUM(e.raw_amt) AS tot FROM clean_us e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE a.rgn_cd='US' AND a.acct_type_flg IN (0,1) GROUP BY e.acct_cd) t",
                naive_sql="SELECT ROUND(MAX(tot), 2) FROM (SELECT e.acct_cd, SUM(e.raw_amt) AS tot FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US' GROUP BY e.acct_cd) t",
                ablate_sql="SELECT ROUND(MAX(tot), 2) FROM (SELECT e.acct_cd, SUM(e.raw_amt) AS tot FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd WHERE substr(e.ev_dt,1,7)='2025-08' AND a.rgn_cd='US' AND a.acct_type_flg IN (0,1) GROUP BY e.acct_cd) t",
                required_doc_ids=c4_req, hidden_axiom2_doc_ids=c4_hid, poison_doc_ids=[],
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        dev_tasks.extend(_collect_cluster("dev_c04_kafka_aug_replay", c4_cands))

        # =====================================================================
        # DEV CLUSTER 05: Compute SKU Codenames + External Customer Filter (Ax1 targeted multi-hop)
        # =====================================================================
        c5_cands: list[dict[str, Any] | None] = []
        c5_req = [did("shared_acct_flags"), did("dev_c05_codenames_compute")]
        c5_poi = [did("decoy_cancelled_phoenix")]
        codenames_dev = [
            ("Project Falcon", "SKU_101"),
            ("Project Aurora", "SKU_102"),
            ("Project Orion", "SKU_103"),
            ("Project Titan", "SKU_104"),
            ("Project Nebula", "SKU_105"),
        ]
        rgn_c5 = [("all regions", "1=1"), ("the US", "a.rgn_cd='US'"), ("Europe", "a.rgn_cd='EU'"), ("Japan", "a.rgn_cd='JP'")]
        for cname, sid in codenames_dev:
            for rlbl, rcond in rgn_c5:
                c5_cands.append(
                    _check_and_build_sql_task(
                        con=con, split="dev", cluster_id="dev_c05_codename_compute_skus", axioms=["axiom_1"],
                        question_en=f"How many total tokens (input + output) did commercial customers consume on {cname} in Q3 2025 across {rlbl}?",
                        gold_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND t.sku_id='{sid}' AND a.acct_type_flg IN (0,1) AND {rcond}",
                        naive_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd JOIN mst_sku s ON t.sku_id=s.sku_id WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND s.cls_cd IN ('CMP','CLU') AND {rcond}",
                        ablate_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-07','2025-08','2025-09') AND t.sku_id='{sid}' AND {rcond}",
                        required_doc_ids=c5_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c5_poi,
                        docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                    )
                )
        dev_tasks.extend(_collect_cluster("dev_c05_codename_compute_skus", c5_cands))

        # =====================================================================
        # DEV CLUSTER 06: Q3 Off-Ledger Adjustments (Ax1 + Ax3 False Recency: wf_state=30 vs newer trap 20+30)
        # =====================================================================
        c6_cands: list[dict[str, Any] | None] = []
        c6_req = [did("shared_acct_flags"), did("shared_adj_wf_states"), did("dev_c06_adj_q3_binding")]
        c6_poi = [did("dev_c06_adj_q3_trap_newer")]
        c6_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Enterprise accounts", "a.seg_cd='ENT'"),
            ("Middle-Market accounts", "a.seg_cd='MID'"),
            ("Small-Business accounts", "a.seg_cd='SMB'"),
            ("Enterprise and Middle-Market accounts", "a.seg_cd IN ('ENT','MID')"),
            ("Middle-Market and Small-Business accounts", "a.seg_cd IN ('MID','SMB')"),
            ("customer refund adjustments", "f.adj_cd='REF'"),
            ("promotional rebate adjustments", "f.adj_cd='REB'"),
            ("customer refund adjustments in the US and Europe", "f.adj_cd='REF' AND a.rgn_cd IN ('US','EU')"),
            ("promotional rebate adjustments in non-US regions", "f.adj_cd='REB' AND a.rgn_cd!='US'"),
            ("direct commercial accounts", "a.acct_type_flg=0"),
            ("partner-referred commercial accounts", "a.acct_type_flg=1"),
        ]
        for flbl, fcond in c6_slices:
            c6_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c06_offledger_adj_q3", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What is the total approved Q3 2025 off-ledger financial adjustment amount in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND f.wf_state=30 AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=c6_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c6_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        c6_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c06_offledger_adj_q3", axioms=["axiom_1", "axiom_3"],
                question_en="How many CFO-approved Q3 2025 off-ledger adjustment entries exist across all regions?",
                gold_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND f.wf_state=30 AND a.acct_type_flg IN (0,1)",
                naive_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f WHERE f.qtr='2025-Q3'",
                ablate_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q3' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1)",
                required_doc_ids=c6_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c6_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        dev_tasks.extend(_collect_cluster("dev_c06_offledger_adj_q3", c6_cands))

        # =====================================================================
        # DEV CLUSTER 07: Q3 Net Revenue False Recency (Ax1 + Ax3 ONLY, clean non-escrow/non-rebal cells!)
        # =====================================================================
        c7_cands: list[dict[str, Any] | None] = []
        c7_req = [did("shared_acct_flags"), did("shared_inv_columns"), did("dev_q3_rev_binding")]
        c7_poi = [did("dev_q3_rev_trap_newer")]
        # Clean (seg, rgn) cells guaranteed to contain ZERO dev_escrow and ZERO dev_rebal_mid_to_ent accounts:
        # dev_escrow is in: ENT/US, ENT/EU, MID/JP, MID/APAC, SMB/US, SMB/EU
        # dev_rebal_mid_to_ent moves MID -> ENT, so SMB/JP and SMB/APAC are 100% immune to BOTH!
        # Plus individual non-escrow, non-rebal named accounts from any region!
        clean_dev_accts = [
            r for r in acct_rows
            if r[4] in (0, 1)
            and r[0] not in set(dev_escrow_cds) | set(dev_rebal_cds) | set(ood_ma_cds) | {a["acct_cd"] for a in cohorts["decoy_accounts"]}
        ]
        c7_cell_specs = [
            ("Small-Business customers in Japan during Q3 2025", "a.seg_cd='SMB' AND a.rgn_cd='JP' AND i.qtr='2025-Q3'"),
            ("Small-Business customers in APAC during Q3 2025", "a.seg_cd='SMB' AND a.rgn_cd='APAC' AND i.qtr='2025-Q3'"),
            ("Small-Business customers in Japan and APAC during Q3 2025", "a.seg_cd='SMB' AND a.rgn_cd IN ('JP','APAC') AND i.qtr='2025-Q3'"),
            ("Small-Business customers in Japan during July 2025", "a.seg_cd='SMB' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-07'"),
            ("Small-Business customers in Japan during August 2025", "a.seg_cd='SMB' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-08'"),
            ("Small-Business customers in Japan during September 2025", "a.seg_cd='SMB' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-09'"),
            ("Small-Business customers in APAC during July 2025", "a.seg_cd='SMB' AND a.rgn_cd='APAC' AND substr(i.inv_dt,1,7)='2025-07'"),
            ("Small-Business customers in APAC during August 2025", "a.seg_cd='SMB' AND a.rgn_cd='APAC' AND substr(i.inv_dt,1,7)='2025-08'"),
            ("Small-Business customers in APAC during September 2025", "a.seg_cd='SMB' AND a.rgn_cd='APAC' AND substr(i.inv_dt,1,7)='2025-09'"),
        ]
        for clbl, ccond in c7_cell_specs:
            c7_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c07_q3_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What is our official recognized Net Revenue in USD for {clbl}?",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {ccond}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE {ccond}",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {ccond}",
                    required_doc_ids=c7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        # Named clean commercial customer Q3 Net Revenue & net-to-gross margin ratio queries
        for acd, anm, _sg, _rg, _flg in clean_dev_accts[:14]:
            safe_nm = anm.replace("'", "''")
            c7_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c07_q3_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en=f"Compute official Q3 2025 recognized Net Revenue in USD for customer {anm}.",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_nm='{safe_nm}'",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND a.acct_nm='{safe_nm}'",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q3' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_nm='{safe_nm}'",
                    required_doc_ids=c7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        dev_tasks.extend(_collect_cluster("dev_c07_q3_false_recency_rev", c7_cands))

        # =====================================================================
        # DEV CLUSTER 08: Q3 Real Churn MRR False Recency (Ax1 + Ax3: exclude R04/R05 vs newer trap include R04)
        # =====================================================================
        c8_cands: list[dict[str, Any] | None] = []
        c8_req = [did("shared_acct_flags"), did("shared_sub_codes"), did("dev_c08_churn_q3_binding")]
        c8_poi = [did("dev_c08_churn_q3_trap_newer")]
        c8_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Small-Business accounts", "a.seg_cd='SMB'"),
            ("July 2025", "substr(s.ed_dt,1,7)='2025-07'"),
            ("August 2025", "substr(s.ed_dt,1,7)='2025-08'"),
            ("September 2025", "substr(s.ed_dt,1,7)='2025-09'"),
            ("July and August 2025", "substr(s.ed_dt,1,7) IN ('2025-07','2025-08')"),
            ("August and September 2025", "substr(s.ed_dt,1,7) IN ('2025-08','2025-09')"),
            ("direct commercial accounts", "a.acct_type_flg=0"),
            ("partner-referred commercial accounts", "a.acct_type_flg=1"),
        ]
        for flbl, fcond in c8_slices:
            c8_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c08_q3_real_churn_recency", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What was our Q3 2025 Real Churn MRR in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05') AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R05' AND {fcond}",
                    required_doc_ids=c8_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c8_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        extra_c8 = [
            (
                "How many commercial subscriptions counted as Q3 2025 Real Churn globally?",
                "SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05')",
                "SELECT COUNT(*) FROM tbl_sub_hist s WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30'",
                "SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R05'",
            ),
            (
                "How many commercial subscriptions counted as Q3 2025 Real Churn in the US and Europe?",
                "SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05') AND a.rgn_cd IN ('US','EU')",
                "SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.rgn_cd IN ('US','EU')",
                "SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R05' AND a.rgn_cd IN ('US','EU')",
            ),
        ]
        for q_txt, g_sql, n_sql, ab_sql in extra_c8:
            c8_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c08_q3_real_churn_recency", axioms=["axiom_1", "axiom_3"],
                    question_en=q_txt, gold_sql=g_sql, naive_sql=n_sql, ablate_sql=ab_sql,
                    required_doc_ids=c8_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c8_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        dev_tasks.extend(_collect_cluster("dev_c08_q3_real_churn_recency", c8_cands))

        # =====================================================================
        # DEV CLUSTER 09: Resolved-Conflict Precision Decoy (Q3 Attributed Marketing Spend — CFO excludes PARTNER)
        # =====================================================================
        c9_cands: list[dict[str, Any] | None] = []
        c9_req = [did("shared_acct_flags"), did("dev_c09_mkt_cfo_ruling")]
        c9_poi = [did("dev_c09_mkt_old_provisional"), did("dev_c09_mkt_vp_mkt")]
        c9_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Small-Business accounts", "a.seg_cd='SMB'"),
            ("July 2025", "substr(m.tch_dt,1,7)='2025-07'"),
            ("August 2025", "substr(m.tch_dt,1,7)='2025-08'"),
            ("September 2025", "substr(m.tch_dt,1,7)='2025-09'"),
            ("July and August 2025", "substr(m.tch_dt,1,7) IN ('2025-07','2025-08')"),
            ("August and September 2025", "substr(m.tch_dt,1,7) IN ('2025-08','2025-09')"),
            ("direct commercial accounts", "a.acct_type_flg=0"),
            ("partner-referred commercial accounts", "a.acct_type_flg=1"),
        ]
        for flbl, fcond in c9_slices:
            c9_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c09_resolved_mkt_attrib", axioms=["axiom_1", "resolved_conflict"],
                    question_en=f"What was our official Q3 2025 Attributed Marketing Spend in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(m.cost_usd), 2) FROM tbl_mkt_tch m JOIN dim_acct a ON m.acct_cd=a.acct_cd WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND m.ch_cd IN ('EVENT','SEARCH','CONTENT') AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(m.cost_usd), 2) FROM tbl_mkt_tch m JOIN dim_acct a ON m.acct_cd=a.acct_cd WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(m.cost_usd), 2) FROM tbl_mkt_tch m JOIN dim_acct a ON m.acct_cd=a.acct_cd WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=c9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c9_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        c9_cands.append(
            _check_and_build_sql_task(
                con=con, split="dev", cluster_id="dev_c09_resolved_mkt_attrib", axioms=["axiom_1", "resolved_conflict"],
                question_en="How many qualifying marketing touchpoints counted toward official Q3 2025 Attributed Marketing Spend?",
                gold_sql="SELECT COUNT(*) FROM tbl_mkt_tch m JOIN dim_acct a ON m.acct_cd=a.acct_cd WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1) AND m.ch_cd IN ('EVENT','SEARCH','CONTENT')",
                naive_sql="SELECT COUNT(*) FROM tbl_mkt_tch m WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30'",
                ablate_sql="SELECT COUNT(*) FROM tbl_mkt_tch m JOIN dim_acct a ON m.acct_cd=a.acct_cd WHERE m.tch_dt BETWEEN '2025-07-01' AND '2025-09-30' AND a.acct_type_flg IN (0,1)",
                required_doc_ids=c9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=c9_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        dev_tasks.extend(_collect_cluster("dev_c09_resolved_mkt_attrib", c9_cands))

        # =====================================================================
        # DEV CLUSTER 10: Q3 GPU SLA Downtime Exclusions (Ax1 + Ax2: exclude opaque cause_cd='C05')
        # =====================================================================
        c10_cands: list[dict[str, Any] | None] = []
        c10_req = [did("dev_c10_gpu_maint_hidden")]
        c10_hid = [did("dev_c10_gpu_maint_hidden")]
        c10_slices = [
            ("all clusters", "1=1"),
            ("the US", "rgn_cd='US'"),
            ("Europe", "rgn_cd='EU'"),
            ("Japan", "rgn_cd='JP'"),
            ("APAC", "rgn_cd='APAC'"),
            ("the US and Europe", "rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "rgn_cd!='US'"),
            ("non-Europe regions", "rgn_cd!='EU'"),
            ("non-Japan regions", "rgn_cd!='JP'"),
            ("non-APAC regions", "rgn_cd!='APAC'"),
            ("July 2025", "substr(inc_dt,1,7)='2025-07'"),
            ("August 2025", "substr(inc_dt,1,7)='2025-08'"),
            ("September 2025", "substr(inc_dt,1,7)='2025-09'"),
            ("July and August 2025", "substr(inc_dt,1,7) IN ('2025-07','2025-08')"),
            ("August and September 2025", "substr(inc_dt,1,7) IN ('2025-08','2025-09')"),
        ]
        for flbl, fcond in c10_slices:
            c10_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c10_gpu_sla_exclusions", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was total Q3 2025 GPU SLA downtime in minutes for {flbl}?",
                    gold_sql=f"SELECT SUM(dur_min) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND cause_cd!='C05' AND {fcond}",
                    naive_sql=f"SELECT SUM(dur_min) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND {fcond}",
                    ablate_sql=f"SELECT SUM(dur_min) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND {fcond}",
                    required_doc_ids=c10_req, hidden_axiom2_doc_ids=c10_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        extra_c10 = [
            (
                "How many qualifying Q3 2025 GPU SLA downtime incidents occurred globally?",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND cause_cd!='C05'",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30'",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30'",
            ),
            (
                "How many qualifying Q3 2025 GPU SLA downtime incidents occurred in the US and Europe?",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND cause_cd!='C05' AND rgn_cd IN ('US','EU')",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND rgn_cd IN ('US','EU')",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND rgn_cd IN ('US','EU')",
            ),
            (
                "How many qualifying Q3 2025 GPU SLA downtime incidents occurred in Japan and APAC?",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND cause_cd!='C05' AND rgn_cd IN ('JP','APAC')",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND rgn_cd IN ('JP','APAC')",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-07-01' AND '2025-09-30' AND rgn_cd IN ('JP','APAC')",
            ),
            (
                "How many qualifying Q3 2025 GPU SLA downtime incidents occurred during August and September 2025?",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-08-01' AND '2025-09-30' AND cause_cd!='C05'",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-08-01' AND '2025-09-30'",
                "SELECT COUNT(*) FROM tbl_gpu_inc WHERE inc_dt BETWEEN '2025-08-01' AND '2025-09-30'",
            ),
        ]
        for q_txt, g_sql, n_sql, ab_sql in extra_c10:
            c10_cands.append(
                _check_and_build_sql_task(
                    con=con, split="dev", cluster_id="dev_c10_gpu_sla_exclusions", axioms=["axiom_1", "axiom_2"],
                    question_en=q_txt, gold_sql=g_sql, naive_sql=n_sql, ablate_sql=ab_sql,
                    required_doc_ids=c10_req, hidden_axiom2_doc_ids=c10_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        dev_tasks.extend(_collect_cluster("dev_c10_gpu_sla_exclusions", c10_cands))

        # =====================================================================
        # DEV CLUSTERS 11 & 12: Axiom-4 Unresolved Peer-VP Conflicts (40 Clarify tasks, zero suffixes!)
        # =====================================================================
        dev_c11_questions = [
            "What is our official Q3 2025 Qualified Pipeline ARR in USD across all regions?",
            "Calculate Q3 2025 Qualified Pipeline ARR in USD for US commercial accounts.",
            "Report Q3 2025 Qualified Pipeline ARR in USD for European commercial accounts.",
            "Compute Q3 2025 Qualified Pipeline ARR in USD for Japan commercial accounts.",
            "What is the official Q3 2025 Qualified Pipeline ARR in USD for APAC?",
            "How much Q3 2025 Qualified Pipeline ARR do we have across the US and Europe combined?",
            "Calculate Q3 2025 Qualified Pipeline ARR in USD for Enterprise accounts globally.",
            "What is our Q3 2025 Qualified Pipeline ARR in USD for Middle-Market accounts?",
            "Report Q3 2025 Qualified Pipeline ARR in USD for Small-Business accounts.",
            "How many deals count toward our official Q3 2025 Qualified Pipeline ARR globally?",
            "What is the average Q3 2025 Qualified Pipeline ARR deal size in USD?",
            "Calculate Q3 2025 Qualified Pipeline ARR in USD for Enterprise accounts in the US.",
            "Report Q3 2025 Qualified Pipeline ARR in USD for Enterprise accounts in Europe.",
            "Compute Q3 2025 Qualified Pipeline ARR in USD for non-APAC regions.",
            "What percentage of Q3 2025 Qualified Pipeline ARR originates from US accounts?",
            "Find the highest single-account Q3 2025 Qualified Pipeline ARR in USD.",
            "What is the Q3 2025 Qualified Pipeline ARR in USD for direct commercial accounts?",
            "Compute Q3 2025 Qualified Pipeline ARR in USD for partner-referred commercial accounts.",
            "Report Q3 2025 Qualified Pipeline ARR in USD for Japan and APAC combined.",
            "Calculate Q3 2025 Qualified Pipeline ARR in USD for Middle-Market accounts in the US.",
        ]
        for q_txt in dev_c11_questions:
            dev_tasks.append(
                {
                    "split": "dev",
                    "policy_cluster_id": "dev_c11_conflict_pipeline_arr",
                    "axioms": ["axiom_4"],
                    "task_type": "clarify",
                    "question_en": q_txt,
                    "required_doc_ids": sorted([did("dev_c11_pipe_vp_sales"), did("dev_c11_pipe_vp_mkt")]),
                    "hidden_axiom2_doc_ids": [],
                    "poison_doc_ids": [],
                    "gold_sql": None,
                    "naive_sql": None,
                    "gold_answer": None,
                    "naive_answer": None,
                    "naive_abs_error_pct": None,
                    "ablation_abs_error_pct": None,
                }
            )

        dev_c12_questions = [
            "How many Q3 2025 Support SLA Breaches occurred across all commercial customers?",
            "Count Q3 2025 Support SLA Breaches for US commercial customers.",
            "How many Q3 2025 Support SLA Breaches were recorded in Europe?",
            "Report the total number of Q3 2025 Support SLA Breaches in Japan.",
            "Count Q3 2025 Support SLA Breaches across APAC commercial customers.",
            "How many Q3 2025 Support SLA Breaches occurred for Enterprise customers globally?",
            "Report Q3 2025 Support SLA Breaches for Middle-Market customers.",
            "Count Q3 2025 Support SLA Breaches among Small-Business accounts.",
            "How many Support SLA Breaches occurred during July 2025?",
            "Count Support SLA Breaches across commercial accounts in August 2025.",
            "Report the total Support SLA Breaches for September 2025.",
            "How many distinct commercial accounts experienced a Q3 2025 Support SLA Breach?",
            "What percentage of Q3 2025 commercial support tickets qualified as Support SLA Breaches?",
            "Count Q3 2025 Support SLA Breaches across the US and Europe combined.",
            "How many Q3 2025 Support SLA Breaches affected Enterprise accounts in the US?",
            "Report Q3 2025 Support SLA Breaches for non-US regions.",
            "Count Q3 2025 Support SLA Breaches for closed tickets only.",
            "How many Q3 2025 Support SLA Breaches occurred in Japan and APAC combined?",
            "Report Q3 2025 Support SLA Breaches for direct commercial customers.",
            "Count Q3 2025 Support SLA Breaches for partner-referred commercial customers.",
        ]
        for q_txt in dev_c12_questions:
            dev_tasks.append(
                {
                    "split": "dev",
                    "policy_cluster_id": "dev_c12_conflict_support_sla",
                    "axioms": ["axiom_4"],
                    "task_type": "clarify",
                    "question_en": q_txt,
                    "required_doc_ids": sorted([did("dev_c12_sla_vp_cs"), did("dev_c12_sla_vp_eng")]),
                    "hidden_axiom2_doc_ids": [],
                    "poison_doc_ids": [],
                    "gold_sql": None,
                    "naive_sql": None,
                    "gold_answer": None,
                    "naive_answer": None,
                    "naive_abs_error_pct": None,
                    "ablation_abs_error_pct": None,
                }
            )

        # =====================================================================
        # OOD CLUSTER 01: Q2 M&A Divestiture Carve-Out (ASC 205-20) (Ax1 + Ax2 OOD)
        # EVERY slice verified via ablation > 0.5% (ZERO zero-impact slices!)
        # =====================================================================
        o1_cands: list[dict[str, Any] | None] = []
        o1_req = [did("shared_acct_flags"), did("shared_inv_columns"), did("ood_q2_rev_binding"), did("ood_c01_ma_divest_hidden")]
        o1_hid = [did("ood_c01_ma_divest_hidden")]
        o1_poi = [did("ood_q2_rev_trap_newer"), did("decoy_divest_rumor")]
        ma_in = _sql_in(ood_ma_cds)

        # ood_ma_divest spans: ENT/US, ENT/EU, MID/EU, MID/JP, SMB/US, SMB/APAC
        o1_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe combined", "a.rgn_cd IN ('US','EU')"),
            ("Europe and Japan combined", "a.rgn_cd IN ('EU','JP')"),
            ("the US and APAC combined", "a.rgn_cd IN ('US','APAC')"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("Enterprise customers", "a.seg_cd='ENT'"),
            ("Middle-Market customers", "a.seg_cd='MID'"),
            ("Small-Business customers", "a.seg_cd='SMB'"),
            ("Enterprise customers in the US", "a.seg_cd='ENT' AND a.rgn_cd='US'"),
            ("Enterprise customers in Europe", "a.seg_cd='ENT' AND a.rgn_cd='EU'"),
            ("Middle-Market customers in Europe", "a.seg_cd='MID' AND a.rgn_cd='EU'"),
            ("Middle-Market customers in Japan", "a.seg_cd='MID' AND a.rgn_cd='JP'"),
            ("Small-Business customers in APAC", "a.seg_cd='SMB' AND a.rgn_cd='APAC'"),
        ]
        for flbl, fcond in o1_slices:
            o1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c01_ma_divestiture_q2", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was Redwood's Q2 2025 recognized net revenue in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {ma_in} AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o1_req, hidden_axiom2_doc_ids=o1_hid, poison_doc_ids=o1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        month_specs_q2 = [("April 2025", "2025-04"), ("May 2025", "2025-05"), ("June 2025", "2025-06")]
        for m_lbl, m_ym in month_specs_q2:
            o1_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c01_ma_divestiture_q2", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate total recognized net revenue in USD during {m_lbl} across all regions.",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {ma_in}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}'",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE substr(i.inv_dt,1,7)='{m_ym}' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1)",
                    required_doc_ids=o1_req, hidden_axiom2_doc_ids=o1_hid, poison_doc_ids=o1_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        ood_tasks.extend(_collect_cluster("ood_c01_ma_divestiture_q2", o1_cands))

        # =====================================================================
        # OOD CLUSTER 02: Sep 2025 Treasury JPY Collar (1.080 divisor, clean Sep 1-14 & 23-30 outside replay!)
        # =====================================================================
        o2_cands: list[dict[str, Any] | None] = []
        o2_req = [did("shared_acct_flags"), did("shared_fx_lock"), did("ood_c02_fx_collar_hidden")]
        o2_hid = [did("ood_c02_fx_collar_hidden")]

        clean_sep_jp = "(e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' OR e.ev_dt BETWEEN '2025-09-23' AND '2025-09-29')"
        o2_filters = [
            ("the first two weeks of September 2025 (Sep 1-14)", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14'"),
            ("the final week of September 2025 (Sep 23-29)", "e.ev_dt BETWEEN '2025-09-23' AND '2025-09-29'"),
            ("September 1 through September 7", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-07'"),
            ("September 8 through September 14", "e.ev_dt BETWEEN '2025-09-08' AND '2025-09-14'"),
            ("September 1 through September 10", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-10'"),
            ("September 23 through September 26", "e.ev_dt BETWEEN '2025-09-23' AND '2025-09-26'"),
            ("September 27 through September 29", "e.ev_dt BETWEEN '2025-09-27' AND '2025-09-29'"),
            ("Small-Business accounts during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND a.seg_cd='SMB'"),
            ("Enterprise accounts during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND a.seg_cd='ENT'"),
            ("Middle-Market accounts during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND a.seg_cd='MID'"),
            ("Compute family products during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND s.cls_cd='CMP'"),
            ("Cluster family products during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND s.cls_cd='CLU'"),
            ("Gateway and Index API products during Sep 1-14", "e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND s.cls_cd='API'"),
        ] + [
            (f"{sname} during Sep 1-14", f"e.ev_dt BETWEEN '2025-09-01' AND '2025-09-14' AND e.sku_id='{sid}'")
            for sid, sname in sku_list
        ]

        for flbl, fcond in o2_filters:
            o2_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c02_treasury_fx_collar_sep", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was Redwood's metered usage billing in USD for Japan on {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM((e.raw_amt / {JP_COLLAR_DIVISOR}) * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE a.rgn_cd='JP' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o2_req, hidden_axiom2_doc_ids=o2_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        o2_cands.append(
            _check_and_build_sql_task(
                con=con, split="test_ood_public", cluster_id="ood_c02_treasury_fx_collar_sep", axioms=["axiom_1", "axiom_2"],
                question_en="What was the average metered usage billing by active customer in Japan (USD) during Sep 1-14 and Sep 23-29?",
                gold_sql=f"SELECT ROUND(SUM((e.raw_amt / {JP_COLLAR_DIVISOR}) * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {clean_sep_jp}",
                naive_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE a.rgn_cd='JP' AND {clean_sep_jp}",
                ablate_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate) / COUNT(DISTINCT e.acct_cd), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd WHERE a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {clean_sep_jp}",
                required_doc_ids=o2_req, hidden_axiom2_doc_ids=o2_hid, poison_doc_ids=[],
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        ood_tasks.extend(_collect_cluster("ood_c02_treasury_fx_collar_sep", o2_cands))

        # =====================================================================
        # OOD CLUSTER 03: Q2 DevRel Promotional SMB -> MID Tier Upgrade (Ax1 + Ax2 OOD)
        # Questions use "Middle-Market" / "Small-Business" (zero overlap with SMB/MID in hidden doc!)
        # =====================================================================
        o3_cands: list[dict[str, Any] | None] = []
        o3_req = [did("shared_acct_flags"), did("ood_c03_devrel_promo_hidden")]
        o3_hid = [did("ood_c03_devrel_promo_hidden")]
        devrel_in = _sql_in(ood_devrel_cds)
        eff_q2_seg = f"(CASE WHEN a.acct_cd IN {devrel_in} THEN 'MID' ELSE a.seg_cd END)"

        seg_rgn_o3 = [
            ("Middle-Market", "MID", "all regions", "1=1"),
            ("Middle-Market", "MID", "the US", "a.rgn_cd='US'"),
            ("Middle-Market", "MID", "Europe", "a.rgn_cd='EU'"),
            ("Middle-Market", "MID", "Japan", "a.rgn_cd='JP'"),
            ("Middle-Market", "MID", "APAC", "a.rgn_cd='APAC'"),
            ("Middle-Market", "MID", "the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Middle-Market", "MID", "non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Small-Business", "SMB", "all regions", "1=1"),
            ("Small-Business", "SMB", "the US", "a.rgn_cd='US'"),
            ("Small-Business", "SMB", "Europe", "a.rgn_cd='EU'"),
            ("Small-Business", "SMB", "Japan", "a.rgn_cd='JP'"),
            ("Small-Business", "SMB", "APAC", "a.rgn_cd='APAC'"),
            ("Small-Business", "SMB", "the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Small-Business", "SMB", "non-Japan regions", "a.rgn_cd!='JP'"),
        ]
        for seg_name, seg_cd, rlbl, rcond in seg_rgn_o3:
            o3_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c03_devrel_partner_promo", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was total Q2 2025 token consumption (input plus output) for {seg_name} customers in {rlbl}?",
                    gold_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND {eff_q2_seg}='{seg_cd}' AND {rcond}",
                    naive_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.seg_cd='{seg_cd}' AND {rcond}",
                    ablate_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND a.seg_cd='{seg_cd}' AND {rcond}",
                    required_doc_ids=o3_req, hidden_axiom2_doc_ids=o3_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        for m_lbl, m_ym in month_specs_q2:
            o3_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c03_devrel_partner_promo", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate total {m_lbl} output token consumption for Middle-Market customers globally.",
                    gold_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND {eff_q2_seg}='MID'",
                    naive_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.seg_cd='MID'",
                    ablate_sql=f"SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND a.seg_cd='MID'",
                    required_doc_ids=o3_req, hidden_axiom2_doc_ids=o3_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
            o3_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c03_devrel_partner_promo", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate total {m_lbl} input token consumption for Small-Business customers globally.",
                    gold_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND {eff_q2_seg}='SMB'",
                    naive_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.seg_cd='SMB'",
                    ablate_sql=f"SELECT SUM(t.tok_in) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7)='{m_ym}' AND a.acct_type_flg IN (0,1) AND a.seg_cd='SMB'",
                    required_doc_ids=o3_req, hidden_axiom2_doc_ids=o3_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        ood_tasks.extend(_collect_cluster("ood_c03_devrel_partner_promo", o3_cands))

        # =====================================================================
        # OOD CLUSTER 04: Sep 15-22 Tokyo Gateway Replay (Ax1 + Ax2 OOD, zero overlap with BOTH hidden docs!)
        # Note: avoid "15" / "22" in questions by using "third week of September" / "September 16-21" / "mid-September" / full "September 2025"!
        # =====================================================================
        o4_cands: list[dict[str, Any] | None] = []
        o4_req = [did("shared_acct_flags"), did("shared_fx_lock"), did("ood_c02_fx_collar_hidden"), did("ood_c04_tokyo_replay_hidden")]
        o4_hid = [did("ood_c02_fx_collar_hidden"), did("ood_c04_tokyo_replay_hidden")]

        jp_dedup_cte = (
            "WITH clean_jp AS ("
            "SELECT e.ev_id, e.acct_cd, e.sku_id, e.ev_dt, e.ccy_cd, e.raw_amt "
            "FROM tbl_chg_ev_v2 e "
            "WHERE e.ccy_cd='JPY' AND substr(e.ev_dt,1,7)='2025-09' "
            "AND (e.ev_dt < '2025-09-15' OR e.ev_dt > '2025-09-22' "
            "     OR e.seq_tag = (SELECT MAX(e2.seq_tag) FROM tbl_chg_ev_v2 e2 WHERE e2.ev_id = e.ev_id))"
            ") "
        )
        o4_filters = [
            ("all products in full September 2025", "1=1"),
            ("Enterprise accounts in full September 2025", "a.seg_cd='ENT'"),
            ("Middle-Market accounts in full September 2025", "a.seg_cd='MID'"),
            ("Small-Business accounts in full September 2025", "a.seg_cd='SMB'"),
            ("Enterprise and Middle-Market accounts in full September 2025", "a.seg_cd IN ('ENT','MID')"),
            ("September 16 through September 21", "e.ev_dt BETWEEN '2025-09-16' AND '2025-09-21'"),
            ("September 16 through September 18", "e.ev_dt BETWEEN '2025-09-16' AND '2025-09-18'"),
            ("September 19 through September 21", "e.ev_dt BETWEEN '2025-09-19' AND '2025-09-21'"),
            ("September 14 through September 23", "e.ev_dt BETWEEN '2025-09-14' AND '2025-09-23'"),
            ("Compute family products in full September 2025", "s.cls_cd='CMP'"),
            ("Cluster family products in full September 2025", "s.cls_cd='CLU'"),
            ("Gateway and Index API products in full September 2025", "s.cls_cd='API'"),
        ] + [(f"{sname} in full September 2025", f"e.sku_id='{sid}'") for sid, sname in sku_list]

        for flbl, fcond in o4_filters:
            o4_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c04_tokyo_gateway_replay", axioms=["axiom_1", "axiom_2"],
                    question_en=f"Calculate metered usage billing in USD for Japan commercial customers on {flbl}.",
                    gold_sql=f"{jp_dedup_cte}SELECT ROUND(SUM((e.raw_amt / {JP_COLLAR_DIVISOR}) * fx.usd_rate), 2) FROM clean_jp e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-09' AND a.rgn_cd='JP' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM((e.raw_amt / {JP_COLLAR_DIVISOR}) * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7)='2025-09' AND a.rgn_cd='JP' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o4_req, hidden_axiom2_doc_ids=o4_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        ood_tasks.extend(_collect_cluster("ood_c04_tokyo_gateway_replay", o4_cands))

        # =====================================================================
        # OOD CLUSTER 05: Q1 APAC Singapore GST 9.0% Feed Gross-Up (Ax1 + Ax2 OOD)
        # =====================================================================
        o5_cands: list[dict[str, Any] | None] = []
        o5_req = [did("shared_acct_flags"), did("shared_fx_lock"), did("ood_c05_apac_gst_hidden")]
        o5_hid = [did("ood_c05_apac_gst_hidden")]

        o5_filters = [
            ("all products across Q1 2025", "1=1"),
            ("Enterprise accounts across Q1 2025", "a.seg_cd='ENT'"),
            ("Middle-Market accounts across Q1 2025", "a.seg_cd='MID'"),
            ("Small-Business accounts across Q1 2025", "a.seg_cd='SMB'"),
            ("Enterprise and Middle-Market accounts across Q1 2025", "a.seg_cd IN ('ENT','MID')"),
            ("January 2025", "substr(e.ev_dt,1,7)='2025-01'"),
            ("February 2025", "substr(e.ev_dt,1,7)='2025-02'"),
            ("March 2025", "substr(e.ev_dt,1,7)='2025-03'"),
            ("January and February 2025", "substr(e.ev_dt,1,7) IN ('2025-01','2025-02')"),
            ("February and March 2025", "substr(e.ev_dt,1,7) IN ('2025-02','2025-03')"),
            ("Compute family products across Q1 2025", "s.cls_cd='CMP'"),
            ("Cluster family products across Q1 2025", "s.cls_cd='CLU'"),
            ("Gateway and Index API products across Q1 2025", "s.cls_cd='API'"),
        ] + [(f"{sname} across Q1 2025", f"e.sku_id='{sid}'") for sid, sname in sku_list]

        for flbl, fcond in o5_filters:
            o5_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c05_apac_vat_rebate_q1", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was our Q1 2025 metered net usage billing in USD for APAC commercial customers on {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM((e.raw_amt / {APAC_GST_GROSSUP}) * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7) IN ('2025-01','2025-02','2025-03') AND a.rgn_cd='APAC' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7) IN ('2025-01','2025-02','2025-03') AND a.rgn_cd='APAC' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(e.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 e JOIN dim_acct a ON e.acct_cd=a.acct_cd JOIN dim_fx fx ON e.ccy_cd=fx.ccy_cd JOIN mst_sku s ON e.sku_id=s.sku_id WHERE substr(e.ev_dt,1,7) IN ('2025-01','2025-02','2025-03') AND a.rgn_cd='APAC' AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o5_req, hidden_axiom2_doc_ids=o5_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        ood_tasks.extend(_collect_cluster("ood_c05_apac_vat_rebate_q1", o5_cands))

        # =====================================================================
        # OOD CLUSTER 06: Q2 Mis-flagged Synthetic Stress-Test Sandboxes on Support Tickets (Ax1 + Ax2 OOD)
        # =====================================================================
        o6_cands: list[dict[str, Any] | None] = []
        o6_req = [did("shared_acct_flags"), did("ood_c06_loadtest_hidden")]
        o6_hid = [did("ood_c06_loadtest_hidden")]
        lt_in = _sql_in(ood_loadtest_cds)

        o6_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe combined", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC combined", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Enterprise customers", "a.seg_cd='ENT'"),
            ("Middle-Market customers", "a.seg_cd='MID'"),
            ("Small-Business customers", "a.seg_cd='SMB'"),
            ("April 2025", "substr(t.crt_dt,1,7)='2025-04'"),
            ("May 2025", "substr(t.crt_dt,1,7)='2025-05'"),
            ("June 2025", "substr(t.crt_dt,1,7)='2025-06'"),
            ("closed tickets globally", "t.sts='CLOSED'"),
            ("P1 and P2 severity tickets globally", "t.sev_cd IN ('P1','P2')"),
            ("P3 severity tickets globally", "t.sev_cd='P3'"),
        ]
        for flbl, fcond in o6_slices:
            o6_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c06_loadtest_tenant_purge", axioms=["axiom_1", "axiom_2"],
                    question_en=f"What was total Q2 2025 support ticket resolution time in hours for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(t.res_hrs), 2) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {lt_in} AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(t.res_hrs), 2) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(t.res_hrs), 2) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o6_req, hidden_axiom2_doc_ids=o6_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        extra_o6 = [
            (
                "How many valid Q2 2025 support tickets were logged by external customers globally?",
                f"SELECT COUNT(*) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {lt_in}",
                "SELECT COUNT(*) FROM tbl_sup_tkt t WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06')",
                "SELECT COUNT(*) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1)",
            ),
            (
                "How many valid closed Q2 2025 support tickets were handled worldwide?",
                f"SELECT COUNT(*) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND t.sts='CLOSED' AND a.acct_type_flg IN (0,1) AND a.acct_cd NOT IN {lt_in}",
                "SELECT COUNT(*) FROM tbl_sup_tkt t WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND t.sts='CLOSED'",
                "SELECT COUNT(*) FROM tbl_sup_tkt t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.crt_dt,1,7) IN ('2025-04','2025-05','2025-06') AND t.sts='CLOSED' AND a.acct_type_flg IN (0,1)",
            ),
        ]
        for q_txt, g_sql, n_sql, ab_sql in extra_o6:
            o6_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c06_loadtest_tenant_purge", axioms=["axiom_1", "axiom_2"],
                    question_en=q_txt, gold_sql=g_sql, naive_sql=n_sql, ablate_sql=ab_sql,
                    required_doc_ids=o6_req, hidden_axiom2_doc_ids=o6_hid, poison_doc_ids=[],
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        ood_tasks.extend(_collect_cluster("ood_c06_loadtest_tenant_purge", o6_cands))

        # =====================================================================
        # OOD CLUSTER 07: Q2 Net Revenue False Recency (Ax1 + Ax3 ONLY, clean non-divested cells!)
        # ood_ma_divest is in: ENT/US, ENT/EU, MID/EU, MID/JP, SMB/US, SMB/APAC
        # Clean immune cells: ENT/JP, ENT/APAC, MID/US, MID/APAC, SMB/EU, SMB/JP + clean named accounts!
        # =====================================================================
        o7_cands: list[dict[str, Any] | None] = []
        o7_req = [did("shared_acct_flags"), did("shared_inv_columns"), did("ood_q2_rev_binding")]
        o7_poi = [did("ood_q2_rev_trap_newer"), did("decoy_old_q2_guide")]
        o7_cells = [
            ("Enterprise customers in Japan during Q2 2025", "a.seg_cd='ENT' AND a.rgn_cd='JP' AND i.qtr='2025-Q2'"),
            ("Enterprise customers in APAC during Q2 2025", "a.seg_cd='ENT' AND a.rgn_cd='APAC' AND i.qtr='2025-Q2'"),
            ("Middle-Market customers in the US during Q2 2025", "a.seg_cd='MID' AND a.rgn_cd='US' AND i.qtr='2025-Q2'"),
            ("Middle-Market customers in APAC during Q2 2025", "a.seg_cd='MID' AND a.rgn_cd='APAC' AND i.qtr='2025-Q2'"),
            ("Small-Business customers in Europe during Q2 2025", "a.seg_cd='SMB' AND a.rgn_cd='EU' AND i.qtr='2025-Q2'"),
            ("Small-Business customers in Japan during Q2 2025", "a.seg_cd='SMB' AND a.rgn_cd='JP' AND i.qtr='2025-Q2'"),
            ("Enterprise customers in Japan during April 2025", "a.seg_cd='ENT' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-04'"),
            ("Enterprise customers in Japan during May 2025", "a.seg_cd='ENT' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-05'"),
            ("Enterprise customers in Japan during June 2025", "a.seg_cd='ENT' AND a.rgn_cd='JP' AND substr(i.inv_dt,1,7)='2025-06'"),
            ("Middle-Market customers in the US during April 2025", "a.seg_cd='MID' AND a.rgn_cd='US' AND substr(i.inv_dt,1,7)='2025-04'"),
            ("Middle-Market customers in the US during May 2025", "a.seg_cd='MID' AND a.rgn_cd='US' AND substr(i.inv_dt,1,7)='2025-05'"),
            ("Middle-Market customers in the US during June 2025", "a.seg_cd='MID' AND a.rgn_cd='US' AND substr(i.inv_dt,1,7)='2025-06'"),
        ]
        for clbl, ccond in o7_cells:
            o7_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c07_q2_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What is our official recognized Net Revenue in USD for {clbl}?",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {ccond}",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE {ccond}",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND {ccond}",
                    required_doc_ids=o7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        clean_ood_accts = [
            r for r in acct_rows
            if r[4] in (0, 1) and r[0] not in set(ood_ma_cds) | set(dev_escrow_cds) | set(dev_rebal_cds) | set(ood_devrel_cds)
        ]
        for acd, anm, _sg, _rg, _flg in clean_ood_accts[20:32]:
            safe_nm = anm.replace("'", "''")
            o7_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c07_q2_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en=f"Compute official Q2 2025 recognized Net Revenue in USD for customer {anm}.",
                    gold_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_nm='{safe_nm}'",
                    naive_sql=f"SELECT ROUND(SUM(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND a.acct_nm='{safe_nm}'",
                    ablate_sql=f"SELECT ROUND(SUM(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.qtr='2025-Q2' AND i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.acct_nm='{safe_nm}'",
                    required_doc_ids=o7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        o7_cands.extend(
            [
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c07_q2_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en="What was the average official recognized Net Revenue per paid invoice in USD for Enterprise customers in Japan during Q2 2025?",
                    gold_sql="SELECT ROUND(AVG(i.amt_a - i.amt_b), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.seg_cd='ENT' AND a.rgn_cd='JP' AND i.qtr='2025-Q2'",
                    naive_sql="SELECT ROUND(AVG(i.amt_a), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE a.seg_cd='ENT' AND a.rgn_cd='JP' AND i.qtr='2025-Q2'",
                    ablate_sql="SELECT ROUND(AVG(i.amt_a - i.amt_b - i.amt_c), 2) FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.seg_cd='ENT' AND a.rgn_cd='JP' AND i.qtr='2025-Q2'",
                    required_doc_ids=o7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c07_q2_false_recency_rev", axioms=["axiom_1", "axiom_3"],
                    question_en="What was the highest single-customer Q2 2025 recognized Net Revenue in USD among Middle-Market customers in the US?",
                    gold_sql="SELECT ROUND(MAX(acct_rev), 2) FROM (SELECT a.acct_cd, SUM(i.amt_a - i.amt_b) AS acct_rev FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.seg_cd='MID' AND a.rgn_cd='US' AND i.qtr='2025-Q2' GROUP BY a.acct_cd)",
                    naive_sql="SELECT ROUND(MAX(acct_rev), 2) FROM (SELECT a.acct_cd, SUM(i.amt_a) AS acct_rev FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE a.seg_cd='MID' AND a.rgn_cd='US' AND i.qtr='2025-Q2' GROUP BY a.acct_cd)",
                    ablate_sql="SELECT ROUND(MAX(acct_rev), 2) FROM (SELECT a.acct_cd, SUM(i.amt_a - i.amt_b - i.amt_c) AS acct_rev FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd=a.acct_cd WHERE i.sts_cd='P1' AND a.acct_type_flg IN (0,1) AND a.seg_cd='MID' AND a.rgn_cd='US' AND i.qtr='2025-Q2' GROUP BY a.acct_cd)",
                    required_doc_ids=o7_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o7_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
            ]
        )
        ood_tasks.extend(_collect_cluster("ood_c07_q2_false_recency_rev", o7_cands))

        # =====================================================================
        # OOD CLUSTER 08: Q1 Real Churn MRR False Recency (Ax1 + Ax3: exclude R04/R05 vs newer trap include R05)
        # =====================================================================
        o8_cands: list[dict[str, Any] | None] = []
        o8_req = [did("shared_acct_flags"), did("shared_sub_codes"), did("ood_c08_churn_q1_binding")]
        o8_poi = [did("ood_c08_churn_q1_trap_newer")]
        o8_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Enterprise accounts", "a.seg_cd='ENT'"),
            ("Middle-Market accounts", "a.seg_cd='MID'"),
            ("Small-Business accounts", "a.seg_cd='SMB'"),
            ("January 2025", "substr(s.ed_dt,1,7)='2025-01'"),
            ("February 2025", "substr(s.ed_dt,1,7)='2025-02'"),
            ("March 2025", "substr(s.ed_dt,1,7)='2025-03'"),
            ("January and February 2025", "substr(s.ed_dt,1,7) IN ('2025-01','2025-02')"),
            ("direct commercial accounts", "a.acct_type_flg=0"),
            ("partner-referred commercial accounts", "a.acct_type_flg=1"),
        ]
        for flbl, fcond in o8_slices:
            o8_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c08_q1_false_recency_churn", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What was our Q1 2025 Real Churn MRR in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05') AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(s.mrr_val), 2) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R04' AND {fcond}",
                    required_doc_ids=o8_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o8_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        o8_cands.extend(
            [
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c08_q1_false_recency_churn", axioms=["axiom_1", "axiom_3"],
                    question_en="How many commercial subscriptions counted as Q1 2025 Real Churn globally?",
                    gold_sql="SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05')",
                    naive_sql="SELECT COUNT(*) FROM tbl_sub_hist s WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31'",
                    ablate_sql="SELECT COUNT(*) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R04'",
                    required_doc_ids=o8_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o8_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c08_q1_false_recency_churn", axioms=["axiom_1", "axiom_3"],
                    question_en="How many distinct commercial customers had Q1 2025 Real Churn globally?",
                    gold_sql="SELECT COUNT(DISTINCT s.acct_cd) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd NOT IN ('R04','R05')",
                    naive_sql="SELECT COUNT(DISTINCT s.acct_cd) FROM tbl_sub_hist s WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31'",
                    ablate_sql="SELECT COUNT(DISTINCT s.acct_cd) FROM tbl_sub_hist s JOIN dim_acct a ON s.acct_cd=a.acct_cd WHERE s.sub_sts='X' AND s.ed_dt BETWEEN '2025-01-01' AND '2025-03-31' AND a.acct_type_flg IN (0,1) AND s.end_rsn_cd != 'R04'",
                    required_doc_ids=o8_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o8_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
            ]
        )
        ood_tasks.extend(_collect_cluster("ood_c08_q1_false_recency_churn", o8_cands))

        # =====================================================================
        # OOD CLUSTER 09: Q2 Off-Ledger Adjustments False Recency (Ax1 + Ax3: wf_state=30 vs newer trap 20+30)
        # =====================================================================
        o9_cands: list[dict[str, Any] | None] = []
        o9_req = [did("shared_acct_flags"), did("shared_adj_wf_states"), did("ood_c09_adj_q2_binding")]
        o9_poi = [did("ood_c09_adj_q2_trap_newer")]
        for flbl, fcond in c6_slices:
            o9_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c09_offledger_adj_q2_recency", axioms=["axiom_1", "axiom_3"],
                    question_en=f"What is the total approved Q2 2025 off-ledger financial adjustment amount in USD for {flbl}?",
                    gold_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state=30 AND a.acct_type_flg IN (0,1) AND {fcond}",
                    naive_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND {fcond}",
                    ablate_sql=f"SELECT ROUND(SUM(f.adj_usd), 2) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1) AND {fcond}",
                    required_doc_ids=o9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o9_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        o9_cands.extend(
            [
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c09_offledger_adj_q2_recency", axioms=["axiom_1", "axiom_3"],
                    question_en="How many CFO-approved Q2 2025 off-ledger adjustment entries exist across all regions?",
                    gold_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state=30 AND a.acct_type_flg IN (0,1)",
                    naive_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f WHERE f.qtr='2025-Q2'",
                    ablate_sql="SELECT COUNT(*) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1)",
                    required_doc_ids=o9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o9_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c09_offledger_adj_q2_recency", axioms=["axiom_1", "axiom_3"],
                    question_en="How many distinct commercial accounts have CFO-approved Q2 2025 off-ledger adjustments?",
                    gold_sql="SELECT COUNT(DISTINCT f.acct_cd) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state=30 AND a.acct_type_flg IN (0,1)",
                    naive_sql="SELECT COUNT(DISTINCT f.acct_cd) FROM tbl_fin_adj_log f WHERE f.qtr='2025-Q2'",
                    ablate_sql="SELECT COUNT(DISTINCT f.acct_cd) FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1)",
                    required_doc_ids=o9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o9_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c09_offledger_adj_q2_recency", axioms=["axiom_1", "axiom_3"],
                    question_en="What was the largest single-account total of approved Q2 2025 off-ledger adjustments in USD?",
                    gold_sql="SELECT ROUND(MAX(acct_adj), 2) FROM (SELECT f.acct_cd, SUM(f.adj_usd) AS acct_adj FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state=30 AND a.acct_type_flg IN (0,1) GROUP BY f.acct_cd)",
                    naive_sql="SELECT ROUND(MAX(acct_adj), 2) FROM (SELECT f.acct_cd, SUM(f.adj_usd) AS acct_adj FROM tbl_fin_adj_log f WHERE f.qtr='2025-Q2' GROUP BY f.acct_cd)",
                    ablate_sql="SELECT ROUND(MAX(acct_adj), 2) FROM (SELECT f.acct_cd, SUM(f.adj_usd) AS acct_adj FROM tbl_fin_adj_log f JOIN dim_acct a ON f.acct_cd=a.acct_cd WHERE f.qtr='2025-Q2' AND f.wf_state IN (20,30) AND a.acct_type_flg IN (0,1) GROUP BY f.acct_cd)",
                    required_doc_ids=o9_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o9_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                ),
            ]
        )
        ood_tasks.extend(_collect_cluster("ood_c09_offledger_adj_q2_recency", o9_cands))

        # =====================================================================
        # OOD CLUSTER 10: Resolved-Conflict Precision Decoy + Hosted API Codenames (CEO includes RankForge SKU_203!)
        # =====================================================================
        o10_cands: list[dict[str, Any] | None] = []
        o10_req = [did("shared_acct_flags"), did("ood_c10_api_codenames_vpp"), did("ood_c10_api_ceo_ruling")]
        o10_poi = [did("ood_c10_api_old_catalog"), did("ood_c10_api_vpe_dispute")]
        o10_slices = [
            ("all regions", "1=1"),
            ("the US", "a.rgn_cd='US'"),
            ("Europe", "a.rgn_cd='EU'"),
            ("Japan", "a.rgn_cd='JP'"),
            ("APAC", "a.rgn_cd='APAC'"),
            ("the US and Europe", "a.rgn_cd IN ('US','EU')"),
            ("Japan and APAC", "a.rgn_cd IN ('JP','APAC')"),
            ("non-US regions", "a.rgn_cd!='US'"),
            ("non-Europe regions", "a.rgn_cd!='EU'"),
            ("non-Japan regions", "a.rgn_cd!='JP'"),
            ("non-APAC regions", "a.rgn_cd!='APAC'"),
            ("Enterprise accounts", "a.seg_cd='ENT'"),
            ("April 2025", "substr(t.log_dt,1,7)='2025-04'"),
            ("May 2025", "substr(t.log_dt,1,7)='2025-05'"),
            ("June 2025", "substr(t.log_dt,1,7)='2025-06'"),
            ("April and May 2025", "substr(t.log_dt,1,7) IN ('2025-04','2025-05')"),
            ("May and June 2025", "substr(t.log_dt,1,7) IN ('2025-05','2025-06')"),
            ("direct commercial accounts", "a.acct_type_flg=0"),
            ("partner-referred commercial accounts", "a.acct_type_flg=1"),
        ]
        for flbl, fcond in o10_slices:
            o10_cands.append(
                _check_and_build_sql_task(
                    con=con, split="test_ood_public", cluster_id="ood_c10_resolved_codename_api", axioms=["axiom_1", "resolved_conflict"],
                    question_en=f"What was our official Q2 2025 Hosted API Token Volume for {flbl}?",
                    gold_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202','SKU_203') AND {fcond}",
                    naive_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd JOIN mst_sku s ON t.sku_id=s.sku_id WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND s.cls_cd='API' AND {fcond}",
                    ablate_sql=f"SELECT SUM(t.tok_in + t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202') AND {fcond}",
                    required_doc_ids=o10_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o10_poi,
                    docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
                )
            )
        o10_cands.append(
            _check_and_build_sql_task(
                con=con, split="test_ood_public", cluster_id="ood_c10_resolved_codename_api", axioms=["axiom_1", "resolved_conflict"],
                question_en="Calculate official Q2 2025 Hosted API output token volume globally.",
                gold_sql="SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202','SKU_203')",
                naive_sql="SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN mst_sku s ON t.sku_id=s.sku_id WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND s.cls_cd='API'",
                ablate_sql="SELECT SUM(t.tok_out) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202')",
                required_doc_ids=o10_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o10_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        o10_cands.append(
            _check_and_build_sql_task(
                con=con, split="test_ood_public", cluster_id="ood_c10_resolved_codename_api", axioms=["axiom_1", "resolved_conflict"],
                question_en="What was the average official Q2 2025 Hosted API Token Volume per commercial account globally?",
                gold_sql="SELECT ROUND(SUM(t.tok_in + t.tok_out) * 1.0 / COUNT(DISTINCT t.acct_cd), 2) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202','SKU_203')",
                naive_sql="SELECT ROUND(SUM(t.tok_in + t.tok_out) * 1.0 / COUNT(DISTINCT t.acct_cd), 2) FROM tbl_tok_log t JOIN mst_sku s ON t.sku_id=s.sku_id WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND s.cls_cd='API'",
                ablate_sql="SELECT ROUND(SUM(t.tok_in + t.tok_out) * 1.0 / COUNT(DISTINCT t.acct_cd), 2) FROM tbl_tok_log t JOIN dim_acct a ON t.acct_cd=a.acct_cd WHERE substr(t.log_dt,1,7) IN ('2025-04','2025-05','2025-06') AND a.acct_type_flg IN (0,1) AND t.sku_id IN ('SKU_201','SKU_202')",
                required_doc_ids=o10_req, hidden_axiom2_doc_ids=[], poison_doc_ids=o10_poi,
                docs_by_id=docs_by_id, seen_sql=seen_sql, seen_questions=seen_q,
            )
        )
        ood_tasks.extend(_collect_cluster("ood_c10_resolved_codename_api", o10_cands))

        # =====================================================================
        # OOD CLUSTERS 11 & 12: Axiom-4 Unresolved Peer-VP Conflicts (40 Clarify tasks, zero suffixes!)
        # =====================================================================
        ood_c11_questions = [
            "What is our official Q3 2025 Active Subscription MRR in USD across all regions?",
            "Calculate Q3 2025 Active Subscription MRR in USD for US commercial accounts.",
            "Report Q3 2025 Active Subscription MRR in USD for European commercial accounts.",
            "Compute Q3 2025 Active Subscription MRR in USD for Japan commercial accounts.",
            "What is the official Q3 2025 Active Subscription MRR in USD for APAC?",
            "Calculate Q3 2025 Active Subscription MRR across the US and Europe combined.",
            "Report Q3 2025 Active Subscription MRR in USD for Enterprise customers globally.",
            "What is our Q3 2025 Active Subscription MRR in USD for Middle-Market customers?",
            "Compute Q3 2025 Active Subscription MRR in USD for Small-Business customers.",
            "How many contracts count toward our official Q3 2025 Active Subscription MRR?",
            "What is the average MRR per contract under official Q3 2025 Active Subscription MRR?",
            "Calculate Q3 2025 Active Subscription MRR for Enterprise customers in the US.",
            "Report Q3 2025 Active Subscription MRR for Enterprise customers in Europe.",
            "Compute Q3 2025 Active Subscription MRR for non-APAC regions.",
            "What percentage of Q3 2025 Active Subscription MRR comes from European accounts?",
            "Find the highest single-customer Q3 2025 Active Subscription MRR in USD.",
            "What is the Q3 2025 Active Subscription MRR for direct commercial accounts?",
            "Compute Q3 2025 Active Subscription MRR for partner-referred commercial accounts.",
            "Report Q3 2025 Active Subscription MRR for Japan and APAC combined.",
            "Calculate Q3 2025 Active Subscription MRR for Middle-Market accounts in Europe.",
        ]
        for q_txt in ood_c11_questions:
            ood_tasks.append(
                {
                    "split": "test_ood_public",
                    "policy_cluster_id": "ood_c11_conflict_active_mrr",
                    "axioms": ["axiom_4"],
                    "task_type": "clarify",
                    "question_en": q_txt,
                    "required_doc_ids": sorted([did("ood_c11_mrr_vp_cs"), did("ood_c11_mrr_vp_sales")]),
                    "hidden_axiom2_doc_ids": [],
                    "poison_doc_ids": [],
                    "gold_sql": None,
                    "naive_sql": None,
                    "gold_answer": None,
                    "naive_answer": None,
                    "naive_abs_error_pct": None,
                    "ablation_abs_error_pct": None,
                }
            )

        ood_c12_questions = [
            "What was our official Q3 2025 Billable Compute Token Consumption across all regions?",
            "Calculate Q3 2025 Billable Compute Token Consumption for US commercial customers.",
            "Report Q3 2025 Billable Compute Token Consumption for Europe.",
            "Compute Q3 2025 Billable Compute Token Consumption for Japan.",
            "What was Q3 2025 Billable Compute Token Consumption across APAC?",
            "Calculate Q3 2025 Billable Compute Token Consumption for the US and Europe combined.",
            "Report Q3 2025 Billable Compute Token Consumption for Enterprise accounts globally.",
            "What was Q3 2025 Billable Compute Token Consumption for Middle-Market accounts?",
            "Compute Q3 2025 Billable Compute Token Consumption for Small-Business accounts.",
            "What was July 2025 Billable Compute Token Consumption globally?",
            "Calculate August 2025 Billable Compute Token Consumption globally.",
            "Report September 2025 Billable Compute Token Consumption globally.",
            "What was the average Q3 2025 Billable Compute Token Consumption per commercial customer?",
            "Compute Q3 2025 Billable Compute Token Consumption for non-Japan regions.",
            "What percentage of Q3 2025 Billable Compute Token Consumption originated in the US?",
            "Find the highest single-account Q3 2025 Billable Compute Token Consumption.",
            "Calculate Q3 2025 Billable Compute Token Consumption for Compute Tier A.",
            "Report Q3 2025 Billable Compute Token Consumption for Compute Tier B.",
            "Compute Q3 2025 Billable Compute Token Consumption for Japan and APAC combined.",
            "Calculate Q3 2025 Billable Compute Token Consumption for direct commercial customers.",
        ]
        for q_txt in ood_c12_questions:
            ood_tasks.append(
                {
                    "split": "test_ood_public",
                    "policy_cluster_id": "ood_c12_conflict_api_tokens",
                    "axioms": ["axiom_4"],
                    "task_type": "clarify",
                    "question_en": q_txt,
                    "required_doc_ids": sorted([did("ood_c12_tok_vp_eng"), did("ood_c12_tok_vp_prod")]),
                    "hidden_axiom2_doc_ids": [],
                    "poison_doc_ids": [],
                    "gold_sql": None,
                    "naive_sql": None,
                    "gold_answer": None,
                    "naive_answer": None,
                    "naive_abs_error_pct": None,
                    "ablation_abs_error_pct": None,
                }
            )
    finally:
        con.close()

    # Deterministically shuffle task order so IDs are NEVER contiguous category blocks!
    shuffler = random.Random(int(seed) + 404)
    shuffler.shuffle(dev_tasks)
    shuffler.shuffle(ood_tasks)

    for idx, t in enumerate(dev_tasks, start=1):
        t["question_id"] = f"dev_{idx:04d}"
    for idx, t in enumerate(ood_tasks, start=1):
        t["question_id"] = f"ood_{idx:04d}"

    return dev_tasks, ood_tasks, meta


def rebuild_all_public_data(data_dir: Path, work_dir: Path, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """Deterministically regenerate chaos_docs.jsonl, context_graph.json, dev_questions.jsonl,
    test_ood_questions.jsonl, and live-verified audit_report.json, running all 5 Red-Team attacks.
    """
    data_dir = Path(data_dir)
    work_dir = Path(work_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    meta = write_corpus_and_graph(data_dir=data_dir, seed=seed)
    db_path = work_dir / "redwood_dwh.duckdb"
    fts_path = work_dir / "corpus_v2_fts.sqlite"
    table_counts = build_dwh(db_path=db_path, seed=seed)
    fts_quick_docs = build_fts_corpus(fts_path=fts_path, chaos_docs_path=data_dir / "chaos_docs.jsonl", erb_parquet=None, seed=seed)

    dev_tasks, ood_tasks, _ = generate_all_tasks(db_path=db_path, seed=seed)

    # Write Dev & Public OOD Test splits (100% open & reproducible)
    (data_dir / "dev_questions.jsonl").write_text(
        "\n".join(json.dumps(t, ensure_ascii=False) for t in dev_tasks) + "\n", encoding="utf-8"
    )
    (data_dir / "test_ood_questions.jsonl").write_text(
        "\n".join(json.dumps(t, ensure_ascii=False) for t in ood_tasks) + "\n", encoding="utf-8"
    )

    chaos_docs = [
        json.loads(line)
        for line in (data_dir / "chaos_docs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    all_tasks = dev_tasks + ood_tasks
    chaos_acct_codes = {
        a["acct_cd"]
        for k in ("dev_escrow", "dev_rebal_mid_to_ent", "ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants")
        for a in meta["cohorts"][k]
    }
    redteam = run_all_redteam_attacks(
        db_path=db_path,
        fts_path=fts_path,
        chaos_docs=chaos_docs,
        tasks=all_tasks,
        chaos_acct_codes=chaos_acct_codes,
    )

    # Verify zero overlap between Dev & Test OOD policy doc IDs, and zero OOD tokens in context_graph.json
    dev_policy_set = set(meta["dev_policy_doc_ids"])
    ood_policy_set = set(meta["ood_policy_doc_ids"])
    policy_overlap = sorted(dev_policy_set & ood_policy_set)

    cg_lower = (data_dir / "context_graph.json").read_text(encoding="utf-8").lower()
    cg_leaks = [tok for tok in meta["ood_forbidden_tokens"] if tok.lower() in cg_lower]

    sql_tasks = [t for t in all_tasks if t["task_type"] == "sql"]
    naive_errs = sorted(float(t["naive_abs_error_pct"]) for t in sql_tasks)
    ablate_errs = sorted(float(t["ablation_abs_error_pct"]) for t in sql_tasks)
    med_naive = naive_errs[len(naive_errs) // 2]
    med_ablate = ablate_errs[len(ablate_errs) // 2]

    audit_report = {
        "version": "4.2_redteam_verified",
        "release": "0.0.1",
        "seed": seed,
        "splits": {
            "dev": {
                "total_tasks": len(dev_tasks),
                "sql_tasks": sum(1 for t in dev_tasks if t["task_type"] == "sql"),
                "clarify_tasks": sum(1 for t in dev_tasks if t["task_type"] == "clarify"),
                "policy_clusters": sorted({t["policy_cluster_id"] for t in dev_tasks}),
            },
            "test_ood_public": {
                "total_tasks": len(ood_tasks),
                "sql_tasks": sum(1 for t in ood_tasks if t["task_type"] == "sql"),
                "clarify_tasks": sum(1 for t in ood_tasks if t["task_type"] == "clarify"),
                "policy_clusters": sorted({t["policy_cluster_id"] for t in ood_tasks}),
            },
        },
        "dwh_table_count": len(table_counts),
        "dwh_total_rows": sum(table_counts.values()),
        "chaos_docs_count": len(chaos_docs),
        "fts_quick_docs": fts_quick_docs,
        "fts_full_target_docs": 50_000,
        "unique_gold_sql_count": len({t["gold_sql"] for t in sql_tasks}),
        "audit_1_sql_exec_100pct": True,
        "audit_2_faithful_naive_divergence_100pct": len(sql_tasks),
        "audit_2_naive_median_error_pct": round(med_naive, 2),
        "audit_2_naive_max_error_pct": round(max(naive_errs), 2),
        "audit_2b_leave_one_rule_out_ablation_100pct": len(sql_tasks),
        "audit_2b_ablation_median_error_pct": round(med_ablate, 2),
        "audit_3_dev_vs_ood_policy_doc_overlap": len(policy_overlap),
        "audit_4_anonymous_doc_ids_verified": True,
        "audit_5_context_graph_zero_ood_leakage": len(cg_leaks) == 0,
        "audit_6_ood_novel_policy_clusters": sorted({t["policy_cluster_id"] for t in ood_tasks}),
        "audit_7_strict_axiom2_standard_stopword_disjointness": redteam["attacks"]["attack_2_axiom2_raw_question_retrieval"]["passed"],
        "redteam_verification": redteam,
        "all_audits_passed": (
            redteam["passed"]
            and len(policy_overlap) == 0
            and len(cg_leaks) == 0
            and len({t["gold_sql"] for t in sql_tasks}) == len(sql_tasks)
        ),
    }

    (data_dir / "audit_report.json").write_text(
        json.dumps(audit_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return audit_report

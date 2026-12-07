"""Unit and integration tests for quantitative metrics, Wilson/Clopper-Pearson/Cluster CI & Holm McNemar."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from enterprise2sql.cli import main as cli_main
from enterprise2sql.metrics import (
    STRICT_REL_TOL,
    bootstrap_ci,
    bootstrap_diff_ci,
    clopper_pearson_ci,
    cluster_bootstrap_ci,
    cluster_bootstrap_diff_ci,
    cluster_paired_sign_test,
    compare_systems,
    compute_metrics,
    holm_bonferroni,
    mcnemar_test,
    numeric_match,
    relative_error_pct,
    render_latex_booktabs,
    render_markdown_report,
    wilson_ci,
)


def test_numeric_match_strict_and_standard_tolerances():
    assert numeric_match(100.005, 100.0, rel_tol=STRICT_REL_TOL, abs_tol=0.0) is True
    assert numeric_match(100.05, 100.0, rel_tol=STRICT_REL_TOL, abs_tol=0.0) is False
    assert numeric_match(100.4, 100.0, rel_tol=0.005, abs_tol=0.01) is True
    assert numeric_match(True, 1.0) is False
    assert numeric_match(float("nan"), 1.0) is False
    assert relative_error_pct(110.0, 100.0) == pytest.approx(10.0)


def test_wilson_clopper_pearson_bootstrap_and_cluster_bootstrap():
    # Non-degenerate boundaries at 0% and 100%
    w0 = wilson_ci(0, 20)
    assert w0["estimate"] == 0.0 and w0["ci_low"] == 0.0 and w0["ci_high"] > 10.0
    w100 = wilson_ci(20, 20)
    assert w100["estimate"] == 100.0 and w100["ci_low"] < 90.0 and w100["ci_high"] == 100.0

    cp0 = clopper_pearson_ci(0, 20)
    assert cp0["ci_low"] == 0.0 and 10.0 < cp0["ci_high"] < 25.0
    cp100 = clopper_pearson_ci(20, 20)
    assert 75.0 < cp100["ci_low"] < 90.0 and cp100["ci_high"] == 100.0

    vals = [1, 1, 1, 0, 1, 0, 1, 1, 0, 1]
    ci1 = bootstrap_ci(vals, n_resamples=5000, seed=42)
    ci2 = bootstrap_ci(vals, n_resamples=5000, seed=42)
    assert ci1 == ci2
    assert ci1["ci_low"] <= ci1["estimate"] <= ci1["ci_high"]

    # Cluster block bootstrap captures cluster-level variance
    c_map = {f"c_{i}": ([1] * 10 if i < 6 else [0] * 10) for i in range(12)}
    cb = cluster_bootstrap_ci(c_map, n_resamples=5000, seed=42)
    assert cb["estimate"] == 50.0
    assert cb["n_clusters"] == 12
    assert cb["ci_low"] < 30.0 and cb["ci_high"] > 70.0

    diff = bootstrap_diff_ci([1] * 10, [1] * 5 + [0] * 5, n_resamples=5000, seed=42)
    assert diff["estimate"] == 50.0
    assert diff["ci_low"] > 0.0

    # Cluster-block bootstrap CI for OOD generalization gap (Dev - OOD)
    dev_c = {f"dev_{i}": ([1] * 5 if i < 10 else [0] * 5) for i in range(12)}
    ood_c = {f"ood_{i}": ([1] * 5 if i < 4 else [0] * 5) for i in range(12)}
    cb_diff = cluster_bootstrap_diff_ci(dev_c, ood_c, n_resamples=5000, seed=42)
    assert cb_diff["estimate"] == 50.0
    assert cb_diff["ci_low"] > 10.0 and cb_diff["ci_high"] < 90.0


def test_ex_sql_strict_never_exceeds_ex_sql_on_missing_or_clarify():
    """Regression test: ex_sql_strict_1e4 MUST use full n_sql denominator (never > ex_sql)."""
    recs = [
        {"task_id": "t1", "split": "test_ood_public", "policy_cluster_id": "c1", "axioms": ["axiom_1"], "task_type": "sql", "action": "sql", "correct": True, "reason": "ok", "gold_value": 100.0, "predicted_value": 100.0, "relative_error_pct": 0.0},
        {"task_id": "t2", "split": "test_ood_public", "policy_cluster_id": "c1", "axioms": ["axiom_1"], "task_type": "sql", "action": "clarify", "correct": False, "reason": "false_clarify", "gold_value": 100.0, "predicted_value": None, "relative_error_pct": None},
        {"task_id": "t3", "split": "test_ood_public", "policy_cluster_id": "c2", "axioms": ["axiom_1"], "task_type": "sql", "action": "sql", "correct": False, "reason": "sql_error", "gold_value": 100.0, "predicted_value": None, "relative_error_pct": None},
        {"task_id": "t4", "split": "test_ood_public", "policy_cluster_id": "c2", "axioms": ["axiom_1"], "task_type": "sql", "action": "sql", "correct": True, "reason": "ok", "gold_value": 100.0, "predicted_value": 100.3, "relative_error_pct": 0.3},
    ]
    m = compute_metrics(recs, n_resamples=500, seed=42)
    assert m["ex_sql"]["n"] == 4
    assert m["ex_sql_strict_1e4"]["n"] == 4
    assert m["ex_sql"]["accuracy_pct"] == 50.0
    assert m["ex_sql_strict_1e4"]["accuracy_pct"] == 25.0
    assert m["ex_sql_strict_1e4"]["accuracy_pct"] <= m["ex_sql"]["accuracy_pct"]


def test_mcnemar_holm_bonferroni_and_cluster_sign_test():
    res = mcnemar_test([0] * 12, [1] * 10 + [0] * 2)
    assert res["discordant"] == 10
    assert res["p_value_exact"] == pytest.approx(2.0 / 1024.0, rel=1e-4)
    assert res["significant_0_05"] is True

    # Holm-Bonferroni step-down adjustment
    adj = holm_bonferroni([0.005, 0.02, 0.04, 0.50])
    assert adj == pytest.approx([0.02, 0.06, 0.08, 0.50], rel=1e-5)

    # Cluster-level paired sign test (10 of 12 clusters improved -> p = 2*(1+12+66)/4096 = 0.038574)
    rec_a = [{"policy_cluster_id": f"c_{i}", "correct": (i >= 10)} for i in range(12)]
    rec_b = [{"policy_cluster_id": f"c_{i}", "correct": True} for i in range(12)]
    cl = cluster_paired_sign_test(rec_a, rec_b)
    assert cl["n_clusters"] == 12
    assert cl["b_better_clusters"] == 10
    assert cl["a_better_clusters"] == 0
    assert cl["p_value_cluster_sign"] < 0.01


def test_compute_metrics_compare_and_render_markdown_latex(tmp_path: Path):
    sys_a: list[dict] = []
    sys_b: list[dict] = []
    for i in range(12):
        cid = f"ood_c{i+1:02d}"
        is_clar = i >= 10
        axioms = ["axiom_4"] if is_clar else (["axiom_1", "axiom_2"] if i < 6 else ["axiom_1", "axiom_3"])
        for j in range(5):
            tid = f"ood_{i*5+j+1:04d}"
            sys_a.append(
                {
                    "task_id": tid,
                    "split": "test_ood_public",
                    "policy_cluster_id": cid,
                    "axioms": axioms,
                    "task_type": "clarify" if is_clar else "sql",
                    "action": "clarify" if (is_clar and i == 10) else "sql",
                    "correct": i in (6, 10),
                    "reason": "ok" if i in (6, 10) else "value_mismatch",
                    "gold_value": None if is_clar else 100.0,
                    "predicted_value": None if is_clar else (100.0 if i == 6 else 120.0),
                    "relative_error_pct": None if is_clar else (0.0 if i == 6 else 20.0),
                    "search_calls": 1,
                    "dwh_calls": 1,
                    "tool_calls": 2,
                    "total_tokens": 500,
                    "latency_sec": 1.0,
                }
            )
            sys_b.append(
                {
                    "task_id": tid,
                    "split": "test_ood_public",
                    "policy_cluster_id": cid,
                    "axioms": axioms,
                    "task_type": "clarify" if is_clar else "sql",
                    "action": "clarify" if is_clar else "sql",
                    "correct": i < 11,
                    "reason": "ok" if i < 11 else "expected_clarify_got_sql",
                    "gold_value": None if is_clar else 100.0,
                    "predicted_value": None if is_clar else 100.0,
                    "relative_error_pct": None if is_clar else 0.0,
                    "search_calls": 4,
                    "dwh_calls": 2,
                    "tool_calls": 6,
                    "total_tokens": 1800,
                    "latency_sec": 3.5,
                }
            )

    comp = compare_systems({"gemini_bm25_rag": sys_a, "gemini_adaptive_graph": sys_b}, n_resamples=1000, seed=42)
    assert comp["pairwise_mcnemar"][0]["significant_holm_0_05"] is True
    assert comp["pairwise_mcnemar"][0]["p_value_cluster_sign"] < 0.01

    md = render_markdown_report(comp)
    assert "Gemini: Naive BM25 RAG + SQL" in md
    assert "Gemini: Adaptive Graph + Discovery" in md
    assert "Cluster-Boot 95% CI" in md

    tex = render_latex_booktabs(comp, label="tab:test_v4")
    assert r"\resizebox{\linewidth}{!}" in tex
    assert "Gemini: Adaptive Graph + Discovery" in tex
    assert "gemini\\_bm25\\_rag" not in tex

    # Verify CLI report end-to-end on saved per_task JSON files
    p1 = tmp_path / "gemini_bm25_rag.json"
    p2 = tmp_path / "gemini_adaptive_graph.json"
    p1.write_text(json.dumps({"system_name": "gemini_bm25_rag", "per_task": sys_a}), encoding="utf-8")
    p2.write_text(json.dumps({"system_name": "gemini_adaptive_graph", "per_task": sys_b}), encoding="utf-8")
    out_tex = tmp_path / "table.tex"
    rc = cli_main(["report", str(p1), str(p2), "--format", "latex", "--n-bootstrap", "500", "--output", str(out_tex)])
    assert rc == 0
    assert out_tex.exists()
    assert r"$B=500$" in out_tex.read_text(encoding="utf-8")

    # Single-system Markdown report must number headings sequentially (1, 2, 3 — never jumping 2 -> 4)
    single_comp = compare_systems({"gemini_adaptive_graph": sys_b}, n_resamples=200, seed=42)
    single_md = render_markdown_report(single_comp)
    assert "## 1." in single_md and "## 2." in single_md and "## 3. Efficiency Diagnostics" in single_md
    assert "## 4." not in single_md


def test_compare_systems_holm_uses_unrounded_exact_pvalues():
    """Regression test: compare_systems runs Holm-Bonferroni on unrounded exact p-values."""
    # Construct 3 systems so m=3 pairwise comparisons, with a pair having discordant=19, n10=1 (p_exact = 40 / 2^19 = 7.6293945e-5)
    # Rounded-first: round(7.6293945e-5, 6)=0.000076 -> * 3 = 0.000228; Unrounded: 7.6293945e-5 * 3 = 0.000229
    base = [
        {"task_id": f"t_{i:02d}", "split": "test_ood_public", "policy_cluster_id": f"c_{i % 6}", "axioms": ["axiom_1"], "task_type": "sql", "action": "sql", "correct": (i == 0)}
        for i in range(20)
    ]
    better = [
        {**r, "correct": (i != 0 and i < 19)}
        for i, r in enumerate(base)
    ]
    mid = [
        {**r, "correct": (i < 10)}
        for i, r in enumerate(base)
    ]
    comp = compare_systems({"a": base, "b": better, "c": mid}, n_resamples=200, seed=42)
    pair_ab = [p for p in comp["pairwise_mcnemar"] if p["system_a"] == "a" and p["system_b"] == "b"][0]
    assert pair_ab["discordant"] == 19 and pair_ab["n10_a_only"] == 1
    assert pair_ab["p_value_holm"] == pytest.approx(round((40.0 / (2**19)) * 3, 6), abs=1e-7)

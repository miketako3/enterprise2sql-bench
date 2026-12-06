"""Unit and integration tests for quantitative metrics, bootstrap CIs, McNemar tests, and report rendering."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from enterprise2sql.cli import main as cli_main
from enterprise2sql.metrics import (
    AXIOM_METADATA,
    STRICT_REL_TOL,
    TEST_OOD_CLASSES,
    bootstrap_ci,
    bootstrap_diff_ci,
    compare_systems,
    compute_metrics,
    mcnemar_test,
    numeric_match,
    reconstruct_per_task_from_legacy_eval,
    relative_error_pct,
    render_latex_booktabs,
    render_markdown_report,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


def test_numeric_match_strict_and_standard_tolerances():
    # 0.005% error passes strict 1e-4 (0.01%)
    assert numeric_match(10000.5, 10000.0, rel_tol=STRICT_REL_TOL, abs_tol=1e-2) is True
    # 0.2% error fails strict 1e-4, but passes standard 5e-3 (0.5%)
    assert numeric_match(10020.0, 10000.0, rel_tol=STRICT_REL_TOL, abs_tol=1e-2) is False
    assert numeric_match(10020.0, 10000.0, rel_tol=5e-3, abs_tol=1e-2) is True
    # NaN / None / bool rejected
    assert numeric_match(float("nan"), 100.0) is False
    assert numeric_match(None, 100.0) is False
    assert numeric_match(True, 1.0) is False
    assert relative_error_pct(110.0, 100.0) == pytest.approx(10.0)


def test_bootstrap_ci_determinism_and_bounds():
    vals = [1] * 24 + [0] * 6  # 80.0%
    ci_a = bootstrap_ci(vals, n_resamples=10_000, seed=42)
    ci_b = bootstrap_ci(vals, n_resamples=10_000, seed=42)
    assert ci_a == ci_b
    assert ci_a["n_resamples"] == 10_000
    assert ci_a["seed"] == 42
    assert ci_a["estimate"] == pytest.approx(0.8)
    assert 0.5 < ci_a["ci_low"] < ci_a["estimate"] < ci_a["ci_high"] < 1.0

    # Degenerate constant array
    ci_const = bootstrap_ci([1, 1, 1, 1], n_resamples=1000, seed=42)
    assert ci_const["ci_low"] == 1.0
    assert ci_const["ci_high"] == 1.0

    # Empty array
    ci_empty = bootstrap_ci([])
    assert ci_empty["estimate"] is None

    # Difference CI for Delta_OOD
    diff = bootstrap_diff_ci([1] * 18, [1] * 6 + [0] * 6, n_resamples=10_000, seed=42)
    assert diff["estimate"] == pytest.approx(0.5)
    assert 0.15 < diff["ci_low"] < 0.5 < diff["ci_high"] < 0.85


def test_mcnemar_exact_binomial_and_chi2_cc():
    # n10=0, n01=6 -> exact p = 2 * 0.5^6 = 0.03125; chi2_cc = (6-1)^2 / 6 = 25/6
    a = [1] * 18 + [0] * 12
    b = [1] * 24 + [0] * 6
    res = mcnemar_test(a, b)
    assert res["n_pairs"] == 30
    assert res["n_11"] == 18
    assert res["n_10"] == 0
    assert res["n_01"] == 6
    assert res["n_00"] == 6
    assert res["p_exact"] == pytest.approx(0.03125, rel=1e-5)
    assert res["chi2_cc"] == pytest.approx(25.0 / 6.0, rel=1e-5)
    assert res["significant_005"] is True

    # Identical outcomes
    same = mcnemar_test([1, 0, 1], [1, 0, 1])
    assert same["p_exact"] == 1.0
    assert same["chi2_cc"] == 0.0
    assert same["significant_005"] is False

    # Large discordant count overflow safety
    big_a = [1] * 1200 + [0] * 1200
    big_b = [1] * 1200 + [1] * 600 + [0] * 600
    big_res = mcnemar_test(big_a, big_b)
    assert math.isfinite(big_res["p_exact"])
    assert big_res["p_exact"] < 1e-10

    with pytest.raises(ValueError):
        mcnemar_test([1, 0], [1])


def test_compute_metrics_stratified_severity_and_efficiency():
    per_task = [
        # Dev SQL: passes standard 0.5% tolerance (0.2% err) but fails strict 1e-4 tolerance
        {
            "task_id": "dev_0001",
            "split": "dev",
            "category": "1_unknown_side_letter",
            "task_type": "sql",
            "action": "sql",
            "correct": True,
            "reason": "ok",
            "gold_value": 10000.0,
            "predicted_value": 10020.0,
            "relative_error_pct": 0.2,
            "search_calls": 2,
            "dwh_calls": 1,
            "tool_calls": 3,
            "total_tokens": 1000,
            "latency_sec": 1.0,
        },
        # Dev Clarify TP
        {
            "task_id": "dev_0301",
            "split": "dev",
            "category": "4_hidden_exec_conflict",
            "task_type": "clarify",
            "action": "clarify",
            "correct": True,
            "reason": "ok_clarified",
            "search_calls": 1,
            "dwh_calls": 0,
            "tool_calls": 1,
            "total_tokens": 500,
            "latency_sec": 0.5,
        },
        # Test SQL wrong (M&A divestiture, 4.4% error)
        {
            "task_id": "test_0001",
            "split": "test",
            "category": "1_unknown_side_letter",
            "task_type": "sql",
            "action": "sql",
            "correct": False,
            "reason": "value_mismatch",
            "gold_value": 100.0,
            "predicted_value": 104.4,
            "relative_error_pct": 4.4,
            "search_calls": 3,
            "dwh_calls": 2,
            "tool_calls": 5,
            "total_tokens": 1500,
            "latency_sec": 2.0,
        },
        # Test SQL wrong (DevRel Hackathon, 20.0% error)
        {
            "task_id": "test_0051",
            "split": "test",
            "category": "2_unsynced_reorg_multihop",
            "task_type": "sql",
            "action": "sql",
            "correct": False,
            "reason": "value_mismatch",
            "gold_value": 100.0,
            "predicted_value": 120.0,
            "relative_error_pct": 20.0,
            "search_calls": 4,
            "dwh_calls": 1,
            "tool_calls": 5,
            "total_tokens": 2000,
            "latency_sec": 3.0,
        },
        # Test SQL correct (Retroactive FX Hedge, exact match)
        {
            "task_id": "test_0201",
            "split": "test",
            "category": "5_silent_infra_drift",
            "task_type": "sql",
            "action": "sql",
            "correct": True,
            "reason": "ok",
            "gold_value": 500.0,
            "predicted_value": 500.0,
            "relative_error_pct": 0.0,
            "search_calls": 2,
            "dwh_calls": 1,
            "tool_calls": 3,
            "total_tokens": 1000,
            "latency_sec": 1.5,
        },
        # Test SQL false clarify (FP for clarify, non-numeric error for SQL)
        {
            "task_id": "test_0251",
            "split": "test",
            "category": "6_compound_unknown_unknowns",
            "task_type": "sql",
            "action": "clarify",
            "correct": False,
            "reason": "false_clarify",
            "search_calls": 0,
            "dwh_calls": 0,
            "tool_calls": 0,
            "total_tokens": 600,
            "latency_sec": 0.4,
        },
    ]

    m = compute_metrics(per_task, n_resamples=2000, seed=42)
    assert m["overall"]["correct"] == 3
    assert m["overall"]["total"] == 6
    assert m["ex_sql"]["correct"] == 2
    assert m["ex_sql"]["total"] == 5
    # Strict 1e-4 rejects the 0.2% error task -> only 1/5 passes
    assert m["ex_sql_strict_1e4"]["correct"] == 1

    # Clarify: TP=1, FP=1, FN=0 -> P=0.5, R=1.0, F1=2/3
    assert m["clarify"]["precision"] == pytest.approx(0.5)
    assert m["clarify"]["recall"] == pytest.approx(1.0)
    assert m["clarify"]["f1"] == pytest.approx(2.0 / 3.0, rel=1e-4)

    # OOD gap: Dev=100% (2/2), Test=25% (1/4) -> +75.0 pt
    assert m["ood_generalization_gap"]["delta_ood_pt"] == pytest.approx(75.0)

    # Error severity across the 2 numeric incorrect SQL rows [4.4, 20.0]
    assert m["error_severity"]["incorrect_sql_total"] == 3
    assert m["error_severity"]["incorrect_sql_numeric"] == 2
    assert m["error_severity"]["incorrect_sql_non_numeric"] == 1
    assert m["error_severity"]["median_rel_error_pct"] == pytest.approx(12.2)
    assert m["error_severity"]["p90_rel_error_pct"] == pytest.approx(18.44, abs=0.05)

    # All 4 axioms & all 3 OOD classes present
    assert set(m["by_axiom"].keys()) == set(AXIOM_METADATA.keys())
    assert set(m["by_ood_class"].keys()) == set(TEST_OOD_CLASSES)
    assert m["by_ood_class"]["MA_Divestiture_ASC_205_20"]["total"] == 1
    assert m["by_ood_class"]["DevRel_Hackathon_Promotional_Cohort"]["total"] == 1
    assert m["by_ood_class"]["Retroactive_Treasury_FX_Hedge_Restatement"]["total"] == 2

    # Efficiency
    assert m["efficiency"]["mean_search_calls"] == pytest.approx(2.0)
    assert m["efficiency"]["mean_total_tokens"] == pytest.approx(1100.0)
    assert m["efficiency"]["mean_latency_sec"] == pytest.approx(1.4)


def test_bundled_eval_reproduction_and_cli_markdown_latex_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    eval_4way = json.loads((DATA_DIR / "eval_v2_1_4way.json").read_text(encoding="utf-8"))
    eval_v31 = json.loads((DATA_DIR / "eval_v3_1_adaptive_axiom2.json").read_text(encoding="utf-8"))

    systems = {
        "pure_nl2sql": reconstruct_per_task_from_legacy_eval(eval_4way["1_gemini_pure_nl2sql"]),
        "naive_search": reconstruct_per_task_from_legacy_eval(eval_4way["2_gemini_naive_search"]),
        "static_dev_graph": reconstruct_per_task_from_legacy_eval(eval_4way["3_static_dev_graph_only"]),
        "adaptive_v31": reconstruct_per_task_from_legacy_eval(eval_v31),
    }
    comp = compare_systems(systems, n_resamples=2000, seed=42)

    v31 = comp["systems"]["adaptive_v31"]
    assert v31["overall"]["accuracy_pct"] == 80.0
    assert v31["by_split"]["dev"]["accuracy_pct"] == 100.0
    assert v31["by_split"]["test"]["accuracy_pct"] == 50.0
    assert v31["ood_generalization_gap"]["delta_ood_pt"] == 50.0
    assert v31["by_ood_class"]["MA_Divestiture_ASC_205_20"]["correct"] == 0
    assert v31["by_ood_class"]["MA_Divestiture_ASC_205_20"]["total"] == 4
    assert v31["by_ood_class"]["DevRel_Hackathon_Promotional_Cohort"]["correct"] == 0
    assert v31["by_ood_class"]["DevRel_Hackathon_Promotional_Cohort"]["total"] == 2
    assert v31["by_ood_class"]["Retroactive_Treasury_FX_Hedge_Restatement"]["correct"] == 4
    assert v31["by_ood_class"]["Retroactive_Treasury_FX_Hedge_Restatement"]["total"] == 4

    # 4 systems -> C(4, 2) = 6 pairwise McNemar tests
    assert len(comp["pairwise_mcnemar"]) == 6

    # Render Markdown & LaTeX directly
    md = render_markdown_report(comp)
    assert "## 1. Core Accuracy" in md
    assert "Exact McNemar's Test" in md
    assert "## 5." not in md  # Sequential numbering when efficiency is absent

    tex = render_latex_booktabs(comp)
    assert "\\toprule" in tex
    assert "\\midrule" in tex
    assert "\\bottomrule" in tex
    assert "\\begin{table}[t]" in tex
    assert "adaptive\\_v31" in tex

    # CLI report command: Markdown & LaTeX output files
    tex_path = tmp_path / "tables.tex"
    rc = cli_main(
        [
            "report",
            str(DATA_DIR / "eval_v2_1_4way.json"),
            str(DATA_DIR / "eval_v3_1_adaptive_axiom2.json"),
            "--format",
            "latex",
            "--n-bootstrap",
            "1000",
            "--output",
            str(tex_path),
        ]
    )
    assert rc == 0
    capsys.readouterr()
    assert tex_path.exists()
    assert "\\toprule" in tex_path.read_text(encoding="utf-8")

    rc = cli_main(
        [
            "report",
            str(DATA_DIR / "eval_v3_1_adaptive_axiom2.json"),
            "--format",
            "markdown",
            "--n-bootstrap",
            "1000",
        ]
    )
    assert rc == 0
    md_cli = capsys.readouterr().out
    assert "80.0%" in md_cli
    assert "+50.0" in md_cli

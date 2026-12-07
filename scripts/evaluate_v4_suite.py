#!/usr/bin/env python3
"""Evaluate all frozen Enterprise2SQL-Bench v4.2 prediction suites and emit reports + LaTeX tables.

Evaluates:
  1. Primary 6-architecture Dev-60 & OOD-60 matrix on Gemini Flash (12 runs, 720 evaluations)
  2. Matched 6-architecture OOD-60 matrix on Gemini Flash-Lite (6 runs, 360 evaluations)
  3. Cross-tier 3-model scaling matrix (Flash-Lite vs Flash vs Pro) on matched OOD-24 (2x12 unseen clusters)

All metrics use B=10,000, seed=42, Wilson + Policy-Cluster Block Bootstrap 95% CIs,
Exact McNemar (Holm-Bonferroni corrected), and Policy-Cluster Paired Exact Sign tests.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

from enterprise2sql.evaluator import Evaluator, load_jsonl
from enterprise2sql.metrics import (
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_BOOTSTRAP_SEED,
    compare_systems,
    format_system_name,
    render_latex_booktabs,
    render_markdown_report,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PREDS_DIR = REPO_ROOT / "data/eval_v4/preds"
REPORTS_DIR = REPO_ROOT / "data/eval_v4/reports"
TABLES_DIR = REPO_ROOT / "paper/tables"

def _load_suite_status_module():
    """Import the sibling status module (works both as a script and when imported from tests)."""
    try:
        import eval_suite_status  # type: ignore[import-not-found]
    except ImportError:
        import sys

        spec = importlib.util.spec_from_file_location(
            "eval_suite_status", Path(__file__).resolve().parent / "eval_suite_status.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # required before exec for dataclass resolution
        spec.loader.exec_module(module)
        return module
    return eval_suite_status


_suite_status = _load_suite_status_module()
# Single source of truth for the 22-run suite layout (shared with scripts/eval_suite_status.py).
ALL_ARCHS = list(_suite_status.ALL_ARCHS)
PRO_ARCHS = list(_suite_status.PRO_ARCHS)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _latex_escape(text: str) -> str:
    return (
        text.replace("\\", r"\textbackslash{}")
        .replace("_", r"\_")
        .replace("%", r"\%")
        .replace("&", r"\&")
        .replace("#", r"\#")
    )


def render_dev_vs_ood_latex(
    comp_dev_ood: dict[str, Any],
    comp_ood: dict[str, Any],
    caption: str,
    label: str = "tab:flash_dev_vs_ood",
) -> str:
    """Render Dev-60 vs. Public OOD-60 generalization gap booktabs table."""
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lcccccc}",
        r"\toprule",
        r"Architecture (Gemini Flash) & Dev Acc (95\% Wilson CI) & OOD Acc (95\% Wilson CI) & OOD Cluster CI & $\Delta_{\mathrm{OOD}}$ (pp, Task CI) & $\Delta_{\mathrm{OOD}}$ Cluster CI & OOD Med Err \% \\",
        r"\midrule",
    ]
    for sys_key, m in comp_dev_ood["systems"].items():
        disp = _latex_escape(format_system_name(sys_key).replace(" (Flash)", ""))
        dev = m["dev_acc"]
        ood = m["ood_acc"]
        gap = m["ood_generalization_gap"]
        cb = comp_ood["systems"][sys_key]["overall_acc"].get("ci_95_cluster_bootstrap", ood["ci_95"])
        sev = comp_ood["systems"][sys_key]["error_severity"]
        med_str = f"{sev['median_rel_error_pct']:.1f}\\%" if sev["median_rel_error_pct"] is not None else "--"
        gap_ci = gap["ci_95_bootstrap"]
        gap_cb = gap.get("ci_95_cluster_bootstrap", gap_ci)
        gap_str = f"{gap['delta_ood_pp']:+.1f} [{gap_ci[0]:+.1f}, {gap_ci[1]:+.1f}]"
        gap_cb_str = f"[{gap_cb[0]:+.1f}, {gap_cb[1]:+.1f}]"
        lines.append(
            f"{disp} & "
            f"{dev['accuracy_pct']:.1f}\\% [{dev['ci_95'][0]:.1f}, {dev['ci_95'][1]:.1f}] & "
            f"{ood['accuracy_pct']:.1f}\\% [{ood['ci_95'][0]:.1f}, {ood['ci_95'][1]:.1f}] & "
            f"[{cb[0]:.1f}, {cb[1]:.1f}] & "
            f"{gap_str} & {gap_cb_str} & {med_str} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])
    return "\n".join(lines) + "\n"


def render_cross_tier_latex(
    comp_tier24: dict[str, Any],
    caption: str,
    label: str = "tab:cross_tier_ood24",
) -> str:
    """Render 3-tier scaling table (Flash-Lite vs Flash vs Pro) on matched OOD-24."""
    arch_labels = [
        ("static_dev_graph", "Static Dev Context Graph"),
        ("bm25_rag", "Naive BM25 RAG + SQL"),
        ("react_agent", "ReAct Multi-Hop Agent"),
        ("adaptive_graph", "Adaptive Context Graph"),
    ]
    sys_map = comp_tier24["systems"]
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lcccccc}",
        r"\toprule",
        r" & \multicolumn{2}{c}{Gemini Flash-Lite} & \multicolumn{2}{c}{Gemini Flash} & \multicolumn{2}{c}{Gemini Pro} \\",
        r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}",
        r"Architecture & Overall (Wilson CI) & Ax.2 & Overall (Wilson CI) & Ax.2 & Overall (Wilson CI) & Ax.2 \\",
        r"\midrule",
    ]
    for arch, disp in arch_labels:
        cells = []
        for prefix in ("flashlite", "flash", "pro"):
            m = sys_map[f"{prefix}_{arch}"]
            ov = m["overall_acc"]
            ax2 = m["by_axiom"].get("axiom_2", {}).get("accuracy_pct", 0.0)
            cells.append(f"{ov['accuracy_pct']:.1f}\\% [{ov['ci_95'][0]:.1f}, {ov['ci_95'][1]:.1f}]")
            cells.append(f"{ax2:.1f}\\%")
        lines.append(f"{disp} & " + " & ".join(cells) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])
    return "\n".join(lines) + "\n"


def main() -> int:
    # 0. Pre-flight gate: never score a suite that contains runner errors or missing tasks
    #    (e.g. a run interrupted by model-quota exhaustion) as if they were model failures.
    _suite_status.assert_suite_complete(PREDS_DIR, REPO_ROOT / "data")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    ev = Evaluator(
        db_path=REPO_ROOT / "artifacts/redwood_dwh.duckdb",
        data_dir=REPO_ROOT / "data",
    )

    flash_dev_records: dict[str, list[dict[str, Any]]] = {}
    flash_ood_records: dict[str, list[dict[str, Any]]] = {}
    flash_combined_records: dict[str, list[dict[str, Any]]] = {}
    lite_ood_records: dict[str, list[dict[str, Any]]] = {}
    pro_ood24_records: dict[str, list[dict[str, Any]]] = {}

    # 1. Evaluate all 6 Gemini Flash architectures on Dev-60 & OOD-60
    for arch in ALL_ARCHS:
        sys_key = f"flash_{arch}"
        dev_preds = load_jsonl(PREDS_DIR / f"flash_{arch}_dev60.jsonl")
        ood_preds = load_jsonl(PREDS_DIR / f"flash_{arch}_ood60.jsonl")
        assert len(dev_preds) == 60, f"flash_{arch}_dev60 expected 60 rows"
        assert len(ood_preds) == 60, f"flash_{arch}_ood60 expected 60 rows"

        dev_rep = ev.evaluate(
            dev_preds, split="dev", subset_only=True,
            n_bootstrap=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED,
        )
        ood_rep = ev.evaluate(
            ood_preds, split="test_ood_public", subset_only=True,
            n_bootstrap=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED,
        )
        _write_json(REPORTS_DIR / f"{sys_key}_dev60.json", dev_rep)
        _write_json(REPORTS_DIR / f"{sys_key}_ood60.json", ood_rep)

        flash_dev_records[sys_key] = dev_rep["per_task"]
        flash_ood_records[sys_key] = ood_rep["per_task"]
        flash_combined_records[sys_key] = dev_rep["per_task"] + ood_rep["per_task"]

    # 2. Evaluate all 6 Gemini Flash-Lite architectures on OOD-60
    for arch in ALL_ARCHS:
        sys_key = f"flashlite_{arch}"
        ood_preds = load_jsonl(PREDS_DIR / f"flashlite_{arch}_ood60.jsonl")
        assert len(ood_preds) == 60, f"flashlite_{arch}_ood60 expected 60 rows"
        ood_rep = ev.evaluate(
            ood_preds, split="test_ood_public", subset_only=True,
            n_bootstrap=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED,
        )
        _write_json(REPORTS_DIR / f"{sys_key}_ood60.json", ood_rep)
        lite_ood_records[sys_key] = ood_rep["per_task"]

    # 3. Evaluate all 4 Gemini Pro architectures on OOD-24 (2 tasks x 12 unseen clusters)
    ood24_ids: set[str] | None = None
    for arch in PRO_ARCHS:
        sys_key = f"pro_{arch}"
        ood_preds = load_jsonl(PREDS_DIR / f"pro_{arch}_ood24.jsonl")
        assert len(ood_preds) == 24, f"pro_{arch}_ood24 expected 24 rows"
        ids = {str(r["task_id"]) for r in ood_preds}
        if ood24_ids is None:
            ood24_ids = ids
        else:
            assert ids == ood24_ids, f"pro_{arch}_ood24 task_id mismatch"
        ood_rep = ev.evaluate(
            ood_preds, split="test_ood_public", subset_only=True,
            n_bootstrap=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED,
        )
        _write_json(REPORTS_DIR / f"{sys_key}_ood24.json", ood_rep)
        pro_ood24_records[sys_key] = ood_rep["per_task"]

    assert ood24_ids is not None and len(ood24_ids) == 24

    # 4. Build matched 3-tier OOD-24 comparison (exact same 24 task_ids across Flash-Lite, Flash, Pro)
    tier24_records: dict[str, list[dict[str, Any]]] = {}
    for arch in PRO_ARCHS:
        tier24_records[f"flashlite_{arch}"] = [r for r in lite_ood_records[f"flashlite_{arch}"] if r["task_id"] in ood24_ids]
        tier24_records[f"flash_{arch}"] = [r for r in flash_ood_records[f"flash_{arch}"] if r["task_id"] in ood24_ids]
        tier24_records[f"pro_{arch}"] = pro_ood24_records[f"pro_{arch}"]
        assert len(tier24_records[f"flashlite_{arch}"]) == 24
        assert len(tier24_records[f"flash_{arch}"]) == 24

    # 5. Multi-system statistical comparisons (B=10,000, seed=42)
    comp_flash_dev = compare_systems(flash_dev_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)
    comp_flash_ood = compare_systems(flash_ood_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)
    comp_flash_120 = compare_systems(flash_combined_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)
    comp_lite_ood = compare_systems(lite_ood_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)
    comp_pro_ood24 = compare_systems(pro_ood24_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)
    comp_tier24 = compare_systems(tier24_records, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)

    # Also matched 2-tier OOD-60 comparison (Flash-Lite vs Flash across all 6 architectures)
    two_tier60: dict[str, list[dict[str, Any]]] = {}
    for arch in ALL_ARCHS:
        two_tier60[f"flashlite_{arch}"] = lite_ood_records[f"flashlite_{arch}"]
        two_tier60[f"flash_{arch}"] = flash_ood_records[f"flash_{arch}"]
    comp_two_tier60 = compare_systems(two_tier60, n_resamples=DEFAULT_BOOTSTRAP_RESAMPLES, seed=DEFAULT_BOOTSTRAP_SEED)

    _write_json(REPO_ROOT / "data/eval_v4/summary_flash_dev60.json", comp_flash_dev)
    _write_json(REPO_ROOT / "data/eval_v4/summary_flash_ood60.json", comp_flash_ood)
    _write_json(REPO_ROOT / "data/eval_v4/summary_flash_dev_vs_ood120.json", comp_flash_120)
    _write_json(REPO_ROOT / "data/eval_v4/summary_flashlite_ood60.json", comp_lite_ood)
    _write_json(REPO_ROOT / "data/eval_v4/summary_flashlite_vs_flash_ood60.json", comp_two_tier60)
    _write_json(REPO_ROOT / "data/eval_v4/summary_pro_ood24.json", comp_pro_ood24)
    _write_json(REPO_ROOT / "data/eval_v4/summary_cross_tier_ood24.json", comp_tier24)

    # 6. Emit publication LaTeX tables
    (TABLES_DIR / "flash_dev_vs_ood.tex").write_text(
        render_dev_vs_ood_latex(
            comp_flash_120,
            comp_flash_ood,
            caption=(
                r"In-Distribution (Dev, $N=60$, 12 clusters) vs.\ Policy-Disjoint OOD Generalization "
                r"(Public OOD Test, $N=60$, 12 unseen clusters) on Gemini Flash (equalized \texttt{max\_steps=8}). "
                r"$\Delta_{\mathrm{OOD}} = \mathrm{Acc}_{\mathrm{Dev}} - \mathrm{Acc}_{\mathrm{OOD}}$ "
                r"with both task-level and policy-cluster block bootstrap 95\% CIs ($B=10{,}000$, seed $=42$)."
            ),
            label="tab:flash_dev_vs_ood",
        ),
        encoding="utf-8",
    )

    (TABLES_DIR / "flash_ood60.tex").write_text(
        render_latex_booktabs(
            comp_flash_ood,
            caption=(
                r"Public OOD Test Evaluation across 6 Reference Architectures (Gemini Flash, "
                r"$N=60$ stratified across all 12 unseen OOD policy clusters; 95\% Wilson and "
                r"Policy-Cluster Block Bootstrap CIs, $B=10{,}000$, seed $=42$)."
            ),
            label="tab:flash_ood60",
        ),
        encoding="utf-8",
    )

    (TABLES_DIR / "flashlite_ood60.tex").write_text(
        render_latex_booktabs(
            comp_lite_ood,
            caption=(
                r"Public OOD Test Evaluation across 6 Reference Architectures on Lightweight Tier "
                r"(Gemini Flash-Lite, $N=60$ across all 12 unseen OOD policy clusters; 95\% Wilson "
                r"and Policy-Cluster Block Bootstrap CIs, $B=10{,}000$, seed $=42$)."
            ),
            label="tab:flashlite_ood60",
        ),
        encoding="utf-8",
    )

    (TABLES_DIR / "cross_tier_ood24.tex").write_text(
        render_cross_tier_latex(
            comp_tier24,
            caption=(
                r"Three-Tier Model Scaling $\times$ Context Architecture Matrix on Matched Public OOD-24 "
                r"($N=24$, 2 tasks $\times$ all 12 unseen OOD policy clusters; identical task IDs across "
                r"Gemini Flash-Lite, Gemini Flash, and Gemini Pro; 95\% Wilson CIs)."
            ),
            label="tab:cross_tier_ood24",
        ),
        encoding="utf-8",
    )

    # 7. Emit consolidated Markdown report
    md_parts = [
        render_markdown_report(comp_flash_ood, title="Enterprise2SQL-Bench v4.2 — Public OOD-60 (Gemini Flash)"),
        "\n---\n",
        render_markdown_report(comp_flash_dev, title="Enterprise2SQL-Bench v4.2 — In-Distribution Dev-60 (Gemini Flash)"),
        "\n---\n",
        render_markdown_report(comp_lite_ood, title="Enterprise2SQL-Bench v4.2 — Public OOD-60 (Gemini Flash-Lite)"),
        "\n---\n",
        render_markdown_report(comp_tier24, title="Enterprise2SQL-Bench v4.2 — 3-Tier Scaling Matched OOD-24 (Flash-Lite vs Flash vs Pro)"),
    ]
    (REPO_ROOT / "data/eval_v4/EVALUATION_REPORT.md").write_text("\n".join(md_parts), encoding="utf-8")

    print("Successfully evaluated all 22 runs (1,176 task evaluations) and emitted reports + LaTeX tables.")
    for label_name, comp in [
        ("FLASH DEV-60", comp_flash_dev),
        ("FLASH OOD-60", comp_flash_ood),
        ("FLASH-LITE OOD-60", comp_lite_ood),
        ("PRO OOD-24", comp_pro_ood24),
    ]:
        print(f"\n=== {label_name} ===")
        for sk, m in comp["systems"].items():
            ov = m["overall_acc"]
            ax2 = m["by_axiom"].get("axiom_2", {}).get("accuracy_pct", 0.0)
            cl = m["clarify"]["f1"]
            me = m["error_severity"]["median_rel_error_pct"]
            print(
                f"  {format_system_name(sk):40s} Acc={ov['accuracy_pct']:5.1f}% "
                f"W={ov['ci_95']} CB={ov['ci_95_cluster_bootstrap']} "
                f"Ax2={ax2:5.1f}% ClF1={cl:.3f} MedErr={me}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

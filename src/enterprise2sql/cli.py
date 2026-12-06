"""Command-line interface for Enterprise2SQL-Bench (`e2s-bench`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from enterprise2sql.baselines import run_all_baselines
from enterprise2sql.builder import build_benchmark
from enterprise2sql.evaluator import (
    DEFAULT_DATA_DIR,
    DEFAULT_REPO_ROOT,
    Evaluator,
    run_integrity_audit,
    score_predictions,
    validate_submission,
)


def _format_report_markdown(report: dict[str, Any], title: str | None = None) -> str:
    """Format an evaluation report JSON into a clean Markdown summary."""
    lines: list[str] = []
    heading = title or f"Enterprise2SQL-Bench Evaluation Report ({report.get('split', 'summary')})"
    lines.append(f"# {heading}")
    lines.append("")

    # Evaluator.evaluate() report format
    if "overall_accuracy_pct" in report and "by_category" in report:
        lines.append("## Summary")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|---|---:|")
        lines.append(f"| Split | `{report.get('split', 'dev')}` |")
        lines.append(
            f"| Tasks Evaluated | {report.get('evaluated_tasks', 0)} / {report.get('total_tasks', 0)} |"
        )
        lines.append(
            f"| Overall Accuracy | **{report['overall_accuracy_pct']:.2f}%** ({report.get('overall_correct', 0)}/{report.get('total_tasks', 0)}) |"
        )
        lines.append(f"| EX_sql (SQL Accuracy) | {report.get('ex_sql_pct', 0.0):.2f}% |")
        lines.append(f"| SQL Exec Rate | {report.get('sql_exec_rate', 0.0) * 100:.2f}% |")
        lines.append(
            f"| Clarify F1 (P / R) | {report.get('clarify_f1', 0.0):.3f} ({report.get('clarify_precision', 0.0):.3f} / {report.get('clarify_recall', 0.0):.3f}) |"
        )
        eff = report.get("efficiency") or {}
        if eff:
            lines.append(f"| Mean Tool Calls | {eff.get('mean_tool_calls', 0.0):.2f} |")
            lines.append(f"| Mean Total Tokens | {eff.get('mean_total_tokens', 0.0):.1f} |")
            lines.append(f"| Mean Latency (s) | {eff.get('mean_latency_sec', 0.0):.4f} |")

        lines.append("")
        lines.append("## Per-Category Accuracy")
        lines.append("")
        lines.append("| Category | Correct | Total | Accuracy |")
        lines.append("|---|---:|---:|---:|")
        for cat, stats in sorted(report["by_category"].items()):
            lines.append(
                f"| `{cat}` | {stats.get('correct', 0)} | {stats.get('total', 0)} | {stats.get('accuracy_pct', 0.0):.2f}% |"
            )

        failures = report.get("failure_breakdown") or {}
        if failures:
            lines.append("")
            lines.append("## Failure Breakdown")
            lines.append("")
            lines.append("| Reason | Count |")
            lines.append("|---|---:|")
            for reason, cnt in sorted(failures.items(), key=lambda kv: (-kv[1], kv[0])):
                lines.append(f"| `{reason}` | {cnt} |")
        return "\n".join(lines) + "\n"

    # Legacy single-run eval JSON (e.g. data/eval_v3_1_adaptive_axiom2.json)
    if "accuracy_pct" in report and "by_category" in report:
        lines.append("## Summary")
        lines.append("")
        lines.append(
            f"- **Overall**: **{report['accuracy_pct']:.2f}%** ({report.get('pass', 0)}/{report.get('total', 0)})"
        )
        by_split = report.get("by_split") or {}
        for sp, st in sorted(by_split.items()):
            lines.append(f"- **{sp}**: {st.get('accuracy_pct', 0.0):.2f}% ({st.get('pass', 0)}/{st.get('total', 0)})")
        lines.append("")
        lines.append("## Per-Category Accuracy")
        lines.append("")
        lines.append("| Category | Pass | Total | Accuracy |")
        lines.append("|---|---:|---:|---:|")
        for cat, st in sorted(report["by_category"].items()):
            lines.append(f"| `{cat}` | {st.get('pass', 0)} | {st.get('total', 0)} | {st.get('accuracy_pct', 0.0):.2f}% |")
        return "\n".join(lines) + "\n"

    # Multi-system eval JSON (e.g. data/eval_v2_1_4way.json)
    lines.append("| System | Overall | Dev | Test |")
    lines.append("|---|---:|---:|---:|")
    for sys_name, entry in report.items():
        if not isinstance(entry, dict):
            continue
        overall = entry.get("accuracy_pct", entry.get("overall_accuracy_pct"))
        by_sp = entry.get("by_split") or {}
        dev_acc = (by_sp.get("dev") or {}).get("accuracy_pct")
        test_acc = (by_sp.get("test") or {}).get("accuracy_pct")
        ov_s = f"{overall:.2f}%" if isinstance(overall, (int, float)) else "-"
        dv_s = f"{dev_acc:.2f}%" if isinstance(dev_acc, (int, float)) else "-"
        ts_s = f"{test_acc:.2f}%" if isinstance(test_acc, (int, float)) else "-"
        lines.append(f"| `{sys_name}` | {ov_s} | {dv_s} | {ts_s} |")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="e2s-bench", description="Enterprise2SQL-Bench CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # build
    p_build = sub.add_parser("build", help="Build DuckDB DWH and FTS5 chaos corpus index")
    p_build.add_argument("--work-dir", default="artifacts", help="Output directory for built DB & index")
    mode = p_build.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Fast offline/CI build (no HF download)")
    mode.add_argument("--full", action="store_true", help="Full build fetching real EnterpriseRAG-Bench docs from HF")
    p_build.add_argument("--erb-parquet", default=None, help="Optional local path to EnterpriseRAG-Bench test.parquet")

    # run-baselines
    p_run = sub.add_parser("run-baselines", help="Run 4 official baselines and emit predictions_*.jsonl")
    p_run.add_argument("--work-dir", default="artifacts")
    p_run.add_argument("--questions", default=str(DEFAULT_DATA_DIR / "dev_questions.jsonl"))

    # score (legacy)
    p_score = sub.add_parser("score", help="Score a predictions.jsonl file with the legacy scorer")
    p_score.add_argument("--db", required=True, help="Path to redwood_dwh.duckdb")
    p_score.add_argument("--predictions", required=True, help="Path to predictions.jsonl")
    p_score.add_argument("--questions", default=str(DEFAULT_DATA_DIR / "dev_questions.jsonl"))

    # audit
    p_audit = sub.add_parser("audit", help="Run automated benchmark integrity & zero-leakage audits")
    p_audit.add_argument("--root-dir", default=str(DEFAULT_REPO_ROOT), help="Repository root directory")
    p_audit.add_argument("--data-dir", default=None, help="Override data directory (defaults to <root-dir>/data)")
    p_audit.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # eval
    p_eval = sub.add_parser("eval", help="Evaluate a Prediction JSONL file on a benchmark split")
    p_eval.add_argument("--predictions", required=True, help="Path to predictions JSONL")
    p_eval.add_argument("--split", default="dev", choices=["dev", "test"], help="Benchmark split to evaluate")
    p_eval.add_argument("--db", default=None, help="Optional DuckDB path to execute predicted SQL")
    p_eval.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Directory containing split JSONL files")
    p_eval.add_argument("--rel-tol", type=float, default=0.005, help="Relative numerical tolerance")
    p_eval.add_argument("--abs-tol", type=float, default=0.01, help="Absolute numerical tolerance")
    p_eval.add_argument("--subset", action="store_true", help="Evaluate only task_ids present in predictions")
    p_eval.add_argument("--output", default=None, help="Optional path to save full JSON evaluation report")

    # validate-submission
    p_val = sub.add_parser("validate-submission", help="Validate a Blind Test submission JSONL (300 rows)")
    p_val.add_argument("predictions", help="Path to blind test submission JSONL")
    p_val.add_argument(
        "--blind-test",
        default=str(DEFAULT_DATA_DIR / "test_questions_blind.jsonl"),
        help="Path to test_questions_blind.jsonl",
    )
    p_val.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # report
    p_rep = sub.add_parser("report", help="Render an evaluation report JSON as Markdown or JSON")
    p_rep.add_argument("input_json", help="Path to evaluation report JSON")
    p_rep.add_argument("--format", dest="fmt", default="markdown", choices=["markdown", "json"], help="Output format")
    p_rep.add_argument("--title", default=None, help="Optional report heading title")
    p_rep.add_argument("--output", default=None, help="Optional output file path")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "build":
        build_benchmark(
            work_dir=Path(args.work_dir),
            chaos_docs_path=DEFAULT_DATA_DIR / "chaos_docs.jsonl",
            full=bool(args.full),
            erb_parquet=Path(args.erb_parquet) if args.erb_parquet else None,
        )
        return 0

    if args.command == "run-baselines":
        run_all_baselines(
            work_dir=Path(args.work_dir),
            questions_path=Path(args.questions),
        )
        return 0

    if args.command == "score":
        report = score_predictions(
            db_path=Path(args.db),
            questions_path=Path(args.questions),
            predictions_path=Path(args.predictions),
        )
        print(json.dumps({k: v for k, v in report.items() if k != "per_question"}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "audit":
        res = run_integrity_audit(root_dir=args.root_dir, data_dir=args.data_dir)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            status = "PASS" if res["passed"] else "FAIL"
            print(f"Enterprise2SQL-Bench Integrity Audit: {status}")
            for name, detail in res["checks"].items():
                mark = "PASS" if detail["passed"] else "FAIL"
                print(f"  [{mark}] {name}: {json.dumps(detail, ensure_ascii=False)}")
        return 0 if res["passed"] else 1

    if args.command == "eval":
        evaluator = Evaluator(
            data_dir=args.data_dir,
            db_path=args.db,
            rel_tol=args.rel_tol,
            abs_tol=args.abs_tol,
        )
        report = evaluator.evaluate(
            predictions=Path(args.predictions),
            split=args.split,
            subset_only=bool(args.subset),
        )
        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        summary = {k: v for k, v in report.items() if k != "per_task"}
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if args.command == "validate-submission":
        res = validate_submission(args.predictions, blind_test_path=args.blind_test)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            status = "VALID" if res["valid"] else "INVALID"
            print(f"Submission Validation: {status} ({res['num_rows']}/{res['expected_rows']} rows)")
            print(f"  Actions: {res['action_counts']}")
            for w in res["warnings"]:
                print(f"  [WARN] {w}")
            for err in res["errors"]:
                print(f"  [ERROR] {err}")
        return 0 if res["valid"] else 1

    if args.command == "report":
        raw = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
        if args.fmt == "json":
            rendered = json.dumps(raw, indent=2, ensure_ascii=False) + "\n"
        else:
            rendered = _format_report_markdown(raw, title=args.title)
        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

"""Command-line interface for Enterprise2SQL-Bench (`e2s-bench`)."""

import argparse
import json
from pathlib import Path

from enterprise2sql.baselines import run_all_baselines
from enterprise2sql.builder import build_benchmark
from enterprise2sql.evaluator import score_predictions


DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def main():
    parser = argparse.ArgumentParser(prog="e2s-bench", description="Enterprise2SQL-Bench CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Build DuckDB DWH and FTS5 chaos corpus index")
    p_build.add_argument("--work-dir", default="artifacts", help="Output directory for built DB & index")
    mode = p_build.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Fast offline/CI build (no HF download)")
    mode.add_argument("--full", action="store_true", help="Full build fetching real EnterpriseRAG-Bench docs from HF")
    p_build.add_argument("--erb-parquet", default=None, help="Optional local path to EnterpriseRAG-Bench test.parquet")

    p_run = sub.add_parser("run-baselines", help="Run 4 official baselines and emit predictions_*.jsonl")
    p_run.add_argument("--work-dir", default="artifacts")
    p_run.add_argument("--questions", default=str(DEFAULT_DATA_DIR / "questions.jsonl"))

    p_score = sub.add_parser("score", help="Score a predictions.jsonl file with the official evaluator")
    p_score.add_argument("--db", required=True, help="Path to redwood_dwh.duckdb")
    p_score.add_argument("--predictions", required=True, help="Path to predictions.jsonl")
    p_score.add_argument("--questions", default=str(DEFAULT_DATA_DIR / "questions.jsonl"))

    args = parser.parse_args()

    if args.command == "build":
        build_benchmark(
            work_dir=Path(args.work_dir),
            chaos_docs_path=DEFAULT_DATA_DIR / "chaos_docs.jsonl",
            full=bool(args.full),
            erb_parquet=Path(args.erb_parquet) if args.erb_parquet else None,
        )
    elif args.command == "run-baselines":
        run_all_baselines(
            work_dir=Path(args.work_dir),
            questions_path=Path(args.questions),
        )
    elif args.command == "score":
        report = score_predictions(
            db_path=Path(args.db),
            questions_path=Path(args.questions),
            predictions_path=Path(args.predictions),
        )
        print(json.dumps({k: v for k, v in report.items() if k != "per_question"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

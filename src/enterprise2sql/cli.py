"""Command-line interface for Enterprise2SQL-Bench (`e2s-bench`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from enterprise2sql import __version__
from enterprise2sql.agents import (
    AdaptiveContextGraphAgent,
    GeminiAPIClient,
    MultiQueryHybridRAGAgent,
    NaiveBM25RAGAgent,
    OpenAICompatibleClient,
    PureSchemaNL2SQLAgent,
    ReActMultiHopAgent,
    StaticDevGraphAgent,
)
from enterprise2sql.baselines import run_all_baselines
from enterprise2sql.builder import DEFAULT_SEED, ERB_HF_REVISION, build_benchmark, generate_shuffled_accounts
from enterprise2sql.env import BenchmarkEnv
from enterprise2sql.evaluator import (
    Evaluator,
    load_jsonl,
    resolve_data_dir,
    run_integrity_audit,
    score_predictions,
    validate_submission,
)
from enterprise2sql.metrics import (
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_BOOTSTRAP_SEED,
    compare_systems,
    render_latex_booktabs,
    render_markdown_report,
)
from enterprise2sql.redteam import run_all_redteam_attacks


def _load_systems_for_report(input_paths: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Load one or more evaluation JSON files into `{system_name: per_task_records}`."""
    systems: dict[str, list[dict[str, Any]]] = {}
    for raw_path in input_paths:
        p = Path(raw_path)
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {p}, got {type(data).__name__}")

        if "per_task" in data and isinstance(data["per_task"], list):
            label = str(data.get("system_name") or p.stem)
            systems[label] = data["per_task"]
            continue

        matched = False
        container = data.get("systems") if isinstance(data.get("systems"), dict) else data
        for key, entry in container.items():
            if isinstance(entry, dict) and isinstance(entry.get("per_task"), list):
                systems[key] = entry["per_task"]
                matched = True
        if not matched:
            raise ValueError(f"Unrecognized evaluation report format in {p}")
    return systems


def build_parser() -> argparse.ArgumentParser:
    data_dir = resolve_data_dir()

    parser = argparse.ArgumentParser(prog="e2s-bench", description="Enterprise2SQL-Bench CLI (v4.2)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # build
    p_build = sub.add_parser("build", help="Build DuckDB DWH (15 tables) and FTS5 chaos corpus index")
    p_build.add_argument("--work-dir", default="artifacts", help="Output directory for built DB & index")
    mode = p_build.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="Fast offline/CI build (no HF download)")
    mode.add_argument("--full", action="store_true", help="Full build fetching pinned EnterpriseRAG-Bench docs from HF")
    p_build.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic RNG seed (default: 42)")
    p_build.add_argument("--revision", default=ERB_HF_REVISION, help="Pinned EnterpriseRAG-Bench HF revision SHA")
    p_build.add_argument("--cache-dir", default=".cache/enterprise2sql", help="Cache directory for downloaded HF parquet")
    p_build.add_argument("--erb-parquet", default=None, help="Optional local path to EnterpriseRAG-Bench test.parquet")
    p_build.add_argument("--data-dir", default=str(data_dir), help="Directory containing chaos_docs.jsonl")

    # run-baselines
    p_run = sub.add_parser("run-baselines", help="Run built-in zero-oracle SDK rule baselines")
    p_run.add_argument("--work-dir", default="artifacts")
    p_run.add_argument("--questions", default=str(data_dir / "dev_questions.jsonl"))
    p_run.add_argument("--limit", type=int, default=None, help="Optional task limit for quick smoke runs")

    # run-agent (reproducible multi-architecture LLM evaluation CLI)
    p_agent = sub.add_parser("run-agent", help="Run a reference LLM agent architecture via standard API")
    p_agent.add_argument(
        "--arch",
        required=True,
        choices=["pure_nl2sql", "bm25_rag", "hybrid_rag", "static_dev_graph", "react_agent", "adaptive_graph"],
    )
    p_agent.add_argument("--provider", default="gemini", choices=["gemini", "openai"])
    p_agent.add_argument("--model", required=True, help="Exact model ID (e.g., gemini-2.5-flash, gpt-4o-mini)")
    p_agent.add_argument("--base-url", default="https://api.openai.com/v1", help="OpenAI-compatible base URL")
    p_agent.add_argument("--split", default="test_ood_public", choices=["dev", "test_ood_public", "test_ood", "all"])
    p_agent.add_argument("--work-dir", default="artifacts", help="Directory containing redwood_dwh.duckdb & corpus_v2_fts.sqlite")
    p_agent.add_argument("--data-dir", default=str(data_dir))
    p_agent.add_argument("--limit", type=int, default=None)
    p_agent.add_argument("--temperature", type=float, default=0.0)
    p_agent.add_argument("--predictions-out", required=True, help="Output path for Prediction JSONL")
    p_agent.add_argument("--report-out", default=None, help="Optional output path for evaluated JSON report")

    # score
    p_score = sub.add_parser("score", help="Score a predictions.jsonl file safely via ReadOnlyDWH")
    p_score.add_argument("--db", required=True, help="Path to redwood_dwh.duckdb")
    p_score.add_argument("--predictions", required=True, help="Path to predictions.jsonl")
    p_score.add_argument("--questions", default=str(data_dir / "test_ood_questions.jsonl"))

    # audit
    p_audit = sub.add_parser("audit", help="Run automated benchmark integrity & zero-leakage audits")
    p_audit.add_argument("--root-dir", default=None, help="Optional repository root directory override")
    p_audit.add_argument("--data-dir", default=None, help="Optional data directory override (honors E2S_DATA_DIR)")
    p_audit.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # redteam
    p_rt = sub.add_parser("redteam", help="Run all 5 automated adversarial Red-Team axiom attackers live")
    p_rt.add_argument("--work-dir", default="artifacts", help="Directory containing built DWH & FTS5 index")
    p_rt.add_argument("--data-dir", default=str(data_dir), help="Directory containing chaos_docs.jsonl & splits")
    p_rt.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p_rt.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # eval
    p_eval = sub.add_parser("eval", help="Evaluate a Prediction JSONL file on a benchmark split")
    p_eval.add_argument("--predictions", required=True, help="Path to predictions JSONL")
    p_eval.add_argument(
        "--split",
        default="test_ood_public",
        choices=["dev", "test_ood_public", "test_ood", "all"],
        help="Benchmark split to evaluate",
    )
    p_eval.add_argument("--db", default=None, help="Optional DuckDB path to execute predicted SQL")
    p_eval.add_argument("--data-dir", default=str(data_dir), help="Directory containing split JSONL files")
    p_eval.add_argument("--rel-tol", type=float, default=0.005, help="Relative numerical tolerance")
    p_eval.add_argument("--abs-tol", type=float, default=0.01, help="Absolute numerical tolerance")
    p_eval.add_argument("--subset", action="store_true", help="Evaluate only task_ids present in predictions")
    p_eval.add_argument("--n-bootstrap", type=int, default=DEFAULT_BOOTSTRAP_RESAMPLES, help="Bootstrap resamples")
    p_eval.add_argument("--seed", type=int, default=DEFAULT_BOOTSTRAP_SEED, help="Bootstrap random seed")
    p_eval.add_argument("--system-name", default=None, help="Optional system identifier stored in JSON report")
    p_eval.add_argument("--output", default=None, help="Optional path to save full JSON evaluation report")

    # validate-submission
    p_val = sub.add_parser("validate-submission", help="Validate a submission JSONL against a reference task split")
    p_val.add_argument("predictions", help="Path to submission JSONL")
    p_val.add_argument(
        "--reference-tasks",
        "--blind-test",
        dest="reference_tasks",
        default=str(data_dir / "test_ood_questions.jsonl"),
        help="Path to reference task JSONL (defaults to test_ood_questions.jsonl)",
    )
    p_val.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # report
    p_rep = sub.add_parser(
        "report",
        help="Render evaluation report JSON(s) as Markdown, LaTeX (booktabs), or JSON with Wilson/Cluster CI & Holm McNemar",
    )
    p_rep.add_argument("input_json", nargs="+", help="One or more evaluation report JSON files")
    p_rep.add_argument(
        "--format",
        dest="fmt",
        default="markdown",
        choices=["markdown", "latex", "json"],
        help="Output format (markdown, latex booktabs, or json)",
    )
    p_rep.add_argument("--title", default=None, help="Optional Markdown heading or LaTeX caption")
    p_rep.add_argument("--label", default="tab:e2s_results", help="LaTeX table label")
    p_rep.add_argument("--n-bootstrap", type=int, default=DEFAULT_BOOTSTRAP_RESAMPLES, help="Bootstrap resamples")
    p_rep.add_argument("--seed", type=int, default=DEFAULT_BOOTSTRAP_SEED, help="Bootstrap random seed")
    p_rep.add_argument("--output", default=None, help="Optional output file path")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "build":
        chaos_path = Path(args.data_dir) / "chaos_docs.jsonl"
        if not chaos_path.exists():
            raise FileNotFoundError(
                f"chaos_docs.jsonl not found at {chaos_path}. "
                "Run inside a repository checkout or set E2S_DATA_DIR / --data-dir."
            )
        build_benchmark(
            work_dir=Path(args.work_dir),
            chaos_docs_path=chaos_path,
            full=bool(args.full),
            erb_parquet=Path(args.erb_parquet) if args.erb_parquet else None,
            seed=args.seed,
            revision=args.revision,
            cache_dir=Path(args.cache_dir),
        )
        return 0

    if args.command == "run-baselines":
        run_all_baselines(
            work_dir=Path(args.work_dir),
            questions_path=Path(args.questions),
            limit=args.limit,
        )
        return 0

    if args.command == "run-agent":
        if args.provider == "gemini":
            client = GeminiAPIClient(model_id=args.model)
        else:
            client = OpenAICompatibleClient(model_id=args.model, base_url=args.base_url)

        arch_map = {
            "pure_nl2sql": lambda: PureSchemaNL2SQLAgent(client, temperature=args.temperature),
            "bm25_rag": lambda: NaiveBM25RAGAgent(client, temperature=args.temperature),
            "hybrid_rag": lambda: MultiQueryHybridRAGAgent(client, temperature=args.temperature),
            "static_dev_graph": lambda: StaticDevGraphAgent(client, temperature=args.temperature),
            "react_agent": lambda: ReActMultiHopAgent(client, adaptive_discovery=False, temperature=args.temperature),
            "adaptive_graph": lambda: AdaptiveContextGraphAgent(client, temperature=args.temperature),
        }
        agent = arch_map[args.arch]()
        work_dir = Path(args.work_dir)
        data_path = Path(args.data_dir)
        cg_path = data_path / "context_graph.json"
        evaluator = Evaluator(data_dir=data_path, db_path=work_dir / "redwood_dwh.duckdb")
        with BenchmarkEnv.from_paths(
            db_path=work_dir / "redwood_dwh.duckdb",
            fts_path=work_dir / "corpus_v2_fts.sqlite",
            context_graph_path=cg_path if cg_path.exists() else None,
            split=args.split,
        ) as env:
            preds = evaluator.run_agent(
                agent, env, split=args.split, limit=args.limit, output_path=Path(args.predictions_out)
            )
        report = evaluator.evaluate(preds, split=args.split, subset_only=(args.limit is not None))
        report["system_name"] = f"{args.provider}_{args.arch}"
        report["model_id"] = args.model
        if args.report_out:
            out_p = Path(args.report_out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "per_task"}, indent=2, ensure_ascii=False))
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

    if args.command == "redteam":
        work_dir = Path(args.work_dir)
        data_dir = Path(args.data_dir)
        _, cohorts = generate_shuffled_accounts(seed=args.seed)
        chaos_accts = {
            a["acct_cd"]
            for k in ("dev_escrow", "dev_rebal_mid_to_ent", "ood_ma_divest", "ood_devrel_smb_to_mid", "ood_loadtest_tenants")
            for a in cohorts[k]
        }
        chaos_docs = load_jsonl(data_dir / "chaos_docs.jsonl")
        tasks = load_jsonl(data_dir / "dev_questions.jsonl") + load_jsonl(data_dir / "test_ood_questions.jsonl")
        res = run_all_redteam_attacks(
            db_path=work_dir / "redwood_dwh.duckdb",
            fts_path=work_dir / "corpus_v2_fts.sqlite",
            chaos_docs=chaos_docs,
            tasks=tasks,
            chaos_acct_codes=chaos_accts,
        )
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"Enterprise2SQL-Bench Red-Team Verification: {'PASS' if res['passed'] else 'FAIL'}")
            for name, detail in res["attacks"].items():
                print(f"  [{'PASS' if detail['passed'] else 'FAIL'}] {name}")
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
            n_bootstrap=args.n_bootstrap,
            seed=args.seed,
        )
        if args.system_name:
            report["system_name"] = args.system_name
        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        summary = {k: v for k, v in report.items() if k != "per_task"}
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if args.command == "validate-submission":
        res = validate_submission(args.predictions, blind_test_path=args.reference_tasks)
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
        systems = _load_systems_for_report(args.input_json)
        comparison = compare_systems(
            systems,
            n_resamples=args.n_bootstrap,
            seed=args.seed,
        )
        if args.fmt == "json":
            rendered = json.dumps(comparison, indent=2, ensure_ascii=False) + "\n"
        elif args.fmt == "latex":
            sample_n = next(iter(comparison["systems"].values()))["n_tasks"]
            b_tex = f"{args.n_bootstrap:,}".replace(",", "{,}")
            caption = args.title or (
                f"Enterprise2SQL-Bench Quantitative Evaluation "
                f"($N={sample_n}$; 95\\% Wilson \\& Cluster-Bootstrap CI, $B={b_tex}$, seed={args.seed})."
            )
            rendered = render_latex_booktabs(comparison, caption=caption, label=args.label)
        else:
            title = args.title or "Enterprise2SQL-Bench Quantitative Evaluation Report"
            rendered = render_markdown_report(comparison, title=title)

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

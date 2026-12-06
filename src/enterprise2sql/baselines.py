"""Built-in Zero-Oracle Reference Baselines built on the Enterprise2SQL-Bench SDK.

These lightweight deterministic agents operate strictly on sanitized tasks
(`task_id`, `question_en`) through `BenchmarkEnv` (`ReadOnlyDWH`, `RestrictedSearchTool`,
and optional Dev-only `context_graph`) with zero access to ground-truth fields.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from enterprise2sql.agent import BaseAgent, Prediction, get_task_id
from enterprise2sql.env import BenchmarkEnv
from enterprise2sql.evaluator import Evaluator, load_jsonl, resolve_data_dir


class PureNL2SQLBaseline(BaseAgent):
    """Schema-only naive heuristic baseline (no search, no context graph)."""

    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        tid = get_task_id(task)
        q = str(task["question_en"]).lower()
        qtr = "2025-Q2" if "q2 2025" in q else "2025-Q3"

        if "pipeline arr" in q:
            sql = f"SELECT ROUND(SUM(arr_val), 2) FROM tbl_crm_pipe WHERE close_qtr = '{qtr}'"
        elif "mrr" in q and "churn" in q:
            sql = "SELECT ROUND(SUM(mrr_val), 2) FROM tbl_sub_hist WHERE sub_sts = 'X'"
        elif "mrr" in q:
            sql = "SELECT ROUND(SUM(mrr_val), 2) FROM tbl_sub_hist WHERE sub_sts = 'A'"
        elif "tokens" in q:
            sql = "SELECT SUM(tok_in + tok_out) FROM tbl_tok_log"
        elif "usage billing" in q:
            sql = "SELECT ROUND(SUM(d.raw_amt * fx.usd_rate), 2) FROM tbl_chg_ev_v2 d JOIN dim_fx fx ON d.ccy_cd = fx.ccy_cd"
        else:
            sql = f"SELECT ROUND(SUM(amt_a), 2) FROM tbl_inv_hdr WHERE qtr = '{qtr}' AND sts_cd = 'P1'"

        val = env.dwh.query_scalar(sql) if env.dwh is not None else None
        return Prediction(
            task_id=tid,
            action="sql",
            sql=sql,
            answer_value=float(val) if val is not None else None,
        )


class FlatBM25Baseline(BaseAgent):
    """Zero-oracle Top-5 BM25 search baseline checking conflict cues before emitting naive SQL."""

    _CONFLICT_CUES = ("unresolved", "have not aligned", "flag the disagreement", "ask for clarification")

    def __init__(self) -> None:
        self._fallback = PureNL2SQLBaseline()

    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        tid = get_task_id(task)
        q = str(task["question_en"])
        cited: list[str] = []
        if env.search is not None:
            hits = env.search.search(q, top_k=5)
            cited = [h["doc_id"] for h in hits]
            for h in hits:
                body = f"{h.get('title', '')} {h.get('content', '')}".lower()
                if any(cue in body for cue in self._CONFLICT_CUES):
                    return Prediction(
                        task_id=tid,
                        action="clarify",
                        clarify_reason=f"Unresolved organizational definition conflict cited in {h['doc_id']}.",
                        cited_doc_ids=cited,
                    )

        pred = self._fallback.solve(task, env)
        pred.cited_doc_ids = cited
        return pred


def run_all_baselines(work_dir: Path, questions_path: Path | None = None, limit: int | None = None) -> dict[str, Any]:
    """Run built-in zero-oracle SDK baselines against a built DWH + FTS5 corpus."""
    work_dir = Path(work_dir)
    db_path = work_dir / "redwood_dwh.duckdb"
    fts_path = work_dir / "corpus_v2_fts.sqlite"
    data_dir = resolve_data_dir()
    q_path = Path(questions_path) if questions_path is not None else (data_dir / "dev_questions.jsonl")
    if not q_path.exists():
        raise FileNotFoundError(
            f"Questions file not found at {q_path}. Pass --questions or set E2S_DATA_DIR."
        )
    tasks = load_jsonl(q_path)
    cg_path = q_path.parent / "context_graph.json"
    if not cg_path.exists():
        cg_path = data_dir / "context_graph.json"

    evaluator = Evaluator(data_dir=q_path.parent, db_path=db_path)
    agents: dict[str, BaseAgent] = {
        "pure_nl2sql": PureNL2SQLBaseline(),
        "flat_bm25_rag": FlatBM25Baseline(),
    }

    summary: dict[str, Any] = {}
    with BenchmarkEnv.from_paths(
        db_path=db_path,
        fts_path=fts_path,
        context_graph_path=cg_path if cg_path.exists() else None,
        split="dev",
    ) as env:
        for name, agent in agents.items():
            pred_path = work_dir / f"predictions_{name}.jsonl"
            preds = evaluator.run_agent(
                agent,
                env,
                split="dev",
                limit=limit,
                output_path=pred_path,
                questions=tasks,
            )
            report = evaluator.evaluate(
                preds,
                split="dev",
                questions=tasks,
                subset_only=(limit is not None),
            )
            summary[name] = {k: v for k, v in report.items() if k not in {"per_task", "metrics"}}
            print(
                f"{name:18s} | Acc={report['overall_accuracy_pct']:5.1f}% | "
                f"EX_sql={report['ex_sql_pct']:5.1f}% | ClarifyF1={report['clarify_f1']:.3f}"
            )
    return summary

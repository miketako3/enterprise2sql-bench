"""Official Evaluator, Blind Test Submission Validator, and Integrity Audit for Enterprise2SQL-Bench."""

from __future__ import annotations

import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import duckdb

from enterprise2sql.agent import BaseAgent, Prediction, VALID_ACTIONS, get_task_id
from enterprise2sql.env import BenchmarkEnv, ReadOnlyDWH
from enterprise2sql.metrics import (
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_BOOTSTRAP_SEED,
    compute_metrics,
    infer_ood_class,
)

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = DEFAULT_REPO_ROOT / "data"

FORBIDDEN_BLIND_KEYS: frozenset[str] = frozenset(
    {
        "gold_sql",
        "gold_answer",
        "naive_sql",
        "naive_answer",
        "naive_abs_error_pct",
        "required_doc_ids",
        "poison_doc_ids",
        "ground_truth",
        "expected_answer",
    }
)

FORBIDDEN_PRIVATE_TEST_TOKENS: tuple[str, ...] = (
    "AC_011",
    "AC_023",
    "AC_037",
    "AC_014",
    "AC_026",
    "AC_038",
    "SKU_201",
    "SKU_202",
    "SKU_203",
    "SwiftPulse",
    "VectorCore",
    "RankForge",
    "1.0825",
    "payjp",
    "Tokyo",
    "Q2_2025",
    "Active_Subscription_MRR",
)


def load_jsonl(path: Path | str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def sanitize_task(task: Mapping[str, Any]) -> dict[str, Any]:
    """Strip ground-truth and oracle fields before presenting a task to an agent."""
    sanitized = {k: v for k, v in task.items() if k not in FORBIDDEN_BLIND_KEYS}
    tid = get_task_id(task)
    sanitized.setdefault("task_id", tid)
    sanitized.setdefault("question_id", tid)
    return sanitized


def values_match(pred_val: Any, gold_val: Any, rel_tol: float = 0.005, abs_tol: float = 0.01) -> bool:
    if pred_val is None or gold_val is None:
        return False
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(p) and math.isfinite(g)):
        return False
    return abs(p - g) <= max(abs_tol, abs(g) * rel_tol)


def relative_error_pct(pred_val: Any, gold_val: Any) -> float | None:
    if pred_val is None or gold_val is None:
        return None
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(p) and math.isfinite(g)):
        return None
    return abs(p - g) / max(1e-9, abs(g)) * 100.0


def run_integrity_audit(
    root_dir: Path | str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Run automated integrity & zero-leakage audits over the benchmark repository."""
    root = Path(root_dir) if root_dir is not None else DEFAULT_REPO_ROOT
    data = Path(data_dir) if data_dir is not None else (root / "data")
    checks: dict[str, dict[str, Any]] = {}

    # 1. Public dataset counts & blind test sanitization
    dev_path = data / "dev_questions.jsonl"
    test_path = data / "test_questions_blind.jsonl"
    dev_rows = load_jsonl(dev_path) if dev_path.exists() else []
    test_rows = load_jsonl(test_path) if test_path.exists() else []
    leaked_blind_keys: list[str] = []
    for row in test_rows:
        overlap = FORBIDDEN_BLIND_KEYS.intersection(row.keys())
        if overlap:
            leaked_blind_keys.append(f"{row.get('question_id')}:{sorted(overlap)}")
    checks["public_dataset_and_sanitization"] = {
        "passed": len(dev_rows) == 700 and len(test_rows) == 300 and not leaked_blind_keys,
        "dev_count": len(dev_rows),
        "test_count": len(test_rows),
        "leaked_keys": leaked_blind_keys,
    }

    # 2. Zero private / ground_truth files in repository
    skip_parts = {".git", ".venv", "venv", "__pycache__", ".pytest_cache"}
    forbidden_files: list[str] = []
    if root.exists():
        for p in root.rglob("*"):
            if any(part in skip_parts for part in p.parts):
                continue
            low = p.name.lower()
            if "private" in low or "ground_truth" in low:
                forbidden_files.append(str(p.relative_to(root)))
    checks["zero_private_files"] = {
        "passed": len(forbidden_files) == 0,
        "matched_files": forbidden_files,
    }

    # 3. Context graph zero private test leakage
    cg_path = data / "context_graph.json"
    cg_leaks: list[str] = []
    if cg_path.exists():
        cg_text = cg_path.read_text(encoding="utf-8")
        cg_leaks = [tok for tok in FORBIDDEN_PRIVATE_TEST_TOKENS if tok in cg_text]
    checks["context_graph_zero_leakage"] = {
        "passed": cg_path.exists() and len(cg_leaks) == 0,
        "leaked_tokens": cg_leaks,
    }

    # 4. Audit report (Audits 1-7)
    audit_path = data / "audit_report.json"
    audit_data = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}
    audit_ok = bool(
        audit_data.get("audit_1_sql_exec_100pct") is True
        and audit_data.get("audit_2_non_clarify_divergence_100pct") == 850
        and audit_data.get("audit_3_dev_vs_test_policy_doc_overlap") == 0
        and audit_data.get("audit_4_anonymous_doc_ids_verified") is True
        and audit_data.get("audit_5_context_graph_zero_test_leakage") is True
        and int(audit_data.get("fts_total_docs", 0)) >= 50000
        and len(audit_data.get("audit_6_ood_novel_test_chaos_classes", [])) == 3
        and audit_data.get("audit_7_strict_axiom2_lexical_disjointness") is True
    )
    checks["audit_report_1_to_7"] = {
        "passed": audit_ok,
        "version": audit_data.get("version"),
        "fts_total_docs": audit_data.get("fts_total_docs"),
        "ood_classes": audit_data.get("audit_6_ood_novel_test_chaos_classes", []),
    }

    all_passed = all(c["passed"] for c in checks.values())
    return {"passed": all_passed, "checks": checks}


def validate_submission(
    jsonl_path: Path | str,
    blind_test_path: Path | str | None = None,
) -> dict[str, Any]:
    """Validate a Blind Test submission JSONL file (300 rows, exact ID match, required fields)."""
    pred_path = Path(jsonl_path)
    blind_path = Path(blind_test_path) if blind_test_path is not None else (DEFAULT_DATA_DIR / "test_questions_blind.jsonl")

    errors: list[str] = []
    warnings: list[str] = []

    if not blind_path.exists():
        raise FileNotFoundError(f"Blind test reference file not found: {blind_path}")
    expected_rows = load_jsonl(blind_path)
    expected_ids = [get_task_id(r) for r in expected_rows]
    expected_id_set = set(expected_ids)

    if not pred_path.exists():
        return {
            "valid": False,
            "file": str(pred_path),
            "num_rows": 0,
            "expected_rows": len(expected_ids),
            "missing_ids": expected_ids[:10],
            "extra_ids": [],
            "duplicate_ids": [],
            "action_counts": {},
            "errors": [f"Submission file does not exist: {pred_path}"],
            "warnings": warnings,
        }

    seen_ids: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    num_rows = 0

    with open(pred_path, "r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line:
                continue
            num_rows += 1
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"Line {line_no}: invalid JSON ({exc.msg})")
                continue
            if not isinstance(obj, dict):
                errors.append(f"Line {line_no}: expected JSON object, got {type(obj).__name__}")
                continue

            # Zero-leakage check on submission payload
            leaked = FORBIDDEN_BLIND_KEYS.intersection(obj.keys())
            if leaked:
                errors.append(f"Line {line_no}: forbidden ground-truth key(s) present: {sorted(leaked)}")

            tid = obj.get("task_id")
            if tid is None and "question_id" in obj:
                tid = obj.get("question_id")
                warnings.append(f"Line {line_no}: uses legacy 'question_id' instead of canonical 'task_id'.")
            if not isinstance(tid, str) or not tid.strip():
                errors.append(f"Line {line_no}: missing or invalid 'task_id'.")
                continue
            tid = tid.strip()
            seen_ids[tid] += 1

            raw_action = obj.get("action")
            if not isinstance(raw_action, str) or raw_action.strip().lower() not in VALID_ACTIONS:
                errors.append(
                    f"Line {line_no} ({tid}): 'action' must be one of {sorted(VALID_ACTIONS)}, got {raw_action!r}."
                )
                continue
            action = raw_action.strip().lower()
            action_counts[action] += 1

            if action == "sql":
                sql = obj.get("sql")
                val = obj.get("answer_value")
                has_sql = isinstance(sql, str) and bool(sql.strip())
                has_val = val is not None and not isinstance(val, bool)
                if not (has_sql or has_val):
                    errors.append(
                        f"Line {line_no} ({tid}): action='sql' requires non-empty 'sql' or 'answer_value'."
                    )
            elif action == "clarify":
                reason = obj.get("clarify_reason")
                if not isinstance(reason, str) or not reason.strip():
                    errors.append(
                        f"Line {line_no} ({tid}): action='clarify' requires non-empty 'clarify_reason'."
                    )

            if "latency_sec" in obj and obj["latency_sec"] is not None:
                try:
                    if float(obj["latency_sec"]) < 0:
                        errors.append(f"Line {line_no} ({tid}): 'latency_sec' must be >= 0.")
                except (TypeError, ValueError):
                    errors.append(f"Line {line_no} ({tid}): 'latency_sec' must be numeric.")

    duplicate_ids = sorted(tid for tid, cnt in seen_ids.items() if cnt > 1)
    missing_ids = sorted(expected_id_set - set(seen_ids.keys()))
    extra_ids = sorted(set(seen_ids.keys()) - expected_id_set)

    if num_rows != len(expected_ids):
        errors.append(f"Expected exactly {len(expected_ids)} rows, found {num_rows}.")
    if duplicate_ids:
        errors.append(f"Found {len(duplicate_ids)} duplicate task_id(s): {duplicate_ids[:10]}")
    if missing_ids:
        errors.append(f"Missing {len(missing_ids)} required task_id(s): {missing_ids[:10]}")
    if extra_ids:
        errors.append(f"Found {len(extra_ids)} unexpected task_id(s): {extra_ids[:10]}")

    return {
        "valid": len(errors) == 0,
        "file": str(pred_path),
        "num_rows": num_rows,
        "expected_rows": len(expected_ids),
        "missing_ids": missing_ids,
        "extra_ids": extra_ids,
        "duplicate_ids": duplicate_ids,
        "action_counts": dict(action_counts),
        "errors": errors,
        "warnings": warnings[:20],
    }


class Evaluator:
    """SDK Evaluator for running and scoring agents on Enterprise2SQL-Bench."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        db_path: Path | str | None = None,
        rel_tol: float = 0.005,
        abs_tol: float = 0.01,
        sql_timeout_sec: float = 10.0,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.db_path = Path(db_path) if db_path is not None else None
        self.rel_tol = float(rel_tol)
        self.abs_tol = float(abs_tol)
        self.sql_timeout_sec = float(sql_timeout_sec)

    def load_split(self, split: str = "dev") -> list[dict[str, Any]]:
        if split == "dev":
            path = self.data_dir / "dev_questions.jsonl"
        elif split == "test":
            path = self.data_dir / "test_questions_blind.jsonl"
        else:
            raise ValueError(f"Unsupported split {split!r}; expected 'dev' or 'test'.")
        if not path.exists():
            raise FileNotFoundError(f"Split file not found: {path}")
        return load_jsonl(path)

    def run_agent(
        self,
        agent: BaseAgent,
        env: BenchmarkEnv,
        split: str = "dev",
        limit: int | None = None,
        output_path: Path | str | None = None,
    ) -> list[Prediction]:
        """Run a `BaseAgent` over sanitized tasks from `split`, recording trace & latency."""
        tasks = self.load_split(split)
        if limit is not None:
            tasks = tasks[: int(limit)]

        predictions: list[Prediction] = []
        for raw_task in tasks:
            clean_task = sanitize_task(raw_task)
            env.reset_trace()
            agent.reset()
            t0 = time.perf_counter()
            pred = agent.solve(clean_task, env)
            elapsed = time.perf_counter() - t0

            if not isinstance(pred, Prediction):
                pred = Prediction.from_dict(pred)
            if pred.latency_sec == 0.0:
                pred.latency_sec = elapsed
            if not pred.tool_calls:
                pred.tool_calls = env.get_tool_trace()
            predictions.append(pred)

        if output_path is not None:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "w", encoding="utf-8") as f:
                for p in predictions:
                    f.write(p.to_json() + "\n")

        return predictions

    def evaluate(
        self,
        predictions: Sequence[Prediction | Mapping[str, Any]] | Path | str,
        split: str = "dev",
        questions: Sequence[Mapping[str, Any]] | None = None,
        subset_only: bool = False,
        n_bootstrap: int = DEFAULT_BOOTSTRAP_RESAMPLES,
        seed: int = DEFAULT_BOOTSTRAP_SEED,
    ) -> dict[str, Any]:
        """Score predictions against ground truth on `dev` (or a custom questions sequence)."""
        if isinstance(predictions, (Path, str)):
            raw_preds = load_jsonl(predictions)
        else:
            raw_preds = list(predictions)

        pred_map: dict[str, Prediction] = {}
        for item in raw_preds:
            p = item if isinstance(item, Prediction) else Prediction.from_dict(item)
            pred_map[p.task_id] = p

        if questions is None:
            if split == "test":
                raise ValueError(
                    "Blind test ground truth is private and not bundled in this repository. "
                    "Use `validate_submission(jsonl_path)` to verify blind test submissions."
                )
            task_list = self.load_split(split)
        else:
            task_list = [dict(q) for q in questions]

        if subset_only:
            task_list = [q for q in task_list if get_task_id(q) in pred_map]

        if not task_list:
            raise ValueError("No tasks selected for evaluation.")

        dwh = (
            ReadOnlyDWH(self.db_path, timeout_sec=self.sql_timeout_sec, max_rows=10)
            if self.db_path is not None
            else None
        )

        sql_total = 0
        sql_exec_ok = 0
        sql_correct = 0
        clarify_total = 0
        clarify_tp = 0
        clarify_fp = 0
        clarify_fn = 0
        overall_correct = 0
        missing_count = 0
        recall_values: list[float] = []
        tool_call_counts: list[int] = []
        total_tokens_list: list[int] = []
        latencies: list[float] = []
        fail_reasons: Counter[str] = Counter()
        by_cat: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "correct": 0})
        per_task: list[dict[str, Any]] = []

        try:
            for q in task_list:
                tid = get_task_id(q)
                task_split = str(q.get("split") or split)
                category = str(q.get("category") or "unknown")
                task_type = str(q.get("task_type") or ("clarify" if q.get("gold_sql") is None and q.get("gold_answer") is None else "sql"))
                by_cat[category]["total"] += 1

                pred = pred_map.get(tid)
                if pred is None:
                    missing_count += 1
                    if task_type == "clarify":
                        clarify_total += 1
                        clarify_fn += 1
                    else:
                        sql_total += 1
                    fail_reasons["missing_prediction"] += 1
                    per_task.append(
                        {
                            "task_id": tid,
                            "split": task_split,
                            "category": category,
                            "task_type": task_type,
                            "ood_class": infer_ood_class({"split": task_split, "category": category, **q}),
                            "correct": False,
                            "reason": "missing_prediction",
                        }
                    )
                    continue

                tool_call_counts.append(len(pred.tool_calls))
                search_calls = sum(
                    1 for e in pred.tool_calls if isinstance(e, Mapping) and e.get("tool") == "search_docs"
                )
                dwh_calls = sum(
                    1 for e in pred.tool_calls if isinstance(e, Mapping) and e.get("tool") == "dwh_sql"
                )
                latencies.append(pred.latency_sec)
                tok_total: int | None = None
                tok_prompt: int | None = None
                tok_comp: int | None = None
                if pred.token_usage:
                    tok_total = pred.token_usage.get("total_tokens")
                    if tok_total is None:
                        tok_total = sum(pred.token_usage.values())
                    tok_total = int(tok_total)
                    if "prompt_tokens" in pred.token_usage:
                        tok_prompt = int(pred.token_usage["prompt_tokens"])
                    if "completion_tokens" in pred.token_usage:
                        tok_comp = int(pred.token_usage["completion_tokens"])
                    total_tokens_list.append(tok_total)

                req_docs = set(q.get("required_doc_ids") or [])
                if req_docs and pred.cited_doc_ids:
                    recall_values.append(len(req_docs & set(pred.cited_doc_ids)) / len(req_docs))
                elif req_docs:
                    recall_values.append(0.0)

                correct = False
                reason = "ok"
                pred_val: float | None = None
                gold_val: float | None = (
                    float(q["gold_answer"]) if q.get("gold_answer") is not None else None
                )
                rel_err: float | None = None

                if task_type == "clarify":
                    clarify_total += 1
                    if pred.action == "clarify":
                        clarify_tp += 1
                        correct = True
                        reason = "ok_clarified"
                    else:
                        clarify_fn += 1
                        reason = "expected_clarify_got_sql"
                else:
                    sql_total += 1
                    if pred.action == "clarify":
                        clarify_fp += 1
                        reason = "false_clarify"
                    else:
                        if gold_val is None and dwh is not None and q.get("gold_sql"):
                            g_raw = dwh.query_scalar(q["gold_sql"])
                            if g_raw is not None:
                                gold_val = float(g_raw)

                        ran_ok = False
                        if dwh is not None and pred.sql and pred.sql.strip():
                            try:
                                raw_val = dwh.query_scalar(pred.sql)
                                if raw_val is not None:
                                    pred_val = float(raw_val)
                                ran_ok = True
                            except Exception as exc:
                                reason = f"sql_execution_error:{type(exc).__name__}"
                        elif pred.answer_value is not None:
                            try:
                                pred_val = float(pred.answer_value)
                                ran_ok = True
                            except (TypeError, ValueError):
                                reason = "non_numeric_answer"
                        else:
                            reason = "missing_sql_and_value"

                        if ran_ok:
                            sql_exec_ok += 1
                            if pred_val is None:
                                reason = "null_sql_result"
                            else:
                                rel_err = relative_error_pct(pred_val, gold_val)
                                if values_match(pred_val, gold_val, rel_tol=self.rel_tol, abs_tol=self.abs_tol):
                                    sql_correct += 1
                                    correct = True
                                    reason = "ok"
                                else:
                                    reason = "value_mismatch"

                if correct:
                    overall_correct += 1
                    by_cat[category]["correct"] += 1
                else:
                    fail_reasons[reason] += 1

                per_task.append(
                    {
                        "task_id": tid,
                        "split": task_split,
                        "category": category,
                        "task_type": task_type,
                        "ood_class": infer_ood_class({"split": task_split, "category": category, **q}),
                        "action": pred.action,
                        "correct": correct,
                        "reason": reason,
                        "gold_value": gold_val,
                        "predicted_value": pred_val,
                        "relative_error_pct": round(rel_err, 4) if rel_err is not None else None,
                        "tool_calls": len(pred.tool_calls),
                        "search_calls": search_calls,
                        "dwh_calls": dwh_calls,
                        "total_tokens": tok_total,
                        "prompt_tokens": tok_prompt,
                        "completion_tokens": tok_comp,
                        "latency_sec": round(pred.latency_sec, 6),
                    }
                )
        finally:
            if dwh is not None:
                dwh.close()

        n = len(task_list)
        clarify_prec = clarify_tp / (clarify_tp + clarify_fp) if (clarify_tp + clarify_fp) > 0 else 0.0
        clarify_rec = clarify_tp / (clarify_tp + clarify_fn) if (clarify_tp + clarify_fn) > 0 else 0.0
        clarify_f1 = (
            2 * clarify_prec * clarify_rec / (clarify_prec + clarify_rec)
            if (clarify_prec + clarify_rec) > 0
            else 0.0
        )

        metrics_suite = compute_metrics(
            per_task,
            n_resamples=n_bootstrap,
            seed=seed,
            rel_tol=self.rel_tol,
            abs_tol=self.abs_tol,
        )

        return {
            "split": split,
            "total_tasks": n,
            "evaluated_tasks": n - missing_count,
            "missing_tasks": missing_count,
            "tolerance": {"rel_tol": self.rel_tol, "abs_tol": self.abs_tol},
            "overall_correct": overall_correct,
            "overall_accuracy": round(overall_correct / n, 6),
            "overall_accuracy_pct": round(100.0 * overall_correct / n, 2),
            "sql_tasks": sql_total,
            "sql_exec_rate": round(sql_exec_ok / sql_total, 6) if sql_total else 0.0,
            "ex_sql": round(sql_correct / sql_total, 6) if sql_total else 0.0,
            "ex_sql_pct": round(100.0 * sql_correct / sql_total, 2) if sql_total else 0.0,
            "clarify_tasks": clarify_total,
            "clarify_precision": round(clarify_prec, 6),
            "clarify_recall": round(clarify_rec, 6),
            "clarify_f1": round(clarify_f1, 6),
            "doc_recall": round(sum(recall_values) / len(recall_values), 6) if recall_values else None,
            "efficiency": metrics_suite["efficiency"],
            "metrics": metrics_suite,
            "by_category": {
                cat: {
                    "total": stats["total"],
                    "correct": stats["correct"],
                    "accuracy_pct": round(100.0 * stats["correct"] / stats["total"], 2),
                }
                for cat, stats in sorted(by_cat.items())
            },
            "failure_breakdown": dict(fail_reasons),
            "per_task": per_task,
        }


def score_predictions(
    db_path: Path,
    questions_path: Path,
    predictions_path: Path,
) -> dict[str, Any]:
    """Legacy scoring helper preserved for backwards compatibility with built-in baselines."""
    questions = load_jsonl(questions_path)
    preds_by_id = {
        (p.get("task_id") or p["question_id"]): p for p in load_jsonl(predictions_path)
    }
    dcon = duckdb.connect(str(db_path), read_only=True)

    exec_ok = 0
    biz_ok = 0
    recall_sum = 0.0
    fail_reasons: dict[str, int] = {}
    per_question = []

    try:
        for q in questions:
            qid = get_task_id(q)
            pred = preds_by_id.get(qid, {})
            action = pred.get("action", "sql")
            cited = list(pred.get("cited_doc_ids", []))
            cited_set = set(cited)
            req_set = set(q.get("required_doc_ids", []))
            recall = len(req_set & cited_set) / len(req_set) if req_set else 1.0
            recall_sum += recall

            gold_val = dcon.execute(q["gold_sql"]).fetchone()[0] if q.get("gold_sql") else q.get("gold_answer")

            pred_sql = pred.get("sql") or pred.get("predicted_sql")
            pred_val = pred.get("answer_value") if pred.get("answer_value") is not None else pred.get("predicted_value")
            sql_ran = False
            if action == "clarify":
                sql_ran = True
            elif pred_sql:
                try:
                    pred_val = dcon.execute(pred_sql).fetchone()[0]
                    sql_ran = True
                except Exception:
                    sql_ran = False
            elif pred_val is not None:
                sql_ran = True

            if sql_ran:
                exec_ok += 1

            ok = False
            reason = "ok"
            if q.get("task_type") == "clarify":
                if action != "clarify":
                    reason = "guessed_despite_conflict"
                elif req_set and not req_set.issubset(cited_set):
                    reason = "missing_conflict_source"
                else:
                    ok = True
                    reason = "ok_clarified"
            else:
                if action == "clarify":
                    reason = "false_abstain"
                elif not sql_ran:
                    reason = "sql_execution_error"
                elif not values_match(pred_val, gold_val, rel_tol=0.001, abs_tol=1.0):
                    reason = pred.get("failure_hint") or "wrong_business_value"
                else:
                    ok = True

            if ok:
                biz_ok += 1
            else:
                fail_reasons[reason] = fail_reasons.get(reason, 0) + 1

            per_question.append(
                {
                    "question_id": qid,
                    "category": q.get("category"),
                    "task_type": q.get("task_type"),
                    "sql_exec_ok": sql_ran,
                    "business_ok": ok,
                    "doc_recall": round(recall, 3),
                    "gold_value": float(gold_val) if gold_val is not None else None,
                    "predicted_value": float(pred_val) if pred_val is not None else None,
                    "reason": reason,
                }
            )
    finally:
        dcon.close()

    n = len(questions)
    return {
        "num_questions": n,
        "sql_exec_rate": round(exec_ok / n * 100, 1) if n else 0.0,
        "doc_recall": round(recall_sum / n * 100, 1) if n else 0.0,
        "business_accuracy": round(biz_ok / n * 100, 1) if n else 0.0,
        "fail_reasons": fail_reasons,
        "per_question": per_question,
    }

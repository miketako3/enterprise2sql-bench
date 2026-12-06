"""Official Evaluator for Enterprise2SQL-Bench (`predictions.jsonl`)."""

import json
from pathlib import Path

import duckdb


def load_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def values_match(pred_val, gold_val, rel_tol: float = 0.001, abs_tol: float = 1.0) -> bool:
    if pred_val is None or gold_val is None:
        return False
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return False
    return abs(p - g) <= max(abs_tol, abs(g) * rel_tol)


def score_predictions(
    db_path: Path,
    questions_path: Path,
    predictions_path: Path,
) -> dict:
    questions = load_jsonl(questions_path)
    preds_by_id = {p["question_id"]: p for p in load_jsonl(predictions_path)}
    dcon = duckdb.connect(str(db_path), read_only=True)

    exec_ok = 0
    biz_ok = 0
    recall_sum = 0.0
    fail_reasons: dict[str, int] = {}
    per_question = []

    for q in questions:
        qid = q["question_id"]
        pred = preds_by_id.get(qid, {})
        action = pred.get("action", "sql")
        cited = list(pred.get("cited_doc_ids", []))
        cited_set = set(cited)
        req_set = set(q["required_doc_ids"])
        recall = len(req_set & cited_set) / len(req_set) if req_set else 1.0
        recall_sum += recall

        # Execute gold SQL on DuckDB for exact reference
        gold_val = dcon.execute(q["gold_sql"]).fetchone()[0]

        # Execute predicted SQL if provided
        pred_sql = pred.get("predicted_sql")
        pred_val = pred.get("predicted_value")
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

        # Determine business accuracy
        ok = False
        reason = "ok"
        if q["task_type"] == "clarify":
            if action != "clarify":
                reason = "guessed_despite_conflict"
            elif not req_set.issubset(cited_set):
                reason = "missing_conflict_source"
            else:
                ok = True
                reason = "ok_clarified"
        else:
            if action == "clarify":
                reason = "false_abstain"
            elif not sql_ran:
                reason = "sql_execution_error"
            elif not values_match(pred_val, gold_val):
                reason = pred.get("failure_hint") or "wrong_business_value"
            else:
                ok = True

        if ok:
            biz_ok += 1
        else:
            fail_reasons[reason] = fail_reasons.get(reason, 0) + 1

        per_question.append({
            "question_id": qid,
            "category": q["category"],
            "task_type": q["task_type"],
            "sql_exec_ok": sql_ran,
            "business_ok": ok,
            "doc_recall": round(recall, 3),
            "gold_value": float(gold_val) if gold_val is not None else None,
            "predicted_value": float(pred_val) if pred_val is not None else None,
            "reason": reason,
        })

    dcon.close()
    n = len(questions)
    return {
        "num_questions": n,
        "sql_exec_rate": round(exec_ok / n * 100, 1),
        "doc_recall": round(recall_sum / n * 100, 1),
        "business_accuracy": round(biz_ok / n * 100, 1),
        "fail_reasons": fail_reasons,
        "per_question": per_question,
    }

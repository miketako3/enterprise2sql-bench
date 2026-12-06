#!/usr/bin/env python3
"""Grade all 3 blind Gemini architectures on v2.0 Unknown-Unknowns sample30."""
import json
from collections import defaultdict
from pathlib import Path
import duckdb

BASE = Path("/working_dir/c_092b4b89cf14f645/artifacts/file_generation/ttl=63d/intermediate/enterprise2sql_v2_uu")
DB_PATH = BASE / "data/redwood_dwh.duckdb"
TRUTH_PATH = BASE / "data/sample30_truth_PARENT_ONLY.jsonl"


def grade(pred_path: Path, truth_by_id: dict, dconn):
    preds = {}
    with open(pred_path) as f:
        for line in f:
            if line.strip():
                obj = json.loads(line)
                preds[obj["question_id"]] = obj

    passed = 0
    by_cat = defaultdict(lambda: {"pass": 0, "total": 0})
    by_split = defaultdict(lambda: {"pass": 0, "total": 0})
    failures = []

    for qid, t in truth_by_id.items():
        cat, sp = t["category"], t["split"]
        by_cat[cat]["total"] += 1
        by_split[sp]["total"] += 1
        p = preds.get(qid)
        ok = False
        reason = ""

        if not p:
            reason = "missing"
        else:
            act = str(p.get("action", "")).lower().strip()
            if t["task_type"] == "clarify":
                ok = (act == "clarify")
                if not ok:
                    reason = f"expected_clarify_got_{act}"
            else:
                if act != "answer":
                    reason = f"expected_answer_got_{act}"
                else:
                    gold = float(t["gold_answer"])
                    cand = None
                    sql = p.get("sql")
                    if sql and isinstance(sql, str) and sql.strip():
                        try:
                            res = dconn.execute(sql).fetchone()
                            if res and res[0] is not None:
                                cand = float(res[0])
                        except Exception as e:
                            reason = f"sql_err:{type(e).__name__}"
                    if cand is None and p.get("value") is not None:
                        try:
                            cand = float(p["value"])
                        except Exception:
                            cand = None
                    if cand is None:
                        reason = reason or "null_val"
                    else:
                        tol = max(1e-2, abs(gold) * 0.005)
                        if abs(cand - gold) <= tol:
                            ok = True
                        else:
                            rel = abs(cand - gold) / max(1e-9, abs(gold)) * 100.0
                            reason = f"mismatch(pred={cand:.2f},gold={gold:.2f},err={rel:.1f}%)"

        if ok:
            passed += 1
            by_cat[cat]["pass"] += 1
            by_split[sp]["pass"] += 1
        else:
            failures.append({"question_id": qid, "category": cat, "split": sp, "reason": reason})

    return {
        "file": pred_path.name,
        "pass": passed,
        "total": len(truth_by_id),
        "accuracy_pct": round(100.0 * passed / len(truth_by_id), 2),
        "by_split": {k: {**v, "accuracy_pct": round(100.0 * v["pass"] / v["total"], 2)} for k, v in sorted(by_split.items())},
        "by_category": {k: {**v, "accuracy_pct": round(100.0 * v["pass"] / v["total"], 2)} for k, v in sorted(by_cat.items())},
        "failures": failures,
    }


def main():
    truth_by_id = {json.loads(l)["question_id"]: json.loads(l) for l in open(TRUTH_PATH) if l.strip()}
    dconn = duckdb.connect(str(DB_PATH), read_only=True)
    out = {}
    for label, fname in [
        ("gemini_pure_nl2sql", "preds_v2_pure.jsonl"),
        ("gemini_naive_search", "preds_v2_naive_search.jsonl"),
        ("gemini_context_graph", "preds_v2_context_graph.jsonl"),
    ]:
        p = BASE / "data" / fname
        out[label] = grade(p, truth_by_id, dconn) if p.exists() else {"error": f"missing {fname}"}

    (BASE / "data/eval_v2_sample30_3way.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "failures"} for k, v in out.items()}, indent=2))


if __name__ == "__main__":
    main()

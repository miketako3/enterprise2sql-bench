"""Official Evaluator, Submission Validator, and Integrity Audit for Enterprise2SQL-Bench v4.2."""

from __future__ import annotations

import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from enterprise2sql.agent import BaseAgent, Prediction, VALID_ACTIONS, get_task_id
from enterprise2sql.corpus_gen import generate_chaos_corpus_and_graph
from enterprise2sql.env import BenchmarkEnv, ReadOnlyDWH
from enterprise2sql.metrics import (
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_BOOTSTRAP_SEED,
    compute_metrics,
    numeric_match,
    relative_error_pct,
)
from enterprise2sql.redteam import FORBIDDEN_CLARIFY_LEAK_PHRASES, FORBIDDEN_SUFFIX_RE


def resolve_repo_root() -> Path:
    """Resolve repository root cleanly for both editable and wheel installs."""
    env_root = os.environ.get("E2S_REPO_ROOT")
    if env_root:
        return Path(env_root)
    cwd = Path.cwd()
    if (cwd / "data/dev_questions.jsonl").exists():
        return cwd
    return Path(__file__).resolve().parents[2]


def resolve_data_dir() -> Path:
    """Resolve benchmark data directory for editable, wheel, and container installs."""
    env_data = os.environ.get("E2S_DATA_DIR")
    if env_data:
        return Path(env_data)
    cwd_data = Path.cwd() / "data"
    if (cwd_data / "dev_questions.jsonl").exists():
        return cwd_data
    return Path(__file__).resolve().parents[2] / "data"


DEFAULT_REPO_ROOT = resolve_repo_root()
DEFAULT_DATA_DIR = resolve_data_dir()

# Strict allowlist of fields exposed to agents in `sanitize_task()`
ALLOWED_AGENT_TASK_KEYS: frozenset[str] = frozenset({"task_id", "question_id", "question_en"})

FORBIDDEN_BLIND_KEYS: frozenset[str] = frozenset(
    {
        "category",
        "policy_cluster_id",
        "axioms",
        "task_type",
        "split",
        "gold_sql",
        "gold_answer",
        "naive_sql",
        "naive_answer",
        "naive_abs_error_pct",
        "ablation_abs_error_pct",
        "required_doc_ids",
        "hidden_axiom2_doc_ids",
        "poison_doc_ids",
        "ground_truth",
        "expected_answer",
    }
)


def _load_ood_forbidden_tokens() -> tuple[str, ...]:
    """Derive canonical Test-OOD forbidden tokens directly from corpus_gen (zero manual drift)."""
    _docs, _cg, meta = generate_chaos_corpus_and_graph()
    return tuple(meta["ood_forbidden_tokens"])


# Tokens prohibited in Dev-only `data/context_graph.json` (zero OOD leakage guardrail)
FORBIDDEN_OOD_LEAK_TOKENS: tuple[str, ...] = _load_ood_forbidden_tokens()
# Backward-compatible alias used by env.py & external callers
FORBIDDEN_PRIVATE_TEST_TOKENS: tuple[str, ...] = FORBIDDEN_OOD_LEAK_TOKENS

_FORBIDDEN_FILE_PATTERNS = ("private", "ground_truth", "sample30_truth", "parent_only", "secret", "credential")
_SQL_CLAUSE_RE = re.compile(r"\b(?:SELECT\s+.+\s+FROM|GROUP\s+BY|ORDER\s+BY|ROW_NUMBER\s*\(|PARTITION\s+BY)\b", re.IGNORECASE)
_PHYSICAL_TABLE_RE = re.compile(
    r"\b(?:dim_acct|dim_cal|dim_emp|dim_fx|mst_sku|tbl_inv_hdr|tbl_chg_ev_v1|tbl_chg_ev_v2|"
    r"tbl_fin_adj_log|tbl_sub_hist|tbl_tok_log|tbl_crm_pipe|tbl_gpu_inc|tbl_mkt_tch|tbl_sup_tkt)\b"
)


def load_jsonl(path: Path | str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def sanitize_task(task: Mapping[str, Any]) -> dict[str, Any]:
    """Return strictly allowlisted task fields (`task_id`, `question_id`, `question_en`) for agents."""
    tid = get_task_id(task)
    question_en = task.get("question_en")
    if not isinstance(question_en, str) or not question_en.strip():
        raise ValueError(f"Task {tid!r} is missing non-empty 'question_en'.")
    return {
        "task_id": tid,
        "question_id": tid,
        "question_en": question_en,
    }


def values_match(pred_val: Any, gold_val: Any, rel_tol: float = 0.005, abs_tol: float = 0.01) -> bool:
    """Delegate numerical comparison to canonical `metrics.numeric_match` (rejecting bool/NaN)."""
    return numeric_match(pred_val, gold_val, rel_tol=rel_tol, abs_tol=abs_tol)


def run_integrity_audit(
    root_dir: Path | str | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Run automated integrity, anti-shortcut, and zero-leakage audits over the v4.2 benchmark."""
    if data_dir is not None:
        data = Path(data_dir)
    elif root_dir is not None:
        data = Path(root_dir) / "data"
    else:
        data = resolve_data_dir()

    root: Path | None
    if root_dir is not None:
        root = Path(root_dir)
    elif os.environ.get("E2S_REPO_ROOT"):
        root = Path(os.environ["E2S_REPO_ROOT"])
    elif data.exists() and (data.parent / "pyproject.toml").exists() and (data.parent / "data").resolve() == data.resolve():
        root = data.parent
    elif (Path.cwd() / "pyproject.toml").exists() and (Path.cwd() / "data").exists():
        root = Path.cwd()
    else:
        root = None

    checks: dict[str, dict[str, Any]] = {}

    # 1. Public v4.0 splits (240 Dev + 240 Public OOD Test, 12 disjoint clusters each, 100% unique SQL, 0 suffixes)
    dev_path = data / "dev_questions.jsonl"
    ood_path = data / "test_ood_questions.jsonl"
    dev_rows = load_jsonl(dev_path) if dev_path.exists() else []
    ood_rows = load_jsonl(ood_path) if ood_path.exists() else []
    all_rows = dev_rows + ood_rows

    dev_clusters = {r.get("policy_cluster_id") for r in dev_rows}
    ood_clusters = {r.get("policy_cluster_id") for r in ood_rows}
    cluster_overlap = sorted(c for c in (dev_clusters & ood_clusters) if c)

    sql_rows = [r for r in all_rows if r.get("task_type") == "sql"]
    unique_sqls = {r.get("gold_sql") for r in sql_rows if r.get("gold_sql")}
    suffix_leaks = [r.get("question_id") for r in all_rows if FORBIDDEN_SUFFIX_RE.search(str(r.get("question_en", "")))]

    checks["public_splits_and_uniqueness"] = {
        "passed": (
            len(dev_rows) == 240
            and len(ood_rows) == 240
            and len(dev_clusters) == 12
            and len(ood_clusters) == 12
            and len(cluster_overlap) == 0
            and len(unique_sqls) == len(sql_rows) == 400
            and len(suffix_leaks) == 0
        ),
        "dev_count": len(dev_rows),
        "test_ood_count": len(ood_rows),
        "dev_clusters": len(dev_clusters),
        "ood_clusters": len(ood_clusters),
        "cluster_overlap": cluster_overlap,
        "unique_gold_sql": len(unique_sqls),
        "suffix_leaks": suffix_leaks[:10],
        "data_dir": str(data),
    }

    # 2. Zero private / ground_truth / credential files across repository tree (or data_dir in wheel-only mode)
    skip_parts = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".cache", "site-packages", "dist-packages"}
    scan_root = root if (root is not None and root.exists()) else (data if data.exists() else None)
    forbidden_files: list[str] = []
    scanned_count = 0
    if scan_root is not None:
        for p in scan_root.rglob("*"):
            rel_parts = p.relative_to(scan_root).parts
            if any(part in skip_parts for part in rel_parts):
                continue
            scanned_count += 1
            low = p.name.lower()
            if low == ".env" or low.startswith(".env.") or any(tok in low for tok in _FORBIDDEN_FILE_PATTERNS):
                forbidden_files.append(str(p.relative_to(scan_root)))
    checks["zero_private_files"] = {
        "passed": scan_root is not None and scanned_count > 0 and len(forbidden_files) == 0,
        "scan_root": str(scan_root) if scan_root is not None else None,
        "scanned_entries": scanned_count,
        "matched_files": forbidden_files,
    }

    # 3. Dev-only context graph contains ZERO OOD Test leakage tokens (case-insensitive)
    cg_path = data / "context_graph.json"
    cg_leaks: list[str] = []
    if cg_path.exists():
        cg_lower = cg_path.read_text(encoding="utf-8").lower()
        cg_leaks = [tok for tok in FORBIDDEN_OOD_LEAK_TOKENS if tok.lower() in cg_lower]
    checks["context_graph_zero_ood_leakage"] = {
        "passed": cg_path.exists() and len(cg_leaks) == 0,
        "leaked_tokens": cg_leaks,
    }

    # 4. Chaos docs clean prose (anonymous IDs, zero SQL clauses, zero physical tables, zero clarify prompt leaks)
    chaos_path = data / "chaos_docs.jsonl"
    prose_issues: list[str] = []
    if chaos_path.exists():
        for d in load_jsonl(chaos_path):
            did = str(d.get("doc_id", ""))
            body = f"{d.get('title', '')} {d.get('content', '')}"
            body_low = body.lower()
            if not re.fullmatch(r"doc_[0-9a-f]{12}", did):
                prose_issues.append(f"non_anon_id:{did}")
            if _SQL_CLAUSE_RE.search(body):
                prose_issues.append(f"sql_clause:{did}")
            if _PHYSICAL_TABLE_RE.search(body):
                prose_issues.append(f"physical_table:{did}")
            for cue in FORBIDDEN_CLARIFY_LEAK_PHRASES:
                if cue in body_low:
                    prose_issues.append(f"clarify_prompt_leak:{did}:{cue}")
    checks["chaos_docs_clean_prose"] = {
        "passed": chaos_path.exists() and len(prose_issues) == 0,
        "issues": prose_issues,
    }

    # 5. Zero hardcoded authoring sandbox paths in scripts/ & src/
    hardcoded_paths: list[str] = []
    checked_py = 0
    author_sandbox_marker = "/working_" + "dir/"
    if root is not None:
        for sub in ("src", "scripts", "tools"):
            sub_dir = root / sub
            if not sub_dir.exists():
                continue
            for pyf in sub_dir.rglob("*.py"):
                if "__pycache__" in pyf.parts:
                    continue
                checked_py += 1
                if author_sandbox_marker in pyf.read_text(encoding="utf-8", errors="ignore"):
                    hardcoded_paths.append(str(pyf.relative_to(root)))
    checks["zero_hardcoded_author_paths"] = {
        "passed": (len(hardcoded_paths) == 0) and (root is None or checked_py > 0),
        "checked_py_files": checked_py,
        "wheel_only_mode": root is None,
        "matched_files": hardcoded_paths,
    }

    # 6. Audit report (v4.2 Audits 1-7 + all 5 Red-Team attacks)
    audit_path = data / "audit_report.json"
    audit_data = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}
    rt = audit_data.get("redteam_verification") or {}
    audit_ok = bool(
        audit_data.get("version") == "4.2_redteam_verified"
        and audit_data.get("all_audits_passed") is True
        and audit_data.get("audit_1_sql_exec_100pct") is True
        and audit_data.get("audit_2_faithful_naive_divergence_100pct") == 400
        and audit_data.get("audit_2b_leave_one_rule_out_ablation_100pct") == 400
        and audit_data.get("audit_3_dev_vs_ood_policy_doc_overlap") == 0
        and audit_data.get("audit_5_context_graph_zero_ood_leakage") is True
        and len(audit_data.get("audit_6_ood_novel_policy_clusters", [])) == 12
        and audit_data.get("audit_7_strict_axiom2_standard_stopword_disjointness") is True
        and rt.get("passed") is True
    )
    checks["audit_report_v4_and_redteam"] = {
        "passed": audit_ok,
        "version": audit_data.get("version"),
        "chaos_docs_count": audit_data.get("chaos_docs_count"),
        "unique_gold_sql_count": audit_data.get("unique_gold_sql_count"),
        "redteam_passed": rt.get("passed"),
    }

    all_passed = all(c["passed"] for c in checks.values())
    return {"passed": all_passed, "checks": checks}


def validate_submission(
    jsonl_path: Path | str,
    blind_test_path: Path | str | None = None,
) -> dict[str, Any]:
    """Validate a benchmark submission JSONL against a reference task split (defaults to test_ood_questions.jsonl)."""
    pred_path = Path(jsonl_path)
    ref_path = (
        Path(blind_test_path)
        if blind_test_path is not None
        else (resolve_data_dir() / "test_ood_questions.jsonl")
    )

    errors: list[str] = []
    warnings: list[str] = []

    if not ref_path.exists():
        raise FileNotFoundError(
            f"Reference task file not found: {ref_path}. Pass --reference-tasks or set E2S_DATA_DIR."
        )
    expected_rows = load_jsonl(ref_path)
    expected_ids = [get_task_id(r) for r in expected_rows]
    expected_id_set = set(expected_ids)

    if not pred_path.exists():
        return {
            "valid": False,
            "file": str(pred_path),
            "num_rows": 0,
            "expected_rows": len(expected_ids),
            "missing_ids": expected_ids,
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

            leaked = FORBIDDEN_BLIND_KEYS.intersection(obj.keys())
            if leaked:
                errors.append(f"Line {line_no}: forbidden ground-truth/metadata key(s) present: {sorted(leaked)}")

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
                has_val = False
                if val is not None:
                    if isinstance(val, bool):
                        errors.append(f"Line {line_no} ({tid}): 'answer_value' must be numeric, not bool.")
                    else:
                        try:
                            fval = float(val)
                            if math.isfinite(fval):
                                has_val = True
                            else:
                                errors.append(f"Line {line_no} ({tid}): 'answer_value' must be finite.")
                        except (TypeError, ValueError):
                            errors.append(
                                f"Line {line_no} ({tid}): 'answer_value' must be numeric, got {val!r}."
                            )
                if not (has_sql or has_val):
                    errors.append(
                        f"Line {line_no} ({tid}): action='sql' requires non-empty 'sql' or numeric 'answer_value'."
                    )
            elif action == "clarify":
                reason = obj.get("clarify_reason")
                if not isinstance(reason, str) or not reason.strip():
                    errors.append(
                        f"Line {line_no} ({tid}): action='clarify' requires non-empty 'clarify_reason'."
                    )

            if "latency_sec" in obj and obj["latency_sec"] is not None:
                raw_lat = obj["latency_sec"]
                if isinstance(raw_lat, bool):
                    errors.append(f"Line {line_no} ({tid}): 'latency_sec' must be numeric, not bool.")
                else:
                    try:
                        lat_f = float(raw_lat)
                        if not math.isfinite(lat_f) or lat_f < 0:
                            errors.append(f"Line {line_no} ({tid}): 'latency_sec' must be finite and >= 0.")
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
    """SDK Evaluator for running and scoring agents on Enterprise2SQL-Bench v4.0."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        db_path: Path | str | None = None,
        rel_tol: float = 0.005,
        abs_tol: float = 0.01,
        sql_timeout_sec: float = 10.0,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else resolve_data_dir()
        self.db_path = Path(db_path) if db_path is not None else None
        self.rel_tol = float(rel_tol)
        self.abs_tol = float(abs_tol)
        self.sql_timeout_sec = float(sql_timeout_sec)

    def load_split(self, split: str = "dev") -> list[dict[str, Any]]:
        if split == "dev":
            path = self.data_dir / "dev_questions.jsonl"
        elif split in ("test_ood", "test_ood_public"):
            path = self.data_dir / "test_ood_questions.jsonl"
        elif split == "all":
            return self.load_split("dev") + self.load_split("test_ood_public")
        else:
            raise ValueError(
                f"Unsupported split {split!r}; expected 'dev', 'test_ood_public' (or 'test_ood'), or 'all'."
            )
        if not path.exists():
            raise FileNotFoundError(
                f"Split file not found: {path}. Pass --data-dir or set E2S_DATA_DIR."
            )
        return load_jsonl(path)

    def run_agent(
        self,
        agent: BaseAgent,
        env: BenchmarkEnv,
        split: str = "dev",
        limit: int | None = None,
        output_path: Path | str | None = None,
        questions: Sequence[Mapping[str, Any]] | None = None,
    ) -> list[Prediction]:
        """Run a `BaseAgent` over strictly sanitized tasks from `split` (or custom `questions`)."""
        tasks = [dict(q) for q in questions] if questions is not None else self.load_split(split)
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
        """Score predictions against ground truth on `dev`, `test_ood_public`, `all`, or custom `questions`."""
        if isinstance(predictions, (Path, str)):
            raw_preds = load_jsonl(predictions)
        else:
            raw_preds = list(predictions)

        pred_map: dict[str, Prediction] = {}
        duplicate_pred_ids: list[str] = []
        # Runner/transport failures (e.g. model quota exhaustion) are recorded by evaluation
        # runners as `metadata.error`. They must stay distinguishable from genuine model
        # outputs so that an interrupted run is never silently scored as model failure.
        errored_ids: set[str] = set()
        for item in raw_preds:
            if isinstance(item, Mapping):
                meta = item.get("metadata")
                if isinstance(meta, Mapping) and meta.get("error"):
                    tid = str(item.get("task_id") or item.get("question_id") or "").strip()
                    if tid:
                        errored_ids.add(tid)
            p = item if isinstance(item, Prediction) else Prediction.from_dict(item)
            if p.task_id in pred_map:
                duplicate_pred_ids.append(p.task_id)
            pred_map[p.task_id] = p

        if questions is None:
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
        errored_count = 0
        recall_values: list[float] = []
        fail_reasons: Counter[str] = Counter()
        by_cluster: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "correct": 0})
        per_task: list[dict[str, Any]] = []

        try:
            for q in task_list:
                tid = get_task_id(q)
                task_split = str(q.get("split") or split)
                cluster_id = str(q.get("policy_cluster_id") or q.get("category") or "unknown")
                axioms = list(q.get("axioms") or [])
                task_type = str(
                    q.get("task_type")
                    or ("clarify" if q.get("gold_sql") is None and q.get("gold_answer") is None else "sql")
                )
                by_cluster[cluster_id]["total"] += 1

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
                            "policy_cluster_id": cluster_id,
                            "axioms": axioms,
                            "task_type": task_type,
                            "correct": False,
                            "reason": "missing_prediction",
                        }
                    )
                    continue

                if tid in errored_ids:
                    # Scored as incorrect, but tagged `runner_error` (never as a model answer).
                    if task_type == "clarify":
                        clarify_total += 1
                        clarify_fn += 1
                    else:
                        sql_total += 1
                    errored_count += 1
                    fail_reasons["runner_error"] += 1
                    per_task.append(
                        {
                            "task_id": tid,
                            "split": task_split,
                            "policy_cluster_id": cluster_id,
                            "axioms": axioms,
                            "task_type": task_type,
                            "action": pred.action,
                            "correct": False,
                            "reason": "runner_error",
                        }
                    )
                    continue

                search_calls = sum(
                    1 for e in pred.tool_calls if isinstance(e, Mapping) and e.get("tool") == "search_docs"
                )
                dwh_calls = sum(
                    1 for e in pred.tool_calls if isinstance(e, Mapping) and e.get("tool") == "dwh_sql"
                )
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
                                ran_ok = True
                            except Exception as exc:
                                raw_val = None
                                reason = f"sql_execution_error:{type(exc).__name__}"
                            if ran_ok:
                                if raw_val is None:
                                    reason = "null_sql_result"
                                elif isinstance(raw_val, bool):
                                    reason = "non_numeric_answer"
                                else:
                                    try:
                                        f_val = float(raw_val)
                                        if math.isfinite(f_val):
                                            pred_val = f_val
                                        else:
                                            reason = "non_finite_answer"
                                    except (TypeError, ValueError):
                                        reason = "non_numeric_answer"
                        elif pred.answer_value is not None:
                            if isinstance(pred.answer_value, bool):
                                reason = "non_numeric_answer"
                            else:
                                try:
                                    f_val = float(pred.answer_value)
                                    if math.isfinite(f_val):
                                        pred_val = f_val
                                        ran_ok = True
                                    else:
                                        reason = "non_finite_answer"
                                except (TypeError, ValueError):
                                    reason = "non_numeric_answer"
                        elif pred.sql and pred.sql.strip() and dwh is None:
                            reason = "sql_requires_db_path"
                        else:
                            reason = "missing_sql_and_value"

                        if ran_ok:
                            sql_exec_ok += 1
                            if pred_val is not None:
                                rel_err = relative_error_pct(pred_val, gold_val)
                                if values_match(pred_val, gold_val, rel_tol=self.rel_tol, abs_tol=self.abs_tol):
                                    sql_correct += 1
                                    correct = True
                                    reason = "ok"
                                else:
                                    reason = "value_mismatch"

                if correct:
                    overall_correct += 1
                    by_cluster[cluster_id]["correct"] += 1
                else:
                    fail_reasons[reason] += 1

                per_task.append(
                    {
                        "task_id": tid,
                        "split": task_split,
                        "policy_cluster_id": cluster_id,
                        "axioms": axioms,
                        "task_type": task_type,
                        "action": pred.action,
                        "correct": correct,
                        "reason": reason,
                        "gold_value": round(gold_val, 6) if gold_val is not None else None,
                        "predicted_value": round(pred_val, 6) if pred_val is not None else None,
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

        total_tasks = len(task_list)
        prec = clarify_tp / (clarify_tp + clarify_fp) if (clarify_tp + clarify_fp) else 0.0
        rec = clarify_tp / (clarify_tp + clarify_fn) if (clarify_tp + clarify_fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0

        metrics_suite = compute_metrics(
            per_task,
            n_resamples=n_bootstrap,
            seed=seed,
        )

        return {
            "split": split,
            "total_tasks": total_tasks,
            "missing_predictions": missing_count,
            "errored_predictions": errored_count,
            "duplicate_prediction_ids": duplicate_pred_ids,
            "overall_accuracy": round(overall_correct / total_tasks, 4) if total_tasks else 0.0,
            "overall_accuracy_pct": round(overall_correct / total_tasks * 100, 2) if total_tasks else 0.0,
            "ex_sql": round(sql_correct / sql_total, 4) if sql_total else 0.0,
            "ex_sql_pct": round(sql_correct / sql_total * 100, 2) if sql_total else 0.0,
            "sql_exec_rate": round(sql_exec_ok / sql_total, 4) if sql_total else 0.0,
            "clarify_precision": round(prec, 4),
            "clarify_recall": round(rec, 4),
            "clarify_f1": round(f1, 4),
            "doc_recall": round(sum(recall_values) / len(recall_values), 4) if recall_values else None,
            "by_policy_cluster": {
                k: {
                    "correct": v["correct"],
                    "total": v["total"],
                    "accuracy_pct": round(v["correct"] / v["total"] * 100, 2) if v["total"] else 0.0,
                }
                for k, v in sorted(by_cluster.items())
            },
            "failure_reasons": dict(fail_reasons),
            "efficiency": metrics_suite["efficiency"],
            "metrics": metrics_suite,
            "per_task": per_task,
        }


def score_predictions(db_path: Path, questions_path: Path, predictions_path: Path) -> dict[str, Any]:
    """Score a `predictions.jsonl` file safely via ReadOnlyDWH."""
    questions = load_jsonl(questions_path)
    evaluator = Evaluator(data_dir=Path(questions_path).parent, db_path=db_path)
    report = evaluator.evaluate(predictions=predictions_path, questions=questions)
    return {
        "total_questions": report["total_tasks"],
        "overall_accuracy": report["overall_accuracy"],
        "sql_exec_rate": report["sql_exec_rate"],
        "sql_exact_match": report["ex_sql"],
        "clarify_precision": report["clarify_precision"],
        "clarify_recall": report["clarify_recall"],
        "clarify_f1": report["clarify_f1"],
        "by_policy_cluster": report["by_policy_cluster"],
        "failure_reasons": report["failure_reasons"],
        "per_question": report["per_task"],
    }

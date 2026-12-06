"""Enterprise2SQL-Bench: Benchmarking Data Analysis Agents under Enterprise Chaos."""

from enterprise2sql.agent import BaseAgent, Prediction, get_task_id
from enterprise2sql.env import (
    BenchmarkEnv,
    QueryResult,
    QueryTimeoutError,
    ReadOnlyDWH,
    ReadOnlyViolationError,
    RestrictedSearchTool,
    SearchRestrictionError,
    validate_readonly_sql,
)
from enterprise2sql.evaluator import (
    Evaluator,
    load_jsonl,
    run_integrity_audit,
    sanitize_task,
    score_predictions,
    validate_submission,
    values_match,
)

__version__ = "0.0.1"

__all__ = [
    "__version__",
    "BaseAgent",
    "BenchmarkEnv",
    "Evaluator",
    "Prediction",
    "QueryResult",
    "QueryTimeoutError",
    "ReadOnlyDWH",
    "ReadOnlyViolationError",
    "RestrictedSearchTool",
    "SearchRestrictionError",
    "get_task_id",
    "load_jsonl",
    "run_integrity_audit",
    "sanitize_task",
    "score_predictions",
    "validate_readonly_sql",
    "validate_submission",
    "values_match",
]

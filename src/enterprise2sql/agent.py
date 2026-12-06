"""Agent interface and canonical prediction schema for Enterprise2SQL-Bench."""

from __future__ import annotations

import json
import math
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from enterprise2sql.env import BenchmarkEnv

ActionType = Literal["sql", "clarify"]
VALID_ACTIONS: frozenset[str] = frozenset({"sql", "clarify"})


def get_task_id(task: Mapping[str, Any]) -> str:
    """Return canonical task ID from a benchmark task mapping."""
    tid = task.get("task_id") or task.get("question_id")
    if not tid or not isinstance(tid, str):
        raise ValueError("Task dictionary must contain a non-empty 'task_id' or 'question_id'.")
    return tid


@dataclass
class Prediction:
    """Canonical agent prediction record for a single benchmark task."""

    task_id: str
    action: ActionType
    sql: str | None = None
    answer_value: float | int | str | None = None
    clarify_reason: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    token_usage: dict[str, int] = field(default_factory=dict)
    latency_sec: float = 0.0
    cited_doc_ids: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("Prediction.task_id must be a non-empty string.")
        self.task_id = self.task_id.strip()

        act = str(self.action).strip().lower()
        if act == "answer":
            act = "sql"
        if act not in VALID_ACTIONS:
            raise ValueError(f"Prediction.action must be 'sql' or 'clarify', got {self.action!r}.")
        self.action = act  # type: ignore[assignment]

        if self.latency_sec is None:
            self.latency_sec = 0.0
        elif isinstance(self.latency_sec, bool):
            raise ValueError("Prediction.latency_sec must be a finite non-negative float, not bool.")
        else:
            lat = float(self.latency_sec)
            if not math.isfinite(lat) or lat < 0.0:
                raise ValueError(
                    f"Prediction.latency_sec must be finite and >= 0, got {self.latency_sec!r}."
                )
            self.latency_sec = lat

        if isinstance(self.answer_value, float) and not math.isfinite(self.answer_value):
            raise ValueError(f"Prediction.answer_value must be finite, got {self.answer_value!r}.")

        if self.sql is not None:
            self.sql = str(self.sql)
        if self.clarify_reason is not None:
            self.clarify_reason = str(self.clarify_reason)
        self.tool_calls = list(self.tool_calls or [])
        self.token_usage = {str(k): int(v) for k, v in (self.token_usage or {}).items()}
        self.cited_doc_ids = [str(doc_id) for doc_id in (self.cited_doc_ids or [])]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to canonical JSON-compatible dictionary."""
        return {
            "task_id": self.task_id,
            "action": self.action,
            "sql": self.sql,
            "answer_value": self.answer_value,
            "clarify_reason": self.clarify_reason,
            "tool_calls": self.tool_calls,
            "token_usage": self.token_usage,
            "latency_sec": round(self.latency_sec, 6),
            "cited_doc_ids": self.cited_doc_ids,
        }

    def to_json(self) -> str:
        """Serialize to a single strict JSON line (disallowing NaN/Infinity)."""
        return json.dumps(self.to_dict(), ensure_ascii=False, allow_nan=False)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Prediction:
        """Parse a canonical or legacy prediction dict into a Prediction instance."""
        task_id = data.get("task_id") or data.get("question_id")
        if not task_id:
            raise ValueError("Prediction dict must contain 'task_id' or 'question_id'.")

        raw_action = data.get("action", "sql")
        action = str(raw_action).strip().lower()
        if action == "answer":
            action = "sql"

        sql = data.get("sql")
        if sql is None:
            sql = data.get("predicted_sql")

        answer_value = data.get("answer_value")
        if answer_value is None:
            answer_value = data.get("predicted_value")
        if answer_value is None:
            answer_value = data.get("value")

        clarify_reason = data.get("clarify_reason") or data.get("reason")
        tool_calls = data.get("tool_calls") or []
        token_usage = data.get("token_usage") or {}
        raw_lat = data.get("latency_sec", 0.0)
        latency_sec = 0.0 if raw_lat is None else raw_lat
        cited_doc_ids = data.get("cited_doc_ids") or []

        return cls(
            task_id=str(task_id),
            action=action,  # type: ignore[arg-type]
            sql=sql,
            answer_value=answer_value,
            clarify_reason=clarify_reason,
            tool_calls=list(tool_calls),
            token_usage=dict(token_usage),
            latency_sec=latency_sec,  # type: ignore[arg-type]
            cited_doc_ids=list(cited_doc_ids),
        )


class BaseAgent(ABC):
    """Abstract base class for Enterprise2SQL-Bench agents.

    Implement `solve(task, env)` to benchmark any LLM, RAG pipeline, or Context Graph agent.
    """

    @property
    def name(self) -> str:
        """Human-readable agent identifier."""
        return self.__class__.__name__

    def reset(self) -> None:
        """Optional hook called before each task during batch evaluation."""

    @abstractmethod
    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        """Solve a single benchmark task using the provided read-only environment.

        Args:
            task: Sanitized task dict containing strictly `task_id`, `question_id`, and `question_en`.
            env: BenchmarkEnv providing `env.dwh`, `env.search`, and optional `env.context_graph`.

        Returns:
            Prediction with `action="sql"` (and SQL/value) or `action="clarify"` (and reason).
        """

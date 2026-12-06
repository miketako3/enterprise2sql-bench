"""Safe, restricted execution environment for Enterprise2SQL-Bench agents."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb


class ReadOnlyViolationError(ValueError):
    """Raised when an agent attempts a mutating, DDL, multi-statement, or unsafe SQL query."""


class QueryTimeoutError(TimeoutError):
    """Raised when a DuckDB query exceeds the configured execution timeout."""


class SearchRestrictionError(ValueError):
    """Raised when a search request violates Top-k BM25 restrictions or raw SQLite scan rules."""


_ALLOWED_SQL_PREFIXES: frozenset[str] = frozenset(
    {"SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN", "SUMMARIZE", "VALUES"}
)

_FORBIDDEN_SQL_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "MERGE",
        "TRUNCATE",
        "ATTACH",
        "DETACH",
        "COPY",
        "EXPORT",
        "IMPORT",
        "INSTALL",
        "LOAD",
        "PRAGMA",
        "SET",
        "RESET",
        "CALL",
        "VACUUM",
        "CHECKPOINT",
    }
)

_FORBIDDEN_IO_FUNCTIONS: frozenset[str] = frozenset(
    {
        "READ_CSV",
        "READ_CSV_AUTO",
        "READ_PARQUET",
        "READ_JSON",
        "READ_JSON_AUTO",
        "READ_TEXT",
        "READ_BLOB",
        "GLOB",
        "SNIFF_CSV",
    }
)

_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_SINGLE_QUOTED_RE = re.compile(r"'(?:''|[^'])*'")
_RAW_SCAN_PATTERNS = (
    re.compile(r"\bsqlite_master\b", re.IGNORECASE),
    re.compile(r"\bsqlite_schema\b", re.IGNORECASE),
    re.compile(r"\bselect\b.+\bfrom\b\s+\bdocs_fts\b", re.IGNORECASE),
    re.compile(r"\bpragma\b", re.IGNORECASE),
)


def _strip_comments_and_literals(sql: str) -> str:
    no_comments = _LINE_COMMENT_RE.sub(" ", _BLOCK_COMMENT_RE.sub(" ", sql))
    return _SINGLE_QUOTED_RE.sub(" '' ", no_comments)


def validate_readonly_sql(sql: str) -> str:
    """Validate that SQL is a single read-only query against DWH tables only."""
    if not isinstance(sql, str) or not sql.strip():
        raise ReadOnlyViolationError("SQL query must be a non-empty string.")

    cleaned = _strip_comments_and_literals(sql).strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise ReadOnlyViolationError("SQL query is empty after removing comments.")
    if ";" in cleaned:
        raise ReadOnlyViolationError("Multi-statement SQL queries are prohibited.")

    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cleaned)
    if not tokens:
        raise ReadOnlyViolationError("Unable to parse SQL statement.")

    first = tokens[0].upper()
    if first not in _ALLOWED_SQL_PREFIXES:
        raise ReadOnlyViolationError(
            f"Only read-only queries ({', '.join(sorted(_ALLOWED_SQL_PREFIXES))}) are permitted; got '{first}'."
        )

    upper_tokens = {t.upper() for t in tokens}
    bad_kw = upper_tokens & _FORBIDDEN_SQL_KEYWORDS
    if bad_kw:
        raise ReadOnlyViolationError(f"Forbidden write/DDL/admin SQL keyword(s): {sorted(bad_kw)}")

    bad_io = upper_tokens & _FORBIDDEN_IO_FUNCTIONS
    if bad_io:
        raise ReadOnlyViolationError(f"Forbidden external file I/O function(s): {sorted(bad_io)}")

    return sql.strip()


@dataclass
class QueryResult:
    """Result returned by `ReadOnlyDWH.execute`."""

    columns: list[str]
    rows: list[tuple[Any, ...]]
    row_count: int
    truncated: bool
    elapsed_sec: float
    sql: str

    def scalar(self) -> Any:
        """Return the single value at row 0, col 0, or None if empty."""
        if not self.rows or not self.rows[0]:
            return None
        return self.rows[0][0]

    def to_dicts(self) -> list[dict[str, Any]]:
        """Convert rows to a list of column-keyed dictionaries."""
        return [dict(zip(self.columns, row)) for row in self.rows]


class ReadOnlyDWH:
    """Safe DuckDB wrapper enforcing read_only=True, execution timeout, and row limits."""

    def __init__(
        self,
        db_path: Path | str,
        timeout_sec: float = 10.0,
        max_rows: int = 1000,
    ) -> None:
        if timeout_sec <= 0:
            raise ValueError("timeout_sec must be > 0.")
        if max_rows <= 0:
            raise ValueError("max_rows must be > 0.")

        self.db_path = Path(db_path) if str(db_path) != ":memory:" else Path(":memory:")
        self.timeout_sec = float(timeout_sec)
        self.max_rows = int(max_rows)
        self._query_history: list[dict[str, Any]] = []

        if str(db_path) == ":memory:":
            self._conn = duckdb.connect(":memory:")
        else:
            if not self.db_path.exists():
                raise FileNotFoundError(f"DuckDB database not found: {self.db_path}")
            self._conn = duckdb.connect(str(self.db_path), read_only=True)

    @property
    def query_history(self) -> list[dict[str, Any]]:
        """Return a copy of recorded SQL execution events."""
        return list(self._query_history)

    @property
    def query_count(self) -> int:
        return len(self._query_history)

    def reset_stats(self) -> None:
        self._query_history.clear()

    def execute(
        self,
        sql: str,
        max_rows: int | None = None,
        timeout_sec: float | None = None,
    ) -> QueryResult:
        """Execute a validated read-only SQL query with timeout and row-limit caps."""
        validated_sql = validate_readonly_sql(sql)
        row_cap = self.max_rows if max_rows is None else min(int(max_rows), self.max_rows)
        if row_cap <= 0:
            raise ValueError("max_rows must be > 0.")
        timeout = self.timeout_sec if timeout_sec is None else float(timeout_sec)
        if timeout <= 0:
            raise ValueError("timeout_sec must be > 0.")

        timed_out = threading.Event()

        def _on_timeout() -> None:
            timed_out.set()
            try:
                self._conn.interrupt()
            except Exception:
                pass

        t0 = time.perf_counter()
        timer = threading.Timer(timeout, _on_timeout)
        timer.daemon = True
        timer.start()
        try:
            cursor = self._conn.execute(validated_sql)
            columns = [desc[0] for desc in (cursor.description or [])]
            fetched = cursor.fetchmany(row_cap + 1)
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            is_timeout = timed_out.is_set() or "interrupt" in type(exc).__name__.lower()
            self._query_history.append(
                {
                    "tool": "dwh_sql",
                    "sql": validated_sql,
                    "status": "timeout" if is_timeout else "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "elapsed_sec": round(elapsed, 6),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            if is_timeout:
                raise QueryTimeoutError(f"DuckDB query exceeded timeout of {timeout:.2f}s.") from exc
            raise
        finally:
            timer.cancel()

        elapsed = time.perf_counter() - t0
        if timed_out.is_set():
            self._query_history.append(
                {
                    "tool": "dwh_sql",
                    "sql": validated_sql,
                    "status": "timeout",
                    "error": f"Exceeded timeout of {timeout:.2f}s",
                    "elapsed_sec": round(elapsed, 6),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            raise QueryTimeoutError(f"DuckDB query exceeded timeout of {timeout:.2f}s.")

        truncated = len(fetched) > row_cap
        rows = list(fetched[:row_cap])
        result = QueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            elapsed_sec=elapsed,
            sql=validated_sql,
        )
        self._query_history.append(
            {
                "tool": "dwh_sql",
                "sql": validated_sql,
                "status": "ok",
                "row_count": len(rows),
                "truncated": truncated,
                "elapsed_sec": round(elapsed, 6),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        return result

    def query_scalar(self, sql: str, timeout_sec: float | None = None) -> Any:
        """Execute a read-only SQL query and return its first scalar cell."""
        return self.execute(sql, max_rows=1, timeout_sec=timeout_sec).scalar()

    def list_tables(self) -> list[str]:
        """List available table names in the DWH."""
        res = self.execute("SHOW TABLES")
        return [str(r[0]) for r in res.rows]

    def describe_table(self, table_name: str) -> list[dict[str, Any]]:
        """Describe columns of a validated table identifier."""
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
            raise ReadOnlyViolationError(f"Invalid table identifier: {table_name!r}")
        res = self.execute(f"DESCRIBE {table_name}")
        return res.to_dicts()

    def get_schema_summary(self) -> dict[str, list[dict[str, Any]]]:
        """Return `{table_name: [{column_name, column_type, ...}, ...]}` for all DWH tables."""
        return {tbl: self.describe_table(tbl) for tbl in self.list_tables()}

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> ReadOnlyDWH:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class RestrictedSearchTool:
    """Enforces Top-5 BM25 search cap and prohibits raw SQLite table scanning.

    Mirrors `tools/search_api.py` while automatically tracking search counts and query history.
    """

    MAX_TOP_K: int = 5
    MAX_QUERY_TOKENS: int = 12

    def __init__(
        self,
        fts_path: Path | str,
        max_calls: int | None = None,
        snippet_chars: int = 1200,
    ) -> None:
        self._fts_path = Path(fts_path)
        if not self._fts_path.exists():
            raise FileNotFoundError(f"FTS5 corpus database not found: {self._fts_path}")
        if max_calls is not None and max_calls <= 0:
            raise ValueError("max_calls must be > 0 when specified.")
        self.max_calls = max_calls
        self.snippet_chars = int(snippet_chars)
        self._query_history: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self._query_history)

    @property
    def query_history(self) -> list[dict[str, Any]]:
        return list(self._query_history)

    def reset_stats(self) -> None:
        self._query_history.clear()

    def _build_safe_fts_query(self, query: str) -> str:
        if not isinstance(query, str) or not query.strip():
            raise SearchRestrictionError("Search query must be a non-empty keyword string.")
        stripped = query.strip()
        if stripped in {"*", "%", ".*", "all"}:
            raise SearchRestrictionError("Wildcard / full-corpus dump queries are prohibited.")
        for pat in _RAW_SCAN_PATTERNS:
            if pat.search(stripped):
                raise SearchRestrictionError(
                    "Raw SQLite scanning or schema introspection is prohibited; use BM25 keywords only."
                )

        tokens = [t for t in re.findall(r"[A-Za-z0-9_]+", stripped) if len(t) > 1]
        if not tokens:
            raise SearchRestrictionError("Search query must contain at least one 2+ character keyword token.")
        # Quote each token to prevent FTS5 operator injection (e.g., column filters or wildcard scans).
        deduped = list(dict.fromkeys(tokens))[: self.MAX_QUERY_TOKENS]
        return " OR ".join(f'"{t}"' for t in deduped)

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Run a capped Top-5 BM25 search over the FTS5 corporate corpus."""
        if self.max_calls is not None and self.call_count >= self.max_calls:
            raise SearchRestrictionError(
                f"Search tool budget exceeded (max_calls={self.max_calls})."
            )
        if int(top_k) < 1:
            raise ValueError(f"top_k must be >= 1, got {top_k!r}.")

        effective_top_k = min(int(top_k), self.MAX_TOP_K)
        fts_query = self._build_safe_fts_query(query)

        t0 = time.perf_counter()
        conn = sqlite3.connect(f"file:{self._fts_path}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT doc_id, source_type, timestamp, title, content, bm25(docs_fts) "
                "FROM docs_fts WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?",
                (fts_query, effective_top_k),
            ).fetchall()
        finally:
            conn.close()
        elapsed = time.perf_counter() - t0

        results = [
            {
                "doc_id": r[0],
                "source": r[1],
                "timestamp": r[2],
                "title": r[3],
                "content": (r[4] or "")[: self.snippet_chars],
                "bm25_score": float(r[5]) if r[5] is not None else 0.0,
            }
            for r in rows
        ]

        self._query_history.append(
            {
                "tool": "search_docs",
                "query": query,
                "fts_query": fts_query,
                "requested_top_k": int(top_k),
                "effective_top_k": effective_top_k,
                "num_results": len(results),
                "returned_doc_ids": [r["doc_id"] for r in results],
                "elapsed_sec": round(elapsed, 6),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        return results


class BenchmarkEnv:
    """Unified read-only environment passed to `BaseAgent.solve(task, env)`."""

    def __init__(
        self,
        dwh: ReadOnlyDWH | None = None,
        search: RestrictedSearchTool | None = None,
        context_graph: dict[str, Any] | None = None,
        split: str = "dev",
    ) -> None:
        self.dwh = dwh
        self.search = search
        self.context_graph = context_graph
        self.split = split

    @classmethod
    def from_paths(
        cls,
        db_path: Path | str | None = None,
        fts_path: Path | str | None = None,
        context_graph_path: Path | str | None = None,
        split: str = "dev",
        timeout_sec: float = 10.0,
        max_rows: int = 1000,
        max_search_calls: int | None = None,
    ) -> BenchmarkEnv:
        dwh = ReadOnlyDWH(db_path, timeout_sec=timeout_sec, max_rows=max_rows) if db_path else None
        search = (
            RestrictedSearchTool(fts_path, max_calls=max_search_calls) if fts_path else None
        )
        context_graph = None
        if context_graph_path is not None:
            cg_path = Path(context_graph_path)
            lower_name = cg_path.name.lower()
            if "private" in lower_name or "ground_truth" in lower_name:
                raise ValueError(f"Refusing to load forbidden private file as context graph: {cg_path}")
            context_graph = json.loads(cg_path.read_text(encoding="utf-8"))
        return cls(dwh=dwh, search=search, context_graph=context_graph, split=split)

    def get_tool_trace(self) -> list[dict[str, Any]]:
        """Return chronologically merged tool call history across DWH and Search."""
        events: list[dict[str, Any]] = []
        if self.dwh is not None:
            events.extend(self.dwh.query_history)
        if self.search is not None:
            events.extend(self.search.query_history)
        events.sort(key=lambda e: e.get("timestamp", ""))
        return events

    def reset_trace(self) -> None:
        """Reset recorded tool call histories before evaluating the next task."""
        if self.dwh is not None:
            self.dwh.reset_stats()
        if self.search is not None:
            self.search.reset_stats()

    def close(self) -> None:
        if self.dwh is not None:
            self.dwh.close()

    def __enter__(self) -> BenchmarkEnv:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

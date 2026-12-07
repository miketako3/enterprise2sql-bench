"""Safe, engine-hardened execution environment for Enterprise2SQL-Bench agents."""

from __future__ import annotations

import json
import math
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

# Note: bare scalar REPLACE(str, a, b) is allowed; statement-level REPLACE / INSERT OR REPLACE
# is blocked separately by prefix/keyword rules.
_FORBIDDEN_SQL_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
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
        "PREPARE",
        "EXECUTE",
        "DEALLOCATE",
        "ANALYZE",
        "USE",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "GRANT",
        "REVOKE",
        "COMMENT",
    }
)

_FORBIDDEN_IO_FUNCTIONS: frozenset[str] = frozenset(
    {
        "READ_CSV",
        "READ_CSV_AUTO",
        "READ_PARQUET",
        "READ_JSON",
        "READ_JSON_AUTO",
        "READ_JSON_OBJECTS",
        "READ_NDJSON",
        "READ_NDJSON_AUTO",
        "READ_NDJSON_OBJECTS",
        "READ_TEXT",
        "READ_BLOB",
        "PARQUET_SCAN",
        "PARQUET_METADATA",
        "PARQUET_SCHEMA",
        "CSV_SCAN",
        "JSON_SCAN",
        "SQLITE_SCAN",
        "SQLITE_ATTACH",
        "GLOB",
        "SNIFF_CSV",
        "DUCKDB_SETTINGS",
        "DUCKDB_DATABASES",
        "DUCKDB_EXTENSIONS",
        "DUCKDB_SECRETS",
        "PRAGMA_DATABASE_LIST",
        "CURRENT_SETTING",
        "GETENV",
        "QUERY",
        "QUERY_TABLE",
        "JSON_EXECUTE_SERIALIZED_SQL",
        "JSON_SERIALIZE_SQL",
        "JSON_DESERIALIZE_SQL",
        "WHICH_SECRET",
        "TRUNCATE_DUCKDB_LOGS",
        "ENABLE_LOGGING",
        "DISABLE_LOGGING",
        "ENABLE_PROFILING",
        "DISABLE_PROFILING",
        "ENABLE_PROFILE",
        "DISABLE_PROFILE",
        "CHECKPOINT",
        "FORCE_CHECKPOINT",
        "ENABLE_CHECKPOINT_ON_SHUTDOWN",
        "DISABLE_CHECKPOINT_ON_SHUTDOWN",
        "WRITE_LOG",
        "ADD_PARQUET_KEY",
        "JSON_SERIALIZE_PLAN",
        "ADD_GRAMMAR_EXTENSION",
        "REMOVE_GRAMMAR_EXTENSION",
        "CREATE_EXTERNAL_RESOURCE",
        "REGISTER_EXTERNAL_RESOURCE",
        "REGISTER_EXTERNAL_RESOURCE_TYPE",
        "DEREGISTER_EXTERNAL_RESOURCE",
        "DESTROY_EXTERNAL_RESOURCE",
        "ARROW_SCAN",
        "ARROW_SCAN_DUMB",
        "PANDAS_SCAN",
        "PYTHON_ARROW_SCAN",
        "PYTHON_MAP_FUNCTION",
    }
)

_FORBIDDEN_IO_PREFIXES: tuple[str, ...] = (
    "DUCKDB_",
    "PRAGMA_",
    "PARQUET_",
    "READ_",
    "SQLITE_",
    "POSTGRES_",
    "MYSQL_",
    "ICEBERG_",
    "DELTA_",
    "HTTP_",
)

_ALLOWED_STATEMENT_TYPES: frozenset[Any] = frozenset(
    {duckdb.StatementType.SELECT, duckdb.StatementType.EXPLAIN}
)

_PARSER_LOCK = threading.Lock()
_PARSER_CONN: duckdb.DuckDBPyConnection | None = None


def _get_parser_conn() -> duckdb.DuckDBPyConnection:
    global _PARSER_CONN
    if _PARSER_CONN is None:
        _PARSER_CONN = duckdb.connect(
            ":memory:",
            config={
                "enable_external_access": False,
                "allow_unsigned_extensions": False,
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
                "lock_configuration": True,
            },
        )
    return _PARSER_CONN


def _is_forbidden_io_token(token: str) -> bool:
    up = token.upper()
    return up in _FORBIDDEN_IO_FUNCTIONS or up.startswith(_FORBIDDEN_IO_PREFIXES)


def _effective_path_parts(resolved: Path) -> tuple[str, ...]:
    """Return path parts stripping macOS `/private/tmp` and `/private/var` OS symlink prefixes."""
    parts = resolved.parts
    if (
        len(parts) >= 3
        and parts[0] == "/"
        and parts[1].lower() == "private"
        and parts[2].lower() in ("tmp", "var")
    ):
        return parts[2:]
    return parts

_RAW_SCAN_PATTERNS = (
    re.compile(r"\bsqlite_master\b", re.IGNORECASE),
    re.compile(r"\bsqlite_schema\b", re.IGNORECASE),
    re.compile(r"\bselect\b.+\bfrom\b\s+\bdocs_fts(?:_[a-z0-9_]+)?\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bdocs_fts_(?:content|data|docsize|idx|config)\b", re.IGNORECASE),
    re.compile(r"\bpragma\b", re.IGNORECASE),
)

_FORBIDDEN_PATH_SUBSTRINGS = ("private", "ground_truth", "sample30_truth", "parent_only")


def _lex_sql(sql: str) -> tuple[str, list[str]]:
    """Single-pass left-to-right SQL lexer replacing literals and stripping comments.

    Correctly handles:
    - C-style escape string literals (`E'...'` / `e'...'` with `\\` and `''` escapes)
    - Standard single-quoted string literals (`'...'` with `''` escapes)
    - Double-quoted identifiers (`"..."` with `""` escapes, emitted as `__QIDENT__` and returned separately)
    - Dollar-quoted string literals (`$tag$...$tag$`)
    - Line comments (`-- ...` terminated by either `\\n` or `\\r`)
    - Nested block comments (`/* /* ... */ */`)
    - Strict rejection of any unterminated string, identifier, or comment
    """
    out: list[str] = []
    quoted_idents: list[str] = []
    n = len(sql)
    i = 0

    while i < n:
        ch = sql[i]

        # C-style escape string literal: E'...' or e'...'
        if (
            ch in ("E", "e")
            and i + 1 < n
            and sql[i + 1] == "'"
            and (i == 0 or not (sql[i - 1].isalnum() or sql[i - 1] == "_"))
        ):
            i += 2
            closed = False
            while i < n:
                if sql[i] == "\\":
                    if i + 1 >= n:
                        break
                    i += 2
                    continue
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                raise ReadOnlyViolationError("Unterminated escape string literal in SQL query.")
            out.append(" '__STR__' ")
            continue

        # Standard single-quoted string literal
        if ch == "'":
            i += 1
            closed = False
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                raise ReadOnlyViolationError("Unterminated string literal in SQL query.")
            out.append(" '__STR__' ")
            continue

        # Double-quoted identifier (emit safe placeholder so aliases like `"set"` don't trip keyword rules,
        # while still inspecting the identifier separately against forbidden I/O/system functions).
        if ch == '"':
            i += 1
            ident: list[str] = []
            closed = False
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        ident.append('"')
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                ident.append(sql[i])
                i += 1
            if not closed:
                raise ReadOnlyViolationError("Unterminated double-quoted identifier in SQL query.")
            quoted_idents.append("".join(ident))
            out.append(" __QIDENT__ ")
            continue

        # Dollar-quoted string literal ($tag$...$tag$)
        if ch == "$":
            m = re.match(r"\$[A-Za-z0-9_]*\$", sql[i:])
            if m:
                delim = m.group(0)
                end_idx = sql.find(delim, i + len(delim))
                if end_idx == -1:
                    raise ReadOnlyViolationError("Unterminated dollar-quoted SQL literal.")
                i = end_idx + len(delim)
                out.append(" '__STR__' ")
                continue

        # Line comment (-- ... terminated by \n or \r)
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            nl_n = sql.find("\n", i + 2)
            nl_r = sql.find("\r", i + 2)
            ends = [pos for pos in (nl_n, nl_r) if pos != -1]
            i = n if not ends else min(ends) + 1
            out.append(" ")
            continue

        # Nested block comment (/* ... */)
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            depth = 1
            i += 2
            while i < n and depth > 0:
                if sql[i] == "/" and i + 1 < n and sql[i + 1] == "*":
                    depth += 1
                    i += 2
                elif sql[i] == "*" and i + 1 < n and sql[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            if depth != 0:
                raise ReadOnlyViolationError("Unterminated block comment in SQL query.")
            out.append(" ")
            continue

        out.append(ch)
        i += 1

    return "".join(out), quoted_idents


def _lex_strip_comments_and_literals(sql: str) -> str:
    """Single-pass SQL lexer returning cleaned SQL with string literals replaced and comments stripped."""
    cleaned, _ = _lex_sql(sql)
    return cleaned


_FROM_END_KEYWORDS: frozenset[str] = frozenset(
    {
        "WHERE",
        "GROUP",
        "HAVING",
        "ORDER",
        "LIMIT",
        "OFFSET",
        "UNION",
        "EXCEPT",
        "INTERSECT",
        "WINDOW",
        "QUALIFY",
        "FETCH",
        "FOR",
    }
)


def _validate_positive_int(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise ValueError(f"{name} must be a positive integer, got {val!r}.")
    return int(val)


def _has_comma_join_replacement_scan(cleaned: str) -> bool:
    """Detect `FROM tbl, '__STR__'` comma-join DuckDB file replacement scans at any paren depth."""
    tok_re = re.compile(r"'__STR__'|[A-Za-z_][A-Za-z0-9_]*|[(),;.]")
    tokens = tok_re.findall(cleaned)
    in_from_stack: list[bool] = [False]
    prev_was_comma = False
    prev_was_dot = False

    for tok in tokens:
        if tok == ".":
            prev_was_dot = True
            prev_was_comma = False
            continue
        if tok == "(":
            in_from_stack.append(False)
            prev_was_comma = False
            prev_was_dot = False
            continue
        if tok == ")":
            if len(in_from_stack) > 1:
                in_from_stack.pop()
            prev_was_comma = False
            prev_was_dot = False
            continue
        if tok == ";":
            in_from_stack[-1] = False
            prev_was_comma = False
            prev_was_dot = False
            continue
        if tok == ",":
            prev_was_comma = True
            prev_was_dot = False
            continue

        if prev_was_dot:
            # Dot-qualified member access (e.g. `b.where`) is an identifier, not a clause keyword.
            prev_was_dot = False
            prev_was_comma = False
            continue

        up = tok.upper()
        if up == "FROM":
            in_from_stack[-1] = True
            prev_was_comma = False
            continue
        if up in _FROM_END_KEYWORDS:
            in_from_stack[-1] = False
            prev_was_comma = False
            continue
        if tok == "'__STR__'" and in_from_stack[-1] and prev_was_comma:
            return True
        prev_was_comma = False

    return False


def _validate_duckdb_ast(sql: str, conn: duckdb.DuckDBPyConnection | None = None) -> None:
    """Validate via DuckDB's own SQL parser that `sql` is a single read-only AST statement."""
    try:
        if conn is not None:
            stmts = conn.extract_statements(sql)
        else:
            with _PARSER_LOCK:
                stmts = _get_parser_conn().extract_statements(sql)
    except Exception as exc:
        raise ReadOnlyViolationError(f"SQL failed DuckDB parser validation: {exc}") from exc

    if len(stmts) != 1:
        raise ReadOnlyViolationError(
            f"Multi-statement or empty SQL queries are prohibited (parsed {len(stmts)} statements)."
        )
    stmt_type = stmts[0].type
    if stmt_type not in _ALLOWED_STATEMENT_TYPES:
        raise ReadOnlyViolationError(
            f"Only read-only SELECT/EXPLAIN AST statements are permitted; parsed '{stmt_type}'."
        )


def validate_readonly_sql(sql: str, conn: duckdb.DuckDBPyConnection | None = None) -> str:
    """Validate that SQL is a single read-only query against DWH tables only."""
    if not isinstance(sql, str) or not sql.strip():
        raise ReadOnlyViolationError("SQL query must be a non-empty string.")

    cleaned, quoted_idents = _lex_sql(sql)
    cleaned = cleaned.strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise ReadOnlyViolationError("SQL query is empty after removing comments.")
    if ";" in cleaned:
        raise ReadOnlyViolationError("Multi-statement SQL queries are prohibited.")

    # Reject DuckDB replacement scans (`FROM '/etc/passwd'`, `TABLE '/x'`, `UNPIVOT '/x'`, `DESCRIBE TABLE '/x'`, comma-joins)
    if re.search(
        r"\b(?:FROM|JOIN|UNPIVOT|PIVOT|TABLE|(?:DESCRIBE|DESC|SUMMARIZE)(?:\s+TABLE)?)\s*(?:\(\s*)*'__STR__'",
        cleaned,
        re.IGNORECASE,
    ):
        raise ReadOnlyViolationError(
            "File replacement scans (string literals in FROM/JOIN/TABLE/PIVOT/UNPIVOT/DESCRIBE/SUMMARIZE) are prohibited."
        )
    if _has_comma_join_replacement_scan(cleaned):
        raise ReadOnlyViolationError("File replacement scans (comma-join string literal in FROM clause) are prohibited.")

    # Reject statement-level REPLACE while permitting scalar function REPLACE(...)
    if re.search(r"\bREPLACE\b(?!\s*\()", cleaned, re.IGNORECASE):
        raise ReadOnlyViolationError("Statement-level REPLACE is prohibited.")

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

    bad_io = sorted({t.upper() for t in tokens if _is_forbidden_io_token(t)} | {q.upper() for q in quoted_idents if _is_forbidden_io_token(q)})
    if bad_io:
        raise ReadOnlyViolationError(f"Forbidden external file I/O or system function(s): {bad_io}")

    # Engine-level AST verification via DuckDB's native parser (blocks E'...'/\r/TEMP TABLE smuggling)
    _validate_duckdb_ast(sql, conn=conn)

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
    """Engine-hardened DuckDB wrapper enforcing read_only=True, no external I/O, timeout, and row limits."""

    def __init__(
        self,
        db_path: Path | str,
        timeout_sec: float = 10.0,
        max_rows: int = 1000,
    ) -> None:
        if (
            not isinstance(timeout_sec, (int, float))
            or isinstance(timeout_sec, bool)
            or not math.isfinite(float(timeout_sec))
            or float(timeout_sec) <= 0
        ):
            raise ValueError("timeout_sec must be a finite number > 0.")
        self.max_rows = _validate_positive_int(max_rows, "max_rows")

        self.db_path = Path(db_path) if str(db_path) != ":memory:" else Path(":memory:")
        self.timeout_sec = float(timeout_sec)
        self._query_history: list[dict[str, Any]] = []

        hardened_config: dict[str, Any] = {
            "enable_external_access": False,
            "allow_unsigned_extensions": False,
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
            "threads": 1,
            "lock_configuration": True,
        }

        if str(db_path) == ":memory:":
            self._conn = duckdb.connect(":memory:", config=hardened_config)
        else:
            if not self.db_path.exists():
                raise FileNotFoundError(f"DuckDB database not found: {self.db_path}")
            self._conn = duckdb.connect(str(self.db_path), read_only=True, config=hardened_config)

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
        """Execute a validated read-only SQL query with clamped timeout and row-limit caps."""
        validated_sql = validate_readonly_sql(sql, conn=self._conn)
        row_cap = (
            self.max_rows
            if max_rows is None
            else min(_validate_positive_int(max_rows, "max_rows"), self.max_rows)
        )
        if timeout_sec is not None:
            if (
                not isinstance(timeout_sec, (int, float))
                or isinstance(timeout_sec, bool)
                or not math.isfinite(float(timeout_sec))
                or float(timeout_sec) <= 0
            ):
                raise ValueError("timeout_sec must be a finite number > 0.")
            timeout = min(float(timeout_sec), self.timeout_sec)
        else:
            timeout = self.timeout_sec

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
    """Enforces Top-5 BM25 search cap and prohibits raw SQLite table scanning."""

    MAX_TOP_K: int = 5
    MAX_QUERY_TOKENS: int = 12
    DEFAULT_MAX_CALLS: int = 25

    def __init__(
        self,
        fts_path: Path | str,
        max_calls: int | None = DEFAULT_MAX_CALLS,
        snippet_chars: int = 1200,
    ) -> None:
        self._fts_path = Path(fts_path).resolve()
        if not self._fts_path.exists():
            raise FileNotFoundError(f"FTS5 corpus database not found: {self._fts_path}")
        if max_calls is not None and max_calls <= 0:
            raise ValueError("max_calls must be > 0 when specified.")
        if int(snippet_chars) <= 0:
            raise ValueError("snippet_chars must be > 0.")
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
        if stripped.lower() in {"*", "%", ".*", "all"}:
            raise SearchRestrictionError("Wildcard / full-corpus dump queries are prohibited.")
        for pat in _RAW_SCAN_PATTERNS:
            if pat.search(stripped):
                raise SearchRestrictionError(
                    "Raw SQLite scanning or schema introspection is prohibited; use BM25 keywords only."
                )

        tokens = [t for t in re.findall(r"[A-Za-z0-9_]+", stripped) if len(t) > 1]
        if not tokens:
            raise SearchRestrictionError("Search query must contain at least one 2+ character keyword token.")
        deduped = list(dict.fromkeys(tokens))[: self.MAX_QUERY_TOKENS]
        return " OR ".join(f'"{t}"' for t in deduped)

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        """Run a capped Top-5 BM25 search over the FTS5 corporate corpus."""
        if self.max_calls is not None and self.call_count >= self.max_calls:
            raise SearchRestrictionError(
                f"Search tool budget exceeded (max_calls={self.max_calls})."
            )
        requested_top_k = _validate_positive_int(top_k, "top_k")
        effective_top_k = min(requested_top_k, self.MAX_TOP_K)
        fts_query = self._build_safe_fts_query(query)
        ro_uri = f"{self._fts_path.as_uri()}?mode=ro"

        t0 = time.perf_counter()
        conn = sqlite3.connect(ro_uri, uri=True)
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
    """Unified read-only environment passed to `BaseAgent.solve(task, env)`.

    Note: For untrusted third-party agent evaluation, execute agents inside a separate container
    or OS process boundary (e.g., `Dockerfile`) in addition to these Python wrappers.
    """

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
        max_search_calls: int | None = RestrictedSearchTool.DEFAULT_MAX_CALLS,
    ) -> BenchmarkEnv:
        dwh = ReadOnlyDWH(db_path, timeout_sec=timeout_sec, max_rows=max_rows) if db_path else None
        try:
            search = (
                RestrictedSearchTool(fts_path, max_calls=max_search_calls) if fts_path else None
            )
            context_graph = None
            if context_graph_path is not None:
                cg_resolved = Path(context_graph_path).resolve()
                lower_parts = [part.lower() for part in _effective_path_parts(cg_resolved)]
                if any(bad in part for part in lower_parts for bad in _FORBIDDEN_PATH_SUBSTRINGS):
                    raise ValueError(
                        f"Refusing to load forbidden private file as context graph: {cg_resolved}"
                    )
                raw_text = cg_resolved.read_text(encoding="utf-8")
                # Enforce zero Private Test leakage on any loaded context graph (case-insensitive)
                from enterprise2sql.evaluator import FORBIDDEN_PRIVATE_TEST_TOKENS

                raw_lower = raw_text.lower()
                leaked = [tok for tok in FORBIDDEN_PRIVATE_TEST_TOKENS if tok.lower() in raw_lower]
                if leaked:
                    raise ValueError(
                        f"Refusing to load context graph containing Private Test token(s): {leaked[:5]}"
                    )
                context_graph = json.loads(raw_text)
        except Exception:
            if dwh is not None:
                dwh.close()
            raise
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

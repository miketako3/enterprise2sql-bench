#!/usr/bin/env python3
"""Stateless read-only SDK bridge for isolated workflow evaluation runners.

Executes all DWH queries strictly via `ReadOnlyDWH` and all document searches strictly via
`RestrictedSearchTool` so workflow agents cannot bypass benchmark restrictions.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from enterprise2sql.agents import format_schema_prompt
from enterprise2sql.env import ReadOnlyDWH, RestrictedSearchTool


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only SDK tool bridge")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_schema = sub.add_parser("schema")
    p_schema.add_argument("--db", required=True)
    p_schema.add_argument("--sample-rows", type=int, default=2)

    p_lead = sub.add_parser("leadership")
    p_lead.add_argument("--db", required=True)

    p_sql = sub.add_parser("sql")
    p_sql.add_argument("--db", required=True)
    p_sql.add_argument("--query", required=True)
    p_sql.add_argument("--max-rows", type=int, default=20)

    p_search = sub.add_parser("search")
    p_search.add_argument("--fts", required=True)
    p_search.add_argument("--query", required=True)
    p_search.add_argument("--top-k", type=int, default=5)

    args = parser.parse_args(argv)

    if args.cmd == "schema":
        with ReadOnlyDWH(args.db, timeout_sec=10.0, max_rows=20) as dwh:
            print(json.dumps({"ok": True, "schema_text": format_schema_prompt(dwh, sample_rows=args.sample_rows)}))
        return 0

    if args.cmd == "leadership":
        with ReadOnlyDWH(args.db, timeout_sec=10.0, max_rows=25) as dwh:
            res = dwh.execute(
                "SELECT emp_cd, full_nm, role_nm, dept_nm FROM dim_emp WHERE emp_cd <= 'EMP_020' ORDER BY emp_cd",
                max_rows=25,
            )
            txt = "\n".join(f"- {r[0]}: {r[1]} — {r[2]} ({r[3]})" for r in res.rows)
            print(json.dumps({"ok": True, "leadership_text": txt}))
        return 0

    if args.cmd == "sql":
        with ReadOnlyDWH(args.db, timeout_sec=10.0, max_rows=args.max_rows) as dwh:
            try:
                res = dwh.execute(args.query, max_rows=args.max_rows)
                scalar = res.scalar()
                scalar_num = None
                if scalar is not None and not isinstance(scalar, bool):
                    try:
                        scalar_num = float(scalar)
                    except (TypeError, ValueError):
                        scalar_num = None
                print(
                    json.dumps(
                        {
                            "ok": True,
                            "columns": res.columns,
                            "rows": [list(r) for r in res.rows[:15]],
                            "row_count": res.row_count,
                            "truncated": res.truncated,
                            "scalar": scalar_num,
                            "elapsed_sec": round(res.elapsed_sec, 6),
                        },
                        default=str,
                    )
                )
            except Exception as exc:
                print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        return 0

    if args.cmd == "search":
        tool = RestrictedSearchTool(Path(args.fts), max_calls=1)
        try:
            hits = tool.search(args.query, top_k=args.top_k)
            print(json.dumps({"ok": True, "hits": hits}))
        except Exception as exc:
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}", "hits": []}))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

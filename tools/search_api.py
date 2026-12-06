#!/usr/bin/env python3
"""Realistic Top-k BM25 Search API (strictly capped at top_k=5; no raw SQLite scans)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from enterprise2sql.env import RestrictedSearchTool

REPO_ROOT = Path(__file__).resolve().parents[1]


def resolve_fts_path(explicit: Path | str | None = None) -> Path:
    if explicit is not None:
        return Path(explicit)
    env_p = os.environ.get("E2S_FTS_PATH")
    if env_p:
        return Path(env_p)
    for cand in (
        REPO_ROOT / "artifacts/corpus_v2_fts.sqlite",
        REPO_ROOT / "data/corpus_v2_fts.sqlite",
    ):
        if cand.exists():
            return cand
    raise FileNotFoundError(
        "FTS5 corpus not found. Run `e2s-bench build --quick` (or `--full`) first, "
        "or set E2S_FTS_PATH / pass --fts-path."
    )


def search_docs(query: str, top_k: int = 5, fts_path: Path | str | None = None) -> list[dict[str, Any]]:
    tool = RestrictedSearchTool(resolve_fts_path(fts_path), max_calls=None)
    return tool.search(query, top_k=top_k)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Top-5 BM25 corporate corpus search CLI.")
    parser.add_argument("query", nargs="+", help="Search keywords")
    parser.add_argument("--top-k", type=int, default=5, help="Max results (strictly capped at 5)")
    parser.add_argument("--fts-path", default=None, help="Path to corpus_v2_fts.sqlite")
    args = parser.parse_args()
    print(json.dumps(search_docs(" ".join(args.query), top_k=args.top_k, fts_path=args.fts_path), indent=2))

#!/usr/bin/env python3
"""Realistic Top-k BM25 Search API (strictly capped at top_k=5; no raw SQLite scans)."""
import json, re, sqlite3, sys
from pathlib import Path

FTS_PATH = Path(__file__).resolve().parents[1] / "data/corpus_v2_fts.sqlite"

def search_docs(query: str, top_k: int = 5):
    top_k = min(max(1, int(top_k)), 5)
    tokens = [t for t in re.findall(r"[A-Za-z0-9_]+", query) if len(t) > 1]
    if not tokens:
        return []
    fts_q = " OR ".join(tokens[:12])
    conn = sqlite3.connect(f"file:{FTS_PATH}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT doc_id, source_type, timestamp, title, content FROM docs_fts WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?",
        (fts_q, top_k),
    ).fetchall()
    conn.close()
    return [{"doc_id": r[0], "source": r[1], "timestamp": r[2], "title": r[3], "content": r[4][:1200]} for r in rows]

if __name__ == "__main__":
    q = " ".join(sys.argv[1:])
    print(json.dumps(search_docs(q, top_k=5), indent=2))

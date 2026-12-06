"""Pure-stdlib canonical prompt templates & JSON schemas for Enterprise2SQL-Bench reference agents.

Shared verbatim between the standard API agent suite (`enterprise2sql.agents`) and workflow
evaluation runners so every architecture uses identical, zero-oracle prompts.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

FINAL_ACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["sql", "clarify"]},
        "sql": {"type": "string"},
        "clarify_reason": {"type": "string"},
        "cited_doc_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["action"],
}

REACT_STEP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "step_type": {"type": "string", "enum": ["search_docs", "run_sql", "final"]},
        "query": {"type": "string"},
        "sql": {"type": "string"},
        "action": {"type": "string", "enum": ["sql", "clarify"]},
        "clarify_reason": {"type": "string"},
        "cited_doc_ids": {"type": "array", "items": {"type": "string"}},
        "thought": {"type": "string"},
    },
    "required": ["step_type"],
}

QUERY_EXPANSION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["queries"],
}


def format_docs_block(docs: Sequence[Mapping[str, Any]]) -> str:
    if not docs:
        return "(No documents retrieved.)"
    chunks: list[str] = []
    for d in docs:
        chunks.append(
            f"[{d.get('doc_id')}] ({d.get('source', d.get('source_type', ''))}, {d.get('timestamp', '')}) "
            f"Title: {d.get('title', '')}\n{d.get('content', '')}"
        )
    return "\n\n".join(chunks)


def build_single_turn_prompt(
    *,
    arch: str,
    question: str,
    schema_text: str,
    retrieved_docs: Sequence[Mapping[str, Any]] | None = None,
    context_graph: Mapping[str, Any] | None = None,
) -> str:
    """Build canonical zero-oracle single-turn prompt for Pure / BM25 / Hybrid / Static Graph agents."""
    parts = [
        "You are an enterprise data analysis agent answering a single quantitative business question on DuckDB.",
        "Return a JSON object with keys: `action` ('sql' or 'clarify'), `sql` (single read-only DuckDB SELECT "
        "returning ONE scalar numeric value when action='sql'), `clarify_reason` (concise explanation when "
        "action='clarify'), and `cited_doc_ids` (list of doc_ids relied upon).",
        "Rules:",
        "1. Only choose `action='clarify'` if two equal-authority executives hold an UNRESOLVED conflicting "
        "definition for the requested metric with NO higher-authority executive (CEO/CFO/GC/Controller) ruling.",
        "2. If a junior staff note contradicts an older binding policy from an executive (CFO/VP/Controller), "
        "always follow the authoritative executive policy regardless of timestamp.",
        "3. When `action='sql'`, your DuckDB SQL MUST return exactly one numeric scalar (single row, single column).",
        "",
        schema_text,
    ]
    if context_graph is not None:
        parts.extend(
            [
                "",
                "## Pre-Compiled Dev Context Graph (Compiled strictly from Dev split; may not cover novel OOD policies)",
                json.dumps(context_graph, indent=2, ensure_ascii=False),
            ]
        )
    if retrieved_docs is not None:
        parts.extend(["", "## Retrieved Corporate Documents", format_docs_block(retrieved_docs)])

    parts.extend(["", f"## Business Question ({arch})", question])
    return "\n".join(parts)


def build_react_system_prompt(
    *,
    adaptive_discovery: bool,
    schema_text: str,
    context_graph: Mapping[str, Any] | None = None,
    org_leadership_text: str = "",
) -> str:
    """Build canonical zero-overfitting system prompt for ReActMultiHop vs AdaptiveContextGraph."""
    base = [
        "You are an enterprise data analysis agent solving a quantitative business question over a DuckDB DWH "
        "and a corporate document corpus accessible ONLY via Top-5 BM25 keyword search.",
        "At each turn, return a JSON object with `step_type` in {'search_docs', 'run_sql', 'final'}:",
        '- To search documents (capped at Top-5 BM25): {"step_type": "search_docs", "query": "keyword query", "thought": "..."}',
        '- To inspect data or test candidate SQL on ReadOnlyDWH: {"step_type": "run_sql", "sql": "SELECT ...", "thought": "..."}',
        '- To finish: {"step_type": "final", "action": "sql"|"clarify", "sql": "SELECT ...", "clarify_reason": "...", "cited_doc_ids": ["doc_..."]}',
        "",
        "Core governance rules:",
        "1. Final SQL MUST be a single read-only DuckDB SELECT returning ONE numeric scalar value.",
        "2. Authority beats recency: an authoritative binding policy from CFO/CEO/General Counsel/Controller/VP "
        "ALWAYS overrides a newer informal/unapproved note from a junior analyst, associate, or coordinator.",
        "3. Choose `action='clarify'` ONLY when two peer-level executives (e.g., two VPs) hold genuinely competing "
        "metric definitions and NO higher-authority executive (CEO/CFO) resolved the dispute. If a CEO/CFO tie-breaker "
        "exists, DO NOT clarify — follow the tie-breaker and return `action='sql'`!",
    ]

    if adaptive_discovery:
        base.extend(
            [
                "",
                "## Hypothesis-Driven Organizational Discovery Protocol (Adaptive OOD Mode)",
                "CRITICAL: Enterprise exceptions (legal holds, corporate transfers, FX/tax restatements, "
                "data-pipeline replay incidents, maintenance exclusions, tier reclassifications, and audit "
                "exclusions) frequently share ZERO keywords with the user's question (Unknown-Unknowns).",
                "Before finalizing any answer on an unfamiliar quarter, region, currency, segment, or "
                "operational table, inspect the Corporate Leadership Directory (`dim_emp`) below and "
                "proactively run 2-4 concise organizational-audit search queries pairing relevant department "
                "owners (Legal/General Counsel, Corporate Controller/Treasury, Engineering/SRE, RevOps/CS/Product/Security) "
                "with general accounting, tax, incident-postmortem, roster, or audit terms.",
                "Always verify author roles against `dim_emp` whenever two documents disagree on formulas or dates, "
                "and check whether an executive (CEO/CFO) resolved any VP-level disagreement before choosing `clarify`.",
            ]
        )
        if org_leadership_text:
            base.extend(["", "## Corporate Leadership Directory (from public `dim_emp`)", org_leadership_text])
    else:
        base.extend(
            [
                "",
                "Use `search_docs` and `run_sql` iteratively as needed to verify table semantics, definitions, and "
                "execute your final SQL query before returning `step_type='final'`.",
            ]
        )

    base.extend(["", schema_text])
    if context_graph is not None:
        base.extend(
            [
                "",
                "## Pre-Compiled Dev Context Graph (Compiled strictly from Dev split; verify OOD periods/regions via live search)",
                json.dumps(context_graph, indent=2, ensure_ascii=False),
            ]
        )
    return "\n".join(base)

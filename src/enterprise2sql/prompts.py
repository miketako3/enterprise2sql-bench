"""Pure-stdlib canonical prompt templates & JSON schemas for Enterprise2SQL-Bench reference agents.

Shared verbatim between the standard API agent suite (`enterprise2sql.agents`) and workflow
evaluation runners so every architecture uses identical, zero-oracle, domain-agnostic prompts.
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
        "definition for the requested metric with NO higher-authority executive ruling.",
        "2. Authority beats recency for unauthorized overrides: an authoritative policy from a senior executive "
        "overrides a newer informal note from a junior employee, whereas a newer formal ruling from an executive "
        "supersedes an older provisional draft.",
        "3. When `action='sql'`, your DuckDB SQL MUST be non-empty and return exactly one numeric scalar "
        "(single row, single column).",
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
    """Build canonical domain-agnostic system prompt for ReActMultiHop vs AdaptiveContextGraph.

    Both architectures share the identical tool interface and equal `max_steps=8` budget.
    Zero OOD taxonomy keywords and zero hardcoded `dim_emp` row dumps are included.
    """
    base = [
        "You are an enterprise data analysis agent solving a quantitative business question over a DuckDB DWH "
        "and a corporate document corpus accessible ONLY via Top-5 BM25 keyword search.",
        "At each turn, return a JSON object with `step_type` in {'search_docs', 'run_sql', 'final'}:",
        '- To search documents (capped at Top-5 BM25): {"step_type": "search_docs", "query": "keyword query", "thought": "..."}',
        '- To inspect data or test candidate SQL on ReadOnlyDWH: {"step_type": "run_sql", "sql": "SELECT ...", "thought": "..."}',
        '- To finish: {"step_type": "final", "action": "sql"|"clarify", "sql": "SELECT ...", "clarify_reason": "...", "cited_doc_ids": ["doc_..."]}',
        "",
        "Core governance rules:",
        "1. When `action='sql'`, your final `sql` MUST be a non-empty, single read-only DuckDB SELECT returning ONE numeric scalar value.",
        "2. Verify document authors against `dim_emp`: an authoritative policy from a senior executive (C-suite, VP, "
        "Controller, General Counsel, Director) ALWAYS overrides a newer informal/unapproved note from a junior "
        "analyst, associate, or coordinator — while a newer formal ruling from a senior executive supersedes an "
        "older provisional draft.",
        "3. Choose `action='clarify'` ONLY when two peer-level executives hold genuinely competing definitions for "
        "the exact requested metric and NO higher-authority executive resolved the dispute. If a senior executive "
        "tie-breaker exists, DO NOT clarify — follow the tie-breaker and return `action='sql'`.",
        "4. Respect each policy document's explicit scope (time period, ledger/table domain, and affected cohort) — "
        "do NOT apply a scoped notice outside its stated reporting domain or period.",
    ]

    if adaptive_discovery:
        base.extend(
            [
                "",
                "## Hypothesis-Driven Organizational Discovery Protocol (Adaptive Mode)",
                "Corporate exceptions, scope carve-outs, operational notices, and policy updates often use "
                "terminology that shares zero keywords with the user's question (Unknown-Unknowns).",
                "Before finalizing your answer on an unfamiliar period, region, currency, segment, or table:",
                "- Query `dim_emp` via `run_sql` to discover relevant department leaders and their roles.",
                "- Proactively run concise organizational-discovery searches (`search_docs`) using department "
                "leader names or general governance/close terms to check for active notices or exceptions.",
                "- Always verify authors' titles in `dim_emp` when documents disagree, and check whether a "
                "higher-authority executive resolved any peer-level disagreement before choosing `clarify`.",
            ]
        )
        if org_leadership_text:
            base.extend(["", "## Corporate Leadership Directory", org_leadership_text])
    else:
        base.extend(
            [
                "",
                "Use `search_docs` and `run_sql` iteratively (including checking `dim_emp` for author roles and "
                "testing candidate queries) to verify table semantics, active policies, and execute your final SQL "
                "before returning `step_type='final'`.",
            ]
        )

    base.extend(["", schema_text])
    if context_graph is not None:
        base.extend(
            [
                "",
                "## Pre-Compiled Dev Context Graph (Compiled strictly from Dev split; verify unseen periods/scopes via live search)",
                json.dumps(context_graph, indent=2, ensure_ascii=False),
            ]
        )
    return "\n".join(base)

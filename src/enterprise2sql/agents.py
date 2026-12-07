"""Open-Source, Provider-Agnostic Reference LLM Agent Suite for Enterprise2SQL-Bench v4.0.

Implements 6 transparent, zero-oracle reference architectures sharing canonical prompts and
operating strictly through `BenchmarkEnv` (`ReadOnlyDWH`, `RestrictedSearchTool`, and optional
Dev-only `context_graph.json`):

  1. `PureSchemaNL2SQLAgent`       (`llm_pure_nl2sql`)      : Schema + sample rows only
  2. `NaiveBM25RAGAgent`           (`llm_bm25_rag`)         : Schema + Top-5 BM25 on raw question
  3. `MultiQueryHybridRAGAgent`    (`llm_hybrid_rag`)       : Schema + Multi-query semantic expansion + RRF fusion
  4. `StaticDevGraphAgent`         (`llm_static_dev_graph`) : Schema + Dev-only context graph (no live search)
  5. `ReActMultiHopAgent`          (`llm_react_agent`)      : Multi-turn ReAct (SQL + search, no graph)
  6. `AdaptiveContextGraphAgent`   (`llm_adaptive_graph`)   : Dev graph + org-role hypothesis-driven discovery

Supports standard API backends (`GeminiAPIClient` via `GEMINI_API_KEY`, `OpenAICompatibleClient`
via `OPENAI_API_KEY` / vLLM / OpenRouter) as well as any custom `LLMBackend` callable.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from enterprise2sql.agent import BaseAgent, Prediction, get_task_id
from enterprise2sql.env import BenchmarkEnv, ReadOnlyDWH
from enterprise2sql.prompts import (
    FINAL_ACTION_SCHEMA,
    QUERY_EXPANSION_SCHEMA,
    REACT_STEP_SCHEMA,
    build_react_system_prompt,
    build_single_turn_prompt,
    format_docs_block,
)


def format_schema_prompt(dwh: ReadOnlyDWH, sample_rows: int = 2) -> str:
    """Render a compact, read-only DWH schema summary with sample rows for agent prompts."""
    lines: list[str] = ["## DuckDB Warehouse Schema (15 Tables)"]
    for tbl in dwh.list_tables():
        cols = dwh.describe_table(tbl)
        col_str = ", ".join(f"{c['column_name']} {c['column_type']}" for c in cols)
        lines.append(f"- `{tbl}`({col_str})")
        if sample_rows > 0:
            res = dwh.execute(f"SELECT * FROM {tbl} LIMIT {int(sample_rows)}", max_rows=sample_rows)
            if res.rows:
                sample_str = "; ".join(str(r) for r in res.rows)
                lines.append(f"  sample: {sample_str[:220]}")
    return "\n".join(lines)


# =============================================================================
# Pluggable LLM Client Abstraction (Standard APIs for 3rd-party Reproducibility)
# =============================================================================


@dataclass
class LLMResponse:
    parsed: dict[str, Any]
    raw_text: str = ""
    token_usage: dict[str, int] = field(default_factory=dict)
    model_id: str = ""


class LLMClient(ABC):
    """Provider-agnostic structured JSON LLM client interface."""

    model_id: str = "unknown"

    @abstractmethod
    def complete_json(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        temperature: float = 0.0,
    ) -> LLMResponse:
        raise NotImplementedError


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj
    raise ValueError(f"Could not parse JSON object from model response: {text[:300]}")


class GeminiAPIClient(LLMClient):
    """Official Google Gemini REST API client (`GEMINI_API_KEY`, temperature=0, JSON mode)."""

    def __init__(self, model_id: str = "gemini-2.5-flash", api_key: str | None = None, timeout_sec: float = 90.0) -> None:
        self.model_id = model_id
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or ""
        if not self.api_key:
            raise ValueError("GeminiAPIClient requires `api_key` or GEMINI_API_KEY environment variable.")
        self.timeout_sec = float(timeout_sec)

    def complete_json(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        temperature: float = 0.0,
    ) -> LLMResponse:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent?key={self.api_key}"
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": float(temperature),
                "responseMimeType": "application/json",
            },
        }
        if json_schema:
            payload["generationConfig"]["responseSchema"] = json_schema
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage_meta = data.get("usageMetadata") or {}
        usage = {
            "prompt_tokens": int(usage_meta.get("promptTokenCount", 0)),
            "completion_tokens": int(usage_meta.get("candidatesTokenCount", 0)),
            "total_tokens": int(usage_meta.get("totalTokenCount", 0)),
        }
        return LLMResponse(parsed=_extract_json_object(text), raw_text=text, token_usage=usage, model_id=self.model_id)


class OpenAICompatibleClient(LLMClient):
    """OpenAI / vLLM / OpenRouter chat-completions JSON client (`OPENAI_API_KEY`)."""

    def __init__(
        self,
        model_id: str = "gpt-4o-mini",
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        timeout_sec: float = 90.0,
    ) -> None:
        self.model_id = model_id
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or "EMPTY"
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = float(timeout_sec)

    def complete_json(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        temperature: float = 0.0,
    ) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        response_format: dict[str, Any] = {"type": "json_object"}
        if json_schema:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "enterprise2sql_response",
                    "schema": json_schema,
                },
            }
        payload = {
            "model": self.model_id,
            "messages": messages,
            "temperature": float(temperature),
            "response_format": response_format,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        text = data["choices"][0]["message"]["content"]
        u = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(u.get("prompt_tokens", 0)),
            "completion_tokens": int(u.get("completion_tokens", 0)),
            "total_tokens": int(u.get("total_tokens", 0)),
        }
        return LLMResponse(parsed=_extract_json_object(text), raw_text=text, token_usage=usage, model_id=self.model_id)


# =============================================================================
# 6 Reference Agent Implementations (`BaseAgent`)
# =============================================================================


def _merge_usage(acc: dict[str, int], inc: Mapping[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if k in inc and inc[k] is not None:
            acc[k] = acc.get(k, 0) + int(inc[k])


def _finalize_prediction(
    *,
    task_id: str,
    parsed: Mapping[str, Any],
    env: BenchmarkEnv,
    usage: dict[str, int],
    elapsed_sec: float,
    default_cited: list[str] | None = None,
) -> Prediction:
    action = str(parsed.get("action") or "sql").strip().lower()
    if action not in ("sql", "clarify"):
        action = "sql"
    cited = [str(c) for c in (parsed.get("cited_doc_ids") or default_cited or [])]
    if action == "clarify":
        reason = str(parsed.get("clarify_reason") or "Unresolved conflicting executive definitions.")
        return Prediction(
            task_id=task_id,
            action="clarify",
            clarify_reason=reason,
            cited_doc_ids=cited,
            token_usage=usage,
            latency_sec=elapsed_sec,
        )

    sql = str(parsed.get("sql") or "").strip()
    val: float | None = None
    if sql and env.dwh is not None:
        try:
            raw = env.dwh.query_scalar(sql)
            if raw is not None and not isinstance(raw, bool):
                val = float(raw)
        except Exception:
            val = None
    return Prediction(
        task_id=task_id,
        action="sql",
        sql=sql or None,
        answer_value=val,
        cited_doc_ids=cited,
        token_usage=usage,
        latency_sec=elapsed_sec,
    )


class _SingleTurnLLMAgent(BaseAgent):
    """Base class for single-turn architectures (+ 1 SQL syntax repair retry)."""

    arch_name: str = "single_turn"

    def __init__(self, client: LLMClient, temperature: float = 0.0) -> None:
        self.client = client
        self.temperature = float(temperature)
        self._schema_cache: str | None = None

    def _get_schema(self, env: BenchmarkEnv) -> str:
        if self._schema_cache is None and env.dwh is not None:
            self._schema_cache = format_schema_prompt(env.dwh, sample_rows=2)
        return self._schema_cache or ""

    def _retrieve_context(
        self, question: str, env: BenchmarkEnv, usage: dict[str, int]
    ) -> tuple[list[dict[str, Any]] | None, Mapping[str, Any] | None]:
        return None, None

    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        t0 = time.perf_counter()
        tid = get_task_id(task)
        q = str(task["question_en"])
        usage: dict[str, int] = {}
        schema_text = self._get_schema(env)
        docs, cg = self._retrieve_context(q, env, usage)

        prompt = build_single_turn_prompt(
            arch=self.arch_name,
            question=q,
            schema_text=schema_text,
            retrieved_docs=docs,
            context_graph=cg,
        )
        messages = [{"role": "user", "content": prompt}]
        resp = self.client.complete_json(messages, FINAL_ACTION_SCHEMA, temperature=self.temperature)
        _merge_usage(usage, resp.token_usage)
        parsed = resp.parsed

        # 1 syntax/empty-SQL self-repair retry if generated SQL is missing or fails execution on ReadOnlyDWH
        if str(parsed.get("action", "sql")).lower() == "sql" and env.dwh is not None:
            sql_cand = str(parsed.get("sql") or "").strip()
            repair_err: str | None = None
            if not sql_cand:
                repair_err = "EmptySQL: action='sql' requires a non-empty read-only DuckDB SELECT query."
            else:
                try:
                    env.dwh.query_scalar(sql_cand)
                except Exception as exc:
                    repair_err = f"{type(exc).__name__}: {exc}"
            if repair_err is not None:
                messages.append({"role": "assistant", "content": json.dumps(parsed)})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Your SQL failed with error: {repair_err}. "
                        "Return a corrected JSON object with valid non-empty read-only DuckDB SQL (or action='clarify' if genuinely unresolved).",
                    }
                )
                resp2 = self.client.complete_json(messages, FINAL_ACTION_SCHEMA, temperature=self.temperature)
                _merge_usage(usage, resp2.token_usage)
                parsed = resp2.parsed

        default_cited = [str(d["doc_id"]) for d in (docs or [])]
        return _finalize_prediction(
            task_id=tid,
            parsed=parsed,
            env=env,
            usage=usage,
            elapsed_sec=time.perf_counter() - t0,
            default_cited=default_cited,
        )


class PureSchemaNL2SQLAgent(_SingleTurnLLMAgent):
    """Architecture 1: Schema + sample rows only (no document search, no context graph)."""

    arch_name = "llm_pure_nl2sql"


class NaiveBM25RAGAgent(_SingleTurnLLMAgent):
    """Architecture 2: Single-shot Top-5 BM25 search on raw question text."""

    arch_name = "llm_bm25_rag"

    def _retrieve_context(self, question: str, env: BenchmarkEnv, usage: dict[str, int]):
        docs = env.search.search(question, top_k=5) if env.search is not None else []
        return docs, None


class MultiQueryHybridRAGAgent(_SingleTurnLLMAgent):
    """Architecture 3: Multi-query semantic expansion + Reciprocal Rank Fusion (RRF) capped at Top-5."""

    arch_name = "llm_hybrid_rag"

    def _retrieve_context(self, question: str, env: BenchmarkEnv, usage: dict[str, int]):
        if env.search is None:
            return [], None
        exp_prompt = (
            "Generate 2 alternative concise keyword search queries (max 6 words each) expanding synonyms "
            "and metric terminology from the business question below. Return JSON {\"queries\": [\"...\", \"...\"]}.\n"
            f"Question: {question}"
        )
        exp_resp = self.client.complete_json(
            [{"role": "user", "content": exp_prompt}],
            QUERY_EXPANSION_SCHEMA,
            temperature=self.temperature,
        )
        _merge_usage(usage, exp_resp.token_usage)
        queries = [question] + [str(x) for x in (exp_resp.parsed.get("queries") or [])[:2] if str(x).strip()]

        rrf_scores: dict[str, float] = {}
        doc_map: dict[str, dict[str, Any]] = {}
        for q_str in queries:
            try:
                hits = env.search.search(q_str, top_k=5)
            except Exception:
                continue
            for rank, h in enumerate(hits, start=1):
                did = str(h["doc_id"])
                doc_map[did] = h
                rrf_scores[did] = rrf_scores.get(did, 0.0) + 1.0 / (60.0 + rank)

        top_ids = sorted(rrf_scores.keys(), key=lambda d: -rrf_scores[d])[:5]
        return [doc_map[d] for d in top_ids], None


class StaticDevGraphAgent(_SingleTurnLLMAgent):
    """Architecture 4: Dev-only Context Graph with NO live document search."""

    arch_name = "llm_static_dev_graph"

    def _retrieve_context(self, question: str, env: BenchmarkEnv, usage: dict[str, int]):
        return None, env.context_graph


class ReActMultiHopAgent(BaseAgent):
    """Architecture 5 (plain ReAct) & Architecture 6 (Adaptive Context Graph + Org Discovery)."""

    def __init__(
        self,
        client: LLMClient,
        *,
        adaptive_discovery: bool = False,
        max_steps: int = 8,
        temperature: float = 0.0,
    ) -> None:
        self.client = client
        self.adaptive_discovery = bool(adaptive_discovery)
        self.max_steps = int(max_steps)
        self.temperature = float(temperature)
        self._schema_cache: str | None = None

    def _get_schema(self, env: BenchmarkEnv) -> str:
        if self._schema_cache is None and env.dwh is not None:
            self._schema_cache = format_schema_prompt(env.dwh, sample_rows=2)
        return self._schema_cache or ""

    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        t0 = time.perf_counter()
        tid = get_task_id(task)
        q = str(task["question_en"])
        usage: dict[str, int] = {}
        schema_text = self._get_schema(env)

        sys_prompt = build_react_system_prompt(
            adaptive_discovery=self.adaptive_discovery,
            schema_text=schema_text,
            context_graph=env.context_graph if self.adaptive_discovery else None,
            org_leadership_text="",
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"Business Question: {q}\nBegin step 1."},
        ]
        seen_doc_ids: list[str] = []
        last_parsed: dict[str, Any] = {"action": "sql", "sql": ""}

        for step_idx in range(1, self.max_steps + 1):
            step_schema = FINAL_ACTION_SCHEMA if step_idx == self.max_steps else REACT_STEP_SCHEMA
            resp = self.client.complete_json(messages, step_schema, temperature=self.temperature)
            _merge_usage(usage, resp.token_usage)
            step = resp.parsed
            last_parsed = step
            messages.append({"role": "assistant", "content": json.dumps(step, ensure_ascii=False)})

            stype = "final" if step_idx == self.max_steps else str(step.get("step_type") or "final").strip().lower()
            if stype == "final":
                if str(step.get("action", "sql")).lower() == "sql" and not str(step.get("sql") or "").strip():
                    if step_idx < self.max_steps:
                        rem = self.max_steps - step_idx
                        hint = " You MUST return step_type='final' with valid non-empty SQL (or action='clarify') on this turn." if rem <= 1 else f" ({rem} steps remaining.)"
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Observation:\nError: step_type='final' with action='sql' requires a non-empty `sql` query.\n{hint}",
                            }
                        )
                        continue
                return _finalize_prediction(
                    task_id=tid,
                    parsed=step,
                    env=env,
                    usage=usage,
                    elapsed_sec=time.perf_counter() - t0,
                    default_cited=seen_doc_ids,
                )

            if stype == "search_docs" and env.search is not None:
                query = str(step.get("query") or "").strip()
                try:
                    hits = env.search.search(query, top_k=5)
                    for h in hits:
                        if h["doc_id"] not in seen_doc_ids:
                            seen_doc_ids.append(str(h["doc_id"]))
                    obs = f"Search results for {query!r} (Top-{len(hits)}):\n{format_docs_block(hits)}"
                except Exception as exc:
                    obs = f"Search error: {type(exc).__name__}: {exc}"
            elif stype == "run_sql" and env.dwh is not None:
                sql = str(step.get("sql") or "").strip()
                try:
                    res = env.dwh.execute(sql, max_rows=20)
                    obs = f"SQL succeeded ({res.row_count} rows, truncated={res.truncated}): cols={res.columns}, rows={res.rows[:15]}"
                except Exception as exc:
                    obs = f"SQL error: {type(exc).__name__}: {exc}"
            else:
                obs = "Tool unavailable or unrecognized step_type. Please return step_type='final'."

            rem = self.max_steps - step_idx
            hint = " You MUST return step_type='final' on this turn." if rem <= 1 else f" ({rem} steps remaining.)"
            messages.append({"role": "user", "content": f"Observation:\n{obs}\n{hint}"})

        return _finalize_prediction(
            task_id=tid,
            parsed=last_parsed,
            env=env,
            usage=usage,
            elapsed_sec=time.perf_counter() - t0,
            default_cited=seen_doc_ids,
        )


class AdaptiveContextGraphAgent(ReActMultiHopAgent):
    """Architecture 6: Dev Context Graph + Hypothesis-Driven Organizational Discovery."""

    def __init__(self, client: LLMClient, max_steps: int = 8, temperature: float = 0.0) -> None:
        super().__init__(client, adaptive_discovery=True, max_steps=max_steps, temperature=temperature)

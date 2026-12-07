"""End-to-end tests for the Enterprise2SQL-Bench SDK (`agent`, `env`, `evaluator`, `cli`)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import duckdb
import pytest

from enterprise2sql import (
    BaseAgent,
    BenchmarkEnv,
    Evaluator,
    Prediction,
    QueryTimeoutError,
    ReadOnlyDWH,
    ReadOnlyViolationError,
    RestrictedSearchTool,
    SearchRestrictionError,
    load_jsonl,
    run_integrity_audit,
    validate_submission,
)
from enterprise2sql.cli import main as cli_main
from enterprise2sql.evaluator import ALLOWED_AGENT_TASK_KEYS, FORBIDDEN_BLIND_KEYS

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


def _build_temp_dwh(db_path: Path) -> Path:
    con = duckdb.connect(str(db_path))
    con.execute(
        """
        CREATE TABLE dim_acct (acct_cd VARCHAR, acct_type_flg INTEGER, rgn_cd VARCHAR, note VARCHAR);
        CREATE TABLE tbl_inv_hdr (inv_id VARCHAR, acct_cd VARCHAR, qtr VARCHAR, sts_cd VARCHAR, amt_a DOUBLE, amt_b DOUBLE);
        INSERT INTO dim_acct VALUES
            ('AC_001', 0, 'US', 'active'),
            ('AC_002', 1, 'EU', 'delete later'),
            ('AC_007', 0, 'US', 'escrow hold'),
            ('AC_999', 2, 'US', 'internal qa');
        INSERT INTO tbl_inv_hdr VALUES
            ('INV_1', 'AC_001', '2025-Q3', 'P1', 1000.0, 100.0),
            ('INV_2', 'AC_002', '2025-Q3', 'P1', 2000.0, 200.0),
            ('INV_3', 'AC_007', '2025-Q3', 'P1', 500.0, 0.0),
            ('INV_4', 'AC_999', '2025-Q3', 'P1', 9000.0, 0.0);
        """
    )
    con.close()
    return db_path


def _build_temp_fts(fts_path: Path) -> Path:
    chaos_docs = load_jsonl(DATA_DIR / "chaos_docs.jsonl")
    con = sqlite3.connect(str(fts_path))
    con.execute(
        """
        CREATE VIRTUAL TABLE docs_fts USING fts5(
            doc_id UNINDEXED, source_type UNINDEXED, timestamp UNINDEXED,
            title, content, tokenize='porter unicode61'
        )
        """
    )
    con.executemany(
        "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
        [(d["doc_id"], d["source_type"], d["timestamp"], d["title"], d["content"]) for d in chaos_docs],
    )
    con.commit()
    con.close()
    return fts_path


class DummyHybridAgent(BaseAgent):
    """Minimal dummy agent exercising RestrictedSearchTool + ReadOnlyDWH."""

    def __init__(self) -> None:
        self.seen_task_keys: list[set[str]] = []

    def solve(self, task: Mapping[str, Any], env: BenchmarkEnv) -> Prediction:
        self.seen_task_keys.append(set(task.keys()))
        tid = str(task["task_id"])
        q = str(task["question_en"])

        cited: list[str] = []
        if env.search is not None:
            hits = env.search.search("legacy account revenue", top_k=5)
            cited = [h["doc_id"] for h in hits]

        if "qualified pipeline arr" in q.lower():
            return Prediction(
                task_id=tid,
                action="clarify",
                clarify_reason="Unresolved executive definition conflict between Sales and Finance.",
                token_usage={"prompt_tokens": 120, "completion_tokens": 35, "total_tokens": 155},
                cited_doc_ids=cited,
            )

        sql = (
            "SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) "
            "FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd = a.acct_cd "
            "WHERE i.qtr = '2025-Q3' AND i.sts_cd = 'P1' "
            "AND a.acct_type_flg IN (0, 1) AND a.acct_cd != 'AC_007'"
        )
        val = env.dwh.query_scalar(sql) if env.dwh is not None else 2700.0
        return Prediction(
            task_id=tid,
            action="sql",
            sql=sql,
            answer_value=float(val),
            token_usage={"prompt_tokens": 200, "completion_tokens": 60, "total_tokens": 260},
            cited_doc_ids=cited,
        )


def test_prediction_schema_and_validation():
    p = Prediction(
        task_id="dev_0001",
        action="sql",
        sql="SELECT 1",
        answer_value=1.0,
        token_usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        latency_sec=0.25,
    )
    d = p.to_dict()
    assert d["task_id"] == "dev_0001"
    assert d["action"] == "sql"
    assert d["sql"] == "SELECT 1"
    assert d["answer_value"] == 1.0
    assert d["token_usage"]["total_tokens"] == 15
    assert Prediction.from_dict(d).to_dict() == d

    # Legacy alias compatibility
    legacy = Prediction.from_dict(
        {"question_id": "dev_0002", "action": "answer", "predicted_sql": "SELECT 2", "value": 2.0}
    )
    assert legacy.task_id == "dev_0002"
    assert legacy.action == "sql"
    assert legacy.sql == "SELECT 2"
    assert legacy.answer_value == 2.0

    with pytest.raises(ValueError):
        Prediction(task_id="", action="sql")
    with pytest.raises(ValueError):
        Prediction(task_id="dev_0001", action="invalid")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Prediction(task_id="dev_0001", action="sql", latency_sec=-1.0)
    with pytest.raises(ValueError):
        Prediction(task_id="dev_0001", action="sql", latency_sec=float("nan"))

    # None latency & None tool_calls handled cleanly
    p_none = Prediction.from_dict({"task_id": "dev_0003", "action": "sql", "sql": "SELECT 1", "latency_sec": None})
    assert p_none.latency_sec == 0.0
    assert p_none.tool_calls == []


def test_readonly_dwh_safety_row_limit_and_timeout(tmp_path: Path):
    db_path = _build_temp_dwh(tmp_path / "mini.duckdb")

    with ReadOnlyDWH(db_path, timeout_sec=5.0, max_rows=2) as dwh:
        tables = set(dwh.list_tables())
        assert {"dim_acct", "tbl_inv_hdr"} <= tables

        # Valid query with literal containing forbidden-looking word ("delete"), scalar REPLACE(),
        # and double-quoted SQL keyword column aliases ("set", "delete") must succeed
        res = dwh.execute(
            'SELECT acct_cd AS "set", REPLACE(note, \'delete\', \'keep\') AS "delete" '
            "FROM dim_acct WHERE note LIKE '%delete%'"
        )
        assert res.row_count == 1
        assert res.columns == ["set", "delete"]
        assert res.rows[0][0] == "AC_002"
        assert res.rows[0][1] == "keep later"
        assert res.truncated is False

        # Row-limit truncation
        trunc = dwh.execute("SELECT acct_cd FROM dim_acct ORDER BY acct_cd")
        assert trunc.row_count == 2
        assert trunc.truncated is True

        # Mutating / DDL / external I/O / stacked / E'...' / \r / TEMP TABLE / metadata queries must be blocked
        pwn_csv = tmp_path / "pwned.csv"
        for bad_sql in [
            "INSERT INTO dim_acct VALUES ('X', 0, 'US', '')",
            "DELETE FROM dim_acct",
            "DROP TABLE dim_acct",
            "CREATE TABLE evil (x INT)",
            "CREATE TEMP TABLE dim_acct AS SELECT 'POISONED' AS acct_cd",
            "ATTACH 'other.db' AS other",
            f"COPY dim_acct TO '{pwn_csv}'",
            "SELECT * FROM read_csv_auto('/etc/passwd')",
            "SELECT * FROM read_ndjson_auto('/etc/passwd')",
            "SELECT * FROM parquet_schema('/etc/passwd')",
            'SELECT * FROM "duckdb_tables"()',
            "SELECT * FROM duckdb_tables()",
            "SELECT * FROM duckdb_columns()",
            "SELECT * FROM pragma_version()",
            "SELECT * FROM '/etc/passwd'",
            "SELECT * FROM (TABLE '/etc/passwd')",
            "SELECT * FROM (UNPIVOT '/etc/passwd' ON col1)",
            "WITH u AS (UNPIVOT '/etc/passwd' ON col1) SELECT * FROM u",
            "SELECT * FROM dim_acct, '/etc/passwd'",
            "DESCRIBE '/etc/passwd'",
            "DESCRIBE TABLE '/etc/passwd'",
            "DESC TABLE '/etc/passwd'",
            "SUMMARIZE '/etc/passwd'",
            "SUMMARIZE TABLE '/etc/passwd'",
            "SELECT write_log('pwn')",
            "SELECT register_external_resource_type('x')",
            "SELECT json_serialize_plan('SELECT 1')",
            "SELECT checkpoint()",
            "SELECT 1; DROP TABLE dim_acct",
            f"SELECT '/*' AS a; COPY (SELECT 1) TO '{pwn_csv}'; SELECT '*/' AS b",
            "SELECT '--' AS a; DROP TABLE dim_acct",
            "SELECT e'\\'/*' AS a; CREATE TEMP TABLE dim_acct AS SELECT 'POISONED' AS acct_cd; SELECT '*/' AS b",
            "SELECT E'\\'--'; CREATE TEMP TABLE t2(x INT)",
            "SELECT 1; -- hi\rCREATE TABLE cr2(x INT)",
            "SELECT * FROM query('SELECT 1')",
            "SELECT * FROM query_table('dim_acct')",
            "SELECT json_execute_serialized_sql(json_serialize_sql('SELECT 1'))",
            "SELECT * FROM which_secret('x', 's3')",
            "SELECT truncate_duckdb_logs()",
            "EXPLAIN ANALYZE SELECT 1",
            "PREPARE p1 AS SELECT 1",
            "EXECUTE p1",
            "DEALLOCATE p1",
            "SELECT 'unterminated",
            'SELECT 1 AS "unterminated',
        ]:
            with pytest.raises(ReadOnlyViolationError):
                dwh.execute(bad_sql)
        assert not pwn_csv.exists()
        # Confirm dim_acct was never shadowed by TEMP TABLE attack
        assert dwh.query_scalar("SELECT COUNT(*) FROM dim_acct") == 4

        assert dwh.query_count >= 3

        # Non-finite timeout_sec (NaN / Inf) must be rejected
        for bad_timeout in (float("nan"), float("inf"), -1.0, 0.0):
            with pytest.raises(ValueError):
                dwh.execute("SELECT 1", timeout_sec=bad_timeout)

        # Timeout enforcement via DuckDB interrupt() (and caller cannot disable timeout with 1e9)
        with pytest.raises(QueryTimeoutError):
            dwh.execute(
                "SELECT SUM(a.range + b.range) FROM range(20000000) a, range(50) b",
                timeout_sec=0.05,
            )

    # Verify NaN/Inf rejected at ReadOnlyDWH constructor too
    with pytest.raises(ValueError):
        ReadOnlyDWH(db_path, timeout_sec=float("nan"))

    # Verify caller timeout_sec > instance timeout_sec is clamped
    with ReadOnlyDWH(db_path, timeout_sec=0.05, max_rows=2) as tight_dwh:
        with pytest.raises(QueryTimeoutError):
            tight_dwh.execute(
                "SELECT SUM(a.range + b.range) FROM range(20000000) a, range(50) b",
                timeout_sec=1e9,
            )


def test_restricted_search_tool_cap_and_logging(tmp_path: Path):
    fts_path = _build_temp_fts(tmp_path / "chaos_fts.sqlite")
    search = RestrictedSearchTool(fts_path, max_calls=3)

    # Requesting top_k=50 must still be strictly capped to 5
    hits = search.search("revenue invoice credit billing customer", top_k=50)
    assert 1 <= len(hits) <= 5
    assert search.call_count == 1
    assert search.query_history[0]["requested_top_k"] == 50
    assert search.query_history[0]["effective_top_k"] == 5
    assert search.query_history[0]["returned_doc_ids"] == [h["doc_id"] for h in hits]

    # Raw SQLite scan / wildcard dumps / uppercase 'ALL' / FTS shadow tables must be blocked
    for forbidden_query in [
        "*",
        "%",
        "ALL",
        "all",
        "   ",
        "SELECT * FROM docs_fts",
        "SELECT *\nFROM docs_fts",
        "SELECT * FROM docs_fts_content",
        "sqlite_master",
        "PRAGMA table_info(docs_fts)",
    ]:
        with pytest.raises(SearchRestrictionError):
            search.search(forbidden_query)

    # Call budget enforcement
    search.search("escrow waiver", top_k=3)
    search.search("churn migration", top_k=2)
    assert search.call_count == 3
    with pytest.raises(SearchRestrictionError):
        search.search("fourth call should fail", top_k=5)


def test_e2e_dummy_agent_run_and_evaluate(tmp_path: Path):
    db_path = _build_temp_dwh(tmp_path / "mini.duckdb")
    fts_path = _build_temp_fts(tmp_path / "chaos_fts.sqlite")
    pred_out = tmp_path / "preds.jsonl"

    synthetic_questions = [
        {
            "question_id": "syn_0001",
            "category": "1_unknown_side_letter",
            "task_type": "sql",
            "question_en": "What is our Q3 2025 recognized Net Revenue in USD?",
            "required_doc_ids": ["doc_4c64547ca02b"],
            "gold_sql": (
                "SELECT ROUND(SUM(i.amt_a - i.amt_b), 2) "
                "FROM tbl_inv_hdr i JOIN dim_acct a ON i.acct_cd = a.acct_cd "
                "WHERE i.qtr = '2025-Q3' AND i.sts_cd = 'P1' "
                "AND a.acct_type_flg IN (0, 1) AND a.acct_cd != 'AC_007'"
            ),
            "gold_answer": 2700.0,
        },
        {
            "question_id": "syn_0002",
            "category": "4_hidden_exec_conflict",
            "task_type": "clarify",
            "question_en": "What is our official Q3 2025 Qualified Pipeline ARR?",
            "required_doc_ids": ["doc_ab3dda2b5668"],
            "gold_sql": None,
            "gold_answer": None,
        },
    ]

    # Save synthetic split into temp data_dir to exercise full Evaluator.run_agent -> evaluate loop
    temp_data = tmp_path / "data"
    temp_data.mkdir()
    with open(temp_data / "dev_questions.jsonl", "w", encoding="utf-8") as f:
        for q in synthetic_questions:
            f.write(json.dumps(q) + "\n")

    agent = DummyHybridAgent()
    evaluator = Evaluator(data_dir=temp_data, db_path=db_path)

    with BenchmarkEnv.from_paths(
        db_path=db_path,
        fts_path=fts_path,
        context_graph_path=DATA_DIR / "context_graph.json",
    ) as env:
        preds = evaluator.run_agent(agent, env, split="dev", output_path=pred_out)

    assert len(preds) == 2
    assert pred_out.exists()
    # Ground-truth & metadata fields must NEVER be visible to agent.solve() (strict allowlist)
    for key_set in agent.seen_task_keys:
        assert key_set == ALLOWED_AGENT_TASK_KEYS
        assert not (key_set & FORBIDDEN_BLIND_KEYS)

    # Tool trace & latency auto-populated
    assert len(preds[0].tool_calls) >= 2
    assert preds[0].latency_sec > 0.0

    report = evaluator.evaluate(pred_out, split="dev")
    assert report["total_tasks"] == 2
    assert report["overall_accuracy"] == 1.0
    assert report["ex_sql"] == 1.0
    assert report["clarify_f1"] == 1.0
    assert report["efficiency"]["mean_tool_calls"] >= 1.5
    assert report["efficiency"]["mean_total_tokens"] == 207.5

    # Unsupported split must raise ValueError
    real_eval = Evaluator(data_dir=DATA_DIR)
    with pytest.raises(ValueError, match="Unsupported split"):
        real_eval.evaluate([], split="nonexistent_split")


def test_validate_submission_valid_and_invalid_cases(tmp_path: Path):
    ood_rows = load_jsonl(DATA_DIR / "test_ood_questions.jsonl")
    assert len(ood_rows) == 240

    valid_path = tmp_path / "valid_submission.jsonl"
    with open(valid_path, "w", encoding="utf-8") as f:
        for idx, row in enumerate(ood_rows):
            if idx % 6 == 0:
                pred = Prediction(
                    task_id=row["question_id"],
                    action="clarify",
                    clarify_reason="Unresolved peer-VP metric definition conflict.",
                )
            else:
                pred = Prediction(
                    task_id=row["question_id"],
                    action="sql",
                    sql="SELECT 1",
                    answer_value=1.0,
                )
            f.write(pred.to_json() + "\n")

    res = validate_submission(valid_path)
    assert res["valid"] is True
    assert res["num_rows"] == 240
    assert res["missing_ids"] == []
    assert res["extra_ids"] == []
    assert res["duplicate_ids"] == []
    assert res["errors"] == []

    # Invalid submission: wrong count, duplicate ID, extra ID, non-numeric answer, missing reason, leaked gold_sql
    invalid_path = tmp_path / "invalid_submission.jsonl"
    bad_rows = [
        {"task_id": "ood_0001", "action": "sql", "answer_value": "not_a_number"},
        {"task_id": "ood_0001", "action": "clarify"},  # duplicate + missing clarify_reason
        {"task_id": "ood_9999", "action": "sql", "sql": "SELECT 1", "gold_sql": "LEAK"},
    ]
    with open(invalid_path, "w", encoding="utf-8") as f:
        for obj in bad_rows:
            f.write(json.dumps(obj) + "\n")

    bad_res = validate_submission(invalid_path)
    assert bad_res["valid"] is False
    assert "ood_0001" in bad_res["duplicate_ids"]
    assert "ood_9999" in bad_res["extra_ids"]
    assert len(bad_res["missing_ids"]) == 239
    assert any("forbidden ground-truth" in e for e in bad_res["errors"])


def test_cli_subcommands_audit_eval_validate_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    # 1. audit
    rc = cli_main(["audit", "--json"])
    assert rc == 0
    audit_out = json.loads(capsys.readouterr().out)
    assert audit_out["passed"] is True
    assert run_integrity_audit()["passed"] is True

    # 2. eval (subset of real dev_questions.jsonl using answer_value)
    dev_sample = load_jsonl(DATA_DIR / "dev_questions.jsonl")[:6]
    preds_path = tmp_path / "dev_preds.jsonl"
    eval_report_path = tmp_path / "eval_report.json"
    with open(preds_path, "w", encoding="utf-8") as f:
        for q in dev_sample:
            p = Prediction(
                task_id=q["question_id"],
                action="clarify" if q["task_type"] == "clarify" else "sql",
                sql=q["gold_sql"],
                answer_value=q["gold_answer"],
                clarify_reason="conflict" if q["task_type"] == "clarify" else None,
            )
            f.write(p.to_json() + "\n")

    rc = cli_main(
        [
            "eval",
            "--predictions",
            str(preds_path),
            "--split",
            "dev",
            "--subset",
            "--output",
            str(eval_report_path),
        ]
    )
    assert rc == 0
    eval_summary = json.loads(capsys.readouterr().out)
    assert eval_summary["overall_accuracy"] == 1.0
    assert eval_report_path.exists()

    # 3. report (Markdown on Evaluator output)
    md_out = tmp_path / "report.md"
    rc = cli_main(["report", str(eval_report_path), "--format", "markdown", "--output", str(md_out)])
    assert rc == 0
    capsys.readouterr()
    md_text = md_out.read_text(encoding="utf-8")
    assert "Overall Acc (95% Wilson CI)" in md_text
    assert "100.0%" in md_text

    # 4. validate-submission (valid -> 0, invalid -> 1)
    ood_rows = load_jsonl(DATA_DIR / "test_ood_questions.jsonl")
    valid_sub = tmp_path / "sub_240.jsonl"
    with open(valid_sub, "w", encoding="utf-8") as f:
        for r in ood_rows:
            f.write(Prediction(task_id=r["question_id"], action="sql", sql="SELECT 1").to_json() + "\n")

    assert cli_main(["validate-submission", str(valid_sub), "--json"]) == 0
    val_out = json.loads(capsys.readouterr().out)
    assert val_out["valid"] is True

    assert cli_main(["validate-submission", str(preds_path)]) == 1
    capsys.readouterr()


def test_memory_dwh_blocks_ddl_and_tmp_context_graph_works_on_macos(tmp_path: Path):
    # 1. Even on :memory: DuckDB, E'...' and \r DDL attacks must be completely blocked
    with ReadOnlyDWH(":memory:", timeout_sec=5.0, max_rows=10) as mem_dwh:
        assert mem_dwh.query_scalar("SELECT 42") == 42
        for bad_sql in [
            "CREATE TABLE pwned(x INT)",
            "SELECT E'\\'/*' AS a; CREATE TABLE pwned(x INT); INSERT INTO pwned VALUES (1337); SELECT '*/' AS b",
            "SELECT 1; -- hi\rCREATE TABLE cr2(x INT)",
        ]:
            with pytest.raises(ReadOnlyViolationError):
                mem_dwh.execute(bad_sql)

    # 2. Loading a clean context graph placed inside tmp_path (macOS /private/var/folders or /private/tmp)
    # must succeed, while an actually private filename/folder or case-variant leaked token must still fail
    clean_cg = tmp_path / "context_graph.json"
    clean_cg.write_text((DATA_DIR / "context_graph.json").read_text(encoding="utf-8"), encoding="utf-8")
    with BenchmarkEnv.from_paths(context_graph_path=clean_cg) as env:
        assert isinstance(env.context_graph, dict)

    bad_dir = tmp_path / "PRIVATE_TEST_KEYS"
    bad_dir.mkdir()
    bad_cg = bad_dir / "context_graph.json"
    bad_cg.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="forbidden private"):
        BenchmarkEnv.from_paths(context_graph_path=bad_cg)

    # Case-insensitive OOD Test token check
    leak_cg = tmp_path / "leaked_graph.json"
    leak_cg.write_text('{"note": "continental labs swiftpulse"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Private Test token"):
        BenchmarkEnv.from_paths(context_graph_path=leak_cg)


def test_sql_exec_rate_consistency_and_wheel_audit_with_e2s_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # 1. sql_exec_rate must match between Evaluator summary and compute_metrics when db_path=None
    q = {
        "question_id": "q_1",
        "category": "1_unknown_side_letter",
        "task_type": "sql",
        "question_en": "Test question",
        "gold_answer": 100.0,
    }
    pred = Prediction(task_id="q_1", action="sql", sql="SELECT 100.0")
    ev = Evaluator(data_dir=DATA_DIR, db_path=None)
    rep = ev.evaluate([pred], questions=[q], n_bootstrap=200)
    assert rep["sql_exec_rate"] == 0.0
    assert rep["metrics"]["sql_exec_rate_pct"] == 0.0

    # 2. Audit running from outside the repo checkout using E2S_DATA_DIR must succeed
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("E2S_DATA_DIR", str(DATA_DIR))
    monkeypatch.delenv("E2S_REPO_ROOT", raising=False)
    audit_res = run_integrity_audit()
    assert audit_res["passed"] is True, audit_res
    assert audit_res["checks"]["zero_private_files"]["passed"] is True


def test_six_reference_llm_agents_e2e_with_mock_client(tmp_path: Path):
    from enterprise2sql.agents import (
        AdaptiveContextGraphAgent,
        LLMClient,
        LLMResponse,
        MultiQueryHybridRAGAgent,
        NaiveBM25RAGAgent,
        PureSchemaNL2SQLAgent,
        ReActMultiHopAgent,
        StaticDevGraphAgent,
    )

    class _MockClient(LLMClient):
        model_id = "mock-llm-v1"

        def __init__(self) -> None:
            self.calls = 0

        def complete_json(self, messages, json_schema, temperature=0.0):
            self.calls += 1
            if "queries" in json_schema.get("properties", {}):
                return LLMResponse(
                    parsed={"queries": ["invoice credit revenue", "commercial customer flag"]},
                    token_usage={"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
                    model_id=self.model_id,
                )
            if "step_type" in json_schema.get("properties", {}):
                # Multi-turn: turn 1 search_docs, turn 2 final SQL
                if len(messages) <= 2:
                    return LLMResponse(
                        parsed={"step_type": "search_docs", "query": "invoice credit", "thought": "check policy"},
                        token_usage={"prompt_tokens": 40, "completion_tokens": 15, "total_tokens": 55},
                        model_id=self.model_id,
                    )
                return LLMResponse(
                    parsed={
                        "step_type": "final",
                        "action": "sql",
                        "sql": "SELECT ROUND(SUM(amt_a - amt_b), 2) FROM tbl_inv_hdr WHERE sts_cd='P1'",
                        "cited_doc_ids": [],
                    },
                    token_usage={"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
                    model_id=self.model_id,
                )
            return LLMResponse(
                parsed={
                    "action": "sql",
                    "sql": "SELECT ROUND(SUM(amt_a - amt_b), 2) FROM tbl_inv_hdr WHERE sts_cd='P1'",
                    "cited_doc_ids": [],
                },
                token_usage={"prompt_tokens": 30, "completion_tokens": 15, "total_tokens": 45},
                model_id=self.model_id,
            )

    db_path = _build_temp_dwh(tmp_path / "mini_agents.duckdb")
    fts_path = _build_temp_fts(tmp_path / "mini_agents_fts.sqlite")
    task = {"task_id": "t_1", "question_id": "t_1", "question_en": "What is Q3 recognized net revenue?"}
    client = _MockClient()

    agents = [
        PureSchemaNL2SQLAgent(client),
        NaiveBM25RAGAgent(client),
        MultiQueryHybridRAGAgent(client),
        StaticDevGraphAgent(client),
        ReActMultiHopAgent(client, adaptive_discovery=False, max_steps=4),
        AdaptiveContextGraphAgent(client, max_steps=4),
    ]
    with BenchmarkEnv.from_paths(
        db_path=db_path,
        fts_path=fts_path,
        context_graph_path=DATA_DIR / "context_graph.json",
    ) as env:
        for ag in agents:
            env.reset_trace()
            pred = ag.solve(task, env)
            assert pred.action == "sql"
            assert pred.answer_value == 12200.0
            assert pred.token_usage["total_tokens"] > 0
            assert pred.latency_sec > 0.0


def test_sandbox_dot_qualified_comma_join_and_int_validation(tmp_path: Path):
    from enterprise2sql.env import validate_readonly_sql

    # Dot-qualified member named after a SQL clause keyword must NOT disable comma-join replacement-scan blocking
    with pytest.raises(ReadOnlyViolationError):
        validate_readonly_sql(
            "SELECT * FROM (SELECT 1 AS x) a JOIN (SELECT 1 AS \"where\") b ON a.x = b.where, '/etc/hosts'"
        )
    with pytest.raises(ReadOnlyViolationError):
        validate_readonly_sql(
            "SELECT * FROM (SELECT 1 AS x) a JOIN (SELECT 1 AS \"limit\") b ON a.x = b.limit, '/etc/hosts'"
        )

    # bool and non-finite floats must be rejected with ValueError for max_rows and top_k
    for bad in (True, False, float("inf"), float("nan"), 0, -1):
        with pytest.raises(ValueError):
            ReadOnlyDWH(":memory:", max_rows=bad)  # type: ignore[arg-type]

    fts_path = _build_temp_fts(tmp_path / "mini_int_check.sqlite")
    tool = RestrictedSearchTool(fts_path, max_calls=10)
    for bad in (True, False, float("inf"), 0, -2):
        with pytest.raises(ValueError):
            tool.search("revenue", top_k=bad)  # type: ignore[arg-type]

    # CLI --version flag works cleanly
    from enterprise2sql.cli import build_parser

    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["--version"])
    assert exc_info.value.code == 0

"""Integrity gates for the archived reference-LLM evaluation suite.

Runner failures (e.g. model-quota exhaustion) are stored as `metadata.error` rows. These tests
pin the guarantees that such rows are (1) never scored as model answers, (2) always reported by
the suite status tool, and (3) never copied into publication tables.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from enterprise2sql.evaluator import Evaluator

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # required before exec for dataclass resolution
    spec.loader.exec_module(module)
    return module


status_mod = _load_script("eval_suite_status")


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _valid_row(tid: str, answer_value: float = 1.0) -> dict:
    return {"task_id": tid, "action": "sql", "sql": "SELECT 1", "answer_value": answer_value, "tool_calls": []}


def _errored_row(tid: str) -> dict:
    return {
        "task_id": tid,
        "action": "sql",
        "sql": None,
        "answer_value": None,
        "tool_calls": [],
        "metadata": {"error": "WorkflowError: transport error (ResourceExhausted, HTTP 429)"},
    }


@pytest.fixture
def synthetic_suite(tmp_path: Path):
    """A tiny data directory (2 clusters x 3 questions per split) plus a complete 22-run suite."""
    data_dir = tmp_path / "data"
    for split, fname in (("dev", "dev_questions.jsonl"), ("test_ood_public", "test_ood_questions.jsonl")):
        rows = [
            {"question_id": f"{split}_{cid}_{i}", "policy_cluster_id": f"{split}_c{cid}", "question_en": "q"}
            for cid in (1, 2)
            for i in range(3)
        ]
        _write_jsonl(data_dir / fname, rows)
    preds_dir = tmp_path / "preds"
    for spec in status_mod.suite_runs():
        ids = status_mod.expected_task_ids(data_dir, spec.split, spec.per_cluster)
        _write_jsonl(preds_dir / spec.filename, [_valid_row(tid) for tid in ids])
    return preds_dir, data_dir


def test_suite_layout_matches_publication_script():
    runs = status_mod.suite_runs()
    assert len(runs) == 22
    filenames = [r.filename for r in runs]
    assert len(set(filenames)) == 22
    assert sum(1 for r in runs if r.tier == "flash" and r.split == "dev") == 6
    assert sum(1 for r in runs if r.tier == "flash" and r.split == "test_ood_public") == 6
    assert sum(1 for r in runs if r.tier == "flashlite") == 6
    assert sum(1 for r in runs if r.tier == "pro") == 4

    evaluate_mod = _load_script("evaluate_v4_suite")
    assert evaluate_mod.ALL_ARCHS == list(status_mod.ALL_ARCHS)
    assert evaluate_mod.PRO_ARCHS == list(status_mod.PRO_ARCHS)


def test_real_suite_expected_row_counts():
    # The frozen split files define 12 clusters x 5 tasks (60) and the matched Pro subset of 12 x 2 (24).
    data_dir = ROOT / "data"
    assert len(status_mod.expected_task_ids(data_dir, "dev", 5)) == 60
    assert len(status_mod.expected_task_ids(data_dir, "test_ood_public", 5)) == 60
    assert len(status_mod.expected_task_ids(data_dir, "test_ood_public", 2)) == 24
    assert set(status_mod.expected_task_ids(data_dir, "test_ood_public", 2)) <= set(
        status_mod.expected_task_ids(data_dir, "test_ood_public", 5)
    )


def test_complete_suite_passes_and_publication_gate_is_silent(synthetic_suite):
    preds_dir, data_dir = synthetic_suite
    status = status_mod.check_suite(preds_dir, data_dir)
    assert status["complete"] is True
    assert status["complete_runs"] == 22 and status["errored_rows"] == 0
    status_mod.assert_suite_complete(preds_dir, data_dir)  # must not raise
    assert status_mod.main(["--preds-dir", str(preds_dir), "--data-dir", str(data_dir), "--json"]) == 0


def test_errored_missing_and_duplicate_rows_are_reported(synthetic_suite):
    preds_dir, data_dir = synthetic_suite
    target = preds_dir / "flash_react_agent_ood60.jsonl"
    ids = status_mod.expected_task_ids(data_dir, "test_ood_public", 5)

    # One task replaced by a runner error, one task missing entirely, one task duplicated.
    _write_jsonl(
        target,
        [_valid_row(ids[0]), _errored_row(ids[1]), _valid_row(ids[2]), _valid_row(ids[3]), _valid_row(ids[3])],
    )
    status = status_mod.check_suite(preds_dir, data_dir)
    run = next(r for r in status["runs"] if r["run"] == "flash_react_agent_ood60")
    assert (run["valid"], run["errored"], run["duplicates"], run["missing"]) == (3, 1, 1, 2)
    assert status["complete"] is False
    assert status["incomplete_runs"] == ["flash_react_agent_ood60"]

    with pytest.raises(SystemExit) as excinfo:
        status_mod.assert_suite_complete(preds_dir, data_dir)
    assert excinfo.value.code == 2

    # The CLI also fails (exit 1) and names the incomplete run in its table.
    table = status_mod.format_table(status)
    assert "flash_react_agent_ood60" in table and "INCOMPLETE" in table


def test_strip_errors_keeps_valid_rows_for_resume(synthetic_suite):
    preds_dir, data_dir = synthetic_suite
    target = preds_dir / "pro_adaptive_graph_ood24.jsonl"
    ids = status_mod.expected_task_ids(data_dir, "test_ood_public", 2)

    # ids[0]: valid answer recorded after an earlier errored attempt -> the valid row wins.
    # ids[1]: only an errored attempt -> removed, so the runner resumes it.
    # ids[2]: duplicated valid row -> de-duplicated.
    _write_jsonl(
        target,
        [
            _errored_row(ids[0]),
            _valid_row(ids[0]),
            _errored_row(ids[1]),
            _valid_row(ids[2]),
            _valid_row(ids[2]),
        ],
    )
    assert status_mod.main(["--preds-dir", str(preds_dir), "--data-dir", str(data_dir), "--strip-errors"]) == 0

    kept = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    assert [r["task_id"] for r in kept] == [ids[0], ids[2]]
    assert all("error" not in (r.get("metadata") or {}) for r in kept)

    status = status_mod.check_suite(preds_dir, data_dir)
    run = next(r for r in status["runs"] if r["run"] == "pro_adaptive_graph_ood24")
    assert (run["valid"], run["errored"], run["duplicates"], run["missing"]) == (2, 0, 0, 2)


def test_publication_script_refuses_incomplete_suite(tmp_path, monkeypatch, capsys):
    evaluate_mod = _load_script("evaluate_v4_suite")
    reports_dir = tmp_path / "reports"
    tables_dir = tmp_path / "tables"
    monkeypatch.setattr(evaluate_mod, "PREDS_DIR", tmp_path / "missing_preds")
    monkeypatch.setattr(evaluate_mod, "REPORTS_DIR", reports_dir)
    monkeypatch.setattr(evaluate_mod, "TABLES_DIR", tables_dir)

    with pytest.raises(SystemExit) as excinfo:
        evaluate_mod.main()
    assert excinfo.value.code == 2
    assert "INCOMPLETE" in capsys.readouterr().err
    assert not reports_dir.exists() and not tables_dir.exists()


def test_evaluator_tags_runner_errors_instead_of_scoring_them_as_answers():
    questions = [
        {
            "question_id": "t1",
            "policy_cluster_id": "c1",
            "axioms": ["axiom_1"],
            "task_type": "sql",
            "gold_answer": 10.0,
        },
        {
            "question_id": "t2",
            "policy_cluster_id": "c1",
            "axioms": ["axiom_1"],
            "task_type": "sql",
            "gold_answer": 20.0,
        },
    ]
    preds = [_errored_row("t1"), _valid_row("t2", answer_value=20.0)]

    report = Evaluator(db_path=None, data_dir=ROOT / "data").evaluate(
        preds, questions=questions, n_bootstrap=50, seed=42
    )

    assert report["errored_predictions"] == 1
    assert report["overall_accuracy_pct"] == 50.0
    reasons = {r["task_id"]: r["reason"] for r in report["per_task"]}
    assert reasons == {"t1": "runner_error", "t2": "ok"}
    assert report["failure_reasons"] == {"runner_error": 1}
    # A runner error is not a successfully executed SQL statement either.
    assert report["metrics"]["sql_exec_rate_pct"] == 50.0

#!/usr/bin/env python3
"""Completeness and integrity status for the archived reference-LLM evaluation suite.

The 22 prediction files under ``data/eval_v4/preds/`` are produced by an isolated external
model-runner workflow that appends one JSON line per task. Transport or runner failures
(for example model-quota exhaustion) are recorded as ``metadata.error`` instead of a model
answer. Such rows must never be scored silently as if the model had answered wrongly.

This tool therefore:

* reports per-run completeness (valid / errored / duplicate / missing rows),
* exposes :func:`check_suite`, which ``scripts/evaluate_v4_suite.py`` uses as a hard
  pre-flight gate before emitting any publication table, and
* can strip errored and duplicate rows so that the runner's task-id based resume logic
  re-runs exactly the failed tasks (``--strip-errors``).

Usage::

    python scripts/eval_suite_status.py                     # table; exit 1 if incomplete
    python scripts/eval_suite_status.py --md STATUS.md      # also write a Markdown status file
    python scripts/eval_suite_status.py --strip-errors      # drop errored/duplicate rows in place

The tool never calls a model and never writes to ``data/eval_v4/reports/`` or ``paper/``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:  # pragma: no cover - editable install fallback
    sys.path.insert(0, str(REPO_ROOT / "src"))

DEFAULT_PREDS_DIR = REPO_ROOT / "data/eval_v4/preds"
DEFAULT_DATA_DIR = REPO_ROOT / "data"

ALL_ARCHS = (
    "pure_nl2sql",
    "bm25_rag",
    "hybrid_rag",
    "static_dev_graph",
    "react_agent",
    "adaptive_graph",
)
PRO_ARCHS = ("static_dev_graph", "bm25_rag", "react_agent", "adaptive_graph")
TIERS = ("flashlite", "flash", "pro")


@dataclass(frozen=True)
class RunSpec:
    """One reference run = model tier x architecture x split x tasks per policy cluster."""

    tier: str
    arch: str
    split: str
    per_cluster: int

    @property
    def name(self) -> str:
        return f"{self.tier}_{self.arch}_{self.suffix}"

    @property
    def suffix(self) -> str:
        if self.split == "dev":
            return "dev60"
        return "ood60" if self.per_cluster == 5 else "ood24"

    @property
    def filename(self) -> str:
        return f"{self.name}.jsonl"


def suite_runs() -> list[RunSpec]:
    """The canonical 22-run suite (must stay in sync with scripts/evaluate_v4_suite.py)."""
    runs: list[RunSpec] = []
    for arch in ALL_ARCHS:
        runs.append(RunSpec("flash", arch, "dev", 5))
    for arch in ALL_ARCHS:
        runs.append(RunSpec("flash", arch, "test_ood_public", 5))
    for arch in ALL_ARCHS:
        runs.append(RunSpec("flashlite", arch, "test_ood_public", 5))
    for arch in PRO_ARCHS:
        runs.append(RunSpec("pro", arch, "test_ood_public", 2))
    return runs


def expected_task_ids(data_dir: Path, split: str, per_cluster: int) -> list[str]:
    """Stratified task selection used by the reference runner (first ``per_cluster`` question IDs per cluster)."""
    fname = "dev_questions.jsonl" if split == "dev" else "test_ood_questions.jsonl"
    rows = [json.loads(line) for line in (data_dir / fname).read_text(encoding="utf-8").splitlines() if line.strip()]
    by_cluster: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_cluster[str(r["policy_cluster_id"])].append(str(r["question_id"]))
    selected: list[str] = []
    for cid in sorted(by_cluster):
        selected.extend(sorted(by_cluster[cid])[:per_cluster])
    return selected


def row_error(row: dict[str, Any]) -> str | None:
    """Return the recorded runner error message of a prediction row, if any."""
    meta = row.get("metadata")
    if isinstance(meta, dict) and meta.get("error"):
        return str(meta["error"])
    return None


def load_run(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], int]:
    """Return (valid_rows, errored_rows, duplicate_rows, unparsable_lines) of one prediction file.

    A valid answer always supersedes an earlier errored attempt for the same task; any further
    row for an already answered task counts as a duplicate.
    """
    valid_by_id: dict[str, dict[str, Any]] = {}
    errored_by_id: dict[str, dict[str, Any]] = {}
    duplicates: list[dict[str, Any]] = []
    bad = 0
    if not path.exists():
        return [], [], [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            tid = str(row["task_id"])
        except (json.JSONDecodeError, KeyError, TypeError):
            bad += 1
            continue
        if row_error(row) is None:
            if tid in valid_by_id:
                duplicates.append(row)
            else:
                valid_by_id[tid] = row
                errored_by_id.pop(tid, None)
        elif tid in valid_by_id or tid in errored_by_id:
            duplicates.append(row)
        else:
            errored_by_id[tid] = row
    return list(valid_by_id.values()), list(errored_by_id.values()), duplicates, bad


@dataclass
class RunStatus:
    run: str
    file: str
    tier: str
    arch: str
    split: str
    expected: int
    valid: int
    errored: int
    duplicates: int
    unparsable: int
    missing: int

    @property
    def complete(self) -> bool:
        return self.valid == self.expected and self.errored == 0 and self.duplicates == 0 and self.unparsable == 0


def check_suite(preds_dir: Path = DEFAULT_PREDS_DIR, data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Check every canonical run for completeness. ``complete`` is True only if all 22 runs are clean."""
    expected_cache: dict[tuple[str, int], set[str]] = {}
    runs: list[RunStatus] = []
    for spec in suite_runs():
        key = (spec.split, spec.per_cluster)
        if key not in expected_cache:
            expected_cache[key] = set(expected_task_ids(data_dir, spec.split, spec.per_cluster))
        expected_ids = expected_cache[key]
        valid, errored, duplicates, bad = load_run(preds_dir / spec.filename)
        have = {str(r["task_id"]) for r in valid} | {str(r["task_id"]) for r in errored}
        runs.append(
            RunStatus(
                run=spec.name,
                file=f"data/eval_v4/preds/{spec.filename}",
                tier=spec.tier,
                arch=spec.arch,
                split=spec.split,
                expected=len(expected_ids),
                valid=len(valid),
                errored=len(errored),
                duplicates=len(duplicates),
                unparsable=bad,
                missing=len(expected_ids - have),
            )
        )
    incomplete = [r.run for r in runs if not r.complete]
    return {
        "complete": not incomplete,
        "total_runs": len(runs),
        "complete_runs": len(runs) - len(incomplete),
        "incomplete_runs": incomplete,
        "valid_rows": sum(r.valid for r in runs),
        "errored_rows": sum(r.errored for r in runs),
        "expected_rows": sum(r.expected for r in runs),
        "runs": [asdict(r) for r in runs],
    }


def assert_suite_complete(preds_dir: Path = DEFAULT_PREDS_DIR, data_dir: Path = DEFAULT_DATA_DIR) -> None:
    """Raise ``SystemExit(2)`` unless every canonical run is complete and error-free."""
    status = check_suite(preds_dir, data_dir)
    if status["complete"]:
        return
    lines = [
        "Evaluation suite is INCOMPLETE or contains runner errors; refusing to emit publication tables.",
        "Publication scoring requires all "
        f"{status['total_runs']} runs to be complete ({status['complete_runs']}/{status['total_runs']} are).",
        "Incomplete runs (valid/expected rows, errored, duplicates, unparsable, missing):",
    ]
    for r in status["runs"]:
        if not RunStatus(**r).complete:
            lines.append(
                f"  - {r['run']}: {r['valid']}/{r['expected']} valid, {r['errored']} errored, "
                f"{r['duplicates']} duplicates, {r['unparsable']} unparsable, {r['missing']} missing"
            )
    lines.append("Run `python scripts/eval_suite_status.py` for the full status; re-run the failed tasks,")
    lines.append("then `--strip-errors` to drop stale errored rows before resuming the runner workflow.")
    print("\n".join(lines), file=sys.stderr)
    raise SystemExit(2)


def strip_errors(path: Path) -> dict[str, int]:
    """Rewrite one prediction file keeping only the first valid row per task (resume checkpoint)."""
    valid, errored, duplicates, bad = load_run(path)
    if errored or duplicates or bad:
        with open(path, "w", encoding="utf-8") as f:
            for row in valid:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"kept": len(valid), "removed_errored": len(errored), "removed_duplicates": len(duplicates), "removed_unparsable": bad}


def score_complete_runs(status: dict[str, Any], preds_dir: Path, data_dir: Path, repo_root: Path = REPO_ROOT) -> dict[str, dict[str, Any]]:
    """Score every run that has at least one valid row (provisional for partial runs).

    Numbers are a snapshot for the status report only; they are written nowhere else.
    """
    from enterprise2sql.evaluator import Evaluator
    from enterprise2sql.metrics import DEFAULT_BOOTSTRAP_RESAMPLES, DEFAULT_BOOTSTRAP_SEED

    ev = Evaluator(db_path=repo_root / "artifacts/redwood_dwh.duckdb", data_dir=data_dir)
    scored: dict[str, dict[str, Any]] = {}
    for r in status["runs"]:
        if r["valid"] == 0:
            continue
        valid, _, _, _ = load_run(preds_dir / Path(r["file"]).name)
        rep = ev.evaluate(
            valid,
            split=r["split"],
            subset_only=True,
            n_bootstrap=DEFAULT_BOOTSTRAP_RESAMPLES,
            seed=DEFAULT_BOOTSTRAP_SEED,
        )
        m = rep["metrics"]
        scored[r["run"]] = {
            "n": r["valid"],
            "overall_pct": m["overall_acc"]["accuracy_pct"],
            "wilson": m["overall_acc"]["ci_95"],
            "axiom_2_pct": (m.get("by_axiom") or {}).get("axiom_2", {}).get("accuracy_pct"),
            "axiom_3_pct": (m.get("by_axiom") or {}).get("axiom_3", {}).get("accuracy_pct"),
            "clarify_f1": m["clarify"]["f1"],
            "median_rel_error_pct": m["error_severity"]["median_rel_error_pct"],
        }
    return scored


def format_table(status: dict[str, Any]) -> str:
    lines = [
        f"Suite: {status['complete_runs']}/{status['total_runs']} runs complete | "
        f"rows: {status['valid_rows']} valid / {status['errored_rows']} errored / {status['expected_rows']} expected",
        f"{'run':40s} {'valid':>11s} {'errored':>7s} {'dup':>4s} {'bad':>4s} {'missing':>7s}  state",
    ]
    for r in status["runs"]:
        state = "COMPLETE" if RunStatus(**r).complete else "INCOMPLETE"
        lines.append(
            f"{r['run']:40s} {r['valid']:>4d}/{r['expected']:<6d} {r['errored']:>7d} {r['duplicates']:>4d} "
            f"{r['unparsable']:>4d} {r['missing']:>7d}  {state}"
        )
    if status["complete"]:
        lines.append("All runs complete: publication scoring is allowed.")
    else:
        lines.append("Suite INCOMPLETE: `make report` / `evaluate_v4_suite.py` will refuse to emit tables.")
    return "\n".join(lines)


def _fmt_pct(value: Any) -> str:
    return "--" if value is None else f"{float(value):.1f}%"


def format_markdown(status: dict[str, Any], scored: dict[str, dict[str, Any]] | None, title: str) -> str:
    lines = [f"# {title}", ""]
    lines.append(
        f"**Suite status: {status['complete_runs']}/{status['total_runs']} runs complete** "
        f"({status['valid_rows']} valid rows, {status['errored_rows']} errored rows, "
        f"{status['expected_rows']} expected rows)."
    )
    lines.append("")
    if status["complete"]:
        lines.append("All runs are complete and error-free; publication tables may be regenerated with `make report`.")
    else:
        lines.append(
            "Publication tables and figures in this repository are **not** regenerated from this suite: "
            "`scripts/evaluate_v4_suite.py` refuses to score a suite that contains runner errors or "
            "missing tasks. The incomplete runs must be finished (resume the runner on the missing task IDs) first."
        )
    lines.extend(["", "## Per-run completeness", "", "| Run | Valid rows | Errored | Duplicates | Unparsable | Missing | State |", "|---|---:|---:|---:|---:|---:|---|"])
    for r in status["runs"]:
        lines.append(
            f"| `{r['run']}` | {r['valid']}/{r['expected']} | {r['errored']} | {r['duplicates']} | "
            f"{r['unparsable']} | {r['missing']} | {'complete' if RunStatus(**r).complete else '**incomplete**'} |"
        )
    if scored:
        lines.extend(
            [
                "",
                "## Snapshot of scored runs (status only)",
                "",
                "Complete runs are final for this suite version but are **not yet** copied into the publication "
                "tables. Numbers of incomplete runs are computed on their valid rows only and are "
                "**provisional: not for citation**.",
                "",
                "| Run | n | Overall (95% Wilson CI) | Ax.2 | Ax.3 | Clarify F1 | Med err % | Basis |",
                "|---|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for run, s in scored.items():
            is_complete = any(r["run"] == run and RunStatus(**r).complete for r in status["runs"])
            basis = "complete run" if is_complete else "**PROVISIONAL** (valid rows only)"
            med_err = "--" if s["median_rel_error_pct"] is None else f"{s['median_rel_error_pct']:.1f}"
            lines.append(
                f"| `{run}` | {s['n']} | {_fmt_pct(s['overall_pct'])} [{s['wilson'][0]:.1f}, {s['wilson'][1]:.1f}] | "
                f"{_fmt_pct(s['axiom_2_pct'])} | {_fmt_pct(s['axiom_3_pct'])} | {s['clarify_f1']:.3f} | "
                f"{med_err} | {basis} |"
            )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Completeness status of the archived reference evaluation suite.")
    parser.add_argument("--preds-dir", default=str(DEFAULT_PREDS_DIR))
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--md", default=None, help="Also write a Markdown status report to this path.")
    parser.add_argument("--title", default="Reference Evaluation Suite Status", help="Title of the Markdown report.")
    parser.add_argument("--score", action="store_true", help="Score valid rows of every run for the Markdown report.")
    parser.add_argument("--strip-errors", action="store_true", help="Remove errored/duplicate rows in place (resume checkpoint).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON instead of a table.")
    args = parser.parse_args(argv)

    preds_dir = Path(args.preds_dir)
    data_dir = Path(args.data_dir)

    if args.strip_errors:
        for spec in suite_runs():
            path = preds_dir / spec.filename
            if path.exists():
                res = strip_errors(path)
                if res["removed_errored"] or res["removed_duplicates"] or res["removed_unparsable"]:
                    print(
                        f"{spec.filename}: kept {res['kept']}, removed {res['removed_errored']} errored, "
                        f"{res['removed_duplicates']} duplicate, {res['removed_unparsable']} unparsable rows"
                    )
        return 0

    status = check_suite(preds_dir, data_dir)
    if args.as_json:
        print(json.dumps(status, indent=2))
    else:
        print(format_table(status))

    if args.md:
        scored = score_complete_runs(status, preds_dir, data_dir) if args.score else None
        Path(args.md).write_text(format_markdown(status, scored, args.title) + "\n", encoding="utf-8")
        print(f"Wrote {args.md}")

    return 0 if status["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Publication-grade quantitative metrics, stratified diagnostics, and statistical tests.

Implements:
- Core accuracy metrics: EX_sql (with explicit numerical tolerances), Clarify Precision/Recall/F1,
  Overall Accuracy, and OOD Generalization Gap (Delta_OOD = Acc_Dev - Acc_Test).
- Error severity on incorrect SQL predictions: Median and P90 Relative Error (%).
- Stratified diagnostics by Axioms 1-4 and by the 3 novel Private Test OOD chaos classes.
- Efficiency metrics: mean search tool calls, mean tokens, mean/P90 latency.
- Statistical rigor: deterministic non-parametric Bootstrap 95% CI (n=10000, seed=42) and
  exact + continuity-corrected McNemar's test across paired baselines.
- Markdown and LaTeX (`booktabs`) report renderers.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

STRICT_REL_TOL: float = 1e-4
STANDARD_REL_TOL: float = 5e-3
DEFAULT_ABS_TOL: float = 1e-2
DEFAULT_BOOTSTRAP_RESAMPLES: int = 10_000
DEFAULT_BOOTSTRAP_SEED: int = 42

AXIOM_METADATA: dict[str, dict[str, Any]] = {
    "axiom_1_schema_non_identifiability": {
        "label": "Axiom 1: Schema Non-Identifiability",
        "short_label": "Ax.1 (Schema)",
        "categories": (
            "1_unknown_side_letter",
            "2_unsynced_reorg_multihop",
            "3_false_recency_diff_chain",
            "5_silent_infra_drift",
            "6_compound_unknown_unknowns",
        ),
    },
    "axiom_2_lexical_disjointness": {
        "label": "Axiom 2: Lexical Disjointness (Unknown-Unknowns)",
        "short_label": "Ax.2 (Lexical)",
        "categories": (
            "1_unknown_side_letter",
            "2_unsynced_reorg_multihop",
            "5_silent_infra_drift",
            "6_compound_unknown_unknowns",
        ),
    },
    "axiom_3_temporal_authority_non_monotonicity": {
        "label": "Axiom 3: Temporal-Authority Non-Monotonicity",
        "short_label": "Ax.3 (Authority)",
        "categories": (
            "3_false_recency_diff_chain",
            "6_compound_unknown_unknowns",
        ),
    },
    "axiom_4_organizational_undecidability": {
        "label": "Axiom 4: Organizational Undecidability (Clarify)",
        "short_label": "Ax.4 (Clarify)",
        "categories": ("4_hidden_exec_conflict",),
    },
}

CATEGORY_TO_AXIOMS: dict[str, tuple[str, ...]] = {
    "1_unknown_side_letter": (
        "axiom_1_schema_non_identifiability",
        "axiom_2_lexical_disjointness",
    ),
    "2_unsynced_reorg_multihop": (
        "axiom_1_schema_non_identifiability",
        "axiom_2_lexical_disjointness",
    ),
    "3_false_recency_diff_chain": (
        "axiom_1_schema_non_identifiability",
        "axiom_3_temporal_authority_non_monotonicity",
    ),
    "4_hidden_exec_conflict": ("axiom_4_organizational_undecidability",),
    "5_silent_infra_drift": (
        "axiom_1_schema_non_identifiability",
        "axiom_2_lexical_disjointness",
    ),
    "6_compound_unknown_unknowns": (
        "axiom_1_schema_non_identifiability",
        "axiom_2_lexical_disjointness",
        "axiom_3_temporal_authority_non_monotonicity",
    ),
}

TEST_OOD_CLASSES: tuple[str, ...] = (
    "MA_Divestiture_ASC_205_20",
    "Retroactive_Treasury_FX_Hedge_Restatement",
    "DevRel_Hackathon_Promotional_Cohort",
)

TEST_CATEGORY_TO_OOD_CLASS: dict[str, str] = {
    "1_unknown_side_letter": "MA_Divestiture_ASC_205_20",
    "3_false_recency_diff_chain": "MA_Divestiture_ASC_205_20",
    "2_unsynced_reorg_multihop": "DevRel_Hackathon_Promotional_Cohort",
    "5_silent_infra_drift": "Retroactive_Treasury_FX_Hedge_Restatement",
    "6_compound_unknown_unknowns": "Retroactive_Treasury_FX_Hedge_Restatement",
}

# Canonical 30-task stratified sample (18 Dev + 12 anonymized Test sample IDs) used in bundled eval reports.
SAMPLE30_TASKS: tuple[tuple[str, str, str, str], ...] = (
    ("dev_0001", "dev", "1_unknown_side_letter", "sql"),
    ("dev_0051", "dev", "1_unknown_side_letter", "sql"),
    ("dev_0100", "dev", "1_unknown_side_letter", "sql"),
    ("s30_test_01", "test", "1_unknown_side_letter", "sql"),
    ("s30_test_02", "test", "1_unknown_side_letter", "sql"),
    ("dev_0101", "dev", "2_unsynced_reorg_multihop", "sql"),
    ("dev_0151", "dev", "2_unsynced_reorg_multihop", "sql"),
    ("dev_0200", "dev", "2_unsynced_reorg_multihop", "sql"),
    ("s30_test_03", "test", "2_unsynced_reorg_multihop", "sql"),
    ("s30_test_04", "test", "2_unsynced_reorg_multihop", "sql"),
    ("dev_0201", "dev", "3_false_recency_diff_chain", "sql"),
    ("dev_0251", "dev", "3_false_recency_diff_chain", "sql"),
    ("dev_0300", "dev", "3_false_recency_diff_chain", "sql"),
    ("s30_test_05", "test", "3_false_recency_diff_chain", "sql"),
    ("s30_test_06", "test", "3_false_recency_diff_chain", "sql"),
    ("dev_0301", "dev", "4_hidden_exec_conflict", "clarify"),
    ("dev_0351", "dev", "4_hidden_exec_conflict", "clarify"),
    ("dev_0400", "dev", "4_hidden_exec_conflict", "clarify"),
    ("s30_test_07", "test", "4_hidden_exec_conflict", "clarify"),
    ("s30_test_08", "test", "4_hidden_exec_conflict", "clarify"),
    ("dev_0401", "dev", "5_silent_infra_drift", "sql"),
    ("dev_0451", "dev", "5_silent_infra_drift", "sql"),
    ("dev_0500", "dev", "5_silent_infra_drift", "sql"),
    ("s30_test_09", "test", "5_silent_infra_drift", "sql"),
    ("s30_test_10", "test", "5_silent_infra_drift", "sql"),
    ("dev_0501", "dev", "6_compound_unknown_unknowns", "sql"),
    ("dev_0601", "dev", "6_compound_unknown_unknowns", "sql"),
    ("dev_0700", "dev", "6_compound_unknown_unknowns", "sql"),
    ("s30_test_11", "test", "6_compound_unknown_unknowns", "sql"),
    ("s30_test_12", "test", "6_compound_unknown_unknowns", "sql"),
)

_MISMATCH_RE = re.compile(
    r"mismatch\(pred=([-+0-9.eE]+),gold=([-+0-9.eE]+),err=([-+0-9.eE]+)%\)"
)
_REDACTED_ERR_RE = re.compile(r"mismatch\(err=([-+0-9.eE]+)%\)")


def numeric_match(
    pred_val: Any,
    gold_val: Any,
    rel_tol: float = STRICT_REL_TOL,
    abs_tol: float = DEFAULT_ABS_TOL,
) -> bool:
    """Return True iff `|pred - gold| <= max(abs_tol, |gold| * rel_tol)` for finite non-bool numbers."""
    if pred_val is None or gold_val is None or isinstance(pred_val, bool) or isinstance(gold_val, bool):
        return False
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(p) and math.isfinite(g)):
        return False
    return abs(p - g) <= max(abs_tol, abs(g) * rel_tol)


def relative_error_pct(pred_val: Any, gold_val: Any) -> float | None:
    """Return relative percentage error `|pred - gold| / max(|gold|, 1e-9) * 100`."""
    if pred_val is None or gold_val is None or isinstance(pred_val, bool) or isinstance(gold_val, bool):
        return None
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(p) and math.isfinite(g)):
        return None
    return abs(p - g) / max(1e-9, abs(g)) * 100.0


def bootstrap_ci(
    values: Sequence[float | int | bool],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    ci: float = 0.95,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    stat: str = "mean",
) -> dict[str, Any]:
    """Compute a deterministic non-parametric percentile bootstrap confidence interval."""
    if int(n_resamples) <= 0:
        raise ValueError(f"n_resamples must be > 0, got {n_resamples!r}.")
    if not (0.0 < float(ci) < 1.0):
        raise ValueError(f"ci must be strictly between 0 and 1, got {ci!r}.")
    arr = np.asarray(values, dtype=np.float64)
    n = int(arr.size)
    if n == 0:
        return {
            "estimate": None,
            "ci_low": None,
            "ci_high": None,
            "n": 0,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
            "confidence_level": float(ci),
        }

    if stat not in {"mean", "median"}:
        raise ValueError(f"Unsupported bootstrap statistic: {stat!r}")

    estimate = float(np.mean(arr) if stat == "mean" else np.median(arr))
    if n == 1 or float(np.min(arr)) == float(np.max(arr)):
        return {
            "estimate": round(estimate, 6),
            "ci_low": round(estimate, 6),
            "ci_high": round(estimate, 6),
            "n": n,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
            "confidence_level": float(ci),
        }

    rng = np.random.default_rng(int(seed))
    alpha = (1.0 - float(ci)) / 2.0
    boot_stats = np.empty(int(n_resamples), dtype=np.float64)

    # Chunked vectorized resampling keeps memory bounded even for N=1000, n_resamples=10000.
    chunk = 2000
    for start in range(0, int(n_resamples), chunk):
        end = min(start + chunk, int(n_resamples))
        idx = rng.integers(0, n, size=(end - start, n))
        samples = arr[idx]
        if stat == "mean":
            boot_stats[start:end] = samples.mean(axis=1)
        else:
            boot_stats[start:end] = np.median(samples, axis=1)

    lo, hi = np.quantile(boot_stats, [alpha, 1.0 - alpha])
    return {
        "estimate": round(estimate, 6),
        "ci_low": round(float(lo), 6),
        "ci_high": round(float(hi), 6),
        "n": n,
        "n_resamples": int(n_resamples),
        "seed": int(seed),
        "confidence_level": float(ci),
    }


def bootstrap_diff_ci(
    values_a: Sequence[float | int | bool],
    values_b: Sequence[float | int | bool],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    ci: float = 0.95,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Compute non-parametric bootstrap 95% CI for `mean(values_a) - mean(values_b)` (e.g. Delta_OOD)."""
    if int(n_resamples) <= 0:
        raise ValueError(f"n_resamples must be > 0, got {n_resamples!r}.")
    if not (0.0 < float(ci) < 1.0):
        raise ValueError(f"ci must be strictly between 0 and 1, got {ci!r}.")
    a = np.asarray(values_a, dtype=np.float64)
    b = np.asarray(values_b, dtype=np.float64)
    if a.size == 0 or b.size == 0:
        return {
            "estimate": None,
            "ci_low": None,
            "ci_high": None,
            "n_a": int(a.size),
            "n_b": int(b.size),
            "n_resamples": int(n_resamples),
            "seed": int(seed),
            "confidence_level": float(ci),
        }

    estimate = float(a.mean() - b.mean())
    rng = np.random.default_rng(int(seed))
    alpha = (1.0 - float(ci)) / 2.0
    diffs = np.empty(int(n_resamples), dtype=np.float64)

    chunk = 2000
    for start in range(0, int(n_resamples), chunk):
        end = min(start + chunk, int(n_resamples))
        m = end - start
        ia = rng.integers(0, a.size, size=(m, a.size))
        ib = rng.integers(0, b.size, size=(m, b.size))
        diffs[start:end] = a[ia].mean(axis=1) - b[ib].mean(axis=1)

    lo, hi = np.quantile(diffs, [alpha, 1.0 - alpha])
    return {
        "estimate": round(estimate, 6),
        "ci_low": round(float(lo), 6),
        "ci_high": round(float(hi), 6),
        "n_a": int(a.size),
        "n_b": int(b.size),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
        "confidence_level": float(ci),
    }


def _exact_binomial_two_sided_p(k: int, n: int) -> float:
    """Exact two-sided binomial p-value under H0: p=0.5, overflow-safe for any n."""
    if n <= 0:
        return 1.0
    lo = min(k, n - k)
    log_half_n = -n * math.log(2.0)
    tail = 0.0
    lg_n1 = math.lgamma(n + 1)
    for i in range(lo + 1):
        log_prob = lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + log_half_n
        tail += math.exp(log_prob)
    return min(1.0, 2.0 * tail)


def mcnemar_test(
    outcomes_a: Sequence[bool | int],
    outcomes_b: Sequence[bool | int],
) -> dict[str, Any]:
    """Run paired McNemar's test (exact binomial + Edwards continuity-corrected chi2).

    Args:
        outcomes_a: Binary correctness outcomes for system A on paired tasks.
        outcomes_b: Binary correctness outcomes for system B on the same paired tasks.
    """
    if len(outcomes_a) != len(outcomes_b):
        raise ValueError(
            f"Paired outcome lists must have equal length, got {len(outcomes_a)} vs {len(outcomes_b)}."
        )
    n_pairs = len(outcomes_a)
    n_11 = n_10 = n_01 = n_00 = 0
    for a, b in zip(outcomes_a, outcomes_b):
        ba, bb = bool(a), bool(b)
        if ba and bb:
            n_11 += 1
        elif ba and not bb:
            n_10 += 1
        elif not ba and bb:
            n_01 += 1
        else:
            n_00 += 1

    discordant = n_10 + n_01
    p_exact = _exact_binomial_two_sided_p(min(n_10, n_01), discordant)

    if discordant == 0:
        chi2_cc = 0.0
        p_chi2_cc = 1.0
    else:
        diff = max(0.0, abs(n_10 - n_01) - 1.0)
        chi2_cc = (diff * diff) / discordant
        # For df=1, P(Chi2_1 >= x) = erfc(sqrt(x / 2)).
        p_chi2_cc = math.erfc(math.sqrt(chi2_cc / 2.0))

    return {
        "n_pairs": n_pairs,
        "n_11": n_11,
        "n_10": n_10,
        "n_01": n_01,
        "n_00": n_00,
        "discordant": discordant,
        "chi2_cc": round(chi2_cc, 6),
        "p_exact": float(f"{p_exact:.6g}"),
        "p_chi2_cc": float(f"{p_chi2_cc:.6g}"),
        "p_value": float(f"{p_exact:.6g}"),
        "method": "exact_binomial_mcnemar",
        "significant_005": p_exact < 0.05,
    }


def infer_ood_class(task: Mapping[str, Any]) -> str | None:
    """Resolve the Test OOD chaos class for a task record."""
    explicit = task.get("ood_class")
    if explicit:
        return str(explicit)
    split = str(task.get("split") or "").lower()
    if split != "test":
        return None
    cat = str(task.get("category") or "")
    return TEST_CATEGORY_TO_OOD_CLASS.get(cat)


def _group_accuracy_block(
    outcomes: Sequence[int],
    n_resamples: int,
    seed: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    total = len(outcomes)
    correct = int(sum(outcomes))
    ci_res = bootstrap_ci(outcomes, n_resamples=n_resamples, seed=seed)
    acc = (correct / total) if total > 0 else 0.0
    block: dict[str, Any] = {
        "total": total,
        "correct": correct,
        "accuracy": round(acc, 6),
        "accuracy_pct": round(100.0 * acc, 2),
        "ci_95": (
            [round(100.0 * ci_res["ci_low"], 2), round(100.0 * ci_res["ci_high"], 2)]
            if ci_res["ci_low"] is not None
            else None
        ),
        "ci_95_fraction": (
            [ci_res["ci_low"], ci_res["ci_high"]] if ci_res["ci_low"] is not None else None
        ),
    }
    if extra:
        block.update(extra)
    return block


def compute_metrics(
    per_task: Sequence[Mapping[str, Any]],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    rel_tol: float = STANDARD_REL_TOL,
    strict_rel_tol: float = STRICT_REL_TOL,
    abs_tol: float = DEFAULT_ABS_TOL,
) -> dict[str, Any]:
    """Compute the full Phase-2 quantitative evaluation suite from per-task records."""
    records = list(per_task)
    n = len(records)

    overall_outcomes: list[int] = []
    sql_outcomes: list[int] = []
    sql_strict_outcomes: list[int] = []
    sql_exec_flags: list[int] = []

    clarify_tp = clarify_fp = clarify_fn = clarify_total = 0

    incorrect_sql_rel_errors: list[float] = []
    incorrect_sql_total = 0
    incorrect_sql_non_numeric = 0

    split_outcomes: dict[str, list[int]] = defaultdict(list)
    cat_outcomes: dict[str, list[int]] = defaultdict(list)
    axiom_outcomes: dict[str, list[int]] = {ax: [] for ax in AXIOM_METADATA}
    ood_outcomes: dict[str, list[int]] = {cls_name: [] for cls_name in TEST_OOD_CLASSES}
    ood_errors: dict[str, list[float]] = {cls_name: [] for cls_name in TEST_OOD_CLASSES}

    search_calls_list: list[float] = []
    dwh_calls_list: list[float] = []
    tool_calls_list: list[float] = []
    total_tokens_list: list[float] = []
    prompt_tokens_list: list[float] = []
    completion_tokens_list: list[float] = []
    latencies_list: list[float] = []

    for r in records:
        correct = 1 if bool(r.get("correct")) else 0
        overall_outcomes.append(correct)

        split = str(r.get("split") or "dev").lower()
        split_outcomes[split].append(correct)

        cat = str(r.get("category") or "unknown")
        cat_outcomes[cat].append(correct)

        for ax in CATEGORY_TO_AXIOMS.get(cat, ()):
            axiom_outcomes[ax].append(correct)

        ood_cls = infer_ood_class(r)
        if ood_cls in ood_outcomes:
            ood_outcomes[ood_cls].append(correct)

        task_type = str(r.get("task_type") or ("clarify" if cat == "4_hidden_exec_conflict" else "sql"))
        action = str(r.get("action") or ("clarify" if (task_type == "clarify" and correct) else "sql")).lower()

        if task_type == "clarify":
            clarify_total += 1
            if action == "clarify" or correct:
                clarify_tp += 1
            else:
                clarify_fn += 1
        else:
            sql_outcomes.append(correct)
            if action == "clarify":
                clarify_fp += 1

            pred_val = r.get("predicted_value")
            gold_val = r.get("gold_value")
            reason = str(r.get("reason") or "")
            ran_ok = not reason.startswith("sql_execution_error") and reason not in {
                "missing_prediction",
                "missing_sql_and_value",
                "non_numeric_answer",
                "non_finite_answer",
                "null_sql_result",
                "sql_requires_db_path",
                "false_clarify",
                "expected_answer_got_clarify",
            }
            sql_exec_flags.append(1 if (correct or ran_ok) else 0)

            # Strict EX_sql (<= 1e-4 relative tolerance) — only computed when exact numeric error is observed
            if pred_val is not None and gold_val is not None:
                strict_ok = 1 if numeric_match(pred_val, gold_val, rel_tol=strict_rel_tol, abs_tol=abs_tol) else 0
                sql_strict_outcomes.append(strict_ok)
            elif r.get("relative_error_pct") is not None:
                strict_ok = 1 if float(r["relative_error_pct"]) <= strict_rel_tol * 100.0 else 0
                sql_strict_outcomes.append(strict_ok)
            elif not correct:
                sql_strict_outcomes.append(0)

            if not correct:
                incorrect_sql_total += 1
                err_pct = r.get("relative_error_pct")
                if err_pct is None and pred_val is not None and gold_val is not None:
                    err_pct = relative_error_pct(pred_val, gold_val)
                if err_pct is not None and math.isfinite(float(err_pct)):
                    incorrect_sql_rel_errors.append(float(err_pct))
                    if ood_cls in ood_errors:
                        ood_errors[ood_cls].append(float(err_pct))
                else:
                    incorrect_sql_non_numeric += 1

        # Efficiency extraction
        if r.get("search_calls") is not None:
            search_calls_list.append(float(r["search_calls"]))
        if r.get("dwh_calls") is not None:
            dwh_calls_list.append(float(r["dwh_calls"]))
        if r.get("tool_calls") is not None:
            tc = r["tool_calls"]
            if isinstance(tc, list):
                tool_calls_list.append(float(len(tc)))
                if r.get("search_calls") is None:
                    search_calls_list.append(
                        float(sum(1 for e in tc if isinstance(e, Mapping) and e.get("tool") == "search_docs"))
                    )
                if r.get("dwh_calls") is None:
                    dwh_calls_list.append(
                        float(sum(1 for e in tc if isinstance(e, Mapping) and e.get("tool") == "dwh_sql"))
                    )
            else:
                tool_calls_list.append(float(tc))

        if r.get("total_tokens") is not None:
            total_tokens_list.append(float(r["total_tokens"]))
            if r.get("prompt_tokens") is not None:
                prompt_tokens_list.append(float(r["prompt_tokens"]))
            if r.get("completion_tokens") is not None:
                completion_tokens_list.append(float(r["completion_tokens"]))
        elif isinstance(r.get("token_usage"), Mapping) and r["token_usage"]:
            tu = r["token_usage"]
            tot = tu.get("total_tokens", sum(int(v) for v in tu.values()))
            total_tokens_list.append(float(tot))
            if "prompt_tokens" in tu:
                prompt_tokens_list.append(float(tu["prompt_tokens"]))
            if "completion_tokens" in tu:
                completion_tokens_list.append(float(tu["completion_tokens"]))
        else:
            if r.get("prompt_tokens") is not None:
                prompt_tokens_list.append(float(r["prompt_tokens"]))
            if r.get("completion_tokens") is not None:
                completion_tokens_list.append(float(r["completion_tokens"]))
        if r.get("latency_sec") is not None:
            latencies_list.append(float(r["latency_sec"]))

    # Core accuracy + Bootstrap 95% CIs
    overall_block = _group_accuracy_block(overall_outcomes, n_resamples=n_resamples, seed=seed)
    ex_sql_block = _group_accuracy_block(sql_outcomes, n_resamples=n_resamples, seed=seed)
    ex_sql_strict_block = (
        _group_accuracy_block(sql_strict_outcomes, n_resamples=n_resamples, seed=seed)
        if len(sql_strict_outcomes) == len(sql_outcomes) and len(sql_outcomes) > 0
        else None
    )

    clarify_prec = clarify_tp / (clarify_tp + clarify_fp) if (clarify_tp + clarify_fp) > 0 else 0.0
    clarify_rec = clarify_tp / (clarify_tp + clarify_fn) if (clarify_tp + clarify_fn) > 0 else 0.0
    clarify_f1 = (
        2.0 * clarify_prec * clarify_rec / (clarify_prec + clarify_rec)
        if (clarify_prec + clarify_rec) > 0
        else 0.0
    )

    by_split = {
        sp: _group_accuracy_block(vals, n_resamples=n_resamples, seed=seed)
        for sp, vals in sorted(split_outcomes.items())
    }

    ood_gap: dict[str, Any] | None = None
    if "dev" in split_outcomes and "test" in split_outcomes:
        diff_ci = bootstrap_diff_ci(
            split_outcomes["dev"],
            split_outcomes["test"],
            n_resamples=n_resamples,
            seed=seed,
        )
        ood_gap = {
            "delta_ood": diff_ci["estimate"],
            "delta_ood_pt": round(100.0 * diff_ci["estimate"], 2) if diff_ci["estimate"] is not None else None,
            "ci_95_pt": (
                [round(100.0 * diff_ci["ci_low"], 2), round(100.0 * diff_ci["ci_high"], 2)]
                if diff_ci["ci_low"] is not None
                else None
            ),
            "dev_acc_pct": by_split["dev"]["accuracy_pct"],
            "test_acc_pct": by_split["test"]["accuracy_pct"],
        }

    # Error severity on incorrect SQL predictions
    if incorrect_sql_rel_errors:
        err_arr = np.asarray(incorrect_sql_rel_errors, dtype=np.float64)
        median_err = round(float(np.median(err_arr)), 2)
        p90_err = round(float(np.percentile(err_arr, 90)), 2)
        max_err = round(float(np.max(err_arr)), 2)
    else:
        median_err = p90_err = max_err = None

    error_severity = {
        "incorrect_sql_total": incorrect_sql_total,
        "incorrect_sql_numeric": len(incorrect_sql_rel_errors),
        "incorrect_sql_non_numeric": incorrect_sql_non_numeric,
        "median_rel_error_pct": median_err,
        "p90_rel_error_pct": p90_err,
        "max_rel_error_pct": max_err,
    }

    by_category = {
        cat: _group_accuracy_block(vals, n_resamples=n_resamples, seed=seed)
        for cat, vals in sorted(cat_outcomes.items())
    }

    by_axiom = {
        ax: _group_accuracy_block(
            axiom_outcomes[ax],
            n_resamples=n_resamples,
            seed=seed,
            extra={
                "label": meta["label"],
                "short_label": meta["short_label"],
            },
        )
        for ax, meta in AXIOM_METADATA.items()
    }

    by_ood_class = {
        cls_name: _group_accuracy_block(
            ood_outcomes[cls_name],
            n_resamples=n_resamples,
            seed=seed,
            extra={
                "median_rel_error_pct": (
                    round(float(np.median(ood_errors[cls_name])), 2)
                    if ood_errors[cls_name]
                    else None
                ),
            },
        )
        for cls_name in TEST_OOD_CLASSES
    }

    efficiency = {
        "mean_search_calls": round(float(np.mean(search_calls_list)), 3) if search_calls_list else None,
        "mean_dwh_calls": round(float(np.mean(dwh_calls_list)), 3) if dwh_calls_list else None,
        "mean_tool_calls": round(float(np.mean(tool_calls_list)), 3) if tool_calls_list else None,
        "mean_total_tokens": round(float(np.mean(total_tokens_list)), 2) if total_tokens_list else None,
        "mean_prompt_tokens": round(float(np.mean(prompt_tokens_list)), 2) if prompt_tokens_list else None,
        "mean_completion_tokens": round(float(np.mean(completion_tokens_list)), 2) if completion_tokens_list else None,
        "mean_latency_sec": round(float(np.mean(latencies_list)), 6) if latencies_list else None,
        "p90_latency_sec": round(float(np.percentile(latencies_list, 90)), 6) if latencies_list else None,
    }

    return {
        "n_tasks": n,
        "bootstrap_config": {
            "n_resamples": int(n_resamples),
            "seed": int(seed),
            "confidence_level": 0.95,
        },
        "tolerance": {
            "rel_tol": float(rel_tol),
            "strict_rel_tol": float(strict_rel_tol),
            "abs_tol": float(abs_tol),
        },
        "overall": overall_block,
        "ex_sql": ex_sql_block,
        "ex_sql_strict_1e4": ex_sql_strict_block,
        "sql_exec_rate_pct": round(100.0 * float(np.mean(sql_exec_flags)), 2) if sql_exec_flags else 0.0,
        "clarify": {
            "total": clarify_total,
            "tp": clarify_tp,
            "fp": clarify_fp,
            "fn": clarify_fn,
            "precision": round(clarify_prec, 6),
            "recall": round(clarify_rec, 6),
            "f1": round(clarify_f1, 6),
        },
        "by_split": by_split,
        "ood_generalization_gap": ood_gap,
        "error_severity": error_severity,
        "by_category": by_category,
        "by_axiom": by_axiom,
        "by_ood_class": by_ood_class,
        "efficiency": efficiency,
    }


def reconstruct_per_task_from_legacy_eval(eval_entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Reconstruct canonical per-task records from bundled sample-30 evaluation JSON files."""
    if "per_task" in eval_entry and isinstance(eval_entry["per_task"], list):
        return [dict(r) for r in eval_entry["per_task"]]

    if eval_entry.get("total") != len(SAMPLE30_TASKS):
        raise ValueError(
            f"Legacy sample-30 adapter expects total={len(SAMPLE30_TASKS)}, got {eval_entry.get('total')!r}."
        )

    valid_ids = {t[0] for t in SAMPLE30_TASKS}
    failures_by_id: dict[str, Mapping[str, Any]] = {}
    for f in eval_entry.get("failures", []):
        fid = str(f.get("sample_id") or f.get("task_id") or f.get("question_id"))
        if fid not in valid_ids:
            raise ValueError(f"Unrecognized sample-30 failure ID: {fid!r}")
        failures_by_id[fid] = f

    records: list[dict[str, Any]] = []
    for tid, split, cat, ttype in SAMPLE30_TASKS:
        fail = failures_by_id.get(tid)
        if fail is None:
            records.append(
                {
                    "task_id": tid,
                    "split": split,
                    "category": cat,
                    "task_type": ttype,
                    "action": "clarify" if ttype == "clarify" else "sql",
                    "correct": True,
                    "reason": "ok_clarified" if ttype == "clarify" else "ok",
                    "gold_value": None,
                    "predicted_value": None,
                    "relative_error_pct": None,
                    "ood_class": TEST_CATEGORY_TO_OOD_CLASS.get(cat) if split == "test" else None,
                }
            )
            continue

        reason = str(fail.get("reason") or "mismatch")
        action = "clarify" if "got_clarify" in reason else "sql"
        if ttype == "clarify" and "got_answer" in reason:
            action = "sql"

        pred_val = gold_val = rel_err = None
        if fail.get("err_pct") is not None:
            rel_err = float(fail["err_pct"])
        else:
            m = _MISMATCH_RE.search(reason)
            if m:
                pred_val = float(m.group(1))
                gold_val = float(m.group(2))
                rel_err = float(m.group(3))
            else:
                m2 = _REDACTED_ERR_RE.search(reason)
                if m2:
                    rel_err = float(m2.group(1))

        records.append(
            {
                "task_id": tid,
                "split": split,
                "category": cat,
                "task_type": ttype,
                "action": action,
                "correct": False,
                "reason": reason,
                "gold_value": gold_val,
                "predicted_value": pred_val,
                "relative_error_pct": rel_err,
                "ood_class": TEST_CATEGORY_TO_OOD_CLASS.get(cat) if split == "test" else None,
            }
        )
    return records


def compare_systems(
    system_per_task: Mapping[str, Sequence[Mapping[str, Any]]],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Evaluate multiple systems and run pairwise McNemar tests on paired task IDs."""
    systems_metrics: dict[str, dict[str, Any]] = {}
    outcomes_by_sys: dict[str, dict[str, int]] = {}

    for sys_name, rows in system_per_task.items():
        systems_metrics[sys_name] = compute_metrics(rows, n_resamples=n_resamples, seed=seed)
        outcomes_by_sys[sys_name] = {
            str(r.get("task_id") or r.get("question_id")): (1 if bool(r.get("correct")) else 0)
            for r in rows
        }

    names = list(system_per_task.keys())
    pairwise_mcnemar: list[dict[str, Any]] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            sa, sb = names[i], names[j]
            common_ids = sorted(set(outcomes_by_sys[sa]) & set(outcomes_by_sys[sb]))
            if not common_ids:
                continue
            oa = [outcomes_by_sys[sa][tid] for tid in common_ids]
            ob = [outcomes_by_sys[sb][tid] for tid in common_ids]
            res = mcnemar_test(oa, ob)
            pairwise_mcnemar.append(
                {
                    "system_a": sa,
                    "system_b": sb,
                    "acc_a_pct": systems_metrics[sa]["overall"]["accuracy_pct"],
                    "acc_b_pct": systems_metrics[sb]["overall"]["accuracy_pct"],
                    **res,
                }
            )

    return {
        "systems": systems_metrics,
        "pairwise_mcnemar": pairwise_mcnemar,
    }


def _fmt_pct_ci(block: Mapping[str, Any] | None, latex: bool = False) -> str:
    if not block or block.get("total", 0) == 0:
        return "--" if latex else "-"
    pct = f"{block['accuracy_pct']:.1f}"
    ci = block.get("ci_95")
    if ci is None:
        return f"{pct}\\%" if latex else f"{pct}%"
    if latex:
        return f"{pct}\\% [{ci[0]:.1f}, {ci[1]:.1f}]"
    return f"{pct}% [{ci[0]:.1f}, {ci[1]:.1f}]"


def _fmt_num(val: float | None, suffix: str = "", digits: int = 1, latex: bool = False) -> str:
    if val is None:
        return "--" if latex else "-"
    s = f"{val:.{digits}f}{suffix}"
    return s.replace("%", "\\%") if latex else s


def _latex_escape(text: str) -> str:
    return (
        text.replace("\\", "\\textbackslash{}")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("$", "\\$")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("&", "\\&")
        .replace("#", "\\#")
        .replace("^", "\\textasciicircum{}")
        .replace("~", "\\textasciitilde{}")
    )


def render_markdown_report(
    comparison: Mapping[str, Any],
    title: str = "Enterprise2SQL-Bench Quantitative Evaluation Report",
) -> str:
    """Render single-system or multi-system metrics & statistical tests as Markdown tables."""
    systems: Mapping[str, Mapping[str, Any]] = (
        comparison["systems"] if "systems" in comparison else {"system": comparison}
    )
    pairwise = comparison.get("pairwise_mcnemar") or []

    lines: list[str] = [f"# {title}", ""]
    sec = 1

    # 1. Core Accuracy + OOD Gap + Error Severity
    lines.append(f"## {sec}. Core Accuracy, OOD Generalization Gap & Error Severity")
    sec += 1
    lines.append("")
    lines.append(
        "| System | Overall Acc (95% CI) | Dev Acc | Test Acc | $\\Delta_{\\text{OOD}}$ (pt) | EX_sql | Clarify F1 | Med Err % | P90 Err % |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name, m in systems.items():
        ov = _fmt_pct_ci(m.get("overall"))
        by_sp = m.get("by_split") or {}
        dev_s = _fmt_pct_ci(by_sp.get("dev"))
        test_s = _fmt_pct_ci(by_sp.get("test"))
        gap = m.get("ood_generalization_gap")
        if gap and gap.get("delta_ood_pt") is not None:
            ci_g = gap.get("ci_95_pt")
            gap_s = (
                f"{gap['delta_ood_pt']:+.1f} [{ci_g[0]:+.1f}, {ci_g[1]:+.1f}]"
                if ci_g
                else f"{gap['delta_ood_pt']:+.1f}"
            )
        else:
            gap_s = "-"
        ex_sql = _fmt_num((m.get("ex_sql") or {}).get("accuracy_pct"), "%")
        cf1 = _fmt_num((m.get("clarify") or {}).get("f1"), "", digits=3)
        sev = m.get("error_severity") or {}
        med_e = _fmt_num(sev.get("median_rel_error_pct"), "%")
        p90_e = _fmt_num(sev.get("p90_rel_error_pct"), "%")
        lines.append(
            f"| `{name}` | {ov} | {dev_s} | {test_s} | {gap_s} | {ex_sql} | {cf1} | {med_e} | {p90_e} |"
        )

    # 2. Axiom 1-4 Stratified Diagnostics
    lines.extend(["", f"## {sec}. Stratified Diagnostics by Axiom (1-4)", ""])
    sec += 1
    lines.append("| System | Ax.1 (Schema) | Ax.2 (Lexical) | Ax.3 (Authority) | Ax.4 (Clarify) |")
    lines.append("|---|---:|---:|---:|---:|")
    for name, m in systems.items():
        ax = m.get("by_axiom") or {}
        cells = [_fmt_pct_ci(ax.get(k)) for k in AXIOM_METADATA]
        lines.append(f"| `{name}` | " + " | ".join(cells) + " |")

    # 3. Novel Test OOD Chaos 3 Classes (only if any system has Test OOD tasks)
    has_ood = any(
        any((m.get("by_ood_class") or {}).get(c, {}).get("total", 0) > 0 for c in TEST_OOD_CLASSES)
        for m in systems.values()
    )
    if has_ood:
        lines.extend(["", f"## {sec}. Private Test Novel OOD Chaos Classes", ""])
        sec += 1
        lines.append(
            "| System | M&A Divestiture (ASC 205-20) | Retroactive FX Hedge | DevRel Hackathon Cohort |"
        )
        lines.append("|---|---:|---:|---:|")
        for name, m in systems.items():
            oc = m.get("by_ood_class") or {}
            cells = [_fmt_pct_ci(oc.get(c)) for c in TEST_OOD_CLASSES]
            lines.append(f"| `{name}` | " + " | ".join(cells) + " |")

    # 4. Efficiency Metrics (if populated)
    has_eff = any(
        any(v is not None for v in (m.get("efficiency") or {}).values()) for m in systems.values()
    )
    if has_eff:
        lines.extend(["", f"## {sec}. Agent Efficiency", ""])
        sec += 1
        lines.append("| System | Mean Search Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |")
        lines.append("|---|---:|---:|---:|---:|")
        for name, m in systems.items():
            eff = m.get("efficiency") or {}
            lines.append(
                f"| `{name}` | {_fmt_num(eff.get('mean_search_calls'), '', 2)} | "
                f"{_fmt_num(eff.get('mean_tool_calls'), '', 2)} | "
                f"{_fmt_num(eff.get('mean_total_tokens'), '', 1)} | "
                f"{_fmt_num(eff.get('mean_latency_sec'), '', 4)} |"
            )

    # 5. Pairwise McNemar Tests
    if pairwise:
        lines.extend(["", f"## {sec}. Statistical Significance (Exact McNemar's Test)", ""])
        lines.append("| System A | System B | $n_{10}$ (A only) | $n_{01}$ (B only) | Exact $p$-value | $\\chi^2_{\\text{cc}}$ | Significant ($p < 0.05$) |")
        lines.append("|---|---|---:|---:|---:|---:|:---:|")
        for row in pairwise:
            sig = "Yes" if row["significant_005"] else "No"
            lines.append(
                f"| `{row['system_a']}` | `{row['system_b']}` | {row['n_10']} | {row['n_01']} | "
                f"{row['p_exact']:.4g} | {row['chi2_cc']:.3f} | {sig} |"
            )

    return "\n".join(lines) + "\n"


def render_latex_booktabs(
    comparison: Mapping[str, Any],
    caption: str = "Enterprise2SQL-Bench Quantitative Evaluation (95\\% Bootstrap CI, $B=10{,}000$, seed=42).",
    label: str = "tab:e2s_results",
) -> str:
    """Render single-system or multi-system metrics as publication-ready LaTeX `booktabs` tables."""
    systems: Mapping[str, Mapping[str, Any]] = (
        comparison["systems"] if "systems" in comparison else {"system": comparison}
    )
    pairwise = comparison.get("pairwise_mcnemar") or []

    blocks: list[str] = []

    # Table 1: Main Results
    t1 = [
        "% Requires \\usepackage{booktabs}",
        "\\begin{table}[t]",
        "\\centering",
        "\\small",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        "\\begin{tabular}{lrrrrrrr}",
        "\\toprule",
        "System & Overall (95\\% CI) & Dev & Test & $\\Delta_{\\text{OOD}}$ & $\\text{EX}_{\\text{sql}}$ & Clarify F1 & Med/P90 Err \\\\",
        "\\midrule",
    ]
    for name, m in systems.items():
        ov = _fmt_pct_ci(m.get("overall"), latex=True)
        by_sp = m.get("by_split") or {}
        dev_s = _fmt_num((by_sp.get("dev") or {}).get("accuracy_pct"), "%", latex=True)
        test_s = _fmt_num((by_sp.get("test") or {}).get("accuracy_pct"), "%", latex=True)
        gap = m.get("ood_generalization_gap")
        gap_s = f"{gap['delta_ood_pt']:+.1f}" if (gap and gap.get("delta_ood_pt") is not None) else "--"
        ex_sql = _fmt_num((m.get("ex_sql") or {}).get("accuracy_pct"), "%", latex=True)
        cf1 = _fmt_num((m.get("clarify") or {}).get("f1"), "", digits=3, latex=True)
        sev = m.get("error_severity") or {}
        if sev.get("median_rel_error_pct") is not None:
            err_s = f"{sev['median_rel_error_pct']:.1f}\\% / {sev['p90_rel_error_pct']:.1f}\\%"
        else:
            err_s = "--"
        t1.append(
            f"{_latex_escape(name)} & {ov} & {dev_s} & {test_s} & {gap_s} & {ex_sql} & {cf1} & {err_s} \\\\"
        )
    t1.extend(["\\bottomrule", "\\end{tabular}", "\\end{table}"])
    blocks.append("\n".join(t1))

    # Table 2: Axiom 1-4 + Test OOD 3 Classes
    t2 = [
        "\\begin{table}[t]",
        "\\centering",
        "\\small",
        "\\caption{Stratified Accuracy by Organizational Context Chaos Axiom (1--4) and Novel Test OOD Classes.}",
        f"\\label{{{label}_stratified}}",
        "\\begin{tabular}{lrrrrrrr}",
        "\\toprule",
        "System & Ax.1 & Ax.2 & Ax.3 & Ax.4 & M\\&A Divest. & FX Hedge & DevRel Hack. \\\\",
        "\\midrule",
    ]
    for name, m in systems.items():
        ax = m.get("by_axiom") or {}
        oc = m.get("by_ood_class") or {}
        ax_cells = [_fmt_num((ax.get(k) or {}).get("accuracy_pct") if (ax.get(k) or {}).get("total", 0) else None, "%", latex=True) for k in AXIOM_METADATA]
        oc_cells = [_fmt_num((oc.get(c) or {}).get("accuracy_pct") if (oc.get(c) or {}).get("total", 0) else None, "%", latex=True) for c in TEST_OOD_CLASSES]
        t2.append(f"{_latex_escape(name)} & " + " & ".join(ax_cells + oc_cells) + " \\\\")
    t2.extend(["\\bottomrule", "\\end{tabular}", "\\end{table}"])
    blocks.append("\n".join(t2))

    # Table 3: Pairwise McNemar Tests (if present)
    if pairwise:
        t3 = [
            "\\begin{table}[t]",
            "\\centering",
            "\\small",
            "\\caption{Pairwise Exact McNemar's Tests Across Evaluated Architectures.}",
            f"\\label{{{label}_mcnemar}}",
            "\\begin{tabular}{llrrrr}",
            "\\toprule",
            "System A & System B & $n_{10}$ & $n_{01}$ & Exact $p$ & $\\chi^2_{\\text{cc}}$ \\\\",
            "\\midrule",
        ]
        for row in pairwise:
            star = "$^{*}$" if row["significant_005"] else ""
            t3.append(
                f"{_latex_escape(row['system_a'])} & {_latex_escape(row['system_b'])} & "
                f"{row['n_10']} & {row['n_01']} & {row['p_exact']:.4g}{star} & {row['chi2_cc']:.3f} \\\\"
            )
        t3.extend(["\\bottomrule", "\\end{tabular}", "\\end{table}"])
        blocks.append("\n".join(t3))

    return "\n\n".join(blocks) + "\n"

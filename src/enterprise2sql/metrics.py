r"""Quantitative Evaluation Metrics & Statistical Rigor Suite for Enterprise2SQL-Bench v4.0.

Implements publication-grade accuracy, error severity, stratification, efficiency,
and cluster-aware statistical testing:
  1. Primary Accuracy:
     - `EX_sql` (standard tolerance `rel_tol=5e-3`, `abs_tol=1e-2`) & strict `EX_sql` (`<= 1e-4`)
     - `Clarify_F1`, `Clarify_Precision`, `Clarify_Recall`
     - `Overall_Acc` & OOD Generalization Gap (`Delta_OOD = Acc_Dev - Acc_OOD`)
  2. Error Severity:
     - Median Relative Error % and P90 Relative Error % on incorrect numeric SQL predictions
       (explicitly reporting non-numeric / execution-error exclusions alongside numeric counts)
  3. Stratification:
     - By Axiom (`axiom_1`, `axiom_2`, `axiom_3`, `axiom_4`, `resolved_conflict`) directly from
       per-task annotations (never blindly imputing labels across incompatible versions!)
     - By Policy Cluster (`policy_cluster_id`: 12 Dev clusters & 12 disjoint OOD Test clusters)
  4. Efficiency:
     - Mean search calls, DWH SQL calls, total tool calls, token usage, and latency (s)
  5. Statistical Rigor:
     - Wilson Score 95% CI (non-degenerate at 0% and 100% boundaries!)
     - Clopper-Pearson Exact Binomial 95% CI
     - Non-parametric Task-Level Bootstrap 95% CI (`B=10,000`, `seed=42`)
     - Policy-Cluster Block Bootstrap 95% CI (`B=10,000`, `seed=42`, accounting for intra-cluster correlation!)
     - Exact Binomial McNemar test + Continuity-Corrected Chi-Square + Holm-Bonferroni correction
     - Policy-Cluster-Level Exact Paired Sign Test across independent policy clusters
  6. Publication Renderers:
     - Clean Markdown tables and `booktabs` LaTeX tables with human-readable display names,
       `$B=10{,}000$` typography, and `\resizebox{\linewidth}{!}` overflow protection.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

STANDARD_REL_TOL: float = 0.005  # 0.5%
STRICT_REL_TOL: float = 1e-4     # 0.01% (1e-4)
DEFAULT_ABS_TOL: float = 0.01
DEFAULT_BOOTSTRAP_RESAMPLES: int = 10_000
DEFAULT_BOOTSTRAP_SEED: int = 42

AXIOM_METADATA: dict[str, dict[str, str]] = {
    "axiom_1": {
        "short": "Ax.1",
        "name": "Axiom 1: Schema Non-Identifiability",
    },
    "axiom_2": {
        "short": "Ax.2",
        "name": "Axiom 2: Lexical Disjointness (Unknown-Unknowns)",
    },
    "axiom_3": {
        "short": "Ax.3",
        "name": "Axiom 3: Temporal-Authority Non-Monotonicity",
    },
    "axiom_4": {
        "short": "Ax.4",
        "name": "Axiom 4: Organizational Undecidability",
    },
    "resolved_conflict": {
        "short": "Res.Conf.",
        "name": "Resolved Executive Conflict (Precision Control)",
    },
}

# Human-readable system labels for publication Markdown & LaTeX tables
SYSTEM_DISPLAY_NAMES: dict[str, str] = {
    "pure_nl2sql": "Pure Schema NL2SQL (Rule Stub)",
    "flat_bm25_rag": "Flat BM25 RAG (Rule Stub)",
    "llm_pure_nl2sql": "Pure Schema NL2SQL",
    "llm_bm25_rag": "Naive BM25 RAG + SQL",
    "llm_hybrid_rag": "Multi-Query Hybrid RAG + SQL",
    "llm_react_agent": "ReAct Multi-Hop Tool Agent",
    "llm_static_dev_graph": "Static Dev Context Graph",
    "llm_adaptive_graph": "Adaptive Context Graph + Discovery",
    "flashlite_pure_nl2sql": "Pure Schema NL2SQL (Flash-Lite)",
    "flashlite_bm25_rag": "Naive BM25 RAG (Flash-Lite)",
    "flashlite_hybrid_rag": "Multi-Query Hybrid RAG (Flash-Lite)",
    "flashlite_static_dev_graph": "Static Dev Context Graph (Flash-Lite)",
    "flashlite_react_agent": "ReAct Multi-Hop Agent (Flash-Lite)",
    "flashlite_adaptive_graph": "Adaptive Context Graph (Flash-Lite)",
    "flash_pure_nl2sql": "Pure Schema NL2SQL (Flash)",
    "flash_bm25_rag": "Naive BM25 RAG (Flash)",
    "flash_hybrid_rag": "Multi-Query Hybrid RAG (Flash)",
    "flash_static_dev_graph": "Static Dev Context Graph (Flash)",
    "flash_react_agent": "ReAct Multi-Hop Agent (Flash)",
    "flash_adaptive_graph": "Adaptive Context Graph (Flash)",
    "pro_pure_nl2sql": "Pure Schema NL2SQL (Pro)",
    "pro_bm25_rag": "Naive BM25 RAG (Pro)",
    "pro_hybrid_rag": "Multi-Query Hybrid RAG (Pro)",
    "pro_static_dev_graph": "Static Dev Context Graph (Pro)",
    "pro_react_agent": "ReAct Multi-Hop Agent (Pro)",
    "pro_adaptive_graph": "Adaptive Context Graph (Pro)",
    "gemini_pure_nl2sql": "Gemini: Pure Schema NL2SQL",
    "gemini_bm25_rag": "Gemini: Naive BM25 RAG + SQL",
    "gemini_hybrid_rag": "Gemini: Hybrid RAG + SQL",
    "gemini_react_agent": "Gemini: ReAct Multi-Hop Agent",
    "gemini_static_dev_graph": "Gemini: Static Dev Graph",
    "gemini_adaptive_graph": "Gemini: Adaptive Graph + Discovery",
}


def format_system_name(key: str) -> str:
    """Convert raw system keys into publication-ready human-readable names."""
    if key in SYSTEM_DISPLAY_NAMES:
        return SYSTEM_DISPLAY_NAMES[key]
    cleaned = key.replace("_", " ").strip()
    return cleaned.title() if cleaned.islower() else cleaned


def numeric_match(
    pred_val: Any,
    gold_val: Any,
    rel_tol: float = STANDARD_REL_TOL,
    abs_tol: float = DEFAULT_ABS_TOL,
) -> bool:
    """Compare two numeric scalar values safely (rejecting booleans, None, and NaN/Inf)."""
    if pred_val is None or gold_val is None:
        return False
    if isinstance(pred_val, bool) or isinstance(gold_val, bool):
        return False
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(p) and math.isfinite(g)):
        return False
    if abs(g) < 1e-9:
        return abs(p - g) <= abs_tol
    return abs(p - g) <= max(abs_tol, abs(g) * rel_tol)


def relative_error_pct(pred_val: Any, gold_val: Any) -> float | None:
    """Compute unsigned relative error in percent: |pred - gold| / max(|gold|, 1e-9) * 100."""
    if pred_val is None or gold_val is None:
        return None
    if isinstance(pred_val, bool) or isinstance(gold_val, bool):
        return None
    try:
        p = float(pred_val)
        g = float(gold_val)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(p) and math.isfinite(g)):
        return None
    denom = max(abs(g), 1e-9)
    return abs(p - g) / denom * 100.0


def wilson_ci(
    successes: int,
    n: int,
    z: float = 1.959963984540054,
    scale: float = 100.0,
) -> dict[str, float | int]:
    """Wilson score 95% confidence interval for a binomial proportion (non-degenerate at 0% / 100%)."""
    if n <= 0:
        return {"estimate": 0.0, "ci_low": 0.0, "ci_high": 0.0, "n": 0, "k": 0}
    p = float(successes) / float(n)
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) / n) + (z2 / (4.0 * n * n)))
    lo = max(0.0, center - margin) * scale
    hi = min(1.0, center + margin) * scale
    return {
        "estimate": round(p * scale, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "n": int(n),
        "k": int(successes),
    }


def _binom_cdf_upper_tail(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) >= k) computed in log-space for numerical stability."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    total = 0.0
    for i in range(k, n + 1):
        log_c = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
        total += math.exp(log_c + i * log_p + (n - i) * log_q)
    return min(1.0, total)


def _binom_cdf_lower_tail(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) <= k) computed in log-space."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    total = 0.0
    for i in range(0, k + 1):
        log_c = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
        total += math.exp(log_c + i * log_p + (n - i) * log_q)
    return min(1.0, total)


def clopper_pearson_ci(
    successes: int,
    n: int,
    alpha: float = 0.05,
    scale: float = 100.0,
) -> dict[str, float | int]:
    """Exact Clopper-Pearson binomial confidence interval via bisection (no scipy required)."""
    if n <= 0:
        return {"estimate": 0.0, "ci_low": 0.0, "ci_high": 0.0, "n": 0, "k": 0}
    k = int(successes)
    half_alpha = alpha / 2.0

    if k <= 0:
        lo = 0.0
    else:
        a, b = 0.0, 1.0
        for _ in range(60):
            mid = 0.5 * (a + b)
            if _binom_cdf_upper_tail(k, n, mid) < half_alpha:
                a = mid
            else:
                b = mid
        lo = 0.5 * (a + b)

    if k >= n:
        hi = 1.0
    else:
        a, b = 0.0, 1.0
        for _ in range(60):
            mid = 0.5 * (a + b)
            if _binom_cdf_lower_tail(k, n, mid) < half_alpha:
                b = mid
            else:
                a = mid
        hi = 0.5 * (a + b)

    return {
        "estimate": round((k / n) * scale, 4),
        "ci_low": round(lo * scale, 4),
        "ci_high": round(hi * scale, 4),
        "n": int(n),
        "k": k,
    }


def bootstrap_ci(
    values: Sequence[float | int | bool],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    alpha: float = 0.05,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    scale: float = 100.0,
) -> dict[str, float | int]:
    """Non-parametric percentile bootstrap CI for the sample mean (`n_resamples=10000`, `seed=42`)."""
    arr = np.asarray([float(v) for v in values], dtype=np.float64)
    n = int(arr.size)
    if n == 0:
        return {
            "estimate": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n": 0,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    point = float(arr.mean()) * scale
    if n == 1:
        return {
            "estimate": round(point, 4),
            "ci_low": round(point, 4),
            "ci_high": round(point, 4),
            "n": 1,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    rng = np.random.default_rng(int(seed))
    chunk = 2000
    means = np.empty(int(n_resamples), dtype=np.float64)
    done = 0
    while done < n_resamples:
        b = min(chunk, n_resamples - done)
        idx = rng.integers(0, n, size=(b, n))
        means[done : done + b] = arr[idx].mean(axis=1)
        done += b

    lo = float(np.quantile(means, alpha / 2.0)) * scale
    hi = float(np.quantile(means, 1.0 - alpha / 2.0)) * scale
    return {
        "estimate": round(point, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "n": n,
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


def cluster_bootstrap_ci(
    cluster_to_outcomes: Mapping[str, Sequence[int | bool]],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    alpha: float = 0.05,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    scale: float = 100.0,
) -> dict[str, float | int]:
    """Policy-cluster block bootstrap 95% CI resampling independent policy clusters with replacement.

    Properly captures intra-cluster correlation when multiple tasks share an underlying business policy.
    """
    clusters = [
        (cid, np.asarray([float(x) for x in vals], dtype=np.float64))
        for cid, vals in sorted(cluster_to_outcomes.items())
        if len(vals) > 0
    ]
    k_clusters = len(clusters)
    if k_clusters == 0:
        return {
            "estimate": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n_clusters": 0,
            "n_tasks": 0,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    sums = np.array([c[1].sum() for c in clusters], dtype=np.float64)
    counts = np.array([c[1].size for c in clusters], dtype=np.float64)
    point = float(sums.sum() / counts.sum()) * scale

    if k_clusters == 1:
        return {
            "estimate": round(point, 4),
            "ci_low": round(point, 4),
            "ci_high": round(point, 4),
            "n_clusters": 1,
            "n_tasks": int(counts.sum()),
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    rng = np.random.default_rng(int(seed))
    chunk = 2000
    boots = np.empty(int(n_resamples), dtype=np.float64)
    done = 0
    while done < n_resamples:
        b = min(chunk, n_resamples - done)
        idx = rng.integers(0, k_clusters, size=(b, k_clusters))
        boots[done : done + b] = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
        done += b

    lo = float(np.quantile(boots, alpha / 2.0)) * scale
    hi = float(np.quantile(boots, 1.0 - alpha / 2.0)) * scale
    return {
        "estimate": round(point, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "n_clusters": k_clusters,
        "n_tasks": int(counts.sum()),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


def bootstrap_diff_ci(
    values_a: Sequence[float | int | bool],
    values_b: Sequence[float | int | bool],
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    alpha: float = 0.05,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    scale: float = 100.0,
) -> dict[str, float | int]:
    """Bootstrap CI for independent difference `mean(values_a) - mean(values_b)` (e.g., Delta_OOD)."""
    a = np.asarray([float(v) for v in values_a], dtype=np.float64)
    b = np.asarray([float(v) for v in values_b], dtype=np.float64)
    if a.size == 0 or b.size == 0:
        return {
            "estimate": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n_a": int(a.size),
            "n_b": int(b.size),
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    point = (float(a.mean()) - float(b.mean())) * scale
    rng = np.random.default_rng(int(seed))
    chunk = 2000
    diffs = np.empty(int(n_resamples), dtype=np.float64)
    done = 0
    while done < n_resamples:
        bsz = min(chunk, n_resamples - done)
        ia = rng.integers(0, a.size, size=(bsz, a.size))
        ib = rng.integers(0, b.size, size=(bsz, b.size))
        diffs[done : done + bsz] = a[ia].mean(axis=1) - b[ib].mean(axis=1)
        done += bsz

    lo = float(np.quantile(diffs, alpha / 2.0)) * scale
    hi = float(np.quantile(diffs, 1.0 - alpha / 2.0)) * scale
    return {
        "estimate": round(point, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "n_a": int(a.size),
        "n_b": int(b.size),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


def cluster_bootstrap_diff_ci(
    clusters_a: Mapping[str, Sequence[bool | int]],
    clusters_b: Mapping[str, Sequence[bool | int]],
    *,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    alpha: float = 0.05,
    scale: float = 100.0,
) -> dict[str, Any]:
    """Two-sample policy-cluster block bootstrap 95% CI for accuracy difference (A - B)."""
    keys_a = sorted(k for k, v in clusters_a.items() if len(v) > 0)
    keys_b = sorted(k for k, v in clusters_b.items() if len(v) > 0)
    if not keys_a or not keys_b:
        return {
            "estimate": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n_clusters_a": len(keys_a),
            "n_clusters_b": len(keys_b),
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    sums_a = np.asarray([float(sum(1 if bool(x) else 0 for x in clusters_a[k])) for k in keys_a], dtype=np.float64)
    cnts_a = np.asarray([float(len(clusters_a[k])) for k in keys_a], dtype=np.float64)
    sums_b = np.asarray([float(sum(1 if bool(x) else 0 for x in clusters_b[k])) for k in keys_b], dtype=np.float64)
    cnts_b = np.asarray([float(len(clusters_b[k])) for k in keys_b], dtype=np.float64)

    point = (float(sums_a.sum() / cnts_a.sum()) - float(sums_b.sum() / cnts_b.sum())) * scale
    rng = np.random.default_rng(int(seed))
    chunk = 2000
    diffs = np.empty(int(n_resamples), dtype=np.float64)
    done = 0
    while done < n_resamples:
        bsz = min(chunk, n_resamples - done)
        ia = rng.integers(0, len(keys_a), size=(bsz, len(keys_a)))
        ib = rng.integers(0, len(keys_b), size=(bsz, len(keys_b)))
        ma = sums_a[ia].sum(axis=1) / cnts_a[ia].sum(axis=1)
        mb = sums_b[ib].sum(axis=1) / cnts_b[ib].sum(axis=1)
        diffs[done : done + bsz] = ma - mb
        done += bsz

    lo = float(np.quantile(diffs, alpha / 2.0)) * scale
    hi = float(np.quantile(diffs, 1.0 - alpha / 2.0)) * scale
    return {
        "estimate": round(point, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "n_clusters_a": len(keys_a),
        "n_clusters_b": len(keys_b),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


def _exact_two_sided_sign_p(k: int, n: int) -> float:
    """Exact two-sided binomial sign-test p-value for `k` successes out of `n` under p=0.5."""
    if n <= 0:
        return 1.0
    m = min(k, n - k)
    tail = 0.0
    log2n = n * math.log(2.0)
    for i in range(0, m + 1):
        log_comb = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
        tail += math.exp(log_comb - log2n)
    return min(1.0, 2.0 * tail)


def mcnemar_test(
    outcomes_a: Sequence[bool | int],
    outcomes_b: Sequence[bool | int],
) -> dict[str, Any]:
    """Paired McNemar test between two binary correctness vectors on identical task ordering."""
    if len(outcomes_a) != len(outcomes_b):
        raise ValueError(
            f"McNemar test requires equal-length paired outcome lists ({len(outcomes_a)} vs {len(outcomes_b)})."
        )
    a = [1 if bool(x) else 0 for x in outcomes_a]
    b = [1 if bool(x) else 0 for x in outcomes_b]
    n = len(a)

    n11 = sum(1 for x, y in zip(a, b) if x == 1 and y == 1)
    n10 = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    n01 = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    n00 = sum(1 for x, y in zip(a, b) if x == 0 and y == 0)
    discordant = n10 + n01

    p_exact = _exact_two_sided_sign_p(n10, discordant)

    if discordant == 0:
        chi2_cc = 0.0
        p_chi2_cc = 1.0
    else:
        diff = max(0.0, abs(n10 - n01) - 1.0)
        chi2_cc = (diff * diff) / discordant
        p_chi2_cc = math.erfc(math.sqrt(chi2_cc / 2.0))

    acc_a = (sum(a) / n * 100.0) if n else 0.0
    acc_b = (sum(b) / n * 100.0) if n else 0.0
    return {
        "n_paired": n,
        "n11_both_correct": n11,
        "n10_a_only": n10,
        "n01_b_only": n01,
        "n00_both_wrong": n00,
        "discordant": discordant,
        "acc_a_pct": round(acc_a, 2),
        "acc_b_pct": round(acc_b, 2),
        "delta_b_minus_a_pp": round(acc_b - acc_a, 2),
        "p_value_exact": round(p_exact, 6),
        "chi2_cc": round(chi2_cc, 4),
        "p_value_chi2_cc": round(p_chi2_cc, 6),
        "significant_0_05": p_exact < 0.05,
    }


def _holm_bonferroni_raw(p_values: Sequence[float]) -> list[float]:
    """Step-down Holm-Bonferroni FWER adjustment returning full-precision floats."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, pval) in enumerate(indexed):
        val = min(1.0, float(pval) * (m - rank))
        running_max = max(running_max, val)
        adjusted[orig_idx] = running_max
    return adjusted


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Apply step-down Holm-Bonferroni family-wise error rate correction to a sequence of p-values."""
    return [round(v, 6) for v in _holm_bonferroni_raw(p_values)]


def cluster_paired_sign_test(
    records_a: Sequence[Mapping[str, Any]],
    records_b: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Policy-cluster-level paired exact sign test across independent policy clusters."""
    by_cl_a: dict[str, list[int]] = defaultdict(list)
    by_cl_b: dict[str, list[int]] = defaultdict(list)
    for r in records_a:
        cid = str(r.get("policy_cluster_id") or r.get("category") or "unknown")
        by_cl_a[cid].append(1 if r.get("correct") else 0)
    for r in records_b:
        cid = str(r.get("policy_cluster_id") or r.get("category") or "unknown")
        by_cl_b[cid].append(1 if r.get("correct") else 0)

    common = sorted(set(by_cl_a.keys()) & set(by_cl_b.keys()))
    a_better = 0
    b_better = 0
    ties = 0
    for cid in common:
        ma = sum(by_cl_a[cid]) / len(by_cl_a[cid])
        mb = sum(by_cl_b[cid]) / len(by_cl_b[cid])
        if abs(ma - mb) < 1e-9:
            ties += 1
        elif ma > mb:
            a_better += 1
        else:
            b_better += 1
    non_ties = a_better + b_better
    p_exact = _exact_two_sided_sign_p(a_better, non_ties)
    return {
        "n_clusters": len(common),
        "a_better_clusters": a_better,
        "b_better_clusters": b_better,
        "tied_clusters": ties,
        "p_value_cluster_sign": round(p_exact, 6),
    }


def _safe_mean(values: Sequence[float]) -> float | None:
    return round(float(np.mean(values)), 4) if values else None


def _safe_percentile(values: Sequence[float], q: float) -> float | None:
    return round(float(np.percentile(values, q)), 4) if values else None


def _proportion_summary(
    outcomes: Sequence[int],
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    n = len(outcomes)
    k = int(sum(outcomes))
    boot = bootstrap_ci(outcomes, n_resamples=n_resamples, seed=seed, scale=100.0)
    wilson = wilson_ci(k, n, scale=100.0)
    cp = clopper_pearson_ci(k, n, scale=100.0)
    return {
        "n": n,
        "correct": k,
        "accuracy_pct": round((k / n * 100.0) if n else 0.0, 2),
        "ci_95_wilson": [round(wilson["ci_low"], 2), round(wilson["ci_high"], 2)],
        "ci_95_clopper_pearson": [round(cp["ci_low"], 2), round(cp["ci_high"], 2)],
        "ci_95_bootstrap": [round(boot["ci_low"], 2), round(boot["ci_high"], 2)],
        # Canonical 95% CI uses Wilson score so boundary points (0% / 100%) never show degenerate [0,0]/[100,100]
        "ci_95": [round(wilson["ci_low"], 2), round(wilson["ci_high"], 2)],
    }


def compute_metrics(
    per_task: Sequence[Mapping[str, Any]],
    *,
    strict_rel_tol: float = STRICT_REL_TOL,
    abs_tol: float = DEFAULT_ABS_TOL,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Compute the full quantitative & cluster-aware evaluation metric suite from per-task records."""
    records = list(per_task)
    overall_outcomes: list[int] = []
    dev_outcomes: list[int] = []
    ood_outcomes: list[int] = []
    sql_outcomes: list[int] = []
    sql_strict_outcomes: list[int] = []
    sql_exec_flags: list[int] = []

    clarify_total = 0
    clarify_tp = 0
    clarify_fp = 0
    clarify_fn = 0

    incorrect_sql_rel_errors: list[float] = []
    incorrect_sql_total = 0
    incorrect_sql_non_numeric = 0

    axiom_outcomes: dict[str, list[int]] = {ax: [] for ax in AXIOM_METADATA}
    cluster_outcomes: dict[str, list[int]] = defaultdict(list)
    cluster_errors: dict[str, list[float]] = defaultdict(list)
    dev_cluster_outcomes: dict[str, list[int]] = defaultdict(list)
    ood_cluster_outcomes: dict[str, list[int]] = defaultdict(list)

    search_calls_list: list[float] = []
    dwh_calls_list: list[float] = []
    tool_calls_list: list[float] = []
    tokens_list: list[float] = []
    prompt_tokens_list: list[float] = []
    completion_tokens_list: list[float] = []
    latency_list: list[float] = []

    for r in records:
        correct = 1 if bool(r.get("correct")) else 0
        overall_outcomes.append(correct)

        split = str(r.get("split") or "dev").lower()
        cid = str(r.get("policy_cluster_id") or r.get("category") or "unknown")
        cluster_outcomes[cid].append(correct)
        if split in ("test", "test_ood", "test_ood_public"):
            ood_outcomes.append(correct)
            ood_cluster_outcomes[cid].append(correct)
        else:
            dev_outcomes.append(correct)
            dev_cluster_outcomes[cid].append(correct)

        for ax in (r.get("axioms") or []):
            if ax in axiom_outcomes:
                axiom_outcomes[ax].append(correct)

        task_type = str(r.get("task_type") or "sql")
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
                "runner_error",
                "non_numeric_answer",
                "non_finite_answer",
                "null_sql_result",
                "sql_requires_db_path",
                "false_clarify",
                "expected_answer_got_clarify",
            }
            sql_exec_flags.append(1 if (correct or ran_ok) else 0)

            if action != "clarify" and pred_val is not None and gold_val is not None:
                strict_ok = 1 if numeric_match(pred_val, gold_val, rel_tol=strict_rel_tol, abs_tol=abs_tol) else 0
            elif action != "clarify" and r.get("relative_error_pct") is not None:
                strict_ok = 1 if float(r["relative_error_pct"]) <= strict_rel_tol * 100.0 else 0
            else:
                # Non-numeric SQL failures, NULL outputs, missing predictions, and false_clarify
                # MUST count as 0 in the strict denominator so EX_strict <= EX_standard always holds.
                strict_ok = 0
            sql_strict_outcomes.append(strict_ok)

            if not correct:
                incorrect_sql_total += 1
                err_pct = r.get("relative_error_pct")
                if err_pct is None and pred_val is not None and gold_val is not None:
                    err_pct = relative_error_pct(pred_val, gold_val)
                if err_pct is not None and math.isfinite(float(err_pct)):
                    incorrect_sql_rel_errors.append(float(err_pct))
                    cluster_errors[cid].append(float(err_pct))
                else:
                    incorrect_sql_non_numeric += 1

        if r.get("search_calls") is not None:
            search_calls_list.append(float(r["search_calls"]))
        if r.get("dwh_calls") is not None:
            dwh_calls_list.append(float(r["dwh_calls"]))
        if r.get("tool_calls") is not None:
            tc = r["tool_calls"]
            if isinstance(tc, list):
                tool_calls_list.append(float(len(tc)))
                if r.get("search_calls") is None:
                    search_calls_list.append(float(sum(1 for e in tc if isinstance(e, Mapping) and e.get("tool") == "search_docs")))
                if r.get("dwh_calls") is None:
                    dwh_calls_list.append(float(sum(1 for e in tc if isinstance(e, Mapping) and e.get("tool") == "dwh_sql")))
            else:
                tool_calls_list.append(float(tc))

        tok_total = r.get("total_tokens")
        if tok_total is None and isinstance(r.get("token_usage"), Mapping):
            tu = r["token_usage"]
            tok_total = tu.get("total_tokens") or (
                (tu.get("prompt_tokens", 0) or 0) + (tu.get("completion_tokens", 0) or 0)
            )
            if tu.get("prompt_tokens") is not None:
                prompt_tokens_list.append(float(tu["prompt_tokens"]))
            if tu.get("completion_tokens") is not None:
                completion_tokens_list.append(float(tu["completion_tokens"]))
        if tok_total is not None:
            tokens_list.append(float(tok_total))
        if r.get("prompt_tokens") is not None:
            prompt_tokens_list.append(float(r["prompt_tokens"]))
        if r.get("completion_tokens") is not None:
            completion_tokens_list.append(float(r["completion_tokens"]))
        if r.get("latency_sec") is not None:
            latency_list.append(float(r["latency_sec"]))

    clarify_prec = (clarify_tp / (clarify_tp + clarify_fp)) if (clarify_tp + clarify_fp) > 0 else 0.0
    clarify_rec = (clarify_tp / (clarify_tp + clarify_fn)) if (clarify_tp + clarify_fn) > 0 else 0.0
    clarify_f1 = (
        2.0 * clarify_prec * clarify_rec / (clarify_prec + clarify_rec)
        if (clarify_prec + clarify_rec) > 0
        else 0.0
    )

    overall_summary = _proportion_summary(overall_outcomes, n_resamples=n_resamples, seed=seed)
    overall_cluster_boot = cluster_bootstrap_ci(cluster_outcomes, n_resamples=n_resamples, seed=seed)
    overall_summary["ci_95_cluster_bootstrap"] = [
        round(overall_cluster_boot["ci_low"], 2),
        round(overall_cluster_boot["ci_high"], 2),
    ]
    overall_summary["n_clusters"] = overall_cluster_boot["n_clusters"]

    ex_sql_summary = _proportion_summary(sql_outcomes, n_resamples=n_resamples, seed=seed + 1)
    ex_sql_strict_summary = (
        _proportion_summary(sql_strict_outcomes, n_resamples=n_resamples, seed=seed + 2)
        if sql_strict_outcomes
        else None
    )

    dev_summary = _proportion_summary(dev_outcomes, n_resamples=n_resamples, seed=seed + 3) if dev_outcomes else None
    if dev_summary is not None:
        dcb = cluster_bootstrap_ci(dev_cluster_outcomes, n_resamples=n_resamples, seed=seed + 30)
        dev_summary["ci_95_cluster_bootstrap"] = [round(dcb["ci_low"], 2), round(dcb["ci_high"], 2)]
        dev_summary["n_clusters"] = dcb["n_clusters"]

    ood_summary = _proportion_summary(ood_outcomes, n_resamples=n_resamples, seed=seed + 4) if ood_outcomes else None
    if ood_summary is not None:
        ocb = cluster_bootstrap_ci(ood_cluster_outcomes, n_resamples=n_resamples, seed=seed)
        ood_summary["ci_95_cluster_bootstrap"] = [round(ocb["ci_low"], 2), round(ocb["ci_high"], 2)]
        ood_summary["n_clusters"] = ocb["n_clusters"]

    ood_gap: dict[str, Any] | None = None
    if dev_outcomes and ood_outcomes:
        diff_ci = bootstrap_diff_ci(dev_outcomes, ood_outcomes, n_resamples=n_resamples, seed=seed + 5, scale=100.0)
        cl_diff_ci = cluster_bootstrap_diff_ci(
            dev_cluster_outcomes, ood_cluster_outcomes, n_resamples=n_resamples, seed=seed + 55, scale=100.0
        )
        ood_gap = {
            "delta_ood_pp": round(diff_ci["estimate"], 2),
            "ci_95_bootstrap": [round(diff_ci["ci_low"], 2), round(diff_ci["ci_high"], 2)],
            "ci_95_cluster_bootstrap": [round(cl_diff_ci["ci_low"], 2), round(cl_diff_ci["ci_high"], 2)],
            "dev_acc_pct": dev_summary["accuracy_pct"] if dev_summary else None,
            "ood_acc_pct": ood_summary["accuracy_pct"] if ood_summary else None,
        }

    by_axiom: dict[str, Any] = {}
    for idx, (ax, meta) in enumerate(AXIOM_METADATA.items()):
        outs = axiom_outcomes[ax]
        if not outs:
            continue
        stat = _proportion_summary(outs, n_resamples=n_resamples, seed=seed + 10 + idx)
        stat["name"] = meta["name"]
        stat["short"] = meta["short"]
        by_axiom[ax] = stat

    by_cluster: dict[str, Any] = {}
    for idx, cid in enumerate(sorted(cluster_outcomes.keys())):
        outs = cluster_outcomes[cid]
        stat = _proportion_summary(outs, n_resamples=n_resamples, seed=seed + 50 + idx)
        errs = cluster_errors.get(cid, [])
        stat["median_rel_error_pct"] = _safe_percentile(errs, 50)
        stat["p90_rel_error_pct"] = _safe_percentile(errs, 90)
        by_cluster[cid] = stat

    return {
        "n_tasks": len(records),
        "n_clusters": len(cluster_outcomes),
        "n_resamples": int(n_resamples),
        "seed": int(seed),
        "tolerances": {
            "standard_rel_tol": STANDARD_REL_TOL,
            "strict_rel_tol": strict_rel_tol,
            "abs_tol": abs_tol,
        },
        "overall_acc": overall_summary,
        "ex_sql": ex_sql_summary,
        "ex_sql_strict_1e4": ex_sql_strict_summary,
        "sql_exec_rate_pct": round((sum(sql_exec_flags) / len(sql_exec_flags) * 100.0) if sql_exec_flags else 0.0, 2),
        "clarify": {
            "total": clarify_total,
            "tp": clarify_tp,
            "fp": clarify_fp,
            "fn": clarify_fn,
            "precision": round(clarify_prec, 4),
            "recall": round(clarify_rec, 4),
            "f1": round(clarify_f1, 4),
        },
        "dev_acc": dev_summary,
        "ood_acc": ood_summary,
        "ood_generalization_gap": ood_gap,
        "error_severity": {
            "incorrect_sql_count": incorrect_sql_total,
            "numeric_error_count": len(incorrect_sql_rel_errors),
            "non_numeric_or_exec_error_count": incorrect_sql_non_numeric,
            "median_rel_error_pct": _safe_percentile(incorrect_sql_rel_errors, 50),
            "p90_rel_error_pct": _safe_percentile(incorrect_sql_rel_errors, 90),
            "max_rel_error_pct": round(max(incorrect_sql_rel_errors), 4) if incorrect_sql_rel_errors else None,
        },
        "by_axiom": by_axiom,
        "by_policy_cluster": by_cluster,
        "efficiency": {
            "mean_search_calls": _safe_mean(search_calls_list),
            "mean_dwh_calls": _safe_mean(dwh_calls_list),
            "mean_tool_calls": _safe_mean(tool_calls_list),
            "mean_total_tokens": _safe_mean(tokens_list),
            "mean_prompt_tokens": _safe_mean(prompt_tokens_list),
            "mean_completion_tokens": _safe_mean(completion_tokens_list),
            "mean_latency_sec": _safe_mean(latency_list),
            "p90_latency_sec": _safe_percentile(latency_list, 90),
        },
    }


def compare_systems(
    systems: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Evaluate multiple systems and run pairwise McNemar + Holm-Bonferroni + cluster sign tests."""
    sys_metrics: dict[str, Any] = {}
    aligned_maps: dict[str, dict[str, int]] = {}
    records_by_sys: dict[str, list[Mapping[str, Any]]] = {}

    for name, records in systems.items():
        rec_list = list(records)
        records_by_sys[name] = rec_list
        sys_metrics[name] = compute_metrics(rec_list, n_resamples=n_resamples, seed=seed)
        aligned_maps[name] = {
            str(r.get("task_id") or r.get("question_id") or idx): (1 if bool(r.get("correct")) else 0)
            for idx, r in enumerate(rec_list)
        }

    names = list(systems.keys())
    pairwise: list[dict[str, Any]] = []
    raw_mc_ps: list[float] = []
    raw_cl_ps: list[float] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a_name, b_name = names[i], names[j]
            common_ids = sorted(set(aligned_maps[a_name].keys()) & set(aligned_maps[b_name].keys()))
            if not common_ids:
                continue
            mc = mcnemar_test(
                [aligned_maps[a_name][tid] for tid in common_ids],
                [aligned_maps[b_name][tid] for tid in common_ids],
            )
            cl_test = cluster_paired_sign_test(records_by_sys[a_name], records_by_sys[b_name])
            raw_mc_ps.append(_exact_two_sided_sign_p(mc["n10_a_only"], mc["discordant"]))
            raw_cl_ps.append(
                _exact_two_sided_sign_p(
                    cl_test["a_better_clusters"],
                    cl_test["a_better_clusters"] + cl_test["b_better_clusters"],
                )
            )
            pairwise.append({"system_a": a_name, "system_b": b_name, **mc, **cl_test})

    # Apply Holm-Bonferroni correction on full-precision unrounded exact p-values before display rounding
    if pairwise:
        raw_adj_ps = _holm_bonferroni_raw(raw_mc_ps)
        raw_adj_cl_ps = _holm_bonferroni_raw(raw_cl_ps)
        for entry, p_raw, p_adj, p_cl_adj in zip(pairwise, raw_mc_ps, raw_adj_ps, raw_adj_cl_ps):
            entry["p_value_exact"] = 0.0 if p_raw < 1e-6 else round(p_raw, 6)
            entry["p_value_holm"] = 0.0 if p_adj < 1e-6 else round(p_adj, 6)
            entry["significant_holm_0_05"] = p_adj < 0.05
            entry["p_value_cluster_holm"] = 0.0 if p_cl_adj < 1e-6 else round(p_cl_adj, 6)

    return {
        "n_resamples": int(n_resamples),
        "seed": int(seed),
        "systems": sys_metrics,
        "pairwise_mcnemar": pairwise,
    }


def _fmt_pct_ci(stat: Mapping[str, Any] | None, use_cluster: bool = False) -> str:
    if not stat or stat.get("n", 0) == 0:
        return "—"
    ci = stat.get("ci_95_cluster_bootstrap") if (use_cluster and stat.get("ci_95_cluster_bootstrap")) else stat["ci_95"]
    return f"{stat['accuracy_pct']:.1f}% [{ci[0]:.1f}, {ci[1]:.1f}]"


def _fmt_opt_pct(val: float | None) -> str:
    return f"{val:.1f}%" if val is not None else "—"


def _fmt_opt_float(val: float | None, digits: int = 2) -> str:
    return f"{val:.{digits}f}" if val is not None else "—"


def _fmt_pval_md(p: float) -> str:
    if p < 1e-6:
        return "<1e-6"
    return f"{p:.4g}"


def _fmt_pval_latex(p: float, significant: bool = False) -> str:
    if p < 1e-6:
        return r"$<10^{-6\,*}$" if significant else r"$<10^{-6}$"
    return f"{p:.4g}$^{{*}}$" if significant else f"{p:.4g}"


def _latex_escape(text: str) -> str:
    return (
        text.replace("\\", r"\textbackslash{}")
        .replace("_", r"\_")
        .replace("%", r"\%")
        .replace("&", r"\&")
        .replace("#", r"\#")
    )


def render_markdown_report(
    comparison: Mapping[str, Any],
    title: str = "Enterprise2SQL-Bench Quantitative Evaluation Report",
) -> str:
    """Render comparison output as publication-ready Markdown tables."""
    systems: Mapping[str, Any] = comparison["systems"]
    pairwise: Sequence[Mapping[str, Any]] = comparison.get("pairwise_mcnemar", [])
    n_res = comparison.get("n_resamples", DEFAULT_BOOTSTRAP_RESAMPLES)
    seed = comparison.get("seed", DEFAULT_BOOTSTRAP_SEED)

    lines: list[str] = [
        f"# {title}",
        "",
        f"_95% Wilson CI & Cluster Block Bootstrap ($`B={n_res:,}`$, seed={seed}); Exact McNemar with Holm-Bonferroni correction._",
        "",
        "## 1. Main Accuracy, OOD Generalization & Error Severity",
        "",
        "| System | Overall Acc (95% Wilson CI) | Cluster-Boot 95% CI | EX_sql | Clarify F1 (P / R) | Med Err % (n_num) | P90 Err % |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in systems.items():
        disp = format_system_name(name)
        cl = m["clarify"]
        sev = m["error_severity"]
        cb = m["overall_acc"].get("ci_95_cluster_bootstrap", m["overall_acc"]["ci_95"])
        med_str = f"{sev['median_rel_error_pct']:.1f}% ({sev['numeric_error_count']})" if sev["median_rel_error_pct"] is not None else "—"
        lines.append(
            f"| {disp} "
            f"| {_fmt_pct_ci(m['overall_acc'])} "
            f"| [{cb[0]:.1f}, {cb[1]:.1f}] "
            f"| {m['ex_sql']['accuracy_pct']:.1f}% "
            f"| {cl['f1']:.3f} ({cl['precision']:.2f} / {cl['recall']:.2f}) "
            f"| {med_str} "
            f"| {_fmt_opt_pct(sev['p90_rel_error_pct'])} |"
        )

    lines.extend(
        [
            "",
            "## 2. Stratified Accuracy by Axiom",
            "",
            "| System | Ax.1 (Schema) | Ax.2 (Unknown-Unknowns) | Ax.3 (False Recency) | Ax.4 (Undecidable) | Resolved Conflict |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, m in systems.items():
        disp = format_system_name(name)
        ax = m["by_axiom"]
        def _ax_cell(k: str) -> str:
            return f"{ax[k]['accuracy_pct']:.1f}%" if k in ax else "—"
        lines.append(
            f"| {disp} | {_ax_cell('axiom_1')} | {_ax_cell('axiom_2')} | {_ax_cell('axiom_3')} "
            f"| {_ax_cell('axiom_4')} | {_ax_cell('resolved_conflict')} |"
        )

    sec_idx = 3
    if pairwise:
        lines.extend(
            [
                "",
                f"## {sec_idx}. Pairwise Significance Tests (Task McNemar + Holm-Bonferroni & Cluster Sign Test)",
                "",
                "| System A | System B | n_paired | Δ (B - A) | Task p (exact) | Task p (Holm) | Cluster p (sign) | Sig (Holm α=0.05) |",
                "|---|---|---:|---:|---:|---:|---:|:---:|",
            ]
        )
        sec_idx += 1
        for p in pairwise:
            sig = "Yes" if p.get("significant_holm_0_05") else "No"
            lines.append(
                f"| {format_system_name(p['system_a'])} | {format_system_name(p['system_b'])} "
                f"| {p['n_paired']} | {p['delta_b_minus_a_pp']:+.1f} pp "
                f"| {_fmt_pval_md(p['p_value_exact'])} | {_fmt_pval_md(p.get('p_value_holm', p['p_value_exact']))} "
                f"| {_fmt_pval_md(p.get('p_value_cluster_sign', 1.0))} | {sig} |"
            )

    lines.extend(
        [
            "",
            f"## {sec_idx}. Efficiency Diagnostics",
            "",
            "| System | Mean Search Calls | Mean DWH Calls | Mean Tool Calls | Mean Tokens | Mean Latency (s) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, m in systems.items():
        eff = m["efficiency"]
        lines.append(
            f"| {format_system_name(name)} "
            f"| {_fmt_opt_float(eff['mean_search_calls'])} "
            f"| {_fmt_opt_float(eff['mean_dwh_calls'])} "
            f"| {_fmt_opt_float(eff['mean_tool_calls'])} "
            f"| {_fmt_opt_float(eff['mean_total_tokens'], 1)} "
            f"| {_fmt_opt_float(eff['mean_latency_sec'])} |"
        )

    return "\n".join(lines) + "\n"


def render_latex_booktabs(
    comparison: Mapping[str, Any],
    caption: str = "Enterprise2SQL-Bench Quantitative Evaluation (95\\% Wilson & Cluster-Bootstrap CI).",
    label: str = "tab:e2s_results",
) -> str:
    """Render comparison output as publication-ready LaTeX (`booktabs` + `\\resizebox`)."""
    systems: Mapping[str, Any] = comparison["systems"]
    pairwise: Sequence[Mapping[str, Any]] = comparison.get("pairwise_mcnemar", [])

    lines: list[str] = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lccccccc}",
        r"\toprule",
        r"System & Overall Acc (95\% Wilson CI) & Cluster CI & $\mathrm{EX}_{\mathrm{sql}}$ & Clarify F1 & Med Err \% & P90 Err \% & Mean Calls \\",
        r"\midrule",
    ]
    for name, m in systems.items():
        disp = _latex_escape(format_system_name(name))
        ov = m["overall_acc"]
        cb = ov.get("ci_95_cluster_bootstrap", ov["ci_95"])
        cl = m["clarify"]
        sev = m["error_severity"]
        eff = m["efficiency"]
        med_str = f"{sev['median_rel_error_pct']:.1f}\\%" if sev["median_rel_error_pct"] is not None else "--"
        p90_str = f"{sev['p90_rel_error_pct']:.1f}\\%" if sev["p90_rel_error_pct"] is not None else "--"
        calls_str = f"{eff['mean_tool_calls']:.1f}" if eff["mean_tool_calls"] is not None else "--"
        lines.append(
            f"{disp} & "
            f"{ov['accuracy_pct']:.1f}\\% [{ov['ci_95'][0]:.1f}, {ov['ci_95'][1]:.1f}] & "
            f"[{cb[0]:.1f}, {cb[1]:.1f}] & "
            f"{m['ex_sql']['accuracy_pct']:.1f}\\% & "
            f"{cl['f1']:.3f} & {med_str} & {p90_str} & {calls_str} \\\\"
        )

    lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])

    # Table 2: Axiom-Stratified Diagnostics
    lines.extend(
        [
            "",
            r"\begin{table}[t]",
            r"\centering",
            r"\small",
            f"\\caption{{{caption} Stratified by Axiom and Resolved-Conflict Control.}}",
            f"\\label{{{label}_stratified}}",
            r"\resizebox{\linewidth}{!}{%",
            r"\begin{tabular}{lccccc}",
            r"\toprule",
            r"System & Ax.1 (Schema) & Ax.2 (Unknown-Unknowns) & Ax.3 (False Recency) & Ax.4 (Undecidable) & Res. Conflict \\",
            r"\midrule",
        ]
    )
    for name, m in systems.items():
        disp = _latex_escape(format_system_name(name))
        ax = m["by_axiom"]
        def _ax(k: str) -> str:
            return f"{ax[k]['accuracy_pct']:.1f}\\%" if k in ax else "--"
        lines.append(
            f"{disp} & {_ax('axiom_1')} & {_ax('axiom_2')} & {_ax('axiom_3')} & {_ax('axiom_4')} & {_ax('resolved_conflict')} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])

    # Table 3: Pairwise Exact McNemar + Holm-Bonferroni + Cluster Sign Tests
    if pairwise:
        lines.extend(
            [
                "",
                r"\begin{table}[t]",
                r"\centering",
                r"\small",
                f"\\caption{{Pairwise Exact McNemar (Holm--Bonferroni corrected) and Policy-Cluster Sign Tests for Table~\\ref{{{label}}}. $^{{*}}$ denotes Holm-corrected $p < 0.05$.}}",
                f"\\label{{{label}_mcnemar}}",
                r"\resizebox{\linewidth}{!}{%",
                r"\begin{tabular}{llccccc}",
                r"\toprule",
                r"System A & System B & $n$ & $\Delta$ (B$-$A) & Task $p$ (exact) & Task $p$ (Holm) & Cluster $p$ (sign) \\",
                r"\midrule",
            ]
        )
        for p in pairwise:
            sa = _latex_escape(format_system_name(p["system_a"]))
            sb = _latex_escape(format_system_name(p["system_b"]))
            sig = bool(p.get("significant_holm_0_05"))
            lines.append(
                f"{sa} & {sb} & {p['n_paired']} & {p['delta_b_minus_a_pp']:+.1f} pp & "
                f"{_fmt_pval_latex(p['p_value_exact'])} & {_fmt_pval_latex(p.get('p_value_holm', p['p_value_exact']), sig)} & "
                f"{_fmt_pval_latex(p.get('p_value_cluster_sign', 1.0))} \\\\"
            )
        lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table}"])

    return "\n".join(lines) + "\n"

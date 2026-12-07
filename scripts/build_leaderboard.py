#!/usr/bin/env python3
"""Deterministic Leaderboard builder and submission validator for Enterprise2SQL-Bench.

Reads:
  1. Frozen, checksum-verified v4.2 reference evaluation reports under `data/eval_v4/`
  2. Community / held-out verified JSON entries under `leaderboard/submissions/*.json`

Writes:
  1. `site/data/leaderboard.json` (consumed by the GitHub Pages interactive web leaderboard)
  2. `LEADERBOARD.md` (auto-synced Markdown ledger in the repository root)

Usage:
  python3 scripts/build_leaderboard.py                  # validate + build site JSON & LEADERBOARD.md
  python3 scripts/build_leaderboard.py --validate-only  # CI gate: validate schema & consistency only
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = REPO_ROOT / "data/eval_v4"
REPORTS_DIR = EVAL_DIR / "reports"
SUBMISSIONS_DIR = REPO_ROOT / "leaderboard/submissions"
SITE_DATA_PATH = REPO_ROOT / "site/data/leaderboard.json"
LEADERBOARD_MD_PATH = REPO_ROOT / "LEADERBOARD.md"

VALID_TRACKS = ("public_ood60", "public_ood24", "public_dev60", "heldout_ood")
VALID_FAMILIES = ("multi_turn", "single_shot_rag", "static_context", "schema_only", "custom")
VALID_TIERS = ("pro", "flash", "flashlite", "frontier", "mid", "small", "open_weights")
VALID_VERIFICATIONS = ("reference_v42", "verified_pr", "verified_heldout", "self_reported")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ARCH_META: dict[str, dict[str, Any]] = {
    "pure_nl2sql": {
        "label": "Pure Schema NL2SQL",
        "family": "schema_only",
        "max_steps": 1,
    },
    "bm25_rag": {
        "label": "Naive BM25 RAG + SQL",
        "family": "single_shot_rag",
        "max_steps": 1,
    },
    "hybrid_rag": {
        "label": "Multi-Query Hybrid RAG",
        "family": "single_shot_rag",
        "max_steps": 1,
    },
    "static_dev_graph": {
        "label": "Static Dev Context Graph",
        "family": "static_context",
        "max_steps": 1,
    },
    "react_agent": {
        "label": "ReAct Multi-Hop Agent",
        "family": "multi_turn",
        "max_steps": 8,
    },
    "adaptive_graph": {
        "label": "Adaptive Context Graph",
        "family": "multi_turn",
        "max_steps": 8,
    },
}

TIER_META: dict[str, dict[str, str]] = {
    "flashlite": {"label": "Gemini Flash-Lite", "model_id": "gemini-flash-lite (reference tier)"},
    "flash": {"label": "Gemini Flash", "model_id": "gemini-flash (reference tier)"},
    "pro": {"label": "Gemini Pro", "model_id": "gemini-pro (reference tier)"},
}

OOD_CLUSTER_CATALOG: list[dict[str, str]] = [
    {"id": "ood_c01_ma_divestiture_q2", "short": "C01", "name": "M&A Divestiture (Q2)", "axiom": "Ax.2"},
    {"id": "ood_c02_treasury_fx_collar_sep", "short": "C02", "name": "Treasury FX Collar (Sep)", "axiom": "Ax.2"},
    {"id": "ood_c03_devrel_partner_promo", "short": "C03", "name": "DevRel Promo Cohort", "axiom": "Ax.2"},
    {"id": "ood_c04_tokyo_gateway_replay", "short": "C04", "name": "Tokyo Gateway Replay", "axiom": "Ax.2"},
    {"id": "ood_c05_apac_vat_rebate_q1", "short": "C05", "name": "APAC GST Gross-Up (Q1)", "axiom": "Ax.2"},
    {"id": "ood_c06_loadtest_tenant_purge", "short": "C06", "name": "Load-Test Sandbox Purge", "axiom": "Ax.2"},
    {"id": "ood_c07_q2_false_recency_rev", "short": "C07", "name": "Q2 Rev False Recency", "axiom": "Ax.3"},
    {"id": "ood_c08_q1_false_recency_churn", "short": "C08", "name": "Q1 Churn False Recency", "axiom": "Ax.3"},
    {"id": "ood_c09_offledger_adj_q2_recency", "short": "C09", "name": "Off-Ledger Adj Supersession", "axiom": "Ax.3"},
    {"id": "ood_c10_resolved_codename_api", "short": "C10", "name": "Resolved Codename Control", "axiom": "Res."},
    {"id": "ood_c11_conflict_active_mrr", "short": "C11", "name": "Undecidable Active MRR", "axiom": "Ax.4"},
    {"id": "ood_c12_conflict_api_tokens", "short": "C12", "name": "Undecidable API Tokens", "axiom": "Ax.4"},
]


def _r(val: Any, ndigits: int = 2) -> float | None:
    if val is None:
        return None
    return round(float(val), ndigits)


def _extract_entry_from_metrics_obj(
    *,
    submission_id: str,
    track: str,
    tier: str,
    arch: str,
    m: dict[str, Any],
    delta_ood_pp: float | None = None,
) -> dict[str, Any]:
    ov = m["overall_acc"]
    cl = m["clarify"]
    err = m["error_severity"]
    eff = m["efficiency"]
    by_ax_raw = m.get("by_axiom") or {}
    by_ax = {
        k: _r(by_ax_raw[k]["accuracy_pct"], 1) if k in by_ax_raw else None
        for k in ("axiom_1", "axiom_2", "axiom_3", "axiom_4", "resolved_conflict")
    }
    by_cl_raw = m.get("by_policy_cluster") or {}
    by_cl = {
        cid: {
            "correct": int(v["correct"]),
            "total": int(v.get("n", v.get("total", 0))),
            "accuracy_pct": _r(v["accuracy_pct"], 1),
        }
        for cid, v in sorted(by_cl_raw.items())
    }
    arch_info = ARCH_META[arch]
    tier_info = TIER_META[tier]
    return {
        "submission_id": submission_id,
        "track": track,
        "system_name": f"{arch_info['label']} ({tier_info['label']})",
        "architecture": arch_info["label"],
        "architecture_key": arch,
        "architecture_family": arch_info["family"],
        "max_steps": arch_info["max_steps"],
        "model_id": tier_info["model_id"],
        "model_tier": tier,
        "model_tier_label": tier_info["label"],
        "organization": "Enterprise2SQL-Bench Reference",
        "code_url": "https://github.com/miketako3/enterprise2sql-bench/blob/main/src/enterprise2sql/agents.py",
        "submitted_at": "2026-12-07",
        "spec_version": "v4.2",
        "verification": "reference_v42",
        "verification_sha256": None,
        "n_tasks": int(m["n_tasks"]),
        "n_clusters": int(m["n_clusters"]),
        "overall_acc_pct": _r(ov["accuracy_pct"], 2),
        "wilson_ci_95": [_r(ov["ci_95"][0], 1), _r(ov["ci_95"][1], 1)],
        "cluster_ci_95": (
            [_r(ov["ci_95_cluster_bootstrap"][0], 1), _r(ov["ci_95_cluster_bootstrap"][1], 1)]
            if ov.get("ci_95_cluster_bootstrap")
            else None
        ),
        "delta_ood_pp": _r(delta_ood_pp, 1) if delta_ood_pp is not None else None,
        "metrics": {
            "ex_sql_pct": _r(m["ex_sql"]["accuracy_pct"], 1),
            "sql_exec_rate_pct": _r(m.get("sql_exec_rate_pct"), 1),
            "clarify_f1": _r(cl["f1"], 3),
            "clarify_precision": _r(cl["precision"], 3),
            "clarify_recall": _r(cl["recall"], 3),
            "median_rel_error_pct": _r(err.get("median_rel_error_pct"), 1),
            "p90_rel_error_pct": _r(err.get("p90_rel_error_pct"), 1),
            "mean_search_calls": _r(eff.get("mean_search_calls"), 2),
            "mean_dwh_calls": _r(eff.get("mean_dwh_calls"), 2),
            "mean_tool_calls": _r(eff.get("mean_tool_calls"), 2),
            "mean_latency_sec": _r(eff.get("mean_latency_sec"), 1),
            "by_axiom": by_ax,
            "by_policy_cluster": by_cl,
        },
    }


def validate_submission_entry(entry: dict[str, Any], source: str) -> list[str]:
    """Validate one leaderboard submission dict strictly against leaderboard/schema.json rules."""
    errors: list[str] = []
    req = (
        "submission_id",
        "track",
        "system_name",
        "architecture",
        "architecture_family",
        "model_id",
        "model_tier",
        "organization",
        "submitted_at",
        "verification",
        "n_tasks",
        "n_clusters",
        "overall_acc_pct",
        "wilson_ci_95",
        "metrics",
    )
    for k in req:
        if k not in entry:
            errors.append(f"{source}: missing required key '{k}'")
    if errors:
        return errors

    if not isinstance(entry["submission_id"], str) or not _ID_RE.match(entry["submission_id"]):
        errors.append(f"{source}: invalid submission_id {entry['submission_id']!r}")
    if entry["track"] not in VALID_TRACKS:
        errors.append(f"{source}: invalid track {entry['track']!r}")
    if entry["architecture_family"] not in VALID_FAMILIES:
        errors.append(f"{source}: invalid architecture_family {entry['architecture_family']!r}")
    if entry["model_tier"] not in VALID_TIERS:
        errors.append(f"{source}: invalid model_tier {entry['model_tier']!r}")
    if entry["verification"] not in VALID_VERIFICATIONS:
        errors.append(f"{source}: invalid verification {entry['verification']!r}")
    if not isinstance(entry["submitted_at"], str) or not _DATE_RE.match(entry["submitted_at"]):
        errors.append(f"{source}: invalid submitted_at {entry['submitted_at']!r} (expected YYYY-MM-DD)")

    acc = entry["overall_acc_pct"]
    if not isinstance(acc, (int, float)) or isinstance(acc, bool) or not (0.0 <= acc <= 100.0):
        errors.append(f"{source}: overall_acc_pct out of range: {acc!r}")

    wci = entry["wilson_ci_95"]
    if (
        not isinstance(wci, list)
        or len(wci) != 2
        or any(not isinstance(x, (int, float)) or isinstance(x, bool) for x in wci)
        or not (0.0 <= wci[0] <= wci[1] <= 100.0)
    ):
        errors.append(f"{source}: invalid wilson_ci_95: {wci!r}")
    elif isinstance(acc, (int, float)) and not (wci[0] - 0.15 <= acc <= wci[1] + 0.15):
        errors.append(f"{source}: overall_acc_pct {acc} outside wilson_ci_95 {wci}")

    cci = entry.get("cluster_ci_95")
    if cci is not None:
        if (
            not isinstance(cci, list)
            or len(cci) != 2
            or any(not isinstance(x, (int, float)) or isinstance(x, bool) for x in cci)
            or not (0.0 <= cci[0] <= cci[1] <= 100.0)
        ):
            errors.append(f"{source}: invalid cluster_ci_95: {cci!r}")

    m = entry["metrics"]
    if not isinstance(m, dict):
        errors.append(f"{source}: metrics must be an object")
        return errors
    for mk, lo, hi in (("ex_sql_pct", 0.0, 100.0), ("clarify_f1", 0.0, 1.0)):
        val = m.get(mk)
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not (lo <= val <= hi):
            errors.append(f"{source}: metrics.{mk} out of [{lo}, {hi}]: {val!r}")
    by_ax = m.get("by_axiom")
    if not isinstance(by_ax, dict):
        errors.append(f"{source}: metrics.by_axiom must be an object")
    else:
        for ax_k, ax_v in by_ax.items():
            if ax_v is not None and (not isinstance(ax_v, (int, float)) or isinstance(ax_v, bool) or not (0.0 <= ax_v <= 100.0)):
                errors.append(f"{source}: metrics.by_axiom.{ax_k} out of range: {ax_v!r}")
    return errors


def load_reference_entries(eval_dir: Path = EVAL_DIR) -> list[dict[str, Any]]:
    """Build deterministic leaderboard entries directly from archived v4.2 summary JSONs."""
    flash_ood = json.loads((eval_dir / "summary_flash_ood60.json").read_text(encoding="utf-8"))
    flash_dev = json.loads((eval_dir / "summary_flash_dev60.json").read_text(encoding="utf-8"))
    flash_gap = json.loads((eval_dir / "summary_flash_dev_vs_ood120.json").read_text(encoding="utf-8"))
    lite_ood = json.loads((eval_dir / "summary_flashlite_ood60.json").read_text(encoding="utf-8"))
    cross_ood24 = json.loads((eval_dir / "summary_cross_tier_ood24.json").read_text(encoding="utf-8"))

    entries: list[dict[str, Any]] = []

    # 1. Public OOD-60 (Flash + Flash-Lite, 12 reference runs)
    for arch in ARCH_META:
        key = f"flash_{arch}"
        gap = (flash_gap["systems"][key].get("ood_generalization_gap") or {}).get("delta_ood_pp")
        entries.append(
            _extract_entry_from_metrics_obj(
                submission_id=f"ref_v42_flash_{arch}_ood60",
                track="public_ood60",
                tier="flash",
                arch=arch,
                m=flash_ood["systems"][key],
                delta_ood_pp=gap,
            )
        )
    for arch in ARCH_META:
        key = f"flashlite_{arch}"
        entries.append(
            _extract_entry_from_metrics_obj(
                submission_id=f"ref_v42_flashlite_{arch}_ood60",
                track="public_ood60",
                tier="flashlite",
                arch=arch,
                m=lite_ood["systems"][key],
            )
        )

    # 2. Matched OOD-24 (3-Tier Scaling: Flash-Lite, Flash, Pro across 4 architectures = 12 entries)
    for sys_key, m in cross_ood24["systems"].items():
        tier, arch = sys_key.split("_", 1)
        entries.append(
            _extract_entry_from_metrics_obj(
                submission_id=f"ref_v42_{sys_key}_ood24",
                track="public_ood24",
                tier=tier,
                arch=arch,
                m=m,
            )
        )

    # 3. In-Distribution Dev-60 (Flash, 6 reference runs)
    for arch in ARCH_META:
        key = f"flash_{arch}"
        gap = (flash_gap["systems"][key].get("ood_generalization_gap") or {}).get("delta_ood_pp")
        entries.append(
            _extract_entry_from_metrics_obj(
                submission_id=f"ref_v42_flash_{arch}_dev60",
                track="public_dev60",
                tier="flash",
                arch=arch,
                m=flash_dev["systems"][key],
                delta_ood_pp=gap,
            )
        )

    return entries


def load_community_submissions(submissions_dir: Path = SUBMISSIONS_DIR) -> tuple[list[dict[str, Any]], list[str]]:
    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    if not submissions_dir.exists():
        return entries, errors
    for path in sorted(submissions_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON ({exc})")
            continue
        items = raw if isinstance(raw, list) else [raw]
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{path.name}[{idx}]: expected JSON object")
                continue
            errs = validate_submission_entry(item, f"{path.name}[{idx}]")
            errors.extend(errs)
            if not errs:
                entries.append(item)
    return entries, errors


def _sort_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def _key(e: dict[str, Any]) -> tuple[float, float, float, float, str]:
        m = e["metrics"]
        ax2 = m["by_axiom"].get("axiom_2")
        med = m.get("median_rel_error_pct")
        return (
            -float(e["overall_acc_pct"]),
            -float(ax2 if ax2 is not None else -1.0),
            -float(m["clarify_f1"]),
            float(med if med is not None else 9999.0),
            str(e["submission_id"]),
        )

    ranked = sorted(entries, key=_key)
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx
    return ranked


def build_significance_highlights(eval_dir: Path = EVAL_DIR) -> list[dict[str, Any]]:
    flash_ood = json.loads((eval_dir / "summary_flash_ood60.json").read_text(encoding="utf-8"))
    vs_lite = json.loads((eval_dir / "summary_flashlite_vs_flash_ood60.json").read_text(encoding="utf-8"))
    pro_ood24 = json.loads((eval_dir / "summary_pro_ood24.json").read_text(encoding="utf-8"))

    def _find(summary: dict[str, Any], a: str, b: str) -> dict[str, Any]:
        for row in summary["pairwise_mcnemar"]:
            if row["system_a"] == a and row["system_b"] == b:
                return row
        raise KeyError(f"Pair ({a}, {b}) not found")

    pairs = [
        ("Public OOD-60 (Flash)", "Static Dev Graph → Adaptive Context Graph", _find(flash_ood, "flash_static_dev_graph", "flash_adaptive_graph")),
        ("Public OOD-60 (Flash)", "Naive BM25 RAG → Adaptive Context Graph", _find(flash_ood, "flash_bm25_rag", "flash_adaptive_graph")),
        ("Public OOD-60 (Flash)", "Static Dev Graph → ReAct Multi-Hop", _find(flash_ood, "flash_static_dev_graph", "flash_react_agent")),
        ("Public OOD-60 (Tier Scaling)", "Flash-Lite Adaptive → Flash Adaptive", _find(vs_lite, "flashlite_adaptive_graph", "flash_adaptive_graph")),
        ("Matched OOD-24 (Pro)", "Pro Static Dev Graph → Pro Adaptive", _find(pro_ood24, "pro_static_dev_graph", "pro_adaptive_graph")),
        ("Public OOD-60 (Multi-Turn)", "Flash ReAct → Flash Adaptive (n.s.)", _find(flash_ood, "flash_react_agent", "flash_adaptive_graph")),
    ]
    out: list[dict[str, Any]] = []
    for scope, label, r in pairs:
        p_holm = float(r["p_value_holm"])
        out.append(
            {
                "scope": scope,
                "comparison": label,
                "n_paired": int(r["n_paired"]),
                "delta_pp": _r(r["delta_b_minus_a_pp"], 1),
                "p_holm_display": "<1e-6" if p_holm == 0.0 else f"{p_holm:.4g}",
                "p_cluster_sign": _r(r["p_value_cluster_sign"], 5),
                "clusters_won": int(r["b_better_clusters"]),
                "clusters_lost": int(r["a_better_clusters"]),
                "significant_holm": bool(r["significant_holm_0_05"]),
            }
        )
    return out


def build_leaderboard_payload(
    eval_dir: Path = EVAL_DIR,
    submissions_dir: Path = SUBMISSIONS_DIR,
) -> tuple[dict[str, Any], list[str]]:
    ref_entries = load_reference_entries(eval_dir)
    errors: list[str] = []
    for e in ref_entries:
        errors.extend(validate_submission_entry(e, f"reference:{e['submission_id']}"))

    comm_entries, comm_errors = load_community_submissions(submissions_dir)
    errors.extend(comm_errors)

    all_entries = ref_entries + comm_entries
    seen_ids: set[str] = set()
    for e in all_entries:
        sid = e["submission_id"]
        if sid in seen_ids:
            errors.append(f"Duplicate submission_id: {sid}")
        seen_ids.add(sid)

    tracks: dict[str, list[dict[str, Any]]] = {t: [] for t in VALID_TRACKS}
    for e in all_entries:
        tracks[e["track"]].append(dict(e))
    for t in VALID_TRACKS:
        tracks[t] = _sort_entries(tracks[t])

    payload = {
        "schema_version": "1.0.0",
        "benchmark": {
            "name": "Enterprise2SQL-Bench",
            "spec_version": "v4.2",
            "release_version": "0.0.1",
            "dwh_tables": 15,
            "dwh_rows": 23043,
            "chaos_docs": 55,
            "offline_corpus_docs": 5000,
            "full_corpus_docs": 50000,
            "total_public_tasks": 480,
            "policy_clusters": 24,
            "reference_runs": 22,
            "reference_evaluations": 1176,
            "bootstrap_resamples": 10000,
            "bootstrap_seed": 42,
            "repo_url": "https://github.com/miketako3/enterprise2sql-bench",
            "release_url": "https://github.com/miketako3/enterprise2sql-bench/releases/tag/v0.0.1",
            "doi": "10.5281/zenodo.24940151",
        },
        "ood_clusters": OOD_CLUSTER_CATALOG,
        "significance_highlights": build_significance_highlights(eval_dir),
        "tracks": {
            "public_ood60": {
                "title": "Public OOD-60 (Primary)",
                "subtitle": "12 unseen OOD policy clusters × 5 tasks/cluster (N = 60, zero-oracle sandbox)",
                "entries": tracks["public_ood60"],
            },
            "public_ood24": {
                "title": "Matched OOD-24 (3-Tier Scaling)",
                "subtitle": "Identical stratified subset across all 12 unseen OOD clusters (2/cluster, N = 24)",
                "entries": tracks["public_ood24"],
            },
            "public_dev60": {
                "title": "In-Distribution Dev-60",
                "subtitle": "12 Dev policy clusters × 5 tasks/cluster (N = 60, measures Dev memorization vs. OOD collapse)",
                "entries": tracks["public_dev60"],
            },
            "heldout_ood": {
                "title": "Held-Out Private Track",
                "subtitle": "Physically isolated held-out warehouse seed, unseen chaos policies & private keys (miketako3/enterprise2sql-bench-private)",
                "entries": tracks["heldout_ood"],
            },
        },
    }
    return payload, errors


def _fmt_opt(val: float | None, suffix: str = "%", ndigits: int = 1) -> str:
    if val is None:
        return "—"
    return f"{val:.{ndigits}f}{suffix}"


def render_leaderboard_markdown(payload: dict[str, Any]) -> str:
    b = payload["benchmark"]
    lines = [
        f"# {b['name']} Leaderboard (Spec {b['spec_version']} · Release v{b['release_version']})",
        "",
        "Interactive Web Leaderboard: **[miketako3.github.io/enterprise2sql-bench](https://miketako3.github.io/enterprise2sql-bench/)**",
        "",
        "_Auto-generated deterministically by `scripts/build_leaderboard.py` from verified evaluation reports (`B=10,000`, `seed=42`, Wilson 95% CI & Policy-Cluster Block Bootstrap 95% CI). To submit a model or agent, see [`CONTRIBUTING.md`](./CONTRIBUTING.md)._",
        "",
    ]

    for track_key in ("public_ood60", "public_ood24", "public_dev60", "heldout_ood"):
        track = payload["tracks"][track_key]
        lines.append(f"## {track['title']}")
        lines.append(f"_{track['subtitle']}_")
        lines.append("")
        entries = track["entries"]
        if not entries:
            lines.append(
                "_No verified entries published on this track yet. Open a [Leaderboard Submission Issue](https://github.com/miketako3/enterprise2sql-bench/issues/new?template=leaderboard_submission.yml) to submit an open-source `BaseAgent` adapter for isolated maintainer scoring in `miketako3/enterprise2sql-bench-private`._"
            )
            lines.append("")
            continue
        lines.append(
            "| Rank | System | Tier | Overall Acc (95% Wilson CI) | Cluster CI | Ax.2 (Hidden) | Ax.3 (Recency) | Clarify F1 | Med Err % | Calls | Verified |"
        )
        lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|:---:|")
        for e in entries:
            m = e["metrics"]
            ax = m["by_axiom"]
            wci = f"[{e['wilson_ci_95'][0]:.1f}, {e['wilson_ci_95'][1]:.1f}]"
            cci = (
                f"[{e['cluster_ci_95'][0]:.1f}, {e['cluster_ci_95'][1]:.1f}]"
                if e.get("cluster_ci_95")
                else "—"
            )
            badge = {
                "reference_v42": "Ref v4.2",
                "verified_pr": "Verified PR",
                "verified_heldout": "Held-Out",
                "self_reported": "Self-Rep.",
            }[e["verification"]]
            lines.append(
                f"| {e['rank']} | **{e['system_name']}** | `{e['model_tier']}` | "
                f"**{e['overall_acc_pct']:.1f}%** {wci} | {cci} | "
                f"{_fmt_opt(ax.get('axiom_2'))} | {_fmt_opt(ax.get('axiom_3'))} | "
                f"{m['clarify_f1']:.3f} | {_fmt_opt(m.get('median_rel_error_pct'))} | "
                f"{_fmt_opt(m.get('mean_tool_calls'), suffix='', ndigits=1)} | {badge} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate submissions and build Enterprise2SQL-Bench Leaderboard artifacts.")
    parser.add_argument("--validate-only", action="store_true", help="Validate without writing files.")
    parser.add_argument("--site-json", default=str(SITE_DATA_PATH))
    parser.add_argument("--markdown-out", default=str(LEADERBOARD_MD_PATH))
    args = parser.parse_args(argv)

    payload, errors = build_leaderboard_payload()
    if errors:
        print("Leaderboard validation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.validate_only:
        total = sum(len(t["entries"]) for t in payload["tracks"].values())
        print(f"Leaderboard validation PASS ({total} verified entries across {len(payload['tracks'])} tracks).")
        return 0

    site_path = Path(args.site_json)
    site_path.parent.mkdir(parents=True, exist_ok=True)
    site_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md_path = Path(args.markdown_out)
    md_path.write_text(render_leaderboard_markdown(payload), encoding="utf-8")
    total = sum(len(t["entries"]) for t in payload["tracks"].values())
    print(f"Built {site_path} and {md_path} ({total} verified entries).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

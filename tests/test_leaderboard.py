"""Automated tests for the Enterprise2SQL-Bench Leaderboard registry, builder, and web artifacts."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_leaderboard_script():
    spec = importlib.util.spec_from_file_location("build_leaderboard", ROOT / "scripts/build_leaderboard.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_leaderboard_payload_valid_and_synced_with_site_and_markdown():
    mod = _load_leaderboard_script()
    payload, errors = mod.build_leaderboard_payload()
    assert errors == [], f"Unexpected validation errors: {errors}"

    tracks = payload["tracks"]
    assert len(tracks["public_ood60"]["entries"]) >= 12
    assert len(tracks["public_ood24"]["entries"]) >= 12
    assert len(tracks["public_dev60"]["entries"]) >= 6
    assert "heldout_ood" in tracks

    # Top-ranked reference entries match v4.2 headline numbers
    assert tracks["public_ood60"]["entries"][0]["overall_acc_pct"] == 83.33
    assert tracks["public_ood24"]["entries"][0]["overall_acc_pct"] == 87.5
    assert tracks["public_dev60"]["entries"][0]["overall_acc_pct"] == 98.33

    # Generated files exist and match deterministic build output exactly
    site_json = ROOT / "site/data/leaderboard.json"
    assert site_json.exists()
    assert json.loads(site_json.read_text(encoding="utf-8")) == payload

    lb_md = ROOT / "LEADERBOARD.md"
    assert lb_md.exists()
    assert lb_md.read_text(encoding="utf-8") == mod.render_leaderboard_markdown(payload)

    # Static site assets present
    for fname in ("index.html", "styles.css", "app.js", ".nojekyll"):
        assert (ROOT / "site" / fname).exists(), f"Missing site/{fname}"


def test_leaderboard_rejects_malformed_submission():
    mod = _load_leaderboard_script()
    bad = {
        "submission_id": "INVALID ID!",
        "track": "unknown_track",
        "system_name": "Bad",
        "architecture": "Bad",
        "architecture_family": "multi_turn",
        "model_id": "x",
        "model_tier": "flash",
        "organization": "Org",
        "submitted_at": "not-a-date",
        "verification": "verified_pr",
        "n_tasks": 60,
        "n_clusters": 12,
        "overall_acc_pct": 95.0,
        "wilson_ci_95": [10.0, 20.0],  # overall_acc outside CI!
        "metrics": {"ex_sql_pct": 120.0, "clarify_f1": 1.5, "by_axiom": {}},
    }
    errs = mod.validate_submission_entry(bad, "test_bad")
    assert len(errs) >= 5

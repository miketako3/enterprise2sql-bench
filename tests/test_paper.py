"""Tests verifying paper LaTeX syntax, BibTeX resolution, cross-refs, double-blind anonymity, and zero leakage."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_latex", ROOT / "paper/check_latex.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_latex_syntax_citations_assets_and_double_blind_anonymity():
    checker = _load_checker()
    res = checker.validate_paper()
    assert res["passed"] is True, f"LaTeX validation errors: {res['errors']}"
    assert res["citations_verified"] >= 16
    assert res["figures_verified"] >= 2
    assert res["inputs_verified"] >= 2


def test_en_and_ja_papers_in_sync_on_key_sections():
    en = (ROOT / "docs/PAPER.md").read_text(encoding="utf-8")
    ja = (ROOT / "docs/PAPER.ja.md").read_text(encoding="utf-8")
    for token in (
        "Definition 1",
        "Axiom 1",
        "Axiom 2",
        "Axiom 3",
        "Axiom 4",
        "test_ood_public",
        "Wilson",
        "Holm",
        "Limitations",
        "Ethics",
        "Licensing",
        "69916e31c68a",
    ):
        assert token in en, f"Missing expected section/token in docs/PAPER.md: {token}"
    for token in (
        "Definition 1",
        "test_ood_public",
        "Wilson",
        "Holm",
        "Limitations",
        "Ethics",
        "Licensing",
        "69916e31c68a",
        "McNemar",
    ):
        assert token in ja, f"Missing expected section/token in docs/PAPER.ja.md: {token}"

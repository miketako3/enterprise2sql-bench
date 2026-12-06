#!/usr/bin/env python3
"""Static LaTeX syntax, BibTeX metadata, asset, double-blind anonymity, and zero-leakage checker."""

from __future__ import annotations

import json
import re
from pathlib import Path

PAPER_DIR = Path(__file__).resolve().parent
REPO_ROOT = PAPER_DIR.parent

ANONYMOUS_FORBIDDEN_STRINGS = (
    "kaito",
    "hiruta",
    "miketako3",
    "hiru-t.com",
    "10.5281/zenodo",
)

LEAK_FORBIDDEN_TOKENS = (
    "test_ground_truth_PRIVATE",
    "PRIVATE_TEST_KEYS",
    "AC_011",
    "AC_023",
    "AC_037",
    "AC_014",
    "AC_026",
    "AC_038",
    "SKU_201",
    "SKU_202",
    "SKU_203",
    "SwiftPulse",
    "VectorCore",
    "RankForge",
    "1.0825",
    "0.006281755",
    "payjp",
    "gold=",
)

BIB_PLACEHOLDER_PATTERNS = (
    re.compile(r"author\s*=\s*\{[^}]*\bAuthors\b[^}]*\}"),
    re.compile(r"author\s*=\s*\{[^}]*\bResearch Team\b[^}]*\}"),
    re.compile(r"author\s*=\s*\{[^}]*\band others\b[^}]*\}"),
)


def strip_latex_comments(src: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in src.splitlines())


def resolve_ifanonymous(src: str, anonymous: bool) -> str:
    """Evaluate top-level \\ifanonymous ... \\else ... \\fi blocks."""
    pattern = re.compile(r"\\ifanonymous\b(.*?)\\else\b(.*?)\\fi\b", re.DOTALL)
    return pattern.sub(lambda m: m.group(1) if anonymous else m.group(2), src)


def check_balanced_braces(src: str) -> list[str]:
    errors: list[str] = []
    depth = 0
    i = 0
    while i < len(src):
        ch = src[i]
        if ch == "\\" and i + 1 < len(src):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                errors.append("Unmatched closing brace '}'.")
                return errors
        i += 1
    if depth != 0:
        errors.append(f"Unbalanced braces: net depth = {depth}.")
    return errors


def check_balanced_environments(src: str) -> list[str]:
    errors: list[str] = []
    stack: list[str] = []
    for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", src):
        kind, env = m.group(1), m.group(2)
        if kind == "begin":
            stack.append(env)
        else:
            if not stack or stack[-1] != env:
                errors.append(f"Mismatched \\end{{{env}}} (open stack: {stack}).")
            else:
                stack.pop()
    if stack:
        errors.append(f"Unclosed LaTeX environment(s): {stack}.")
    return errors


def validate_paper() -> dict:
    errors: list[str] = []
    tex_path = PAPER_DIR / "main.tex"
    bib_path = PAPER_DIR / "references.bib"
    mk_path = PAPER_DIR / "Makefile"

    for req in (tex_path, bib_path, mk_path):
        if not req.exists():
            errors.append(f"Missing required paper file: {req}")
    if errors:
        return {"passed": False, "errors": errors}

    raw_tex = tex_path.read_text(encoding="utf-8")
    tex_no_comments = strip_latex_comments(raw_tex)

    # 1. Brace & environment balance on main.tex and any \input files
    errors.extend(check_balanced_braces(tex_no_comments))
    errors.extend(check_balanced_environments(tex_no_comments))

    input_files = re.findall(r"\\input\{([^}]+)\}", tex_no_comments)
    combined_tex = tex_no_comments
    for rel in input_files:
        p = PAPER_DIR / (rel if rel.endswith(".tex") else f"{rel}.tex")
        if not p.exists():
            errors.append(f"Missing \\input file: {rel}")
        else:
            sub = strip_latex_comments(p.read_text(encoding="utf-8"))
            errors.extend(check_balanced_braces(sub))
            errors.extend(check_balanced_environments(sub))
            combined_tex += "\n" + sub

    # 2. Verify all \includegraphics assets exist
    graphics = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", combined_tex)
    for g in graphics:
        if not (PAPER_DIR / g).exists():
            errors.append(f"Missing figure file referenced by \\includegraphics: {g}")

    # 3. Verify all BibTeX citations resolve and contain no placeholder author entries
    bib_text = bib_path.read_text(encoding="utf-8")
    bib_keys = set(re.findall(r"@\w+\{([^,\s]+)\s*,", bib_text))
    cited_keys: set[str] = set()
    for m in re.finditer(r"\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}", combined_tex):
        for k in m.group(1).split(","):
            if k.strip():
                cited_keys.add(k.strip())
    missing_cites = sorted(cited_keys - bib_keys)
    if missing_cites:
        errors.append(f"Undefined BibTeX citation key(s): {missing_cites}")
    for pat in BIB_PLACEHOLDER_PATTERNS:
        if pat.search(bib_text):
            errors.append(f"Placeholder BibTeX author matched {pat.pattern!r} in references.bib")

    # 4. Double-blind anonymity check on anonymous expansion
    anon_tex = resolve_ifanonymous(tex_no_comments, anonymous=True)
    anon_low = anon_tex.lower()
    for bad in ANONYMOUS_FORBIDDEN_STRINGS:
        if bad in anon_low:
            errors.append(f"Double-blind anonymity leak in anonymous build: found {bad!r}")
    if "anonymous authors" not in anon_low:
        errors.append("Anonymous build must include 'Anonymous Authors' header.")

    # 5. Zero private-test leakage across paper/main.tex, docs/PAPER.md, docs/PAPER.ja.md, docs/BENCHMARK_SPEC.md
    for doc_path in (
        tex_path,
        REPO_ROOT / "docs/PAPER.md",
        REPO_ROOT / "docs/PAPER.ja.md",
        REPO_ROOT / "docs/BENCHMARK_SPEC.md",
    ):
        if doc_path.exists():
            txt = doc_path.read_text(encoding="utf-8")
            for tok in LEAK_FORBIDDEN_TOKENS:
                if tok in txt:
                    errors.append(f"Forbidden private-test token {tok!r} found in {doc_path.relative_to(REPO_ROOT)}")

    # 6. Makefile targets check
    mk_text = mk_path.read_text(encoding="utf-8")
    for target in ("paper:", "paper-anon:"):
        if target not in mk_text:
            errors.append(f"Missing target {target!r} in paper/Makefile")

    return {
        "passed": len(errors) == 0,
        "citations_verified": len(cited_keys),
        "figures_verified": len(graphics),
        "inputs_verified": len(input_files),
        "errors": errors,
    }


def main() -> int:
    res = validate_paper()
    print(json.dumps(res, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Static LaTeX syntax, BibTeX metadata, cross-reference, asset, anonymity, and zero-leak checker."""

from __future__ import annotations

import json
import re
from collections import Counter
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
    "sample30_truth",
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


def check_unescaped_underscores(src: str, filename: str) -> list[str]:
    """Detect stray unescaped '_' in prose outside math, URLs, labels, refs, cites, paths, and verbatim."""
    # Remove environments where '_' is valid unescaped
    cleaned = re.sub(r"\\begin\{(equation\*?|align\*?|verbatim|lstlisting)\}.*?\\end\{\1\}", "", src, flags=re.DOTALL)
    cleaned = re.sub(r"\\\[.*?\\\]", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"\$\$.*?\$\$", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"(?<!\\)\$[^$\n]+?(?<!\\)\$", "", cleaned)
    # Remove command arguments where raw underscores are valid
    cleaned = re.sub(
        r"\\(?:label|ref|eqref|autoref|pageref|cite[a-zA-Z]*\*?|url|href|input|include|includegraphics|texttt|verb\*?|begin|end)(?:\[[^\]]*\])*\{[^}]*\}",
        "",
        cleaned,
    )
    cleaned = re.sub(r"\\_", "", cleaned)
    errors: list[str] = []
    for lineno, line in enumerate(cleaned.splitlines(), 1):
        if "_" in line:
            errors.append(f"Possible unescaped underscore in {filename}:{lineno}: {line.strip()[:90]}")
            if len(errors) >= 10:
                break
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

    # 1. Brace, environment balance, and unescaped underscore checks on main.tex and \input files
    errors.extend(check_balanced_braces(tex_no_comments))
    errors.extend(check_balanced_environments(tex_no_comments))
    errors.extend(check_unescaped_underscores(tex_no_comments, "paper/main.tex"))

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
            errors.extend(check_unescaped_underscores(sub, f"paper/{rel}"))
            combined_tex += "\n" + sub

    for m in re.finditer(r"\\begin\{tabular\}.*?\\end\{tabular\}", combined_tex, flags=re.DOTALL):
        if "$$" in m.group(0):
            errors.append("Adjacent '$$' detected inside tabular environment (breaks pdflatex math mode).")
            break

    # 2. Cross-reference & duplicate-label integrity
    labels = re.findall(r"\\label\{([^}]+)\}", combined_tex)
    dup_labels = sorted(k for k, c in Counter(labels).items() if c > 1)
    if dup_labels:
        errors.append(f"Duplicate LaTeX \\label(s): {dup_labels}")
    label_set = set(labels)
    refs = re.findall(r"\\(?:ref|eqref|autoref)\{([^}]+)\}", combined_tex)
    unresolved_refs = sorted(set(refs) - label_set)
    if unresolved_refs:
        errors.append(f"Unresolved LaTeX \\ref(s): {unresolved_refs}")
    fig_labels = {lbl for lbl in label_set if lbl.startswith("fig:")}
    unreferenced_figs = sorted(fig_labels - set(refs))
    if unreferenced_figs:
        errors.append(f"Figure label(s) never referenced in text: {unreferenced_figs}")

    # 3. Verify all \includegraphics assets exist
    graphics = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", combined_tex)
    for g in graphics:
        if not (PAPER_DIR / g).exists():
            errors.append(f"Missing figure file referenced by \\includegraphics: {g}")

    # 4. Verify all BibTeX citations resolve and contain no placeholder author entries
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

    # 5. Double-blind anonymity check on anonymous expansion
    anon_tex = resolve_ifanonymous(tex_no_comments, anonymous=True)
    anon_low = anon_tex.lower()
    for bad in ANONYMOUS_FORBIDDEN_STRINGS:
        if bad in anon_low:
            errors.append(f"Double-blind anonymity leak in anonymous build: found {bad!r}")
    if "anonymous authors" not in anon_low:
        errors.append("Anonymous build must include 'Anonymous Authors' header.")

    # 6. Zero private-test leakage across documentation & paper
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

    # 7. Makefile targets check
    mk_text = mk_path.read_text(encoding="utf-8")
    for target in ("paper:", "paper-anon:"):
        if target not in mk_text:
            errors.append(f"Missing target {target!r} in paper/Makefile")

    return {
        "passed": len(errors) == 0,
        "citations_verified": len(cited_keys),
        "labels_verified": len(label_set),
        "refs_verified": len(set(refs)),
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

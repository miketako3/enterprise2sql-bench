#!/usr/bin/env python3
"""Generate or verify SHA256SUMS for public Enterprise2SQL-Bench artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUMS_FILE = REPO_ROOT / "SHA256SUMS"

TRACKED_ARTIFACT_PATTERNS: tuple[str, ...] = (
    "LICENSE",
    "NOTICE",
    "requirements-lock.txt",
    "data/*.json",
    "data/*.jsonl",
    "data/eval_v4/*.json",
    "data/eval_v4/EVALUATION_REPORT.md",
    "data/eval_v4/preds/*.jsonl",
    "data/eval_v4/reports/*.json",
    "assets/*.png",
    "paper/tables/*.tex",
    "paper/figures/*.pdf",
    "paper/figures/*.png",
)


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def collect_tracked_files(root: Path) -> list[Path]:
    paths: set[Path] = set()
    for pat in TRACKED_ARTIFACT_PATTERNS:
        for p in root.glob(pat):
            if not p.is_file():
                continue
            low = p.name.lower()
            if "private" in low or "ground_truth" in low:
                raise ValueError(f"Forbidden private artifact detected: {p}")
            paths.add(p)
    return sorted(paths, key=lambda p: p.relative_to(root).as_posix())


def generate_checksums(root: Path = REPO_ROOT, sums_file: Path = DEFAULT_SUMS_FILE) -> dict[str, str]:
    files = collect_tracked_files(root)
    digests: dict[str, str] = {}
    lines: list[str] = []
    for p in files:
        rel = p.relative_to(root).as_posix()
        digest = sha256_file(p)
        digests[rel] = digest
        lines.append(f"{digest}  {rel}")
    sums_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return digests


def verify_checksums(
    root: Path = REPO_ROOT,
    sums_file: Path = DEFAULT_SUMS_FILE,
    strict_completeness: bool = True,
) -> dict[str, Any]:
    if not sums_file.exists():
        return {"passed": False, "checked": 0, "errors": [f"Checksum file not found: {sums_file}"]}

    errors: list[str] = []
    checked = 0
    seen_paths: set[str] = set()
    root_resolved = root.resolve()
    for line_no, raw in enumerate(sums_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            errors.append(f"Line {line_no}: malformed SHA256SUMS entry: {raw!r}")
            continue
        expected, rel_path = parts[0].strip(), parts[1].strip()
        if "private" in rel_path.lower() or "ground_truth" in rel_path.lower():
            errors.append(f"Line {line_no}: forbidden private path in SHA256SUMS: {rel_path}")
            continue
        rel_obj = Path(rel_path)
        if rel_obj.is_absolute():
            errors.append(f"Line {line_no}: absolute path prohibited in SHA256SUMS: {rel_path}")
            continue
        target = (root_resolved / rel_obj).resolve()
        if not target.is_relative_to(root_resolved):
            errors.append(f"Line {line_no}: path traversal prohibited in SHA256SUMS: {rel_path}")
            continue
        norm_rel = target.relative_to(root_resolved).as_posix()
        if norm_rel in seen_paths:
            errors.append(f"Line {line_no}: duplicate SHA256SUMS entry: {norm_rel}")
            continue
        seen_paths.add(norm_rel)
        checked += 1
        if not target.exists():
            errors.append(f"MISSING: {rel_path}")
            continue
        actual = sha256_file(target)
        if actual != expected:
            errors.append(f"MISMATCH: {rel_path} (expected {expected[:12]}..., got {actual[:12]}...)")

    if strict_completeness:
        expected_tracked = {p.resolve().relative_to(root_resolved).as_posix() for p in collect_tracked_files(root_resolved)}
        untracked = sorted(expected_tracked - seen_paths)
        for rel in untracked:
            errors.append(f"UNTRACKED: {rel} is missing from {sums_file.name}")

    return {
        "passed": len(errors) == 0 and checked > 0,
        "checked": checked,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify or regenerate SHA256SUMS.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root directory")
    parser.add_argument("--sums-file", default=str(DEFAULT_SUMS_FILE), help="Path to SHA256SUMS")
    parser.add_argument("--generate", action="store_true", help="Regenerate SHA256SUMS from tracked public artifacts")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    root = Path(args.root)
    sums_file = Path(args.sums_file)

    if args.generate:
        digests = generate_checksums(root=root, sums_file=sums_file)
        if args.as_json:
            print(json.dumps({"generated": len(digests), "sums_file": str(sums_file)}, indent=2))
        else:
            print(f"Generated {sums_file} ({len(digests)} files).")
        return 0

    res = verify_checksums(root=root, sums_file=sums_file)
    if args.as_json:
        print(json.dumps(res, indent=2))
    else:
        status = "PASS" if res["passed"] else "FAIL"
        print(f"Checksum verification: {status} ({res['checked']} files checked)")
        for err in res["errors"]:
            print(f"  [ERROR] {err}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Replay three review-feedback prototypes on historical source without running it.

Run from the repository root with ``python -m scripts.eval.replay_review_feedback_checks``.
The exit-code experiment uses only the derive split. Results for the two Python
experiments include both splits. These prototypes are not production checks.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
# Support direct script entry points without an editable project install.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validation.io_portability_rules import scan_source  # noqa: E402

CASES = ROOT / "evals" / "review-feedback-90d" / "replay-cases.jsonl"
WINDOW = 3
SHA = re.compile(r"[a-f0-9]{40}")
HUNK = re.compile(r"^@@ .*? \+(\d+)(?:,(\d+))? @@", re.M)
BASELINE_DIGESTS = {
    "src/claude/skills/technical-writing/scripts/same_pr.py": (
        "f8b2789974ad6a351ae0780fc9392d8ea0456f8b162d4ac80e5b20b1508e3969"
    ),
    "scripts/validation/io_portability_rules.py": (
        "799b9ac524d3da9db268b3861ab864a9cb5afcf5212e5076af6a8358cce3395b"
    ),
}


def check_baseline() -> None:
    for path, expected in BASELINE_DIGESTS.items():
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"baseline checker changed: {path}")


def _doc_checker() -> ModuleType:
    """Use the same-pr checker from this checkout, never from a reviewed revision."""
    import importlib

    return importlib.import_module("src.claude.skills.technical-writing.scripts.same_pr")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    ).stdout


def source(sha: str, path: str) -> str:
    rel = PurePosixPath(path)
    if not SHA.fullmatch(sha) or rel.is_absolute() or ".." in rel.parts:
        raise ValueError("expected a full commit SHA and a relative tree path")
    return git("show", f"{sha}:{path}")


def isolation_lines(text: str) -> list[int]:
    """Prototype A: direct module-level calls that change Python's import path."""
    return [
        stmt.lineno
        for stmt in ast.parse(text).body
        if isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Call)
        and isinstance(stmt.value.func, ast.Attribute)
        and stmt.value.func.attr in {"insert", "append", "extend"}
        and ast.unparse(stmt.value.func.value) == "sys.path"
    ]


def _file_error_only(handlers: list[ast.ExceptHandler]) -> bool:
    catches = {
        name.id
        for handler in handlers
        if handler.type is not None
        for name in ast.walk(handler.type)
        if isinstance(name, ast.Name)
    }
    if any(handler.type is None for handler in handlers):
        return False
    if catches & {"UnicodeDecodeError", "UnicodeError", "ValueError", "Exception", "BaseException"}:
        return False
    return bool(catches & {"OSError", "FileNotFoundError", "PermissionError", "IOError"})


def _text_reads(body: list[ast.stmt]) -> list[ast.Call]:
    return [
        call
        for stmt in body
        for call in ast.walk(stmt)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "read_text"
    ]


def read_handler_spans(text: str) -> list[tuple[int, int]]:
    """Prototype B: read_text calls in a try with an incomplete exception list."""
    result: list[tuple[int, int]] = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Try) or not _file_error_only(node.handlers):
            continue
        reads = _text_reads(node.body)
        if reads:
            result.extend((call.lineno, call.end_lineno or call.lineno) for call in reads)
            result.extend((handler.lineno, handler.lineno) for handler in node.handlers)
    return result


def near(line: int, spans: list[tuple[int, int]]) -> bool:
    return any(lo - WINDOW <= line <= hi + WINDOW for lo, hi in spans)


def exit_code_hits(row: dict[str, Any], text: str) -> tuple[bool, bool]:
    """Prototype C: pair a touched exit-code table with explicit unchanged scripts."""
    checker = _doc_checker()
    path, sha, base = row["path"], row["commit"], row["merge_base"]
    if not SHA.fullmatch(base):
        raise ValueError("expected a full merge-base SHA")
    diff = git("diff", "--no-renames", "--unified=0", base, sha, "--", path)
    ranges = []
    for match in HUNK.finditer(diff):
        start, count = int(match[1]), int(match[2] or 1)
        # A deletion touches the two new-side neighbors; a leading deletion starts at line 1.
        ranges.append([start, start + count - 1] if count else [max(start, 1), start + 1])
    prose = checker._expand_exit_table(path, text, checker.classify_file(path, text, ranges)[0])
    touched = {claim.line for claim in prose}
    sources = {path: text}
    references = {}
    for name in git(
        "diff", "--name-only", "--no-renames", "--diff-filter=ACMRT", base, sha, "--", "*.py"
    ).splitlines():
        sources[name] = source(sha, name)
    for mention in sorted(set(checker._SCRIPT_MENTION.findall(text))):
        try:
            references[mention] = source(sha, mention)
        except (subprocess.CalledProcessError, ValueError):
            continue  # not an explicit existing tree path
    # CodeIndex intentionally tolerates SyntaxError. In a scored replay missing
    # AST facts are unavailable evidence, not a miss.
    for name, python_text in {**references, **sources}.items():
        if name.endswith(".py"):
            ast.parse(python_text, filename=name)
    baseline = checker.check_exit_codes(path, text, touched, checker.CodeIndex(sources))
    candidate = checker.check_exit_codes(
        path, text, touched, checker.CodeIndex({**references, **sources})
    )

    def hits(findings: list[dict[str, Any]]) -> bool:
        return any(abs(finding["prose"]["line"] - row["line"]) <= WINDOW for finding in findings)

    return hits(baseline), hits(candidate)


def replay(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    result: dict[str, Counter[str]] = {}
    for row in rows:
        pattern = row["pattern"]
        if pattern == "exit-code-doc-drift" and row["split"] == "heldout":
            continue
        if pattern not in {"sys-path-leak", "oserror-only-read-handler", "exit-code-doc-drift"}:
            raise ValueError(f"unknown replay pattern: {pattern}")
        counts = result.setdefault(f"{pattern}.{row['split']}", Counter())
        counts["rows"] += 1
        try:
            text = source(row["commit"], row["path"])
            line = row["line"]
            if pattern == "exit-code-doc-drift":
                baseline, candidate = exit_code_hits(row, text)
            else:
                spans = (
                    [(n, n) for n in isolation_lines(text)]
                    if pattern == "sys-path-leak"
                    else read_handler_spans(text)
                )
                baseline = near(
                    line,
                    [(v.line, max(v.line, v.end_line)) for v in scan_source(row["path"], text)],
                )
                candidate = near(line, spans)
            counts["baseline_hits"] += baseline
            counts["candidate_hits"] += candidate
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, SyntaxError):
            counts["unavailable"] += 1
    return {key: dict(sorted(counts.items())) for key, counts in sorted(result.items())}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=CASES)
    args = parser.parse_args()
    try:
        check_baseline()
        rows = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines()]
        results = replay(rows)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2))
    return int(any(counts.get("unavailable", 0) for counts in results.values()))


if __name__ == "__main__":
    sys.exit(main())

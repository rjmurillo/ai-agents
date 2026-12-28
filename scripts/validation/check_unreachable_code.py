#!/usr/bin/env python3
"""Blocking gate: no statement may follow a terminator in the same block.

A statement placed after ``return``, ``raise``, ``continue``, or ``break``
in the same block never executes. Ruff, mypy, pytest, and the push gate all
passed a change that carried one; it was found by hand afterwards (issue #3874).

The repository has zero unreachable statements today, so this gate adds no
backfill burden.

Scope: first-party ``.py`` files tracked by git. The gate skips ``.venv``,
``node_modules``, ``.git``, ``site-packages``, and other non-source trees.

Cost: parsing every file took most of the pre-push time limit. The gate now keeps
the digests of source it found clean in the user's cache, and parses only source
it has not seen. It reads and hashes every file in every run, so the scope and the
verdict do not depend on the cache. Only clean source is stored: a missing, damaged,
or outdated cache matches nothing, and the source is parsed again.

Exit codes (ADR-035):
    0 - Success (no unreachable statements found)
    1 - Logic error (one or more unreachable statements found)
    2 - Config error (invalid repository root)
"""

from __future__ import annotations

import ast
import hashlib
import os
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.validation.host_headroom import cache_home

# Read at import: pre_pr.py scans minutes later, and an edit in between must not make the
# results of the loaded checker look like those of the new one.
_CHECKER_SOURCE = Path(__file__).read_bytes()

_TERMINATORS = (ast.Return, ast.Raise, ast.Continue, ast.Break)

# At 65 bytes each, about 3 MB. One checkout needs about 5,400 digests (2026-12-28).
_MAX_CACHED_DIGESTS = 50_000
# A run that the hook's time limit stops keeps the results it saved, so the next one finishes.
_SAVE_EVERY = 500


class ScanError(RuntimeError):
    """Raised when the gate cannot inspect its declared source corpus."""


def _clean_git_env() -> dict[str, str]:
    """Return the process environment without ambient Git repository pointers."""
    return {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}


def _tracked_python_files(repo_root: Path) -> list[Path]:
    """Return tracked ``*.py`` files via ``git ls-files``."""
    try:
        result = subprocess.run(
            [
                "git",
                "ls-files",
                "-z",
                "--cached",
                "*.py",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env=_clean_git_env(),
        )
    except OSError as exc:
        raise ScanError(f"git could not list Python files: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or f"git exited {result.returncode}"
        raise ScanError(f"git could not list Python files: {detail}")

    files = [repo_root / entry for entry in result.stdout.split("\0") if entry]
    if not files:
        raise ScanError("git reported zero tracked Python files")
    # A tracked file link (ADR-119 decision 14: .claude/lib/paths.py) is scanned
    # through its tracked target. A link to anything else stays in the list and
    # fails the regular-file check in scan.
    tracked = {path.resolve() for path in files if not path.is_symlink()}
    return [
        path for path in files if not (path.is_symlink() and _link_target_is_tracked(path, tracked))
    ]


def _link_target_is_tracked(link: Path, tracked: set[Path]) -> bool:
    """Return whether ``link`` resolves to one of the tracked real files."""
    return link.resolve() in tracked


def _nested_statement_blocks(statement: ast.stmt) -> Iterator[list[ast.stmt]]:
    """Yield executable child blocks without entering nested definitions."""
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return
    for attribute in ("body", "orelse", "finalbody"):
        block = getattr(statement, attribute, None)
        if isinstance(block, list) and all(isinstance(item, ast.stmt) for item in block):
            yield block
    for handler in getattr(statement, "handlers", ()):
        yield handler.body
    for case in getattr(statement, "cases", ()):
        yield case.body


def _find_in_block(
    statements: list[ast.stmt],
    path: Path,
    function_name: str,
) -> list[tuple[Path, str, int]]:
    """Find unreachable statements in this block and its executable child blocks."""
    findings = [
        (path, function_name, statements[index + 1].lineno)
        for index in range(len(statements) - 1)
        if isinstance(statements[index], _TERMINATORS)
    ]
    for statement in statements:
        for block in _nested_statement_blocks(statement):
            findings.extend(_find_in_block(block, path, function_name))
    return findings


def _cache_file() -> Path | None:
    """Locate the cache.

    Returns:
        Its path, or ``None`` for a user without a home folder, who gets full scans.
    """
    try:
        return cache_home(os.environ) / "unreachable-code-clean-digests"
    except RuntimeError:
        return None


def _digest_seed() -> bytes:
    """Hash what a verdict depends on besides the source: this checker and this Python.

    ``-W error`` and the limit on integer digits each turn some source into a ``SyntaxError``,
    so the Python's settings count too.

    Returns:
        The bytes that start every digest.
    """
    python = repr((sys.version, sys.flags, sys.warnoptions))
    return hashlib.sha256(python.encode() + _CHECKER_SOURCE).digest()


def _digest(seed: bytes, path: Path, source: bytes) -> str:
    """Name one verdict in the cache.

    A warning filter can name one file, so equal source can then differ by path.
    The NUL, which no path can hold, keeps the path and the source apart.

    Returns:
        The digest of ``source``, and of ``path`` too when a warning filter is set.
    """
    scope = os.fsencode(path) + b"\0" if sys.warnoptions else b""
    return hashlib.sha256(seed + scope + source).hexdigest()


def _read_clean_digests(cache_file: Path | None) -> set[str]:
    """Read the cache.

    Returns:
        The stored digests, or none when the cache cannot be read.
    """
    if cache_file is None or not cache_file.is_file():
        return set()
    try:
        return set(cache_file.read_text(encoding="ascii").splitlines())
    except (OSError, UnicodeDecodeError):
        return set()


def _write_clean_digests(cache_file: Path | None, known: set[str], clean: set[str]) -> None:
    """Add ``clean`` to the cache in one step. A failure costs only the time of the next run."""
    if cache_file is None or clean <= known:
        return
    merged = known | clean
    digests = merged if len(merged) <= _MAX_CACHED_DIGESTS else clean
    try:
        _replace_file(cache_file, "\n".join(sorted(digests)))
    except OSError as exc:
        print(f"note: unreachable-code cache not saved: {exc}", file=sys.stderr)


def _replace_file(target: Path, text: str) -> None:
    """Write ``target`` in one step. An error leaves no temporary file behind; a kill can."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="ascii", dir=target.parent, prefix=target.name, delete_on_close=False
    ) as handle:
        handle.write(text)
        handle.close()
        Path(handle.name).replace(target)


def find_in_source(source: bytes, path: Path) -> list[tuple[Path, str, int]]:
    """Find unreachable statements in every function of one file.

    Returns:
        ``(file, function_name, lineno)`` for each.
    """
    tree = ast.parse(source.decode("utf-8"), filename=str(path))
    findings: list[tuple[Path, str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            findings.extend(_find_in_block(node.body, path, node.name))
    return findings


def scan(repo_root: Path) -> tuple[list[tuple[Path, str, int]], int]:
    """Return ``(file, function_name, lineno)`` for each unreachable statement.

    A statement is unreachable when it follows a ``return``, ``raise``,
    ``continue``, or ``break`` within the same block of a function body.
    Only the immediately following statement is reported to avoid redundant
    cascaded hits.
    """
    files = _tracked_python_files(repo_root)
    findings: list[tuple[Path, str, int]] = []
    seed = _digest_seed()
    cache_file = _cache_file()
    known = _read_clean_digests(cache_file)
    clean: set[str] = set()
    parsed = 0
    for path in files:
        try:
            mode = path.stat(follow_symlinks=False).st_mode
        except OSError as exc:
            raise ScanError(f"Python source is missing: {path}") from exc
        if not stat.S_ISREG(mode):
            raise ScanError(f"Python source is not a regular file: {path}")
        try:
            source = path.read_bytes()
            digest = _digest(seed, path, source)
            cached = digest in known or digest in clean
            found = [] if cached else find_in_source(source, path)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            raise ScanError(f"could not analyze Python source {path}: {exc}") from exc
        if found:
            findings.extend(found)
        else:
            clean.add(digest)
        parsed += not cached
        if not cached and parsed % _SAVE_EVERY == 0:
            _write_clean_digests(cache_file, known, clean)
    _write_clean_digests(cache_file, known, clean)
    return findings, len(files)


def find_unreachable_statements(repo_root: Path) -> list[tuple[Path, str, int]]:
    """Return ``(file, function_name, lineno)`` for each unreachable statement."""
    return scan(repo_root)[0]


def validate_unreachable_code(repo_root: Path) -> bool:
    """Return ``True`` when no unreachable statements are found, ``False`` otherwise."""
    if not repo_root.is_dir():
        raise ScanError(f"repository root not found: {repo_root}")

    findings, scanned_files = scan(repo_root)
    if not findings:
        print(
            f"check_unreachable_code: OK. Scanned {scanned_files} Python file(s); "
            "0 unreachable statements."
        )
        return True

    for path, func_name, lineno in findings:
        print(
            f"  unreachable: {path}:{lineno} in {func_name}()",
            file=sys.stderr,
        )
    print(
        f"\n{len(findings)} unreachable statement(s) found in "
        f"{scanned_files} Python file(s). "
        "Remove code after return/raise/continue/break.",
        file=sys.stderr,
    )
    return False


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1:
        print("error: expected at most one repository root", file=sys.stderr)
        return 2
    repo_root = Path(args[0]).resolve() if args else Path.cwd()
    try:
        return 0 if validate_unreachable_code(repo_root) else 1
    except ScanError as exc:
        print(f"error: unreachable-code scan did not run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

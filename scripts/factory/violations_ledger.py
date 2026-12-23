"""Check the factory violation ledger.

The ledger at ``.project-toolkit/factory/violations.yaml`` records repeated
factory failures. Its closure rule is the reason this check exists: a fix that
lives only in prose does not close a violation. The schema next to the ledger
makes a ``closed`` entry name at least one ``enforcement`` path and a PR of
this repository in ``closed_by``. This module adds the checks a schema cannot
make: ids run from V001 with no gap; every path is a regular file inside the
checkout; every enforcement path is a pytest module under ``tests/`` that
pytest collects, other than the ledger's own test, that defines a test and
names its violation ID in code, not in a comment; every rule anchor is a
heading of a CommonMark file; and every date is a real calendar date.

The check runs offline. It cannot tell that the ``closed_by`` PR merged or
that a test asserts the rule it names; review checks those. The ledger test
pins the entry count, so deleting the last entry fails CI.

Usage::

    uv run python -m scripts.factory.violations_ledger [--ledger PATH] [--repo-root DIR]

Exit codes: 0 the ledger is valid, 1 the ledger breaks a rule, 2 the ledger
or its schema cannot be read or parsed.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

import yaml
from jsonschema import Draft202012Validator
from markdown_it import MarkdownIt

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LEDGER = REPO_ROOT / ".project-toolkit/factory/violations.yaml"
SCHEMA_PATH = REPO_ROOT / ".project-toolkit/factory/violations.schema.json"

# CI runs every pytest module that pytest collects under tests/ on every PR,
# so a test module is the one enforcement path the check can prove runs. A hook, workflow, or script
# closes a violation through the test that covers it.
TEST_MODULE = re.compile(r"^tests/(?:[^/]+/)*test_[^/]+\.py$")
# pytest's default norecursedirs; pyproject.toml does not override it. pytest
# never collects a module under a directory these match, so it cannot enforce.
SKIPPED_DIRS = ("*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules", "venv", "{arch}")
# pyproject.toml python_functions and python_classes.
TEST_FUNCTION = "test_*"
TEST_CLASS = "Test*"
SCOPES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
# The ledger's own test names every violation ID in fixtures, so it can never
# stand in as the enforcement for one.
SELF_CHECKS = frozenset({"tests/factory/test_violations_ledger.py"})


class Occurrence(TypedDict):
    """One dated occurrence of a violation."""

    date: str
    evidence: str
    refs: list[str]
    count: NotRequired[int]


class Violation(TypedDict):
    """One ledger entry, after the schema accepts it."""

    id: str
    title: str
    rule: str
    status: str
    occurrences: list[Occurrence]
    prose_fix: list[str]
    enforcement: list[str]
    closed_by: NotRequired[str]


class Ledger(TypedDict):
    """The whole ledger document."""

    schema: str
    violations: list[Violation]


def is_enforcement(path: str) -> bool:
    """Tell whether ``path`` can enforce a fix: a pytest module, not the ledger check.

    Args:
        path: A repository-relative path.

    Returns:
        True for a ``tests/**/test_*.py`` module that pytest collects, other
        than the ledger's own test.
    """
    folders = path.split("/")[1:-1]
    skipped = any(fnmatch.fnmatchcase(f, pattern) for f in folders for pattern in SKIPPED_DIRS)
    return TEST_MODULE.match(path) is not None and not skipped and path not in SELF_CHECKS


def ties_test(vid: str, source: str) -> bool:
    """Tell whether Python ``source`` defines a test and names ``vid`` in code.

    Args:
        vid: A violation ID such as ``V001``.
        source: Python source text.

    Returns:
        True when the module defines a test pytest collects (a top-level
        ``test_*`` function, or a ``Test*`` class with a ``test_*`` method)
        and a string literal or an identifier holds the ID, in any case, with
        no digit after it. Comments and docstrings do not count, and source
        that does not parse ties nothing.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    mention = re.compile(rf"{vid}(?!\d)", re.IGNORECASE)
    named = any(mention.search(text) for text in _code_texts(tree))
    return named and any(_is_test(node) for node in tree.body)


def _code_texts(tree: ast.Module) -> list[str]:
    docstrings = {
        id(cast("ast.Expr", node.body[0]).value)
        for node in ast.walk(tree)
        if isinstance(node, SCOPES) and ast.get_docstring(node, clean=False) is not None
    }
    texts: list[str] = []
    for node in ast.walk(tree):
        match node:
            case ast.Constant(value=str() as text) if id(node) not in docstrings:
                texts.append(text)
            case ast.Name(id=text) | ast.Attribute(attr=text) | ast.arg(arg=text):
                texts.append(text)
            case (
                ast.FunctionDef(name=text)
                | ast.AsyncFunctionDef(name=text)
                | ast.ClassDef(name=text)
            ):
                texts.append(text)
    return texts


def _is_test(node: ast.stmt) -> bool:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return fnmatch.fnmatchcase(node.name, TEST_FUNCTION)
    return (
        isinstance(node, ast.ClassDef)
        and fnmatch.fnmatchcase(node.name, TEST_CLASS)
        and any(_is_test(member) for member in node.body)
    )


def _anchors(markdown: str) -> set[str]:
    tokens = MarkdownIt("commonmark").parse(markdown)
    return {
        _slug(tokens[n + 1].content)
        for n, token in enumerate(tokens)
        if token.type == "heading_open"
    }


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 _-]", "", heading.lower()).replace(" ", "-")


def _contained(repo_root: Path, path: str) -> str | None:
    """Resolve ``path`` inside the checkout.

    Returns:
        The repository-relative POSIX path, or None when the path is a
        symlink, leaves the checkout, or names no regular file.
    """
    candidate = repo_root / path
    root = repo_root.resolve()
    resolved = candidate.resolve()
    inside = resolved.is_relative_to(root) and resolved.is_file()
    return resolved.relative_to(root).as_posix() if inside and not candidate.is_symlink() else None


def _rule_errors(entry: Violation, repo_root: Path) -> list[str]:
    path, _, anchor = entry["rule"].partition("#")
    real = _contained(repo_root, path)
    if not real or Path(real).suffix != ".md":
        return [f"{entry['id']}: rule file {path} is not a Markdown file inside the checkout"]
    slugs = _anchors((repo_root / real).read_text(encoding="utf-8"))
    unknown = [anchor] if anchor and anchor not in slugs else []
    return [f"{entry['id']}: rule anchor #{a} is not a heading in {path}" for a in unknown]


def _date_errors(entry: Violation) -> list[str]:
    errors: list[str] = []
    for number, occurrence in enumerate(entry["occurrences"], start=1):
        try:
            date.fromisoformat(occurrence["date"])
        except ValueError:
            errors.append(
                f"{entry['id']} occurrence {number}: {occurrence['date']} is not a calendar date"
            )
    return errors


def _path_errors(entry: Violation, repo_root: Path) -> list[str]:
    vid = entry["id"]
    paths = [*entry["prose_fix"], *entry["enforcement"]]
    resolved = {p: _contained(repo_root, p) for p in paths}
    errors = [
        f"{vid}: path {p} is not a regular file inside the checkout"
        for p in paths
        if not resolved[p]
    ]
    checks = [(p, real) for p in entry["enforcement"] if (real := resolved[p])]
    errors += [
        f"{vid}: enforcement path {p} is not a pytest module under tests/"
        " that pytest collects, other than the ledger check"
        for p, real in checks
        if not is_enforcement(real)
    ]
    errors += [
        f"{vid}: enforcement path {p} does not define a test and name {vid} in code"
        for p, real in checks
        if is_enforcement(real)
        and not ties_test(vid, (repo_root / real).read_text(encoding="utf-8"))
    ]
    return errors


def schema_errors(document: Json, schema: Json) -> list[str]:
    """Return one message per schema violation, sorted by location.

    Args:
        document: The parsed ledger.
        schema: The parsed JSON schema.

    Returns:
        Messages that name the failing location and the reason.
    """
    validator = Draft202012Validator(schema)
    located = [
        ("/".join(str(part) for part in e.absolute_path), e.message)
        for e in validator.iter_errors(document)
    ]
    return [f"{where or 'ledger'}: {message}" for where, message in sorted(located)]


def validate(document: Json, schema: Json, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return every rule the ledger breaks; an empty list means it is valid.

    Args:
        document: The parsed ledger.
        schema: The parsed JSON schema.
        repo_root: The checkout that rule, prose, and enforcement paths resolve against.

    Returns:
        One message per broken rule.
    """
    # Semantic checks read typed fields, so they run only on a ledger the schema accepts.
    return schema_errors(document, schema) or _semantic_errors(cast("Ledger", document), repo_root)


def _semantic_errors(ledger: Ledger, repo_root: Path) -> list[str]:
    ids = [entry["id"] for entry in ledger["violations"]]
    expected = [f"V{number:03d}" for number in range(1, len(ids) + 1)]
    # A gap means an entry was deleted; history stays in the ledger, closed or open.
    errors = [] if ids == expected else [f"ledger: ids must run {', '.join(expected)} in order"]
    for entry in ledger["violations"]:
        errors += (
            _rule_errors(entry, repo_root) + _date_errors(entry) + _path_errors(entry, repo_root)
        )
    return errors


def load(path: Path) -> Json:
    """Parse a YAML or JSON file.

    Args:
        path: The file to read.

    Returns:
        The parsed document.
    """
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return cast("Json", json.loads(text))
    return cast("Json", yaml.safe_load(text))


def main(argv: list[str] | None = None) -> int:
    """Check the ledger and print each broken rule.

    Args:
        argv: Command-line arguments, without the program name.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description="Check the factory violation ledger.")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        document = load(args.ledger)
        errors = validate(document, load(SCHEMA_PATH), args.repo_root)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(
            f"ERROR: cannot read the ledger, its schema, or a cited file: {error}", file=sys.stderr
        )
        return EXIT_CONFIG
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)
    if errors:
        return EXIT_LOGIC
    entries = cast("Ledger", document)["violations"]
    open_count = sum(entry["status"] == "open" for entry in entries)
    print(f"OK: {len(entries)} violation(s), {open_count} open")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

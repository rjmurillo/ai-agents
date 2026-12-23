"""Read and validate the factory violation ledger.

The ledger at ``.project-toolkit/factory/violations.yaml`` records repeated
factory failures. Its closure rule is the reason this check exists: a fix that
lives only in prose does not close a violation. The schema next to the ledger
makes a ``closed`` entry name an ``enforcement`` path, a PR of this
repository, and an evidence receipt. This module adds the checks a schema
cannot make: ids run from V001 with no gap; every path is a regular file
inside the checkout; every enforcement path is a pytest module under
``tests/`` that pytest collects, other than the ledger's own tests, that
defines a test and names its violation ID in code, not in a comment or a
docstring; every rule anchor is a heading outside HTML comments; and every
date is a real calendar date.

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
from jsonschema.exceptions import SchemaError
from markdown_it import MarkdownIt
from referencing import Registry
from referencing.exceptions import Unresolvable

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.hook_utilities.frontmatter_block import decode_frontmatter_yaml
from scripts.validation.md_anchors import anchors_in

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LEDGER = REPO_ROOT / ".project-toolkit/factory/violations.yaml"
SCHEMA_PATH = REPO_ROOT / ".project-toolkit/factory/violations.schema.json"

# CI runs every pytest module that pytest collects under tests/ on every PR,
# so a test module is the one enforcement path the check can prove runs. A
# hook, workflow, or script closes a violation through the test that covers it.
TEST_MODULE = re.compile(r"^tests/(?:[^/]+/)*test_[^/]*\.py$")
# pytest's default norecursedirs; pyproject.toml does not override it. pytest
# never collects a module under a directory these match, so it cannot enforce.
SKIPPED_DIRS = ("*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules", "venv", "{arch}")
# pyproject.toml python_functions and python_classes.
TEST_FUNCTION = "test_*"
TEST_CLASS = "Test*"
# pytest does not collect a test class that defines either of these.
CLASS_BLOCKERS = frozenset({"__init__", "__new__"})
UNITTEST_BASES = frozenset({"TestCase", "IsolatedAsyncioTestCase"})
# The ledger's own tests name every violation ID in fixtures, so they can never
# stand in as the enforcement for one.
SELF_CHECKS = frozenset(
    {"tests/factory/test_violations_ledger.py", "tests/factory/test_violations_replay.py"}
)


class Occurrence(TypedDict):
    """One dated occurrence of a violation."""

    date: str
    evidence: str
    refs: list[str]
    count: NotRequired[int]


class ClosureEvidence(TypedDict):
    """The passing run on the verified head of the fix PR."""

    head_sha: str
    run: str
    result: str


class Violation(TypedDict):
    """One ledger entry, after the schema accepts it."""

    id: str
    title: str
    rule: str
    status: str
    occurrences: list[Occurrence]
    structural_fix: str
    verification: str
    friction_key: NotRequired[str]
    prose_fix: list[str]
    enforcement: list[str]
    closed_by: NotRequired[str]
    closure_evidence: NotRequired[ClosureEvidence]


class Ledger(TypedDict):
    """The whole ledger document."""

    schema: str
    violations: list[Violation]


class LedgerError(ValueError):
    """The factory cannot use the violation ledger."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def is_enforcement(path: str) -> bool:
    """Tell whether ``path`` can enforce a fix: a pytest module, not the ledger tests.

    Args:
        path: A repository-relative path.

    Returns:
        True for a ``tests/**/test_*.py`` module that pytest collects, other
        than the ledger's own tests.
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
        ``test_*`` function that is not a fixture, a ``Test*`` class with a
        ``test_*`` method and no ``__init__`` or ``__new__``, or a ``unittest``
        ``TestCase`` subclass with a ``test`` method, none switched off by
        ``__test__`` here or on a base in the module, or skipped by an
        unconditional ``pytest.mark.skip``) and a string literal or an
        identifier holds the ID, in any case, with no letter or digit before it
        and no digit after it. Comments and string statements, docstrings
        included, do not count, and source that does not parse ties nothing.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    mention = re.compile(rf"(?<![a-z0-9]){vid}(?!\d)", re.IGNORECASE)
    named = any(mention.search(text) for text in _code_texts(tree))
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    collected = any(_is_test(node, classes) for node in tree.body)
    module_on = _collects(setting=_test_setting(tree.body)) and not _skipped(_marks(tree.body))
    return named and module_on and collected


def _code_texts(tree: ast.Module) -> list[str]:
    # A string that is a whole statement, a docstring or not, is prose.
    prose = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    texts: list[str] = []
    for node in ast.walk(tree):
        match node:
            case ast.Constant(value=str() as text) if id(node) not in prose:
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


def _is_test(node: ast.stmt, classes: dict[str, ast.ClassDef]) -> bool:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        fixture = any(_last_name(d) == "fixture" for d in node.decorator_list)
        named = fnmatch.fnmatchcase(node.name, TEST_FUNCTION)
        return named and not fixture and not _skipped(node.decorator_list)
    if not isinstance(node, ast.ClassDef) or not _collects(
        setting=_class_setting(node, classes, set())
    ):
        return False
    if _skipped([*node.decorator_list, *_marks(node.body)]):
        return False
    defs = [m for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)]
    # pytest's unittest collector takes any TestCase subclass and its test* methods.
    if _is_unittest(node, classes, set()):
        return any(m.name.startswith("test") and not _skipped(m.decorator_list) for m in defs)
    return (
        fnmatch.fnmatchcase(node.name, TEST_CLASS)
        and not {m.name for m in defs} & CLASS_BLOCKERS
        and any(_is_test(member, classes) for member in node.body)
    )


def _local_bases(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]
) -> tuple[list[ast.ClassDef], list[str]]:
    # Bases defined in this module, then the last names of the other bases.
    names = [_last_name(base) for base in node.bases]
    local = [classes[n] for n in names if n in classes and n not in seen]
    return local, [n for n in names if n not in classes]


def _class_setting(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]
) -> bool | None:
    # ``__test__`` as attribute lookup finds it: the class's own setting, else
    # the first local base, in declaration order, that sets one.
    own = _test_setting(node.body)
    if own is not None:
        return own
    seen = {*seen, node.name}
    local, _ = _local_bases(node, classes, seen)
    settings = (_class_setting(base, classes, seen) for base in local)
    return next((setting for setting in settings if setting is not None), None)


def _is_unittest(node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]) -> bool:
    seen = {*seen, node.name}
    local, outside = _local_bases(node, classes, seen)
    return bool(set(outside) & UNITTEST_BASES) or any(
        _is_unittest(base, classes, seen) for base in local
    )


def _last_name(expr: ast.expr) -> str:
    # The last dotted name, through a call: ``a.b(...)`` gives ``b``.
    target = expr.func if isinstance(expr, ast.Call) else expr
    match target:
        case ast.Attribute(attr=name) | ast.Name(id=name):
            return name
    return ""


def _skipped(marks: list[ast.expr]) -> bool:
    # An unconditional skip mark: the test never runs. skipif stays a guard.
    return any(_last_name(mark) == "skip" for mark in marks)


def _marks(body: list[ast.stmt]) -> list[ast.expr]:
    # The marks a module or class body sets through ``pytestmark``.
    marks: list[ast.expr] = []
    for stmt in body:
        match stmt:
            case (
                ast.Assign(targets=[ast.Name(id="pytestmark")], value=value)
                | ast.AnnAssign(target=ast.Name(id="pytestmark"), value=value)
            ) if value is not None:
                match value:
                    case ast.List(elts=elts) | ast.Tuple(elts=elts):
                        marks.extend(elts)
                    case _:
                        marks.append(value)
    return marks


def _collects(*, setting: bool | None) -> bool:
    # pytest collects unless ``__test__`` is set off; unset means on.
    return setting is None or setting


def _test_setting(body: list[ast.stmt]) -> bool | None:
    # The last ``__test__`` a module or class body sets: True when it stores a
    # plain truthy constant, False for any other value, None when unset.
    setting: bool | None = None
    for stmt in body:
        match stmt:
            case ast.Assign(targets=targets, value=value) if any(
                isinstance(t, ast.Name) and t.id == "__test__" for t in targets
            ):
                setting = isinstance(value, ast.Constant) and bool(value.value)
            case ast.AnnAssign(target=ast.Name(id="__test__"), value=value) if value is not None:
                setting = isinstance(value, ast.Constant) and bool(value.value)
    return setting


def _without_comments(markdown: str) -> str:
    """Blank every HTML comment block, as CommonMark reads it.

    A comment block runs to its closing marker or to the end of the file, and
    a marker inside a code fence is text, not a comment.

    Returns:
        The Markdown with each comment block's lines left empty.
    """
    # Split the way markdown-it numbers lines, so token maps line up.
    lines = re.sub(r"\r\n?", "\n", markdown).split("\n")
    for token in MarkdownIt("commonmark").parse(markdown):
        if (
            token.type == "html_block"
            and token.map
            and token.content.lstrip(" ").startswith("<!--")
        ):
            start, end = token.map
            lines[start:end] = [""] * (end - start)
    return "\n".join(lines)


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
    relative = _contained(repo_root, path)
    if relative is None:
        return [f"{entry['id']}: rule file {path} is not a regular file inside the checkout"]
    text = _without_comments((repo_root / relative).read_text(encoding="utf-8"))
    slugs = anchors_in(text)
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
    checks = [(p, real) for p in entry["enforcement"] if (real := resolved[p]) is not None]
    errors += [
        f"{vid}: enforcement path {p} is not a pytest module under tests/"
        " that pytest collects, other than the ledger tests"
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
    validator = Draft202012Validator(schema, registry=Registry())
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
    keys = [entry["friction_key"] for entry in ledger["violations"] if "friction_key" in entry]
    errors += [
        f"{key}: duplicate friction_key" for key in sorted({k for k in keys if keys.count(k) > 1})
    ]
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
    return cast("Json", decode_frontmatter_yaml(text, yaml))


def read_entries(path: Path = DEFAULT_LEDGER, repo_root: Path = REPO_ROOT) -> list[Violation]:
    """Read validated entries from the checkout, or raise ``LedgerError``.

    Returns:
        The incident, fix, and evidence records in ledger order.

    Raises:
        LedgerError: The ledger, schema, or a cited file is invalid or unreadable.
    """
    try:
        if path == DEFAULT_LEDGER:
            _check_checkout_file(path)
        document = load(path)
    except (OSError, ValueError, yaml.YAMLError) as error:
        message = f"cannot read factory violations ledger {path}: {error}"
        raise LedgerError(message, EXIT_CONFIG) from error
    schema = _read_schema()
    try:
        errors = validate(document, schema, repo_root)
    except Unresolvable as error:
        message = f"cannot read factory violations schema {SCHEMA_PATH}: unresolved reference"
        raise LedgerError(message, EXIT_CONFIG) from error
    except (OSError, ValueError) as error:
        message = f"cannot check files cited by factory violations ledger {path}: {error}"
        raise LedgerError(message, EXIT_CONFIG) from error
    if errors:
        message = f"invalid factory violations ledger {path}: " + " | ".join(errors)
        raise LedgerError(message, EXIT_LOGIC)
    return cast("Ledger", document)["violations"]


def _read_schema() -> Json:
    try:
        _check_checkout_file(SCHEMA_PATH)
        schema = load(SCHEMA_PATH)
        Draft202012Validator.check_schema(schema)
    except (OSError, ValueError, SchemaError) as error:
        message = f"cannot read factory violations schema {SCHEMA_PATH}: {error}"
        raise LedgerError(message, EXIT_CONFIG) from error
    return schema


def _check_checkout_file(path: Path) -> None:
    if _contained(REPO_ROOT, path.relative_to(REPO_ROOT).as_posix()) is None:
        message = "expected a regular file within the checkout"
        raise ValueError(message)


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
        entries = read_entries(args.ledger, args.repo_root)
    except LedgerError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return error.code
    open_count = sum(entry["status"] == "open" for entry in entries)
    print(f"OK: {len(entries)} violation(s), {open_count} open")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

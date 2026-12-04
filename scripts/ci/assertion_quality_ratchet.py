#!/usr/bin/env python3
"""Whole-tree test-quality count ratchet.

Static AST scan of tracked test modules under ``tests/``. It counts four
shapes of test that cost CI time and prove nothing new:

``test-no-assertion``
    A test function with no ``assert`` statement and no assertion call. An
    assertion call is one whose name, leading underscores dropped, starts with
    ``assert``, ``check``, ``verify``, or ``expect`` (but is not the
    ``subprocess`` helper ``check_output`` or ``check_call``), or is ``raises``,
    ``warns``, ``fail``, ``approx``, or ``deprecated_call``. Some are deliberate
    "does not raise" tests, so this count only blocks growth.
``test-literal-assertion``
    An ``assert`` whose expression uses literals only, such as
    ``assert True`` or ``assert "a" in "abc"``. It cannot fail for a reason
    in the code under test.
``test-mock-call-only``
    A test whose only assertions are ``Mock.assert_called*`` or
    ``assert_awaited*`` calls. It checks how the code calls its collaborator
    and not what the code returns or changes, so it mirrors the
    implementation.
``test-duplicate-body``
    A test with the same body (docstring excluded), decorators, and arguments
    as an earlier test in the same scope (same module, same class). Both bind
    the same names, so the copy runs the same code with the same inputs. Tests in different
    modules or classes are not compared, because the same text can bind
    different imports or class attributes there.

Each rule is a separate count, and no count can grow past its value at the
merge base. A change that fixes one offender may add one under the same rule;
it cannot trade one rule's offender for another's. On a regression the run
lists the offenders, the branch's changed files first. Stdlib only: this runs by path in CI.

Failure modes. The scan is static, so it can miss and it can over-count. A
helper named like an assertion (``check_state``) counts as one, so a test that
calls it and asserts nothing is not flagged: the no-assertion count is a lower
bound. Tests in ``*_test.py`` files, outside ``tests/``, or defined inside an
``if`` or ``try`` block are not scanned. Two tests with the same body can still
differ through a fixture that reads the test name. The ratchet only blocks
growth, so a miss lets a weak test in and never blocks a good one.

Exit codes (AGENTS.md contract):
    0 - ok (no count grew, or bootstrap)
    1 - regression (a count grew)
    2 - config error (no --base-ref, bad args)
    3 - external error (could not read files)
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.base_derived_ratchet import (
    EXIT_EXTERNAL,
    EXIT_OK,
    RuleCounts,
    build_parser,
    run,
)
from scripts.ci.count_ratchet import tracked_files

__all__ = [
    "DUPLICATE_BODY",
    "EXIT_EXTERNAL",
    "EXIT_OK",
    "LITERAL_ASSERTION",
    "MOCK_CALL_ONLY",
    "NO_ASSERTION",
    "RULES",
    "current_count",
    "list_violations",
    "violation_identity",
    "main",
    "scan",
    "scan_source",
]

_SCRIPT = "scripts/ci/assertion_quality_ratchet.py"

NO_ASSERTION = "test-no-assertion"
LITERAL_ASSERTION = "test-literal-assertion"
MOCK_CALL_ONLY = "test-mock-call-only"
DUPLICATE_BODY = "test-duplicate-body"
RULES = (NO_ASSERTION, LITERAL_ASSERTION, MOCK_CALL_ONLY, DUPLICATE_BODY)

_TEST_GLOBS = ("tests/**/test_*.py", "tests/test_*.py")
_ASSERTION_PREFIXES = ("assert", "check", "verify", "expect")
_ASSERTION_NAMES = frozenset({"raises", "warns", "fail", "approx", "deprecated_call"})
_NOT_ASSERTIONS = frozenset({"check_output", "check_call"})
_MOCK_ASSERT_PREFIXES = (
    "assert_called",
    "assert_not_called",
    "assert_any_call",
    "assert_has_calls",
    "assert_awaited",
    "assert_not_awaited",
    "assert_any_await",
    "assert_has_awaits",
)

_FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def _call_name(call: ast.Call) -> str:
    match call.func:
        case ast.Attribute(attr=name) | ast.Name(id=name):
            return name
        case _:
            return ""


def _literal_parts(node: ast.expr) -> list[ast.expr] | None:
    """The sub-expressions that must be literal too, or None for a non-literal node.

    Returns:
        The child expressions to check, empty for a constant, or None.
    """
    match node:
        case ast.Constant():
            return []
        case (
            ast.Tuple(elts=parts)
            | ast.List(elts=parts)
            | ast.Set(elts=parts)
            | ast.BoolOp(values=parts)
        ):
            return parts
        case ast.UnaryOp(operand=operand):
            return [operand]
        case ast.BinOp(left=left, right=right):
            return [left, right]
        case ast.Compare(left=left, comparators=comparators):
            return [left, *comparators]
        case _:
            return None


def _is_literal(node: ast.expr) -> bool:
    parts = _literal_parts(node)
    if parts is None:
        return False
    return all(_is_literal(part) for part in parts)


def _tests_in_scope(body: list[ast.stmt]) -> Iterator[tuple[str, _FunctionNode]]:
    """Yield (scope, test) pairs for module-level tests and tests in ``Test*`` classes.

    Only ``Test*`` classes are walked, as ``python_classes`` in pyproject.toml
    collects; a helper class with ``test_*`` methods is not a test.

    Yields:
        The dotted class scope (empty at module level) and the test node.
    """
    for node in body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
            "test"
        ):
            yield "", node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for scope, test in _tests_in_scope(node.body):
                yield f"{node.name}.{scope}", test


def _is_assertion_call(name: str) -> bool:
    bare = name.lstrip("_").lower()
    if bare in _NOT_ASSERTIONS:
        return False
    return bare.startswith(_ASSERTION_PREFIXES) or bare in _ASSERTION_NAMES


def _fingerprint(test: _FunctionNode) -> str:
    body = test.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    parts = [ast.dump(statement) for statement in body]
    parts += [ast.dump(decorator) for decorator in test.decorator_list]
    parts.append(ast.dump(test.args))
    return "\n".join(parts)


def scan_source(source: str) -> dict[str, list[tuple[int, str]]]:
    """Return (line, test name) offenders per rule for one module's source.

    Returns:
        A map from each rule ID to its offenders, in source order.
    """
    offenders: dict[str, list[tuple[int, str]]] = {rule: [] for rule in RULES}
    tree = ast.parse(source)
    seen: dict[tuple[str, str], str] = {}
    for scope, test in _tests_in_scope(tree.body):
        nodes = list(ast.walk(test))
        asserts = [node for node in nodes if isinstance(node, ast.Assert)]
        call_names = [_call_name(node) for node in nodes if isinstance(node, ast.Call)]
        assertion_calls = [name for name in call_names if _is_assertion_call(name)]
        mock_calls = [name for name in assertion_calls if name.startswith(_MOCK_ASSERT_PREFIXES)]
        label = f"{scope}{test.name}"
        if not asserts and not assertion_calls:
            offenders[NO_ASSERTION].append((test.lineno, label))
        offenders[LITERAL_ASSERTION].extend(
            (node.lineno, label) for node in asserts if _is_literal(node.test)
        )
        if mock_calls and not asserts and len(mock_calls) == len(assertion_calls):
            offenders[MOCK_CALL_ONLY].append((test.lineno, label))
        key = (scope, _fingerprint(test))
        if key in seen:
            offenders[DUPLICATE_BODY].append((test.lineno, f"{label} (copy of {seen[key]})"))
        else:
            seen[key] = label
    return offenders


def scan(repo_root: Path, *, announce_unmerged: bool = True) -> dict[str, list[str]] | None:
    """Return ``path:line:test`` offenders per rule, or None on a read failure.

    None and not an empty result on failure: a zero from a crashed read would
    look like a clean tree and disarm the gate. ``announce_unmerged`` is passed
    to ``tracked_files``: the lister re-reads the index after the count, so it
    passes False and the mid-merge note prints once per run.

    Returns:
        The offenders per rule, or None when git or a file read failed.
    """
    files = tracked_files(repo_root, _TEST_GLOBS, announce_unmerged=announce_unmerged)
    if not files:
        # None, or an empty listing: a pathspec that matches nothing must not
        # read as a clean tree.
        return None
    result: dict[str, list[str]] = {rule: [] for rule in RULES}
    for path_str in sorted(set(files)):
        try:
            source = (repo_root / path_str).read_text(encoding="utf-8")
            offenders = scan_source(source)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            sys.stderr.write(f"could not scan {path_str}: {exc}\n")
            return None
        for rule, found in offenders.items():
            result[rule].extend(f"{path_str}:{line}:{name}" for line, name in found)
    return result


def current_count(repo_root: Path) -> RuleCounts | None:
    """Count offenders per rule over tracked test modules.

    Returns:
        The count per rule, or None when the scan failed.
    """
    offenders = scan(repo_root)
    return {rule: len(found) for rule, found in offenders.items()} if offenders else None


def list_violations(repo_root: Path, priority_paths: frozenset[str]) -> list[str] | None:
    """One ``rule path:line:test`` line per offender, the branch's changed files first.

    Returns:
        The offender lines, or None when the scan failed.
    """
    offenders = scan(repo_root, announce_unmerged=False)
    if not offenders:
        return None
    lines = [f"{rule} {where}" for rule, found in offenders.items() for where in found]
    return sorted(
        lines, key=lambda line: line.split(" ", 1)[1].split(":", 1)[0] not in priority_paths
    )


def violation_identity(line: str) -> str:
    """The line without its line number, so a test that only moved is not new.

    Returns:
        ``rule path:test`` for a ``rule path:line:test`` line.
    """
    rule, _, where = line.partition(" ")
    path, _, rest = where.partition(":")
    return f"{rule} {path}:{rest.partition(':')[2]}"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the blocking ratchet, or print the offenders with --report.

    Returns:
        The process exit code.
    """
    parser = build_parser(__doc__ or "Test-quality count ratchet")
    parser.add_argument("--report", action="store_true", help="Print offenders per rule as JSON.")
    args = parser.parse_args(argv)
    if args.report:
        offenders = scan(args.repo_root.resolve())
        if offenders is None:
            return EXIT_EXTERNAL
        print(json.dumps(offenders, indent=2, sort_keys=True))
        return EXIT_OK
    return run(
        args,
        label="assertion quality ratchet",
        counter=current_count,
        scan_error="could not scan tracked test modules",
        regression_advice=(
            "A new test asserts nothing, asserts a literal, checks only mock calls, "
            "or copies a test in the same scope. Assert on behavior, or remove the test. "
            "Run with --report to list offenders."
        ),
        introduced_by=_SCRIPT,
        lister=list_violations,
        identity=violation_identity,
    )


if __name__ == "__main__":
    sys.exit(main())

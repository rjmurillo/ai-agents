"""Pure rules for the one-shot implementation cases (issue #8331).

A case replays one pull request. The solver sees the reviewed tree with the
pull request's Python source taken out, and writes that source once. The tests
the author added when a reviewer's finding forced a fix stay hidden and grade
it. This module decides which hidden tests are fair, what one run proves, and
which cases stay. No I/O. Method: ``evals/oneshot-cases/README.md``.
"""

from __future__ import annotations

import ast
import hashlib
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeGuard

PASS = "pass"
#: One discriminating test caps a climb at about two attempts (issue #8331 amendment).
MIN_HIDDEN_TESTS = 2
#: First held-out pull request, the cut of ``evals/review-feedback-90d``.
HELDOUT_FIRST_PR = 7381

#: Bump when a fairness or grading rule changes. It is part of every grader digest.
RULES_VERSION = 1

ONE_SHOT = "one-shot"
SAME_DEFECT = "same-defect"
OTHER_FAILURE = "other-failure"
UNRELATED = "unrelated-failure"
INTERFACE_ONLY = "interface-only"
NO_RESULT = "no-result"
#: Verdicts that say nothing about the change. They stay out of every rate.
NOT_GRADED = (INTERFACE_ONLY, NO_RESULT)

#: Classes a behavioral test does not grade. They name a case only when alone.
SECONDARY_CLASSES = ("doc-accuracy", "test-defect")

_BUILTIN = "NoneType|str|bytes|int|float|bool|list|dict|tuple|set|frozenset"
_INTERFACE = re.compile(
    r"^(error: |ImportError|ModuleNotFoundError|NameError|fixture '"
    rf"|AttributeError: (?!'(?:{_BUILTIN})' object)"
    r"|(?:\w+\.)*TypeError: .*(?:argument|callable))"
)
_WORD = re.compile(r"\w+")
MIN_TEXT = 4
#: A shorter added line of a fix is too common to show a leak.
MIN_LINE = 30


@dataclass(frozen=True)
class TestId:
    """One test function, without its parameters."""

    __test__ = False

    path: str
    group: str
    name: str


def parse_test_id(classname: str, name: str, paths: Iterable[str]) -> TestId | None:
    """Map a junit ``classname`` and ``name`` to a file in ``paths``."""
    for path in paths:
        module = path.removesuffix(".py").replace("/", ".")
        if classname == module or classname.startswith(module + "."):
            return TestId(path, classname[len(module) + 1 :], name.split("[")[0])
    return None


def functions(tree: ast.Module) -> dict[tuple[str, str], ast.AST]:
    """Every function in a test file, keyed by its dotted class path and name."""
    found: dict[tuple[str, str], ast.AST] = {}

    def visit(body: Sequence[ast.stmt], group: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[(group, node.name)] = node
            elif isinstance(node, ast.ClassDef):
                visit(node.body, f"{group}.{node.name}" if group else node.name)

    visit(tree.body, "")
    return found


def _names(node: ast.AST) -> set[str]:
    """Names a piece of test code takes from elsewhere. Its own variables do not count."""
    own = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and not _loads(n)}
    names: set[str] = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and item.id not in own:
            names.add(item.id)
        elif isinstance(item, ast.Attribute):
            names.add(item.attr)
        elif isinstance(item, ast.keyword) and item.arg:
            names.add(item.arg)
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            names.update(part for part in item.value.split(".") if part.isidentifier())
    return names


def _loads(node: ast.Name) -> bool:
    return isinstance(node.ctx, ast.Load)


def _parameters(node: ast.AST) -> set[str]:
    return {item.arg for item in ast.walk(node) if isinstance(item, ast.arg)}


def is_interface_failure(message: str) -> bool:
    """True when a test failed on a name, signature, import, or fixture, not on behavior."""
    return _INTERFACE.match(message) is not None


_VOLATILE = (
    (re.compile(r"/tmp/pytest-of-[^/]+/pytest-\d+/"), "TMP/"),
    (re.compile(r"\b0x[0-9a-f]+\b"), "ADDR"),
    (re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b"), "HEX"),
)


def failure_digest(message: str) -> str:
    """Identity of a failure: its first line, without paths, addresses, or object ids."""
    line = message.strip().split("\n")[0]
    for pattern, stand_in in _VOLATILE:
        line = pattern.sub(stand_in, line)
    return hashlib.sha256(line.encode()).hexdigest()[:8]


def import_time_names(source: str) -> set[str]:
    """Names a test file uses when Python imports it: outside every function body."""
    names: set[str] = set()

    def visit(body: Sequence[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = [d for d in node.args.kw_defaults if d is not None]
                for part in (*node.decorator_list, *node.args.defaults, *defaults):
                    names.update(_names(part))
            elif isinstance(node, ast.ClassDef):
                for part in (*node.decorator_list, *node.bases):
                    names.update(_names(part))
                visit(node.body)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(alias.name for alias in node.names)
            else:
                names.update(_names(node))

    visit(ast.parse(source).body)
    return names


def _asserted_text(node: ast.AST) -> set[str]:
    """String constants inside an ``assert`` or a ``match=`` argument."""
    roots: list[ast.AST] = []
    for item in ast.walk(node):
        if isinstance(item, ast.Assert):
            roots.append(item.test)
        elif isinstance(item, ast.keyword) and item.arg == "match":
            roots.append(item.value)
    texts = set()
    for root in roots:
        for item in ast.walk(root):
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                texts.add(item.value.strip())
    return {text for text in texts if len(text) >= MIN_TEXT}


def test_needs(source: str, test: TestId) -> tuple[set[str], set[str]]:
    """Names and asserted text a test uses, with the same-file helpers it reaches."""
    known = functions(ast.parse(source))
    by_name: dict[str, list[ast.AST]] = {}
    for (_, name), node in known.items():
        by_name.setdefault(name, []).append(node)
    start = known.get((test.group, test.name))
    queue = [start] if start is not None else list(by_name.get(test.name, []))
    seen: set[int] = set()
    names: set[str] = set()
    texts: set[str] = set()
    while queue:
        node = queue.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        found = _names(node)
        names |= found
        texts |= _asserted_text(node)
        reached = found | _parameters(node)  # a parameter can name a fixture in this file
        queue += [helper for name in reached for helper in by_name.get(name, [])]
    return names, texts


test_needs.__test__ = False  # type: ignore[attr-defined]


def defined_names(source: str) -> set[str]:
    """What other code can refer to: functions, classes, parameters, constants, attributes."""
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names |= {node.name, *(arg.arg for arg in ast.walk(node.args) if _is_arg(arg))}
        elif isinstance(node, ast.ClassDef):
            names |= {node.name, *_assigned(node.body)}
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.add(node.attr)
    return names | _assigned(tree.body)


def _is_arg(node: ast.AST) -> TypeGuard[ast.arg]:
    return isinstance(node, ast.arg)


def _assigned(body: Sequence[ast.stmt]) -> set[str]:
    """Names assigned directly in a module or class body."""
    targets: list[ast.expr] = []
    for node in body:
        if isinstance(node, ast.Assign):
            targets += node.targets
        elif isinstance(node, ast.AnnAssign):
            targets.append(node.target)
    return {n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name)}


@dataclass(frozen=True)
class Shown:
    """What the solver can read about the change, and what the source defines."""

    #: Prompt, visible tests, the change's docs, and the source before the change.
    text: str
    #: Test functions per file as the solver sees them.
    tests: Mapping[str, str]
    #: Names the change or the fix defines.
    defined: frozenset[str]
    #: Source of the change with the fix applied.
    fixed_source: str


def is_visible(test: TestId, shown: Shown) -> bool:
    """True when the solver's tree already holds a test of this name in this file."""
    source = shown.tests.get(test.path)
    return source is not None and (test.group, test.name) in functions(ast.parse(source))


def unfair_reason(test: TestId, hidden_source: str, reviewed: str, shown: Shown) -> str | None:
    """Why a hidden test does not measure the defect, or None when it does."""
    if is_interface_failure(reviewed):
        return "interface"
    if is_visible(test, shown):
        return "changed-expectation"
    names, texts = test_needs(hidden_source, test)
    unseen = shown.defined - set(_WORD.findall(shown.text))
    if import_time_names(hidden_source) & unseen:
        return "hidden-import"
    if names & unseen:
        return "hidden-name"
    if any(text in shown.fixed_source and text not in shown.text for text in texts):
        return "hidden-text"
    return None


@dataclass
class Selection:
    """The hidden tests a case keeps, and why the others were dropped."""

    hidden: list[str] = field(default_factory=list)
    dropped: Counter[str] = field(default_factory=Counter)
    #: Visible tests that pass before and after the fix. A solver must keep them passing.
    regression: list[str] = field(default_factory=list)


def select_hidden(
    gold: Mapping[str, str],
    reviewed: Mapping[str, str],
    hidden_sources: Mapping[str, str],
    shown: Shown,
) -> Selection:
    """Tests that pass on the fix, fail on the reviewed code, and are fair.

    ``gold`` and ``reviewed`` map ``classname::name`` to ``pass`` or a failure
    message. A test absent from ``reviewed`` never ran there: its file did not
    import, so its failure says nothing about behavior.
    """
    result = Selection()
    for key, outcome in sorted(gold.items()):
        if outcome != PASS:
            continue
        before = reviewed.get(key)
        test = parse_test_id(*key.split("::", 1), {**hidden_sources, **shown.tests})
        if before == PASS:
            if test is not None and is_visible(test, shown):
                result.regression.append(key)
            continue
        if before is None or test is None or test.path not in hidden_sources:
            result.dropped["not-run-on-reviewed"] += 1
            continue
        reason = unfair_reason(test, hidden_sources[test.path], before, shown)
        if reason is None:
            result.hidden.append(key)
        else:
            result.dropped[reason] += 1
    return result


def solution_share(added: Sequence[str], text: str) -> float:
    """Share of the fix's distinctive added lines that ``text`` already holds."""
    lines = {line.strip() for line in added if len(line.strip()) >= MIN_LINE}
    return sum(line in text for line in lines) / len(lines) if lines else 0.0


def primary_class(classes: Sequence[str]) -> str:
    """The class most findings of a fix carry. Prose and test classes yield to the rest."""
    behavioral = [name for name in classes if name not in SECONDARY_CLASSES]
    counts = Counter(behavioral or classes)
    return min(counts, key=lambda name: (-counts[name], name))


def split_of(pr: int) -> str:
    return "heldout" if pr >= HELDOUT_FIRST_PR else "derive"


def grader_digest(
    blobs: Mapping[str, str], failures: Mapping[str, str], kept: Sequence[str]
) -> str:
    """Freeze a grader: its files by blob, each hidden test, its known failure, and the rules."""
    parts = [f"rules {RULES_VERSION}"]
    parts += [f"{path} {blob}" for path, blob in sorted(blobs.items())]
    parts += [f"{test} {digest}" for test, digest in sorted(failures.items())]
    return hashlib.sha256("\n".join([*parts, *sorted(kept)]).encode()).hexdigest()[:16]


def verdict(run: Mapping[str, Any]) -> str:
    """What one graded run proves about its case.

    ``same-defect`` needs a hidden test that fails the way it failed on the
    reviewed code. A test can also encode a choice the author made while fixing
    the defect; a model that chose otherwise fails differently, and that is
    ``other-failure``.
    """
    if run.get("error") or run.get("timed_out") or run.get("hidden_pass") is None:
        return NO_RESULT
    if run["hidden_pass"] < run["hidden_total"]:
        if run["behavior_fail"] == 0:
            return INTERFACE_ONLY
        return SAME_DEFECT if run["same_as_reviewed"] else OTHER_FAILURE
    return UNRELATED if run["regression_fail"] else ONE_SHOT


def wilson(hits: int, total: int) -> tuple[float, float]:
    """95 percent Wilson score interval."""
    if total == 0:
        return 0.0, 1.0
    z = 1.959964
    rate = hits / total
    scale = 1 + z * z / total
    middle = (rate + z * z / (2 * total)) / scale
    spread = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / scale
    return max(0.0, middle - spread), min(1.0, middle + spread)


def rate_row(verdicts: Iterable[str]) -> dict[str, Any]:
    """One-shot and same-defect rates over graded runs."""
    counts = Counter(verdicts)
    graded = sum(n for name, n in counts.items() if name not in NOT_GRADED)
    row: dict[str, Any] = {"graded": graded, "verdicts": dict(sorted(counts.items()))}
    for key, name in (("one_shot", ONE_SHOT), ("same_defect", SAME_DEFECT)):
        low, high = wilson(counts[name], graded)
        row[key] = {"hits": counts[name], "n": graded, "ci95": [round(low, 4), round(high, 4)]}
    return row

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
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

Record = dict[str, Any]

PASSED = "pass"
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


class NodeId(NamedTuple):
    """One test function, without its parameters."""

    path: str
    group: str
    name: str


def parse_test_id(classname: str, name: str, paths: Iterable[str]) -> NodeId | None:
    """
    Returns:
        The file in ``paths`` that a junit ``classname`` and ``name`` belong to.
    """
    for path in sorted(paths, key=len, reverse=True):  # a folder can share a file's name
        module = path.removesuffix(".py").replace("/", ".")
        if classname == module or classname.startswith(module + "."):
            break
    else:
        return None
    return NodeId(path, classname[len(module) + 1 :], name.partition("[")[0])


def functions(tree: ast.Module) -> dict[tuple[str, str], ast.AST]:
    """
    Returns:
        Every function in a test file, keyed by its dotted class path and name. A
        class also holds what it inherits from a class of the same file.
    """
    found: dict[tuple[str, str], ast.AST] = {}
    whole: dict[str, bool] = {}  # per class: are all its ancestors in this file

    def visit(parent: ast.AST, group: str) -> None:
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[group, node.name] = node
            elif isinstance(node, ast.ClassDef):
                own = f"{group}.{node.name}" if group else node.name
                visit(node, own)
                inherit(node, group, own)
            else:  # an ``if`` or a ``try`` can hold a test too
                visit(node, group)

    def inherit(node: ast.ClassDef, group: str, own: str) -> None:
        whole[own] = False
        for base in node.bases:
            name = ast.unparse(base)
            holder = next((at for at in (f"{group}.{name}", name) if at in whole), "")
            taken = {
                (own, name): code for (at, name), code in found.items() if holder and at == holder
            }
            for key, code in taken.items():
                found.setdefault(key, code)
            if not whole.get(holder):
                return  # a class of another file can win over the bases after it
        whole[own] = True

    visit(tree, "")
    return found


def _names(node: ast.AST) -> set[str]:
    """
    Returns:
        The names test code takes from elsewhere. Its own variables do not count.
    """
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
    """
    Returns:
        True when a test failed on a name, signature, import, or fixture.
    """
    return _INTERFACE.match(message) is not None


_VOLATILE = (
    (re.compile(r"(?:/[\w.-]+)*/pytest-of-[^/]+/pytest-\d+/"), "TMP/"),
    (re.compile(r"\b0x[0-9a-f]+\b"), "ADDR"),
    (re.compile(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b"), "HEX"),
)


def failure_digest(message: str) -> str:
    """
    Returns:
        The identity of a failure: its first line, without paths, addresses, or object ids.
    """
    line = message.strip().partition("\n")[0]
    for pattern, stand_in in _VOLATILE:
        line = pattern.sub(stand_in, line)
    return hashlib.sha256(line.encode()).hexdigest()[:8]


_BLOCKS = (
    *(ast.If, ast.For, ast.While, ast.With, ast.Try, ast.TryStar, ast.Match),
    *(ast.ExceptHandler, ast.match_case),
)


def import_time_names(source: str) -> set[str]:
    """
    Returns:
        The names a test file uses on import: outside every function body.
    """
    names: set[str] = set()

    def visit(body: Iterable[ast.AST]) -> None:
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
            elif isinstance(node, _BLOCKS):
                visit(ast.iter_child_nodes(node))
            else:
                names.update(_names(node))

    visit(ast.parse(source).body)
    return names


def _named_texts(body: Iterable[ast.AST]) -> dict[str, ast.Constant]:
    """
    Returns:
        The names that statements bind to one plain constant.
    """
    found: dict[str, ast.Constant] = {}
    for node in body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Constant):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            found |= {item.id: node.value for item in targets if isinstance(item, ast.Name)}
    return found


def _asserted_text(node: ast.AST, tree: ast.Module) -> set[str]:
    """
    Returns:
        The strings inside an ``assert`` or a ``match=`` argument of ``node``. A
        name stands for its constant in the test or the module, and an attribute
        for the constant of that name in any class of the file.
    """
    known = {**_named_texts(tree.body), **_named_texts(ast.walk(node))}
    classes = [item for item in ast.walk(tree) if isinstance(item, ast.ClassDef)]
    held = [_named_texts(item.body) for item in classes]
    asserts = [item.test for item in ast.walk(node) if isinstance(item, ast.Assert)]
    keywords = [item for item in ast.walk(node) if isinstance(item, ast.keyword)]
    roots = [*asserts, *(item.value for item in keywords if item.arg == "match")]
    used = [item for root in roots for item in ast.walk(root)]
    constants = [item for item in used if isinstance(item, ast.Constant)]
    names = {item.id for item in used if isinstance(item, ast.Name)}
    attributes = {item.attr for item in used if isinstance(item, ast.Attribute)}
    constants += [known[name] for name in names & known.keys()]
    constants += [texts[name] for texts in held for name in attributes & texts.keys()]
    texts = {item.value.strip() for item in constants if isinstance(item.value, str)}
    return {text for text in texts if len(text) >= MIN_TEXT}


def names_and_texts(source: str, test: NodeId) -> tuple[set[str], set[str]]:
    """
    Returns:
        The names and asserted text of a test and the same-file helpers it reaches.
    """
    tree = ast.parse(source)
    known = functions(tree)
    exact = (test.group, test.name)
    queue = [node for key, node in known.items() if key == exact]
    queue = queue or [node for (_, name), node in known.items() if name == test.name]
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
        texts |= _asserted_text(node, tree)
        reached = found | _parameters(node)  # a parameter can name a fixture in this file
        queue += [helper for (_, name), helper in known.items() if name in reached]
    return names, texts


def defined_names(source: str) -> set[str]:
    """
    Returns:
        What other code can name: functions, classes, parameters, constants, attributes.
    """
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names |= {node.name, *_parameters(node.args)}
        elif isinstance(node, ast.ClassDef):
            names |= {node.name, *_assigned(node.body)}
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.add(node.attr)
    return names | _assigned(tree.body)


def _assigned(body: Sequence[ast.stmt]) -> set[str]:
    """
    Returns:
        The names assigned directly in a module or class body.
    """
    targets: list[ast.expr] = []
    for node in body:
        if isinstance(node, ast.Assign):
            targets += node.targets
        elif isinstance(node, ast.AnnAssign):
            targets.append(node.target)
    return {n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name)}


class Shown(NamedTuple):
    """What the solver can read about the change, and what the source defines."""

    #: Prompt, visible tests, the change's docs, and the source before the change.
    text: str
    #: Test functions per file as the solver sees them.
    tests: Mapping[str, str]
    #: Names the change or the fix defines.
    defined: frozenset[str]
    #: Source of the change with the fix applied.
    fixed_source: str


def is_visible(test: NodeId, shown: Shown) -> bool:
    """
    Returns:
        True when the solver's tree already holds a test of this name in this file.
    """
    source = shown.tests.get(test.path)
    return source is not None and (test.group, test.name) in functions(ast.parse(source))


def unfair_reason(test: NodeId, hidden_source: str, reviewed: str, shown: Shown) -> str | None:
    """
    Returns:
        Why a hidden test does not measure the defect, or None when it does.
    """
    if is_interface_failure(reviewed):
        return "interface"
    if is_visible(test, shown):
        return "changed-expectation"
    names, texts = names_and_texts(hidden_source, test)
    unseen = shown.defined - set(_WORD.findall(shown.text))
    if import_time_names(hidden_source) & unseen:
        return "hidden-import"
    if names & unseen:
        return "hidden-name"
    leaked = any(text in shown.fixed_source and text not in shown.text for text in texts)
    return "hidden-text" if leaked else None


class Selection(NamedTuple):
    """The hidden tests a case keeps, and why the others were dropped."""

    hidden: list[str]
    #: Visible tests that pass before and after the fix. A solver must keep them passing.
    regression: list[str]
    dropped: Mapping[str, int]


def bucket_of(key: str, before: str | None, hidden_sources: Mapping[str, str], shown: Shown) -> str:
    """``before`` is the outcome on the reviewed code. A test without one never ran
    there: its file did not import, so its failure says nothing about behavior.

    Returns:
        ``hidden``, ``regression``, ``uncounted``, or why the test is dropped.
    """
    classname, _, name = key.partition("::")
    test = parse_test_id(classname, name, {**hidden_sources, **shown.tests})
    if before == PASSED:
        return "regression" if test and is_visible(test, shown) else "uncounted"
    if not before or test is None or test.path not in hidden_sources:
        return "not-run-on-reviewed"
    return unfair_reason(test, hidden_sources[test.path], before, shown) or "hidden"


def select_hidden(
    gold: Mapping[str, str],
    reviewed: Mapping[str, str],
    hidden_sources: Mapping[str, str],
    shown: Shown,
) -> Selection:
    """``gold`` and ``reviewed`` map ``classname::name`` to ``pass`` or a failure
    message.

    Returns:
        The tests that pass on the fix, fail on the reviewed code, and are fair.
    """
    passing = sorted(key for key, outcome in gold.items() if outcome == PASSED)
    buckets = {key: bucket_of(key, reviewed.get(key), hidden_sources, shown) for key in passing}
    dropped = Counter(buckets.values())
    for kept in ("hidden", "regression", "uncounted"):
        del dropped[kept]
    return Selection(
        hidden=[key for key, bucket in buckets.items() if bucket == "hidden"],
        regression=[key for key, bucket in buckets.items() if bucket == "regression"],
        dropped=dropped,
    )


def function_bodies(sources: Mapping[str, str]) -> dict[NodeId | None, str]:
    """
    Returns:
        The code of every function in the test files, without its position.
    """
    return {
        NodeId(path, group, name): ast.dump(node)
        for path, source in sources.items()
        for (group, name), node in functions(ast.parse(source)).items()
    }


def changed_tests(
    keys: Iterable[str], after: Mapping[str, str], before: Mapping[str, str]
) -> list[str]:
    """``after`` and ``before`` are the hidden test files at a fix commit and at
    its parent.

    Returns:
        The tests this fix added or changed. The others came with an earlier fix,
        or their code is not in the file.
    """
    now, old = function_bodies(after), function_bodies(before)
    changed = []
    for key in keys:
        classname, _, name = key.partition("::")
        test = parse_test_id(classname, name, after)
        if test in now and now[test] != old.get(test):
            changed.append(key)
    return changed


def solution_share(added: Sequence[str], text: str) -> float:
    """
    Returns:
        The share of the fix's distinctive added lines that ``text`` already holds.
    """
    lines = {line.strip() for line in added if len(line.strip()) >= MIN_LINE}
    return sum(line in text for line in lines) / len(lines) if lines else 0.0


def primary_class(classes: Sequence[str]) -> str:
    """
    Returns:
        The class most findings of a fix carry. Prose and test classes yield to the rest.
    """
    behavioral = [name for name in classes if name not in SECONDARY_CLASSES]
    counts = Counter(behavioral or classes)
    return min(counts, key=lambda name: (-counts[name], name))


def split_of(pr: int) -> str:
    return "heldout" if pr >= HELDOUT_FIRST_PR else "derive"


def grader_digest(
    blobs: Mapping[str, str], failures: Mapping[str, str], kept: Sequence[str]
) -> str:
    """
    Returns:
        One id for a grader: its files, hidden tests, their known failures, and the rules.
    """
    parts = [f"rules {RULES_VERSION}"]
    parts += [f"{path} {blob}" for path, blob in sorted(blobs.items())]
    parts += [f"{test} {digest}" for test, digest in sorted(failures.items())]
    return hashlib.sha256("\n".join([*parts, *sorted(kept)]).encode()).hexdigest()[:16]


def visible_id(key: str) -> str:
    """
    Returns:
        A short name for a visible test. A row has hundreds, so it holds no ids.
    """
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def verdict(run: Record) -> str:
    """``same-defect`` needs a hidden test that fails the way it failed on the
    reviewed code. A test can also encode a choice the author made while fixing
    the defect; a model that chose otherwise fails differently, and that is
    ``other-failure``.

    Returns:
        What one graded run proves about its case.
    """
    if run.get("error") or run.get("timed_out") or run.get("hidden_pass") is None:
        return NO_RESULT
    if run["hidden_pass"] < run["hidden_total"]:
        if run["behavior_fail"] == 0:
            return INTERFACE_ONLY
        return SAME_DEFECT if run["same_as_reviewed"] else OTHER_FAILURE
    return UNRELATED if run["regression_fail"] else ONE_SHOT


def wilson(hits: int, total: int) -> tuple[float, float]:
    """
    Returns:
        The 95 percent Wilson score interval.
    """
    if total == 0:
        return 0.0, 1.0
    z = 1.959964
    rate = hits / total
    scale = 1 + z * z / total
    middle = (rate + z * z / (2 * total)) / scale
    spread = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / scale
    return max(0.0, middle - spread), min(1.0, middle + spread)


def rate_row(verdicts: Iterable[str]) -> Record:
    """
    Returns:
        The one-shot and same-defect rates over graded runs.
    """
    counts = Counter(verdicts)
    graded = sum(n for name, n in counts.items() if name not in NOT_GRADED)
    row: Record = {"graded": graded, "verdicts": dict(sorted(counts.items()))}
    for key, name in (("one_shot", ONE_SHOT), ("same_defect", SAME_DEFECT)):
        low, high = wilson(counts[name], graded)
        row[key] = {"hits": counts[name], "n": graded, "ci95": [round(low, 4), round(high, 4)]}
    return row

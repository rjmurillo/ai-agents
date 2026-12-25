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

from scripts.oneshot_cases import suite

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
#: A shorter added line of a fix is too common to show a leak.
MIN_LINE = 30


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


def is_visible(test: suite.NodeId, shown: Shown) -> bool:
    """
    Returns:
        True when the solver's tree already holds a test of this name in this file.
    """
    source = shown.tests.get(test.path)
    return source is not None and (test.group, test.name) in suite.functions(ast.parse(source))


def unfair_reason(
    test: suite.NodeId, hidden_source: str, reviewed: str, shown: Shown
) -> str | None:
    """
    Returns:
        Why a hidden test does not measure the defect, or None when it does.
    """
    if is_interface_failure(reviewed):
        return "interface"
    if is_visible(test, shown):
        return "changed-expectation"
    names, texts = suite.names_and_texts(hidden_source, test)
    unseen = shown.defined - set(_WORD.findall(shown.text))
    if suite.import_time_names(hidden_source) & unseen:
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
    test = suite.parse_test_id(classname, name, {**hidden_sources, **shown.tests})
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


def changed_tests(
    keys: Iterable[str], after: Mapping[str, str], before: Mapping[str, str]
) -> list[str]:
    """``after`` and ``before`` are the hidden test files at a fix commit and at
    its parent.

    Returns:
        The tests this fix added or changed. The others came with an earlier fix,
        or their code is not in the file.
    """
    now, old = suite.function_bodies(after), suite.function_bodies(before)
    changed = []
    for key in keys:
        classname, _, name = key.partition("::")
        test = suite.parse_test_id(classname, name, after)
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

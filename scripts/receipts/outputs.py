"""Facts read from tool output: test totals, commits, pushes, PR states, checks.

Every parser works one line at a time on lines of a bounded length, or on JSON
that the standard library decodes. A shape it does not know gives no fact.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

MAX_LINE_CHARS = 2_000
_MAX_DOCUMENTS = 40
_MAX_NODES = 20_000
_MAX_CHECKS = 2_000

_ANSI = re.compile(r"\x1b\[[0-9;]{0,20}[A-Za-z]")
_COUNT_WORD = re.compile(r"\b(\d{1,7}) (passed|failed|errors?|skipped|passing|failing)\b")
_PYTEST_END = re.compile(
    r"(?:={1,200} )?\d{1,7} [a-z]{1,12}(?: [a-z]{1,12})?"
    r"(?:, \d{1,7} [a-z]{1,12}(?: [a-z]{1,12})?){0,12} in \d{1,6}\.\d\ds\b"
)
_JEST = re.compile(r"[ \t]{0,12}Tests:?[ \t]{1,12}\d")
_MOCHA = re.compile(r"[ \t]{0,12}(\d{1,7}) passing \(\d")
_MOCHA_FAIL = re.compile(r"[ \t]{0,12}(\d{1,7}) failing\b")
_CARGO = re.compile(r"test result: (?:ok|FAILED)\. ")
_KEYED_ROW = re.compile(r"[ \t]{0,12}(?:(?:Passed|Failed|Skipped)!|Tests Passed:)")
_KEYED = re.compile(r"\b(Passed|Failed|Skipped): {1,12}(\d{1,7})\b")
_NODE = re.compile(r"[#\u2139] (pass|fail|skipped) (\d{1,7})$")
_UNITTEST = re.compile(r"Ran (\d{1,7}) tests? in \d")
_UNITTEST_FAIL = re.compile(r"FAILED \(")
_UNITTEST_COUNT = re.compile(r"\b(failures|errors|skipped)=(\d{1,7})")
_FAILED_ID = re.compile(r"(?:FAILED|ERROR) ([\w./\\-]{1,300}(?:::[\w.\[\]:-]{1,300})?)")

_COMMIT = re.compile(r"\[([\w./+-]{1,200}|detached HEAD)(?: \(root-commit\))? ([0-9a-f]{7,40})\] ")
_RANGE = re.compile(
    r"[ \t+]{0,8}([0-9a-f]{7,40})\.{2,3}([0-9a-f]{7,40})"
    r"[ \t]{1,20}(\S{1,200}) {1,8}-> {1,4}(\S{1,200})"
)
_NEW_REF = re.compile(
    r"[ \t]{0,8}\* \[new (?:branch|tag)\][ \t]{1,60}(\S{1,200}) {1,8}-> {1,4}(\S{1,200})"
)
_REFUSED = re.compile(r"[ \t]{0,8}! \[(?:remote )?rejected\]|error: failed to push")
_LEADING_SHA = re.compile(
    r"[*|/\\ ]{0,12}(?:commit |HEAD is now at |Updating )?([0-9a-f]{7,40})(?=\s|$|\.\.)"
)
_ONE_LINE = re.compile(r"[*|/\\ ]{0,12}([0-9a-f]{7,12}) (?=[A-Za-z(])")
_LABELED_SHA = re.compile(
    r"\b(?:HEAD|head|sha|SHA|commit)(?: is now at)?[=: ]{1,3}([0-9a-f]{7,40})\b"
)
_HEX = re.compile(r"[0-9a-f]{7,40}")
_SUBJECT_PR = re.compile(r"\(#(\d{1,7})\)$")
_MERGE_LINE = re.compile(
    r"(?:Merged|Squashed and merged|Rebased and merged) pull request (?:[\w./-]{1,120})?#(\d{1,7})"
    r"|PR #(\d{1,7}) (?:already )?merged\b"
)
_PULL_URL = re.compile(r"/pull/(\d{1,7})(?!\d)")
_CHECK_ROW = re.compile(r"^([^\t]{1,300})\t(pass|fail|pending|skipping|cancel)\t")

_TALLY_ROW = re.compile(r"[ \t]{0,12}(\d{1,4}) (pass|fail|pending|skipping|cancel)$")

_PASSED = {"passed", "passing", "pass"}
_FAILED = {"failed", "failing", "error", "errors", "fail", "failures"}


@dataclass(frozen=True, slots=True)
class TestTotal:
    """The end line of one test run."""

    __test__ = False

    passed: int
    failed: int
    skipped: int = 0


@dataclass(frozen=True, slots=True)
class PullState:
    """What one output says about one pull request. ``number`` 0 means unnamed."""

    number: int
    state: str
    shas: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CheckRow:
    """One check run: ``pass``, ``skip``, ``fail``, or ``pending``."""

    name: str
    state: str
    required: bool | None = None


@dataclass(frozen=True, slots=True)
class Push:
    """The refs that one push moved, or the fact that the remote refused it.

    ``made`` holds the local branches that the push created on the remote.
    """

    shas: tuple[str, ...]
    refs: tuple[str, ...]
    refused: bool
    current: bool = False
    made: tuple[str, ...] = ()


def lines(output: str) -> list[str]:
    """The output's lines with text, of a bounded length and without terminal colors."""
    text = _ANSI.sub("", output) if "\x1b" in output else output
    cut = (line[:MAX_LINE_CHARS].rstrip() for line in text.split("\n") if line)
    return [line for line in cut if line]


def _tally(pairs: list[tuple[str, str]]) -> TestTotal:
    passed = failed = skipped = 0
    for word, number in pairs:
        lowered = word.lower()
        passed += int(number) if lowered in _PASSED else 0
        failed += int(number) if lowered in _FAILED else 0
        skipped += int(number) if lowered == "skipped" else 0
    return TestTotal(passed, failed, skipped)


def _line_total(line: str) -> TestTotal | None:
    """The total on a line that holds a whole summary."""
    if _PYTEST_END.match(line) or _JEST.match(line):
        pairs = [(word, number) for number, word in _COUNT_WORD.findall(line)]
        return _tally(pairs) if pairs else None
    if _KEYED_ROW.match(line) and "Passed:" in line and "Failed:" in line:
        return _tally(_KEYED.findall(line))
    return None


def _cargo_total(rows: list[str]) -> TestTotal | None:
    pairs = [
        (word, number)
        for row in rows
        if _CARGO.match(row)
        for number, word in _COUNT_WORD.findall(row)
    ]
    return _tally(pairs) if pairs else None


def _node_total(rows: list[str]) -> TestTotal | None:
    pairs = [match.groups() for match in map(_NODE.match, rows) if match]
    found = [(word, number) for word, number in pairs if word and number]
    return _tally(found) if {word for word, _ in found} >= {"pass", "fail"} else None


def _mocha_total(rows: list[str]) -> TestTotal | None:
    passing = [match for match in map(_MOCHA.match, rows) if match]
    if not passing:
        return None
    failing = [match for match in map(_MOCHA_FAIL.match, rows) if match]
    return TestTotal(int(passing[-1].group(1)), int(failing[-1].group(1)) if failing else 0)


def _unittest_totals(rows: list[str]) -> Iterator[TestTotal]:
    for position, row in enumerate(rows):
        match = _UNITTEST.match(row)
        if match is None:
            continue
        for end in rows[position + 1 : position + 4]:
            if end.startswith("OK") or _UNITTEST_FAIL.match(end):
                counts = {word: int(number) for word, number in _UNITTEST_COUNT.findall(end)}
                skipped = counts.pop("skipped", 0)
                failed = max(sum(counts.values()), 0 if end.startswith("OK") else 1)
                yield TestTotal(max(int(match.group(1)) - failed - skipped, 0), failed, skipped)


def run_totals(rows: list[str]) -> list[TestTotal]:
    """Every test-run total in the output, in output order."""
    totals = [total for total in map(_line_total, rows) if total is not None]
    whole = (_cargo_total(rows), _node_total(rows), _mocha_total(rows))
    totals.extend(total for total in whole if total is not None)
    totals.extend(_unittest_totals(rows))
    return totals


def failed_tests(rows: list[str]) -> list[str]:
    """The ids that pytest names on its FAILED and ERROR lines."""
    return [match.group(1) for match in map(_FAILED_ID.match, rows) if match]


def commits(rows: list[str]) -> dict[str, str]:
    """The last SHA that ``git commit`` printed for each branch."""
    return {match.group(1): match.group(2) for match in map(_COMMIT.match, rows) if match}


def push_result(rows: list[str]) -> Push | None:
    """What ``git push`` printed, or ``None`` when it printed no result."""
    ranges = [match for match in map(_RANGE.match, rows) if match]
    new = [match for match in map(_NEW_REF.match, rows) if match]
    refused = any(_REFUSED.match(row) for row in rows)
    current = any(row.startswith("Everything up-to-date") for row in rows)
    if not (ranges or new or refused or current):
        return None
    refs = [match.group(4) for match in ranges] + [match.group(2) for match in new]
    shas = tuple(match.group(2) for match in ranges)
    made = tuple(match.group(1) for match in new)
    return Push(shas, tuple(refs), refused, current, made)


def json_documents(output: str) -> list[Any]:
    """The JSON values that start at the beginning of a line."""
    decoder = json.JSONDecoder()
    found: list[Any] = []
    position = 0
    for _ in range(_MAX_DOCUMENTS):
        while position < len(output) and output[position] not in "{[":
            following = output.find("\n", position)
            position = len(output) if following < 0 else following + 1
        if position >= len(output):
            break
        try:
            value, position = decoder.raw_decode(output, position)
            found.append(value)
        except (ValueError, RecursionError):
            following = output.find("\n", position)
            position = len(output) if following < 0 else following + 1
    return found


def objects(documents: list[Any]) -> list[dict[str, Any]]:
    """Every JSON object in ``documents``, parents before children."""
    found: list[dict[str, Any]] = []
    stack = list(reversed(documents))
    for _ in range(_MAX_NODES):
        if not stack:
            break
        node = stack.pop()
        if isinstance(node, dict):
            found.append(node)
            stack.extend(value for value in node.values() if isinstance(value, dict | list))
        elif isinstance(node, list):
            stack.extend(value for value in reversed(node) if isinstance(value, dict | list))
    return found


def _keyed_shas(nodes: list[dict[str, Any]]) -> Iterator[str]:
    for node in nodes:
        for key, value in node.items():
            named = any(part in key.lower() for part in ("sha", "oid", "commit", "head"))
            if named and isinstance(value, str) and _HEX.fullmatch(value):
                yield value


def placed_shas(rows: list[str], nodes: list[dict[str, Any]]) -> set[str]:
    """SHAs in a named place that means "this is a commit", not hex text anywhere."""
    found = set(_keyed_shas(nodes)) | set(commits(rows).values())
    for row in rows:
        moved = _RANGE.match(row)
        if moved:
            found.update(moved.group(1, 2))
        found.update(_LABELED_SHA.findall(row))
    return found


def subject_shas(rows: list[str]) -> set[str]:
    """Short SHAs at the start of a line with a subject after them."""
    return {match.group(1) for match in map(_ONE_LINE.match, rows) if match}


def leading_shas(rows: list[str]) -> set[str]:
    """SHAs at the start of a line. The command decides whether they are commits."""
    return {match.group(1) for match in map(_LEADING_SHA.match, rows) if match}


def _number(node: dict[str, Any]) -> int:
    for key in ("number", "Number", "pull_request", "PullRequest", "pr"):
        value = node.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    url = node.get("url")
    match = _PULL_URL.search(url[:300]) if isinstance(url, str) else None
    return int(match.group(1)) if match else 0


def _state(node: dict[str, Any]) -> str:
    if node.get("merged") is True or node.get("mergedAt") or node.get("merged_at"):
        return "MERGED"
    value = node.get("state", node.get("State"))
    known = value.upper() if isinstance(value, str) else ""
    return known if known in {"OPEN", "CLOSED", "MERGED", "PENDING"} else ""


def _merge_shas(node: dict[str, Any]) -> tuple[str, ...]:
    nodes = [node, *(value for value in node.values() if isinstance(value, dict))]
    return tuple(_keyed_shas(nodes))


def pull_states(nodes: list[dict[str, Any]]) -> list[PullState]:
    """The pull request states that JSON objects report."""
    found: list[PullState] = []
    for node in nodes:
        state = _state(node)
        if state:
            found.append(PullState(_number(node), state, _merge_shas(node)))
    return found


def merge_lines(rows: list[str]) -> list[PullState]:
    """The merge line that ``gh pr merge`` or the merge script prints."""
    found: list[PullState] = []
    for row in rows:
        match = _MERGE_LINE.search(row)
        if match:
            found.append(PullState(int(match.group(1) or match.group(2)), "MERGED"))
    return found


def logged_merges(rows: list[str]) -> list[PullState]:
    """Squash-merge rows of ``git log``: a SHA first and ``(#N)`` last."""
    found: list[PullState] = []
    for row in rows:
        sha, number = _LEADING_SHA.match(row), _SUBJECT_PR.search(row[-12:])
        if sha and number:
            found.append(PullState(int(number.group(1)), "MERGED", (sha.group(1),)))
    return found


def pull_numbers(rows: list[str]) -> list[int]:
    """The PR numbers in ``/pull/N`` links."""
    return [int(number) for row in rows for number in _PULL_URL.findall(row)]


_CHECK_STATES = {
    "success": "pass",
    "pass": "pass",
    "neutral": "skip",
    "skipped": "skip",
    "skipping": "skip",
    "failure": "fail",
    "fail": "fail",
    "error": "fail",
    "timed_out": "fail",
    "action_required": "fail",
    "startup_failure": "fail",
    "cancelled": "fail",
    "cancel": "fail",
}


def _check_row(node: dict[str, Any]) -> CheckRow | None:
    lowered = {key.lower(): value for key, value in node.items()}
    name = lowered.get("name", lowered.get("context"))
    states = [lowered.get(key) for key in ("conclusion", "bucket", "state", "status")]
    first = next((value for value in states if isinstance(value, str) and value), None)
    if not isinstance(name, str) or first is None:
        return None
    required = lowered.get("isrequired")
    known = required if isinstance(required, bool) else None
    return CheckRow(name, _CHECK_STATES.get(first.lower(), "pending"), known)


def check_rows(rows: list[str], nodes: list[dict[str, Any]]) -> list[CheckRow]:
    """The check runs of ``gh pr checks`` rows or a JSON check list."""
    found = [row for row in map(_check_row, nodes) if row is not None]
    if found:
        return found
    matches = [match for match in map(_CHECK_ROW.match, rows) if match]
    return [CheckRow(m.group(1).strip(), _CHECK_STATES.get(m.group(2), "pending")) for m in matches]


def check_tally(rows: list[str], nodes: list[dict[str, Any]]) -> list[CheckRow]:
    """Check runs without names, from output that only counts them by state."""
    counts: dict[str, int] = {}
    for node in nodes:
        if node and all(key in _CHECK_STATES or key == "pending" for key in node):
            counts = {key: value for key, value in node.items() if isinstance(value, int)}
    if not counts:
        found = [match for match in map(_TALLY_ROW.match, rows) if match]
        counts = {match.group(2): int(match.group(1)) for match in found}
    return [
        CheckRow("", _CHECK_STATES.get(state, "pending"))
        for state, count in counts.items()
        for _ in range(min(count, _MAX_CHECKS))
    ]

"""Facts read from tool output: test totals, commits, pushes, PR states, checks.

Every parser works one line at a time on lines of a bounded length, or on JSON
that the standard library decodes. A shape it does not know gives no fact.
"""

from __future__ import annotations

import json
import re
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from .model import plain_text, whole_number

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .model import JsonObject, JsonValue

MAX_LINE_CHARS = 2_000
MAX_JSON_CHARS = 200_000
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
_SUITES = re.compile(r"[ \t]{0,12}Test (?:Suites:|Files)[ \t]{1,12}(?:([1-9]\d{0,6}) failed)?")
_NODE = re.compile(r"[#\u2139] (pass|fail|skipped|cancelled) (\d{1,7})$")
_UNITTEST = re.compile(r"Ran (\d{1,7}) tests? in \d")
_UNITTEST_FAIL = re.compile(r"FAILED \(")
_UNITTEST_COUNT = re.compile(r"\b(expected failures|failures|errors|skipped)=(\d{1,7})")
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
_UPDATING = re.compile(r"Updating ([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})")
_ONE_LINE = re.compile(r"[*|/\\ ]{0,12}([0-9a-f]{7,12}) (?=[A-Za-z(])")
_LABELED_SHA = re.compile(
    r"\b(?:HEAD|head|sha|SHA|commit)(?: is now at)?[=: ]{1,3}([0-9a-f]{7,40})\b"
)
_FILE_KEYS = {"filename", "encoding"}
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
_FAILED = {"failed", "failing", "error", "errors", "fail", "failures", "cancelled"}


class RunTotal(NamedTuple):
    """The end line of one test run."""

    passed: int
    failed: int
    skipped: int = 0


class PullState(NamedTuple):
    """What one output says about one pull request. ``number`` 0 means unnamed."""

    number: int
    state: str
    shas: tuple[str, ...] = ()


class CheckRow(NamedTuple):
    """One check run: ``pass``, ``skip``, ``fail``, or ``pending``."""

    name: str
    state: str
    required: bool | None = None


class Push(NamedTuple):
    """The refs that one push moved, or the fact that the remote refused it.

    ``made`` holds the local branches that the push created on the remote, and ``bases`` the
    commits that the moved refs had before.
    """

    shas: tuple[str, ...]
    refs: tuple[str, ...]
    refused: bool
    current: bool = False
    made: tuple[str, ...] = ()
    bases: tuple[str, ...] = ()


# The output's lines with text, of a bounded length and without terminal colors.
def lines(output: str, limit: int = MAX_LINE_CHARS) -> list[str]:
    text = _ANSI.sub("", output) if "\x1b" in output else output
    cut = (line[:limit].rstrip() for line in text.split("\n") if line)
    return [line for line in cut if line]


def _tally(pairs: list[tuple[str, str]]) -> RunTotal:
    passed = failed = skipped = 0
    for word, number in pairs:
        lowered = word.lower()
        passed += int(number) if lowered in _PASSED else 0
        failed += int(number) if lowered in _FAILED else 0
        skipped += int(number) if lowered == "skipped" else 0
    return RunTotal(passed, failed, skipped)


# The total on a line that holds a whole summary.
def _line_total(line: str) -> RunTotal | None:
    pairs: list[tuple[str, str]] = []
    if _PYTEST_END.match(line) or _JEST.match(line):
        pairs = [(word, number) for number, word in _COUNT_WORD.findall(line)]
    elif _KEYED_ROW.match(line) and "Passed:" in line and "Failed:" in line:
        pairs = _KEYED.findall(line)
    return _tally(pairs) if pairs else None


# The totals of one line. Jest and Vitest name a file that did not load only in the row before,
# so without that row and the ``whole`` output their total counts only with a failure.
def _line_totals(rows: list[str], *, whole: bool) -> Iterator[tuple[int, RunTotal]]:
    for place, row in enumerate(rows):
        total = _line_total(row)
        if total and _JEST.match(row):
            suites = [m for m in map(_SUITES.match, rows[max(place - 2, 0) : place]) if m]
            broken = any(match.group(1) for match in suites)
            total = total._replace(failed=max(total.failed, int(broken)))
            total = total if whole or suites or total.failed else None
        if total:
            yield place, total


def _cargo_total(rows: list[str]) -> RunTotal | None:
    pairs = [
        (word, number)
        for row in rows
        if _CARGO.match(row)
        for number, word in _COUNT_WORD.findall(row)
    ]
    return _tally(pairs) if pairs else None


def _node_total(rows: list[str]) -> RunTotal | None:
    pairs = [match.groups() for match in map(_NODE.match, rows) if match]
    found = [(word, number) for word, number in pairs if word and number]
    return _tally(found) if {word for word, _ in found} >= {"pass", "fail"} else None


# Each "5 passing" with the "1 failing" row that comes before the next run.
def _mocha_totals(rows: list[str]) -> Iterator[tuple[int, RunTotal]]:
    starts = [(place, match) for place, match in enumerate(map(_MOCHA.match, rows)) if match]
    ends = [*(place for place, _ in starts[1:]), len(rows)]
    for (place, match), end in zip(starts, ends, strict=False):
        failing = next(filter(None, map(_MOCHA_FAIL.match, rows[place:end])), None)
        yield place, RunTotal(int(match.group(1)), int(failing.group(1)) if failing else 0)


def _unittest_totals(rows: list[str]) -> Iterator[tuple[int, RunTotal]]:
    starts = [(place, match) for place, match in enumerate(map(_UNITTEST.match, rows)) if match]
    for position, match in starts:
        for end in rows[position + 1 : position + 4]:
            if end.startswith("OK") or _UNITTEST_FAIL.match(end):
                counts = {word: int(number) for word, number in _UNITTEST_COUNT.findall(end)}
                skipped = counts.pop("skipped", 0) + counts.pop("expected failures", 0)
                failed = max(sum(counts.values()), 0 if end.startswith("OK") else 1)
                passed = max(int(match.group(1)) - failed - skipped, 0)
                yield position, RunTotal(passed, failed, skipped)
                break


# Every test-run total in the output, in output order. Mocha and Cargo can print a failure on a
# row after the passes, so without the ``whole`` output their totals count only with a failure.
def run_totals(rows: list[str], *, whole: bool = True) -> list[RunTotal]:
    found: list[tuple[int, RunTotal | None]] = [*_line_totals(rows, whole=whole)]
    found += _unittest_totals(rows)
    cargo = [place for place, row in enumerate(rows) if _CARGO.match(row)]
    split: list[tuple[int, RunTotal | None]] = [*_mocha_totals(rows)]
    split += [(place, _cargo_total(rows)) for place in cargo[-1:]]
    found += [(place, total) for place, total in split if whole or (total and total.failed)]
    nodes = [place for place, row in enumerate(rows) if _NODE.match(row)]
    found += [(place, _node_total(rows)) for place in nodes[-1:]]
    found.sort(key=itemgetter(0))
    return [total for _, total in found if total is not None]


# The ids that pytest names on its FAILED and ERROR lines.
def failed_tests(rows: list[str]) -> list[str]:
    return [match.group(1) for match in map(_FAILED_ID.match, rows) if match]


# The last SHA that ``git commit`` printed for each branch.
def commits(rows: list[str]) -> dict[str, str]:
    return {match.group(1): match.group(2) for match in map(_COMMIT.match, rows) if match}


# What ``git push`` printed, or ``None`` when it printed no result.
def push_result(rows: list[str]) -> Push | None:
    ranges = [match for match in map(_RANGE.match, rows) if match and not _is_fetched(match, 3)]
    new = [match for match in map(_NEW_REF.match, rows) if match and not _is_fetched(match, 1)]
    refused = any(_REFUSED.match(row) for row in rows)
    current = any(row.startswith("Everything up-to-date") for row in rows)
    if not (ranges or new or refused or current):
        return None
    refs = [match.group(4) for match in ranges] + [match.group(2) for match in new]
    shas = tuple(match.group(2) for match in ranges)
    made = tuple(match.group(1) for match in new)
    bases = tuple(match.group(1) for match in ranges)
    return Push(shas, tuple(refs), refused, current, made, bases)


# Whether the row is one of ``git fetch``, such as ``main -> origin/main``.
def _is_fetched(row: re.Match[str], source: int) -> bool:
    return row.group(source + 1).endswith("/" + row.group(source))


# The JSON values that start at the beginning of a line.
def json_documents(output: str) -> list[JsonValue]:
    decoder = json.JSONDecoder()
    found: list[JsonValue] = []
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


# Every JSON object in ``documents``, parents before children.
def objects(documents: list[JsonValue]) -> list[JsonObject]:
    found: list[JsonObject] = []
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


# Whether the object is a file, a tree or a tag, which has a ``sha`` that is no commit.
def _is_no_commit(node: JsonObject) -> bool:
    kinds = {"blob", "tree", "tag", "file", "dir", "symlink", "submodule"}
    listed, kind = isinstance(node.get("tree"), list), node.get("type")
    named = isinstance(kind, str) and kind in kinds
    return named or listed or not node.keys().isdisjoint(_FILE_KEYS)


def _keyed_shas(nodes: list[JsonObject]) -> Iterator[str]:
    trees = {id(node.get("tree")) for node in nodes if isinstance(node.get("tree"), dict)}
    for node in nodes:
        if _is_no_commit(node) or id(node) in trees:
            continue
        for key, value in node.items():
            named = any(part in key.lower() for part in ("sha", "oid", "commit", "head"))
            if named and isinstance(value, str) and _HEX.fullmatch(value):
                yield value


# SHAs in a named place that means "this is a commit", not hex text anywhere.
def placed_shas(rows: list[str], nodes: list[JsonObject]) -> set[str]:
    found = set(_keyed_shas(nodes)) | set(commits(rows).values())
    for row in rows:
        moved = _RANGE.match(row)
        if moved:
            found.update(moved.group(1, 2))
        found.update(_LABELED_SHA.findall(row))
    return found


# Short SHAs at the start of a line with a subject after them.
def subject_shas(rows: list[str]) -> set[str]:
    return {match.group(1) for match in map(_ONE_LINE.match, rows) if match}


# The first SHA at the start of a line, or an empty string. A row ``a..b`` moved a ref to ``b``.
# A row of ``git fetch`` shows a branch of the remote, not the local one.
def first_sha(rows: list[str]) -> str:
    fetched = {m.string for m in map(_RANGE.match, rows) if m and _is_fetched(m, 3)}
    local = (row for row in rows if row not in fetched)
    row = next(filter(_LEADING_SHA.match, local), "")
    moved, shown = _RANGE.match(row) or _UPDATING.match(row), _LEADING_SHA.match(row)
    if row.startswith("Updating") and "Fast-forward" not in rows:
        return ""  # The merge stopped, or the output does not show its end.
    return moved.group(2) if moved else shown.group(1) if shown else ""


# SHAs at the start of a line. The command decides whether they are commits.
def leading_shas(rows: list[str]) -> set[str]:
    return {match.group(1) for match in map(_LEADING_SHA.match, rows) if match}


def pull_number(node: JsonObject) -> int:
    keys = ("number", "Number", "pull_request", "PullRequest", "pr")
    named = next(filter(None, (whole_number(node.get(key)) for key in keys)), 0)
    url = node.get("url")
    match = _PULL_URL.search(url[:300]) if isinstance(url, str) else None
    return named or (int(match.group(1)) if match else 0)


# REST calls a merged pull request "closed" too, so that word alone gives "ENDED":
# not open, and maybe merged.
def _state(node: JsonObject) -> str:
    match node:
        case {"merged": True | "true"}:
            return "MERGED"
        case {"mergedAt": str(when)} | {"merged_at": str(when)} if when[:4].isdecimal():
            return "MERGED"
        case {"state": "closed", "merged": False | "false"}:
            return "CLOSED"
        case {"state": "closed", "merged_at": None}:
            return "CLOSED"
        case {"state": "closed"}:
            return "ENDED"
    value = node.get("state", node.get("State"))
    known = value.upper() if isinstance(value, str) else ""
    return known if known in {"OPEN", "CLOSED", "MERGED", "PENDING"} else ""


def _names_merge(key: str) -> bool:
    return "merge" in key and not any(part in key for part in ("head", "base", "potential"))


# The merge commits of one pull request, only from keys that say so. A plain ``commit`` can be
# its last commit, and its head and its base are other commits too.
def _merge_shas(node: JsonObject) -> tuple[str, ...]:
    own = {key: value for key, value in node.items() if _names_merge(key.lower())}
    return tuple(_keyed_shas([own, *(v for v in own.values() if isinstance(v, dict))]))


# The pull request states that JSON objects report.
def pull_states(nodes: list[JsonObject]) -> list[PullState]:
    found: list[PullState] = []
    for node in nodes:
        state = _state(node)
        if state:
            found.append(PullState(pull_number(node), state, _merge_shas(node)))
    return found


# The merge line that ``gh pr merge`` or the merge script prints.
def merge_lines(rows: list[str]) -> list[PullState]:
    found: list[PullState] = []
    for row in rows:
        match = _MERGE_LINE.search(row)
        if match:
            found.append(PullState(int(match.group(1) or match.group(2)), "MERGED"))
    return found


# Squash-merge rows of ``git log``: a SHA first and ``(#N)`` last.
def logged_merges(rows: list[str]) -> list[PullState]:
    found: list[PullState] = []
    for row in rows:
        sha, number = _LEADING_SHA.match(row), _SUBJECT_PR.search(row[-12:])
        if sha and number:
            found.append(PullState(int(number.group(1)), "MERGED", (sha.group(1),)))
    return found


# The PR numbers in ``/pull/N`` links.
def pull_numbers(rows: list[str]) -> list[int]:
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


def _check_row(node: JsonObject) -> CheckRow | None:
    lowered = {key.lower(): value for key, value in node.items()}
    name = lowered.get("name", lowered.get("context"))
    states = [lowered.get(key) for key in ("conclusion", "bucket", "state", "status")]
    first = next((value for value in states if isinstance(value, str) and value), None)
    if not isinstance(name, str) or first is None:
        return None
    known = {"True": True, "False": False}.get(plain_text(lowered.get("isrequired")))
    return CheckRow(name, _CHECK_STATES.get(first.lower(), "pending"), known)


# The check runs of ``gh pr checks`` rows or a JSON check list.
def check_rows(rows: list[str], nodes: list[JsonObject]) -> list[CheckRow]:
    found = [row for row in map(_check_row, nodes) if row is not None]
    matches = [match for match in map(_CHECK_ROW.match, rows) if match]
    return found or [
        CheckRow(m.group(1).strip(), _CHECK_STATES.get(m.group(2), "pending")) for m in matches
    ]


# Check runs without names, from output that only counts them by state.
def check_tally(rows: list[str], nodes: list[JsonObject]) -> list[CheckRow]:
    counts: dict[str, int] = {}
    for node in nodes:
        if node and all(key in _CHECK_STATES or key == "pending" for key in node):
            counts = {key: value for key, value in node.items() if isinstance(value, int)}
    if not counts:
        found = [match for match in map(_TALLY_ROW.match, rows) if match]
        counts = {match.group(2): int(match.group(1)) for match in found}
    if max(counts.values(), default=0) > _MAX_CHECKS:
        return []
    return [
        CheckRow("", _CHECK_STATES.get(state, "pending"))
        for state, count in counts.items()
        for _ in range(count)
    ]

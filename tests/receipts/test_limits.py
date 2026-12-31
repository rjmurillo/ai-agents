"""Time bounds, hostile input, and the import rule (REQ-050 AC-7, AC-19 to AC-21)."""

from __future__ import annotations

import ast
import importlib
import json
import pkgutil
import re
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import scripts.receipts
from scripts.receipts import (
    KINDS,
    Budget,
    BudgetExceededError,
    judge_turn,
    last_reply_turn,
    read_session,
)
from scripts.receipts.claims import MAX_CLAIMS, find_claims
from scripts.receipts.facts import Evidence
from scripts.receipts.shell import parse
from scripts.receipts.text import MAX_LINE_CHARS
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import (
    CallSpec,
    Record,
    TurnSpec,
    claude_records,
    copilot_records,
    lines,
    present,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.receipts.model import JsonValue

PACKAGE = Path(scripts.receipts.__file__).parent
HOSTILE_CHARS = 100_000
SCAN_SECONDS = 1.0
READ_SECONDS = 2.0
REPLY_SECONDS = 3.0
SIZE_LIMIT_SECONDS = 5.0
STAMPS_IN_LAST_TURN = 4
SEEDS = (
    " ", "\t", "a", "1", "f0", "#", "/", ".", "-", "*", "`", "[", "(", "|", "=", ":", "_", "\\",
    "1 ", "a ", "a.", "a/", "1,", "#1 ", "# ", "* ", "- ", "=1 ", "1 passed, ", "36 tests ",
    "36 of ", "all ", "tests ", "test tests ", "checks ", "PR #1 ", "PR ", "merged ", "opened ",
    "created `a", "created ", "deployed ", "published ", "https://a", "https://", "pushed ",
    "build ", "def test_", "test('", "open(a", "--deselect ", "FAILED a::", "[a", "a1b2c3d",
    "a1b2c3d..", "a1b2c3d ", "* [new branch] ", "not ", "is ", "(#1", "/pull/", '"', "'", "\n",
    "\u2139 pass ", "Ran 1 test", "test result: ok. ", "Tests: ", "commit ", "HEAD ", "a, ",
    "://", "HEAD is now at ", '.open("', "open((",
)  # fmt: skip


def _patterns() -> dict[str, re.Pattern[str]]:
    found = {}
    for info in pkgutil.iter_modules([str(PACKAGE)]):
        module = importlib.import_module(f"scripts.receipts.{info.name}")
        for name, value in vars(module).items():
            values = list(value.values()) if isinstance(value, dict) else value
            for place, item in enumerate(values if isinstance(values, (tuple, list)) else [values]):
                last = item[-1] if isinstance(item, tuple) and item else item
                if isinstance(last, re.Pattern):
                    found[f"{info.name}.{name}.{place}"] = last
    return found


PATTERNS = _patterns()


def _hostile(seed: str, chars: int = HOSTILE_CHARS) -> str:
    return seed * (chars // len(seed))


def _seconds(pattern: re.Pattern[str], text: str) -> float:
    start = time.process_time()
    for _ in pattern.finditer(text):
        pass
    return time.process_time() - start


def _slowest(pattern: re.Pattern[str]) -> float:
    """The slowest full-size scan. A short scan of every seed picks the ones to try.

    Returns:
        Seconds of CPU.
    """
    short = sorted(SEEDS, key=lambda seed: _seconds(pattern, _hostile(seed, HOSTILE_CHARS // 20)))
    return max(_seconds(pattern, _hostile(seed)) for seed in short[-5:])


@pytest.mark.parametrize("name", sorted(PATTERNS))
def test_each_pattern_reads_hostile_text_in_time(name: str) -> None:
    # Clock kept: AC-20 states this limit in seconds, and the cost sits inside one regex call, where
    # no count sees it. The slowest of 90 patterns takes 0.16 to 0.19 s of CPU (3 runs at once,
    # 2026-12-29), so the bound leaves about 5 times headroom. A quadratic pattern takes minutes.
    expect(_slowest(PATTERNS[name]) < SCAN_SECONDS, f"{name} is slow")


def _module_level_patterns(path: Path) -> int:
    nodes: list[ast.AST] = [ast.parse(path.read_text(encoding="utf-8"))]
    found = 0
    while nodes:
        node = nodes.pop()
        found += isinstance(node, ast.Call) and ast.unparse(node.func) == "re.compile"
        nodes += [n for n in ast.iter_child_nodes(node) if not isinstance(n, ast.FunctionDef)]
    return found


def test_the_pattern_scan_finds_every_module_level_pattern() -> None:
    written = sum(_module_level_patterns(path) for path in PACKAGE.glob("*.py"))

    expect_equal(len({(pattern.pattern, pattern.flags) for pattern in PATTERNS.values()}), written)


# One line of 100 KB, and many lines that each stay below the line limit.
@pytest.mark.parametrize("length", [HOSTILE_CHARS, MAX_LINE_CHARS])
@pytest.mark.parametrize("seed", SEEDS)
def test_the_claim_finder_reads_a_hostile_reply_in_time(seed: str, length: int) -> None:
    reply = "\n".join([_hostile(seed, length)] * (HOSTILE_CHARS // length))
    start = time.process_time()
    claims = find_claims(reply)

    # Clock kept: the cost sits inside the regex calls. The slowest seed takes about 1.1 s at a
    # host load of 25 (2026-12-29), and the hook stops after 5 s. The seed "a, " took 21 s when
    # each clause searched its whole sentence again.
    expect(time.process_time() - start < REPLY_SECONDS, "claim finder is slow")
    expect(len(claims) <= MAX_CLAIMS, f"{len(claims)} claims")


EVERY_KIND = (
    "36 tests pass. CI is green. The build passes. Commit `a1b2c3d` is on main. I committed it. "
    "I pushed it. PR 12 is merged. I opened PR 13. The app is deployed. "
    "I published it at https://a.test/b. I updated `src/a.py`. 7 files changed."
)
PRODUCERS = (
    "pytest -q", "gh pr checks 12", "npm run build", "git log --oneline", "git commit -m x",
    "git push", "gh pr view 12 --json state", "gh pr create", "npx wrangler deploy",
)  # fmt: skip


OWN_VALUES = ("7 ", "7 a ", "7 file", "12 ", "https://a.test/b", "https://a.test/b/ ", "a1b2c3d ")


@pytest.mark.parametrize("seed", [*SEEDS, *OWN_VALUES])
def test_the_judges_read_hostile_output_in_time(seed: str) -> None:
    calls: list[CallSpec] = [{"run": command, "out": _hostile(seed)} for command in PRODUCERS]
    raw = lines(claude_records([{"calls": calls, "reply": EVERY_KIND}]))
    start = time.process_time()
    session = read_session(raw)
    stamps = judge_turn(session, session.turns[0])

    # Clock kept: the cost sits inside the regex calls. The slowest seed takes 0.04 to 0.06 s of
    # CPU for nine hostile outputs of 100 KB, with the session build included (2026-12-29).
    # A quadratic pattern takes minutes.
    expect(time.process_time() - start < READ_SECONDS, "judges are slow")
    expect_equal({stamp.claim.kind for stamp in stamps}, set(KINDS))


@pytest.mark.parametrize(
    "seed", ["$(", "`", '"', "'", "(", "<<A\n", ">", "a;", "\\", '"$(', "bash -c ", "<<' '\n "]
)
def test_the_shell_reader_takes_a_hostile_command_in_time(seed: str) -> None:
    start = time.process_time()
    parse(_hostile(seed))

    # Clock kept: the parser's cost sits in string scans. The slowest seed takes 0.06 to 0.08 s
    # (3 runs at once, 2026-12-29), about 12 times headroom.
    expect(time.process_time() - start < SCAN_SECONDS, "shell reader is slow")


@pytest.mark.parametrize("unit", ["<<A\n", "$(<<A\n)"])
def test_many_open_here_documents_are_read_in_time(unit: str) -> None:
    start = time.process_time()
    parse('git commit -m "$(' + _hostile(unit))

    # Clock kept: a search for each end mark was the cost, which no count sees. It takes 0.05 s
    # of CPU, and took 2 to 9 s with one search for each mark (2026-12-31).
    expect(time.process_time() - start < SCAN_SECONDS, "here-documents are slow")


def test_thousands_of_joined_commands_are_judged_in_time() -> None:
    call: CallSpec = {"run": "a&&" * 3000 + "a", "out": "x"}
    session = read_session(lines(claude_records([{"calls": [call], "reply": EVERY_KIND}])))

    start = time.process_time()
    judge_turn(session, session.turns[0])

    # Clock kept: the cost was a look at all commands for each command. It takes about 0.3 s
    # of CPU, and took over 10 s before (2026-12-31).
    expect(time.process_time() - start < READ_SECONDS, "joined commands are slow")


@pytest.mark.parametrize("build", [claude_records, copilot_records])
def test_a_4_mb_transcript_takes_under_2_seconds(
    build: Callable[[list[TurnSpec]], list[Record]],
) -> None:
    row = "src/module_name.py:120: some ordinary line of tool output, number 42\n"
    calls: list[CallSpec] = [{"run": f"grep -rn word{i} src", "out": row * 90} for i in range(8)]
    turn: TurnSpec = {
        "calls": calls,
        "reply": "I read the module. 42 files changed, and `a1b2c3d` is new.",
    }
    last: TurnSpec = {
        "calls": [{"run": "pytest -q", "out": row * 50 + "36 passed in 1.20s"}],
        "reply": "36 tests pass. Commit `a1b2c3d` is on main. I pushed. 7 files changed.",
    }
    raw = lines(build([*[turn] * 82, last]))
    expect(sum(map(len, raw)) > 4 * 1024 * 1024, "transcript is under 4 MB")

    start = time.process_time()
    session = read_session(raw)
    judged = present(last_reply_turn(session))
    stamps = judge_turn(session, judged)

    # Clock kept: AC-21 states this limit in seconds. The slower format takes 0.07 to 0.12 s with
    # the session build included (3 runs at once, 2026-12-29), about 16 times headroom.
    expect(time.process_time() - start < READ_SECONDS, "4 MB read is slow")
    expect_equal(len(stamps), STAMPS_IN_LAST_TURN)


def test_thousands_of_failing_totals_take_under_2_seconds() -> None:
    rows = "FAILED t.py::test_x - e\n" + "1 failed in 1.00s\n" * 3000
    failed: CallSpec = {"run": "pytest -q", "out": rows, "ok": False}
    calls = [failed] * 5 + [{"run": "pytest -q", "out": "9 passed in 1.00s"}]
    session = read_session(lines(claude_records([{"calls": calls, "reply": "9 tests pass."}])))

    start = time.process_time()
    judge_turn(session, session.turns[0])

    # Clock kept: the judge compares failing totals with later runs, a product that a count of
    # calls does not show. 3,000 rows take 0.20 s of CPU and 9,000 rows 0.58 to 0.83 s
    # (3 runs each, 2026-12-30). 9,000 rows once took over 2 s on a loaded CI host.
    expect(time.process_time() - start < READ_SECONDS, "failing totals are slow")


@pytest.mark.parametrize("field", ["type", "head"])
def test_nested_json_is_read_in_time(field: str) -> None:
    node: JsonValue = [1] * 30_000
    for _ in range(900):
        node = {field: node}
    call: CallSpec = {"run": "gh api x", "out": json.dumps({"sha": "a1b2c3d", "x": node})}
    session = read_session(lines(claude_records([{"calls": [call], "reply": EVERY_KIND}])))

    start = time.process_time()
    judge_turn(session, session.turns[0])

    # Clock kept: the cost was the text of each nested value, which no count sees. It takes under
    # 0.1 s of CPU, and took 2.3 to 2.7 s before (2026-12-31).
    expect(time.process_time() - start < SCAN_SECONDS, "nested JSON is slow")


@pytest.mark.parametrize(
    ("run", "level", "field", "reply"),
    [
        ("gh pr view 12", {"state": "open"}, "number", "PR #12 is merged."),
        ("gh pr checks 12", {"name": "a", "state": "x"}, "isRequired", "CI is green."),
        ("gh api x", {"sha": "a1b2c3d"}, "url", "The head of PR #12 is `a1b2c3d`."),
        ("gh api x", {"sha": "a1b2c3d", "number": 13}, "x", "The head of PR #12 is `a1b2c3d`."),
        ("gh api x", {"oid": "b2c3d4e", "number": 12}, "x", "The head of PR #12 is `a1b2c3d`."),
    ],
)
def test_nested_objects_of_a_pull_request_are_read_in_time(
    run: str, level: dict[str, JsonValue], field: str, reply: str
) -> None:
    node: JsonValue = [1] * 30_000
    for _ in range(900):
        node = {**level, field: node}
    shown = json.dumps([{"sha": "a1b2c3d"}, node])
    call: CallSpec = {"run": run, "out": shown}
    session = read_session(lines(claude_records([{"calls": [call], "reply": reply}])))

    start = time.process_time()
    judge_turn(session, session.turns[0])

    # Clock kept: the cost was the text of each nested value, which no count sees. It takes under
    # 0.1 s of CPU, and took 2.8 to 10.6 s before (2026-12-31).
    expect(time.process_time() - start < SCAN_SECONDS, "nested objects are slow")


def test_a_command_with_thousands_of_printed_values_gives_no_receipt() -> None:
    call: CallSpec = {
        "run": 'pytest -q; echo "' + "b$\n" * 6000 + '"',
        "out": "1 passed in 1.00s\n" * 9000,
    }
    session = read_session(lines(claude_records([{"calls": [call], "reply": "1 test passed."}])))

    expect_equal(Evidence(session.turns[0].calls[0]).rows, [])
    expect_equal([s.verdict.value for s in judge_turn(session, session.turns[0])], ["no receipt"])


@pytest.mark.parametrize(
    ("command", "output", "reply"),
    [
        # The part after the limit shows an old log.
        (f"pytest >/dev/null;{' ' * 20_000}cat old.log", "35 passed in 1.20s", "35 tests pass."),
        # More checks than the reader counts.
        (
            "gh pr checks 12 | awk '{print $2}' | sort | uniq -c",
            "   2500 pass",
            "2000 checks pass.",
        ),
        # The failure can be in the part that the reader dropped.
        (
            "cargo test",
            f"test result: ok. 5 passed; 0 failed\n{'x' * 80}\n" * 3000,
            "All tests pass.",
        ),
    ],
)
def test_a_call_over_a_limit_gives_no_receipt(command: str, output: str, reply: str) -> None:
    call: CallSpec = {"run": command, "out": output}
    session = read_session(lines(claude_records([{"calls": [call], "reply": reply}])))

    expect_equal([s.verdict.value for s in judge_turn(session, session.turns[0])], ["no receipt"])


@pytest.mark.parametrize("folder", ["src", "/c/repo/src"])
def test_an_edit_on_windows_makes_a_run_old(folder: str) -> None:
    edit: CallSpec = {
        "tool": "Edit",
        "args": {"file_path": "C:\\repo\\lib\\a.py", "old_string": "x", "new_string": "y"},
        "out": "ok",
    }
    run: CallSpec = {"run": f"cd {folder} && pytest -q", "out": "5 passed in 0.10s"}
    records = claude_records([{"calls": [run, edit], "reply": "All tests pass."}])
    session = read_session(lines([{**record, "cwd": "C:\\repo"} for record in records]))

    expect_equal([s.verdict.value for s in judge_turn(session, session.turns[0])], ["no receipt"])


def test_a_2_mb_command_with_thousands_of_totals_gives_no_receipt_in_time() -> None:
    words = "1 passed " * 220_000
    call: CallSpec = {"run": f"pytest -q; printf '{words}\\n'", "out": "1 passed in 1.00s\n" * 9000}
    session = read_session(lines(claude_records([{"calls": [call], "reply": "1 test passed."}])))

    start = time.process_time()
    stamps = judge_turn(session, session.turns[0])

    # Clock kept: the cost is a search of the command for each row, which no count sees. It takes
    # 0.02 to 0.03 s of CPU (2026-12-29). Before the size limit it took 14 s.
    expect(time.process_time() - start < SIZE_LIMIT_SECONDS, "size limit did not hold")
    expect_equal([stamp.verdict.value for stamp in stamps], ["no receipt"])


def test_a_pull_request_number_of_4500_digits_is_no_number() -> None:
    call: CallSpec = {"run": "gh pr checks " + "9" * 4500, "out": "a\tpass\t1s\thttps://x"}
    session = read_session(lines(claude_records([{"calls": [call], "reply": "1 check passed."}])))

    expect_equal(
        [stamp.verdict.value for stamp in judge_turn(session, session.turns[0])], ["proven"]
    )


def test_the_judge_stops_at_its_deadline() -> None:
    session = read_session(
        lines(
            claude_records([{"calls": [{"run": "pytest", "out": ""}], "reply": "36 tests pass."}])
        )
    )
    ticks = iter([0.0, 6.0])

    with pytest.raises(BudgetExceededError):
        judge_turn(session, session.turns[0], Budget(5, clock=lambda: next(ticks)))


def test_the_package_imports_only_the_standard_library_and_itself() -> None:
    outside: set[str] = set()
    for path in PACKAGE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                outside.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                outside.add((node.module or "").split(".")[0])

    expect(outside <= sys.stdlib_module_names, f"imports outside: {outside}")


def test_text_far_behind_a_fence_mark_keeps_the_fence_open() -> None:
    no_end = "`" * 6_000 + " x"
    reply = f"```\n{no_end}\nAll tests pass.\n```"
    expect_equal(find_claims(reply), [])

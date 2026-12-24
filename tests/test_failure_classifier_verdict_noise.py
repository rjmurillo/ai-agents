"""Which failed calls the workaround finder leaves out, and which it keeps (issue #7950).

Each case is a failed call and a changed call that worked, so the pair is a
candidate unless a noise rule drops it. The kept cases are near misses of a
dropped shape.
"""

from __future__ import annotations

import pytest

from scripts.failure_classifier import FailureEvent, workaround_candidates
from tests.require_support import require_equal

FAILED = "tools/publish.py --title one --body-file a.md"
WORKED = "tools/publish.py --title one --body-file b.md"


def _shell(command: str, output: str = "ok", *, ok: bool = True) -> FailureEvent:
    return FailureEvent.build(tool="Bash", ok=ok, error=output, input=command, target=None)


def _seen(output: str, failed: str = FAILED, worked: str = WORKED) -> int:
    events = [_shell(failed, f"Exit code 1\n{output}", ok=False), _shell(worked)]
    return len(workaround_candidates(events))


VERDICTS = {
    "pytest summary": "error: see below\n=== 1 failed, 52 passed in 5.37s ===",
    "pytest failed node": "error: see below\nFAILED tests/test_a.py::test_b - assert 1 == 2",
    "failed assertion": "error: see below\nE   AssertionError: assert 1 == 2",
    "xunit summary": "error: see below\nFailed!  - Failed:     1, Passed:     4, Total: 5",
    "node summary": "error: see below\n\u2139 fail 2",
    "linter summary": "error: see below\nFound 1 error.",
    "tagged verdict": "error: see below\n  \x1b[31m[FAIL]\x1b[0m budget over the ceiling",
    "plain verdict": "error: see below\nFAIL lt-takeover-bare [long-tail]",
    "partition summary": "ERROR: pytest partitions failed: tests",
    "compiler diagnostic": "error: see below\nsrc/App.csproj : error NU1903: vulnerable package",
    "hook step": "error: see below\nPython lint and complexity........Failed",
    "hook runner": "ERROR: a debate log is required\nlefthook_runner: pre-commit FAILED (exit 1)",
}

KEPT = {
    "tool error": "error: the input was rejected",
    "failed to do something": "error: 3 failed to upload",
    "zero failed": "error: upload rejected\n0 failed, 4 passed",
    "push refused by the server": "error: failed to push some refs to 'https://example.com/r.git'",
    "stale lock": "fatal: Unable to create '/r/.git/index.lock': File exists.",
    "missing program": "error: cannot start\nenv: 'node': No such file or directory",
    "usage after a bad call": "usage: publish.py [--title T]\npublish.py: error: bad value",
}


@pytest.mark.parametrize("output", VERDICTS.values(), ids=VERDICTS.keys())
def test_a_tool_that_ran_and_said_no_is_not_a_candidate(output: str) -> None:
    require_equal(_seen(output), 0)


@pytest.mark.parametrize("output", KEPT.values(), ids=KEPT.keys())
def test_a_tool_that_broke_or_refused_stays_a_candidate(output: str) -> None:
    require_equal(_seen(output), 1)


def test_help_text_is_not_a_failure_but_the_same_usage_line_on_a_real_call_is() -> None:
    usage = "usage: publish.py [-h] [--title T]"
    require_equal(_seen(usage, failed=f"{FAILED} --help; ls missing*"), 0)
    require_equal(_seen(usage, failed=f"{FAILED} --help-topic"), 1)


@pytest.mark.parametrize(
    "output",
    [
        "/bin/bash: line 1: cd: /work/gone: No such file or directory",
        "python3: can't open file '/work/x.py': [Errno 2] No such file or directory",
        "(eval):1: no such file or directory: out/r2.diff",
        "ls: cannot access 'tests/test_x.py'",
    ],
)
def test_a_wrong_path_is_not_a_candidate(output: str) -> None:
    require_equal(_seen(f"error: see below\n{output}"), 0)


def test_a_harness_outage_is_not_a_candidate() -> None:
    outage = (
        "error: the model is temporarily unavailable (timed out), so auto mode cannot "
        "determine the safety of Bash right now."
    )
    require_equal(_seen(outage), 0)


def test_a_cut_inline_traceback_is_still_the_agents_own_code() -> None:
    cut = 'error: see below\nTraceback (most recent call last):\n  File "<stdin>", l'
    require_equal(_seen(cut), 0)


@pytest.mark.parametrize(("between", "expected"), [(4, 1), (5, 0)])
def test_a_success_counts_only_within_five_shell_calls(between: int, expected: int) -> None:
    events = [_shell(FAILED, "Exit code 1\nerror: the input was rejected", ok=False)]
    events += [_shell(f"tools/other{index}.sh") for index in range(between)]
    events.append(_shell(WORKED))
    require_equal(len(workaround_candidates(events)), expected)


BLOCKERS = {
    "missing module": "ModuleNotFoundError: No module named 'yaml'",
    "missing program": "zsh:1: command not found: jq",
    "missing interpreter": "env: 'node': No such file or directory",
    "stale lock": "fatal: Unable to create '/r/.git/index.lock': File exists.",
    "read-only disk": "error: cannot open '/r/FETCH_HEAD': Read-only file system",
    "denied write": "mv: cannot move 'a' to 'b': Permission denied",
}


def _blocked(output: str, failed: str = FAILED, worked: str = WORKED) -> list[bool]:
    events = [_shell(failed, f"Exit code 1\n{output}", ok=False), _shell(worked)]
    return [candidate.blocked for candidate in workaround_candidates(events)]


@pytest.mark.parametrize("output", BLOCKERS.values(), ids=BLOCKERS.keys())
def test_an_error_that_names_an_outside_blocker_is_marked(output: str) -> None:
    require_equal(_blocked(output), [True])


def test_an_argument_error_is_listed_but_not_marked() -> None:
    require_equal(_blocked("error: unrecognized arguments: --base-ref"), [False])


def test_a_check_that_could_not_start_is_marked() -> None:
    missing = "/usr/bin/python3: No module named pytest"
    failed, worked = "python3 -m pytest tests/test_a.py", "uv run python -m pytest tests/test_a.py"
    require_equal(_blocked(missing, failed, worked), [True])


def test_a_verdict_that_mentions_a_blocker_is_not_a_candidate() -> None:
    output = "E   ModuleNotFoundError: No module named 'yaml'\n=== 1 failed, 3 passed in 1s ==="
    require_equal(_blocked(output, "pytest tests/test_a.py", "uv run pytest tests/test_a.py"), [])


def test_a_safety_denial_that_mentions_a_blocker_is_not_a_candidate() -> None:
    require_equal(_blocked("The safety check denied this command: Permission denied"), [])

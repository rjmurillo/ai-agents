"""Which failed calls the workaround finder leaves out, and which it keeps (issue #7950).

Each case is a failed call and a changed call that worked, so the pair is a
candidate unless a noise rule drops it. The kept cases are near misses of a
dropped shape.
"""

from __future__ import annotations

import pytest

from scripts.failure_classifier import FailureEvent, workaround_candidates
from scripts.failure_classifier.failure_noise import SCAN_MAX_CHARS
from tests.require_support import require_equal

FAILED = "tools/publish.py --title one --body-file a.md"
WORKED = "tools/publish.py --title one --body-file b.md"


def _shell(command: str, output: str = "ok", *, ok: bool = True) -> FailureEvent:
    return FailureEvent.build(tool="Bash", ok=ok, error=output, input=command, target=None)


def _assert_candidates(
    expected: int, output: str, failed: str = FAILED, worked: str = WORKED
) -> None:
    events = [_shell(failed, f"Exit code 1\n{output}", ok=False), _shell(worked)]
    require_equal(len(workaround_candidates(events)), expected)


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
    "bare name in Python": "FileNotFoundError: [Errno 2] No such file or directory: 'gh'",
    "broken Node install": "Error: Cannot find module '/r/node_modules/a/index.js'",
    "usage after a bad call": "usage: publish.py [--title T]\npublish.py: error: bad value",
}


@pytest.mark.parametrize("output", VERDICTS.values(), ids=VERDICTS.keys())
def test_a_tool_that_ran_and_said_no_is_not_a_candidate(output: str) -> None:
    _assert_candidates(0, output)


@pytest.mark.parametrize("output", KEPT.values(), ids=KEPT.keys())
def test_a_tool_that_broke_or_refused_stays_a_candidate(output: str) -> None:
    _assert_candidates(1, output)


def test_help_text_is_not_a_failure_but_the_same_usage_line_on_a_real_call_is() -> None:
    usage = "usage: publish.py [-h] [--title T]"
    _assert_candidates(0, usage, failed=f"{FAILED} --help; ls missing*")
    _assert_candidates(1, usage, failed=f"{FAILED} --help-topic")


@pytest.mark.parametrize(
    "output",
    [
        "/bin/bash: line 1: cd: /work/gone: No such file or directory",
        "python3: can't open file '/work/x.py': [Errno 2] No such file or directory",
        "(eval):1: no such file or directory: out/r2.diff",
        "ls: cannot access 'tests/test_x.py'",
        "ls: cannot access 'tests/x': No such file or directory",
        "ls: cannot access 'README.md/x': Not a directory",
        "FileNotFoundError: [Errno 2] No such file or directory: 'out/r2.diff'",
        "FileNotFoundError: [Errno 2] No such file or directory: 'r2.diff'",
        "Error: Cannot find module '/work/scripts/build.js'",
        "Error: Cannot find module 'C:\\work\\scripts\\build.js'",
        "Error: Cannot find module './node_modules_helper.js'",
        "sh: 1: ./gone.sh: not found",
        "/usr/bin/env: './gone': No such file or directory",
        "env: tools/gone: No such file or directory",
        "sh: 4: declare: not found",
        "File \"<string>\", line 1\n[Errno 2] No such file or directory: 'data'",
    ],
)
def test_a_wrong_path_is_not_a_candidate(output: str) -> None:
    _assert_candidates(0, f"error: see below\n{output}")


@pytest.mark.parametrize(
    "reason",
    [
        "Stale file handle",
        "Permission denied",
        "Input/output error",
        "Transport endpoint is not connected",
    ],
)
def test_a_path_that_the_system_cannot_reach_stays_a_candidate(reason: str) -> None:
    _assert_candidates(1, f"ls: cannot access '/mnt/share': {reason}")


def test_a_header_that_the_compiler_cannot_find_stays_a_candidate() -> None:
    _assert_candidates(1, "a.c:1:10: fatal error: Python.h: No such file or directory")


def test_a_harness_outage_is_not_a_candidate() -> None:
    outage = (
        "error: the model is temporarily unavailable (timed out), so auto mode cannot "
        "determine the safety of Bash right now."
    )
    _assert_candidates(0, outage)


def test_a_cut_inline_traceback_is_still_the_agents_own_code() -> None:
    cut = 'error: see below\nTraceback (most recent call last):\n  File "<stdin>", l'
    _assert_candidates(0, cut)


@pytest.mark.parametrize(("between", "expected"), [(4, 1), (5, 0)])
def test_a_success_counts_only_within_five_shell_calls(between: int, expected: int) -> None:
    events = [_shell(FAILED, "Exit code 1\nerror: the input was rejected", ok=False)]
    events += [_shell(f"tools/other{index}.sh") for index in range(between)]
    events.append(_shell(WORKED))
    if len(workaround_candidates(events)) != expected:
        pytest.fail(f"expected {expected} candidates")


BLOCKERS = {
    "missing module": "ModuleNotFoundError: No module named 'yaml'",
    "missing program": "zsh:1: command not found: jq",
    "missing program, Bash": "/bin/bash: line 1: jq: command not found",
    "missing program, version": "bash: python3.12: command not found",
    "missing program, cmd": (
        "'pytest' is not recognized as an internal or external command,\r\n"
        "operable program or batch file."
    ),
    "missing program, PowerShell": (
        "pytest : The term 'pytest' is not recognized as the name of a cmdlet, function"
    ),
    "missing library, Linux": (
        "curl: error while loading shared libraries: libcurl.so.4: "
        "cannot open shared object file: No such file or directory"
    ),
    "missing library, Python": (
        "ImportError: libGL.so.1: cannot open shared object file: No such file or directory"
    ),
    "missing library, macOS": "dyld[9]: Library not loaded: @rpath/libssl.3.dylib",
    "stopped service": "dial unix /var/run/docker.sock: connect: no such file or directory",
    "missing program, make": "make: tsc: Command not found",
    "missing program, no name": "exit code 127 (command not found)",
    "missing program, Docker": 'exec: \\"node\\": executable file not found in $PATH',
    "missing interpreter": "env: 'node': No such file or directory",
    "missing interpreter, GNU env": "/usr/bin/env: \u2018node\u2019: No such file or directory",
    "missing interpreter, macOS env": "env: node: No such file or directory",
    "missing interpreter, BusyBox env": "env: can't execute 'node': No such file or directory",
    "missing interpreter, other env path": "/bin/env: 'node': No such file or directory",
    "missing interpreter, CRLF script": "env: \u2018python3\\r\u2019: No such file or directory",
    "missing interpreter, CRLF script, uutils": "env: $'python3\\r': No such file or directory",
    "missing interpreter, CRLF script, no quotes": "env: python3\r: No such file or directory",
    "missing interpreter, CRLF script, BusyBox": (
        "env: can't execute 'python3\r': No such file or directory"
    ),
    "missing interpreter, shebang flag": "env: 'python3 -u': No such file or directory",
    "broken install, Node": "Error: Cannot find module '/r/node_modules/a/index.js'",
    "missing module, Node": "Error: Cannot find module 'vitest'",
    "missing program, uv": "error: Failed to spawn: `pytest`\n  Caused by: No such file",
    "missing program, Python": "in _execute_child\n[Errno 2] No such file or directory: 'gh'",
    "missing program, Go": 'exec: "node": executable file not found in $PATH',
    "missing program, Node": "Error: spawn node ENOENT",
    "missing program with a version, Node": "Error: spawn python3.12 ENOENT",
    "missing program with a version, Python": (
        "in _execute_child\n[Errno 2] No such file or directory: 'python3.12'"
    ),
    "broken install, Node on Windows": "Error: Cannot find module 'C:\\r\\node_modules\\a\\i.js'",
    "broken install, Node on a drive": "Error: Cannot find module 'C:node_modules\\a\\i.js'",
    "missing built-in module, Node": "Error: Cannot find module 'node:sqlite'",
    "missing scoped module, Node": "Error: Cannot find module '@scope/pkg'",
    "missing program, BusyBox sh": "sh: pytest: not found",
    "missing package": "error: jq is not installed",
    "install hint": "gitleaks not found. Install it first",
    "held lock": "E: Could not get lock /var/lib/dpkg/lock",
    "locked database": "sqlite3.OperationalError: database is locked",
    "leftover program": "error: Executable already exists: ruff",
    "refused operation": "chown: a: Operation not permitted",
    "full disk": "write error: No space left on device",
    "unsolvable packages": "No solution found when resolving dependencies",
    "missing program with a version": "sh: 1: python3.12: not found",
    "missing program, sh": "/bin/sh: 1: pytest: not found",
    "missing interpreter, bash": "bash: ./t.sh: /bin/zsh: bad interpreter: No such file",
    "stale lock": "fatal: Unable to create '/r/.git/index.lock': File exists.",
    "read-only disk": "error: cannot open '/r/FETCH_HEAD': Read-only file system",
    "denied write": "mv: cannot move 'a' to 'b': Permission denied",
}


@pytest.mark.parametrize("output", BLOCKERS.values(), ids=BLOCKERS.keys())
def test_a_check_that_could_not_start_is_a_candidate(output: str) -> None:
    failed, worked = "python3 -m pytest tests/test_a.py", "uv run python -m pytest tests/test_a.py"
    _assert_candidates(1, output, failed, worked)


def test_a_check_that_failed_for_another_reason_is_not_a_candidate() -> None:
    failed, worked = "python3 -m pytest tests/test_a.py", "uv run python -m pytest tests/test_a.py"
    _assert_candidates(0, "error: the run stopped early", failed, worked)
    _assert_candidates(0, "env: unrecognized option '--x'", failed, worked)
    _assert_candidates(0, "Error: Cannot find module './gone.js'", failed, worked)
    _assert_candidates(0, "env: './gone': No such file or directory", failed, worked)
    _assert_candidates(0, "env: 'gone.py': No such file or directory", failed, worked)
    _assert_candidates(0, "error: Failed to spawn: `gone.py`", failed, worked)
    _assert_candidates(0, "sh: 1: gone.sh: not found", failed, worked)
    _assert_candidates(0, "/usr/bin/sh: 4: declare: not found", failed, worked)
    _assert_candidates(
        0, "error: Failed to spawn: `./gone.py`\n  Caused by: No such file", failed, worked
    )


@pytest.mark.parametrize(
    "output",
    [
        "Error: spawn gone.py ENOENT",
        "Error: spawn ./gone ENOENT",
        "in _execute_child\n[Errno 2] No such file or directory: 'gone.py'",
        "Error: Cannot find module './node_modules_helper.js'",
        "Error: Cannot find module './my_node_modules/gone.js'",
        "Error: Cannot find module 'C:\\work\\scripts\\build.js'",
        "Error: Cannot find module 'C:/work/scripts/build.js'",
        "Error: Cannot find module 'C:work\\scripts\\build.js'",
        "Error: Cannot find module 'C:build.js'",
        "Error: Cannot find module '.\\gone.js'",
        "error: Failed to spawn: `.\\pytest.exe`",
        "error: Failed to spawn: `C:\\work\\pytest.exe`",
        "env: '.\\gone': No such file or directory",
        "sh: 1: .\\gone: not found",
        "bash: gone.sh: command not found",
        "'gone.py' is not recognized as an internal or external command",
        "'.\\gone' is not recognized as an internal or external command",
        "The term './gone.ps1' is not recognized as a name of a cmdlet, function",
        "OSError: ./gone.so: cannot open shared object file: No such file or directory",
        "/bin/bash: line 1: gone.py: command not found",
        "zsh:1: command not found: gone.py",
        "zsh: command not found: gone.sh",
        "sudo: ./gone: command not found",
        "zsh: command not found: tools/gone",
        'exec: "gone.sh": executable file not found in $PATH',
        'exec: "./gone": executable file not found in $PATH',
    ],
)
def test_a_check_with_a_wrong_path_is_not_a_candidate(output: str) -> None:
    failed, worked = "python3 -m pytest tests/test_a.py", "uv run python -m pytest tests/test_a.py"
    _assert_candidates(0, output, failed, worked)
    # A command that is not a check gets the same answer for the same slip.
    _assert_candidates(0, f"error: see below\n{output}")


@pytest.mark.parametrize(
    "step", ["Step 1", "step 12", "Step #3", "stage 2/3", "deploy v1.2", "job build-4"]
)
def test_a_numbered_step_that_failed_is_not_a_test_verdict(step: str) -> None:
    failed, worked = "python3 -m pytest tests/test_a.py", "uv run python -m pytest tests/test_a.py"
    _assert_candidates(1, f"{step} failed: Permission denied", failed, worked)
    _assert_candidates(1, f"error: {step} failed: the server refused it")


def test_a_progress_line_that_failed_is_not_a_hook_verdict() -> None:
    _assert_candidates(1, "error: the server refused it\nConnecting... Failed")


@pytest.mark.parametrize(
    "summary",
    [
        "1 failed in 0.31s",
        "=== 12 failed, 52 passed in 5.37s ===",
        "Tests:       1 failed, 3 passed, 4 total",
        "Tests: 1 failed, 3 passed",
        " Test Files  1 failed (1)",
        "      Tests  1 failed | 3 passed (4)",
        "Tests 1 failed",
        "test result: FAILED. 3 passed; 1 failed; 0 ignored",
        "  2 failed\n    [chromium] a.spec.ts",
        "Summary (3 passed, 1 failed)",
    ],
)
def test_a_count_of_failed_tests_is_a_verdict(summary: str) -> None:
    output = f"error: Permission denied\n{summary}"
    _assert_candidates(0, output, "pytest tests/test_a.py", "uv run pytest tests/test_a.py")


def test_a_verdict_that_mentions_a_blocker_is_not_a_candidate() -> None:
    output = "E   ModuleNotFoundError: No module named 'yaml'\n=== 1 failed, 3 passed in 1s ==="
    _assert_candidates(0, output, "pytest tests/test_a.py", "uv run pytest tests/test_a.py")


@pytest.mark.parametrize("summary", ["FAILED (errors=1)", "=== 3 passed, 1 error in 2.10s ==="])
def test_a_suite_that_ran_and_hit_a_blocker_is_not_a_candidate(summary: str) -> None:
    output = f"PermissionError: [Errno 13] Permission denied: 'a'\n{summary}"
    _assert_candidates(
        0, output, "python3 -m pytest tests/test_a.py", "python3 -m pytest tests/test_a.py -v"
    )


def test_a_fixture_error_is_a_verdict() -> None:
    output = "E   ModuleNotFoundError: No module named 'yaml'\nERROR tests/test_a.py::test_b - x"
    _assert_candidates(0, output, "pytest tests/test_a.py", "uv run pytest tests/test_a.py")


def test_a_verdict_after_a_long_output_still_counts() -> None:
    output = f"No module named 'yaml'\n{'x' * 2 * SCAN_MAX_CHARS}\n=== 1 failed, 3 passed in 1s ==="
    _assert_candidates(0, output, "pytest tests/test_a.py", "uv run pytest tests/test_a.py")


def test_a_missing_versioned_program_counts_for_a_command_that_is_not_a_check() -> None:
    _assert_candidates(1, "error: x\n[Errno 2] No such file or directory: 'python3.12'")


@pytest.mark.parametrize(
    "program",
    ["'node'", "'python3\\r'", "$'python3\\r'", "'python3\r'", "python3\r", "'python3 -u'"],
)
def test_a_missing_interpreter_counts_for_a_command_that_is_not_a_check(program: str) -> None:
    _assert_candidates(1, f"error: x\n/usr/bin/env: {program}: No such file or directory")


@pytest.mark.parametrize(
    "kind", ["missing library, Linux", "missing library, Python", "stopped service"]
)
def test_a_missing_dependency_counts_for_a_command_that_is_not_a_check(kind: str) -> None:
    _assert_candidates(1, f"error: x\n{BLOCKERS[kind]}")


def test_a_uv_spawn_failure_counts_for_a_command_that_is_not_a_check() -> None:
    _assert_candidates(
        1, "error: Failed to spawn: `sometool`\n  Caused by: No such file or directory"
    )


def test_a_blocker_counts_even_when_an_inline_program_hit_it() -> None:
    output = "File \"<string>\", line 1\nModuleNotFoundError: No module named 'yaml'"
    failed, worked = (
        f"python3 -c 'import yaml'; {FAILED}",
        f"uv run python -c 'import yaml'; {FAILED}",
    )
    _assert_candidates(1, output, failed, worked)


def test_a_safety_denial_that_mentions_a_blocker_is_not_a_candidate() -> None:
    _assert_candidates(0, "The safety check denied this command: Permission denied")

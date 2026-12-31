"""The shell reader: programs, wrappers, redirects, and directories."""

from __future__ import annotations

import pytest

from scripts.receipts.outputs import run_totals
from scripts.receipts.shell import parse, resolve
from tests.lib.expectations import expect, expect_equal


@pytest.mark.parametrize(
    ("command", "programs"),
    [
        ("pytest -q", ["pytest"]),
        ("a && b || c; d | e", ["a", "b", "c", "d", "e"]),
        ("CI=1 timeout 60 uv run --frozen pytest", ["pytest"]),
        ("flock /tmp/lock git push", ["git"]),
        ("env A=1 nohup npm test", ["npm"]),
        ("python3 -m pytest -q", ["pytest"]),
        ("python3 scripts/run.py", ["run.py"]),
        ('bash -c "cd x && pytest"', ["cd", "pytest"]),
        ("echo $(git rev-parse HEAD)", ["git", "echo"]),
        ('echo "$(git rev-parse HEAD)"', ["git", "echo"]),
        ("echo `git rev-parse HEAD`", ["git", "echo"]),
        ("# git push\nls", ["ls"]),
        ("ls \\\n -l", ["ls"]),
        ("cat <<'EOF'\ngit push\nEOF\nls", ["cat", "ls"]),
        ("cat <<< text", ["cat"]),
        ('git commit -m "$(cat <<A\nx\nA)" && git push', ["cat", "git", "git"]),
        ('git commit -m "$(cat <<A\nx\n)" && git push', ["cat", "git", "git"]),
        ('git commit -m "$(cat <<\'EOF\'\na "b; c; d" e)\nEOF\n)"; ls', ["cat", "git", "ls"]),
        ('echo "$(echo ")" "x")"; ls', ["echo", "echo", "ls"]),
        ("flock -n -o /work/lock git push", ["git"]),
        ("flock -w 10 /work/lock git push", ["git"]),
        ("sudo -n -u me git push", ["git"]),
        ("setsid -w git push", ["git"]),
        ("A=1", [""]),
        ("", []),
    ],
)
def test_programs(command: str, programs: list[str]) -> None:
    expect_equal([segment.program for segment in parse(command)], programs)


@pytest.mark.parametrize(
    ("command", "targets"),
    [
        ("a > out.txt", ["out.txt"]),
        ("a >> out.txt 2>&1", ["out.txt"]),
        ("a 2>/dev/null", ["/dev/null"]),
        ("a &> all.log", ["all.log"]),
        ("grep 'x > y' f", []),
        ('grep "x > y" f', []),
        ("a \\> b", []),
    ],
)
def test_redirect_targets(command: str, targets: list[str]) -> None:
    expect_equal([target for segment in parse(command) for target in segment.targets], targets)


def test_cd_moves_the_later_segments() -> None:
    expect_equal(
        [segment.cwd for segment in parse("a; cd sub && b; cd /x; c", "/r")],
        [
            "/r",
            "/r",
            "/r/sub",
            "/r/sub",
            "/x",
        ],
    )


def test_heredoc_text_belongs_to_its_command() -> None:
    (segment,) = parse("python3 - <<'EOF'\nprint(1)\nEOF")

    expect_equal(segment.heredoc, "print(1)\n")


@pytest.mark.parametrize(
    ("command", "body"),
    [
        ("cat <<' '\na\n \nls", "a\n"),
        ("cat <<'A B'\nA\n A B \nA B\nls", "A\n A B \n"),
        ("cat <<-A\n A.\n\tA\nls", " A.\n"),
        ("cat <<A\n\tA\nA\nls", "\tA\n"),
        ("cat <<-A\n<<-A\nA\nls", "<<-A\n"),
    ],
)
def test_a_heredoc_ends_at_the_line_with_its_marker(command: str, body: str) -> None:
    cat, after = parse(command)

    expect_equal((cat.heredoc, after.program), (body, "ls"))


@pytest.mark.parametrize(
    "command", ["echo 'open", 'echo "open', "echo $(open", "cat <<EOF\nx", "a \\"]
)
def test_an_unfinished_command_still_parses(command: str) -> None:
    expect(parse(command), "no segment parsed")


@pytest.mark.parametrize(
    ("path", "cwd", "expected"),
    [
        ("a/../b", "/r", "/r/b"),
        ("/x//y", "/r", "/x/y"),
        ("$HOME/a", "/r", ""),
        ("~/a", "/r", ""),
        ("~/a", "/home/u/r", "/home/u/a"),
        ("${HOME}/a", "/home/u/r", "/home/u/a"),
        ("$HOMEWORK/a", "/home/u/r", ""),
        ("a", "", ""),
    ],
)
def test_resolve(path: str, cwd: str, expected: str) -> None:
    expect_equal(resolve(path, cwd), expected)


@pytest.mark.parametrize(
    ("command", "places"),
    [
        ("cd a && echo $(git log) && cd /b && ls", ["/r", "/r/a", "/r/a", "/r/a", "/b"]),
        ("x=$(cd a && pwd); ls", ["/r", "/r/a", "/r", "/r"]),
        ("cd; ls", ["/r", ""]),
        ("cd - && ls", ["/r", ""]),
        ("bash -c 'cd a && ls'; ls", ["/r", "/r/a", "/r"]),
        ("uv run --directory=/b pytest", ["/b"]),
    ],
)
def test_each_command_has_its_own_folder(command: str, places: list[str]) -> None:
    expect_equal([segment.cwd for segment in parse(command, "/r")], places)


def test_the_last_command_of_an_inner_shell_feeds_the_pipe() -> None:
    segments = parse("bash -euo pipefail -c 'pytest $(x) && echo ok' | tail -1")

    found = [(segment.program, segment.after) for segment in segments]
    expect_equal(found, [("set", "\n"), ("x", "|"), ("pytest", "&&"), ("echo", "|"), ("tail", "")])


def test_totals_of_two_runners_keep_the_output_order() -> None:
    rows = ["Ran 3 tests in 0.001s", "OK", "2 passed in 1.00s", "Ran 1 test in 0.001s", "OK"]

    expect_equal([total.passed for total in run_totals(rows)], [3, 2, 1])

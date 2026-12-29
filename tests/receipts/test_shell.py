"""The shell reader: programs, wrappers, redirects, and directories."""

from __future__ import annotations

import pytest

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
        ("echo $(git rev-parse HEAD)", ["echo", "git"]),
        ('echo "$(git rev-parse HEAD)"', ["echo", "git"]),
        ("echo `git rev-parse HEAD`", ["echo", "git"]),
        ("# git push\nls", ["ls"]),
        ("ls \\\n -l", ["ls"]),
        ("cat <<'EOF'\ngit push\nEOF\nls", ["cat", "ls"]),
        ("cat <<< text", ["cat"]),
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

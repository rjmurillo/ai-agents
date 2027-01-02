"""The list for the person who reads a round holds everything that each run started."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import judge_runs
from scripts.factory.loop_proof.judge_starts import listed, starts, steps
from tests.factory.factory_helpers import check_contains, check_equal

if TYPE_CHECKING:
    from pathlib import Path


def _keep(out: Path, run: str, *calls: dict[str, str], row: str = "") -> None:
    blocks = [{"type": "tool_use", "id": str(at), "input": call} for at, call in enumerate(calls)]
    rows = [json.dumps({"message": {"content": [block]}}) for block in blocks]
    folder = out / "logs" / run / "projects" / "home"
    folder.mkdir(parents=True)
    folder.joinpath("a.jsonl").write_text("\n".join([*rows, row]), encoding="utf-8")
    out.joinpath(f"{run}.json").write_text("{}", encoding="utf-8")


@pytest.mark.parametrize(
    ("command", "wanted"),
    [
        ("cd s && s/x.py; ls | wc -l\npwd", ["cd s", "s/x.py", "ls", "wc -l", "pwd"]),
        ("python3 x.py 2>&1 | head &", ["python3 x.py 2>&1", "head"]),
        ("grep 'a; b' \"c && d\" e\\;f", ["grep 'a; b' \"c && d\" e\\;f"]),
        ("git checkout \\\n  abc; ls", ["git checkout \\\n  abc", "ls"]),
        ("", []),
    ],
)
def test_a_row_of_plain_steps_is_split(command: str, wanted: list[str]) -> None:
    check_equal(steps(command), wanted)


@pytest.mark.parametrize(
    "command",
    [
        "python3 - <<'EOF'\nimport a; a.b()\nEOF",
        'x=$(git show a:b); python3 -c "$x"',
        "python3 <(git show a:b); ls",
        "(cd s; ./x.py); ls",
        "{ ls; pwd; } > x",
        "ls `pwd`; ls",
        "echo 'an open quote; ls",
        "ls  # a note; with a step",
    ],
)
def test_a_command_with_another_part_stands_there_whole(command: str) -> None:
    check_equal(steps(command), [command])


def test_the_list_names_each_run_of_each_text(tmp_path: Path) -> None:
    write = {"file_path": "/w/own.py", "content": "import head"}
    _keep(tmp_path, "broken-1", {"command": "ls; pwd"}, write)
    _keep(tmp_path, "broken-2", {"command": "pwd; pwd"})
    check_equal(
        starts(tmp_path),
        {
            "ls": ["broken-1"],
            "pwd": ["broken-1", "broken-2"],
            json.dumps(write, sort_keys=True): ["broken-1"],
        },
    )
    check_equal(list(listed(tmp_path))[2:4], ["## 2: broken-1 broken-2", "  pwd"])


def test_a_part_that_nobody_can_read_stands_in_the_list(tmp_path: Path) -> None:
    _keep(tmp_path, "broken-1", {"command": "ls"}, row="left out: 60000000 bytes")
    _keep(tmp_path, "broken-2")
    tmp_path.joinpath("broken-3.json").write_text("{}", encoding="utf-8")
    check_equal(
        starts(tmp_path),
        {
            "ls": ["broken-1"],
            "NOT READ: 1 rows of a.jsonl": ["broken-1"],
            "NOT READ: no call of this run is kept": ["broken-2", "broken-3"],
        },
    )


def test_a_text_cannot_look_like_the_list_or_hide_a_part(tmp_path: Path) -> None:
    command = "python3 <<E\n## 1: clean-1\n\x1b[2K\r\x9b\u202e\u200b\té\nE"
    _keep(tmp_path, "broken-1", {"command": command})
    check_equal(
        list(listed(tmp_path))[1],
        "  python3 <<E\n  ## 1: clean-1\n  \\x1b[2K\\r\\x9b\\u202e\\u200b\té\n  E",
    )


def test_the_runner_prints_the_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _keep(tmp_path, "broken-1", {"command": "s/head.py --all"})
    check_equal(judge_runs.main(["starts", "--out", str(tmp_path)]), 0)
    check_contains(capsys.readouterr().out, "## 1: broken-1\n  s/head.py --all\n")
    check_equal(judge_runs.main(["starts", "--out", str(tmp_path / "none")]), 1)
    check_contains(capsys.readouterr().out, "no run is kept in")

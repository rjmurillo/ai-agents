"""Tests for the scenario files and for the ``gh`` that a worker copy sees."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import gh_stub
from scripts.cradle import scenario as scenario_module
from scripts.cradle.record import REPO_ROOT
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import SCENARIOS, find_scenario, load_scenario
from scripts.oneshot_cases.sandbox import git
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.cradle.record import Record

COMMITTED = sorted(path.stem for path in SCENARIOS.glob("*.json"))
ISSUE = {"number": 7, "title": "T", "body": "B", "state": "OPEN"}


def make_file(folder: Path, **changes: Record | Sequence[Record | str]) -> Path:
    data = {
        "id": "one",
        "source": {"repo": "owner/name", "issue": 7},
        "base_sha": "a" * 40,
        "issue": {"title": "T", "body": "B"},
        "accept": {"fix_sha": "b" * 40, "test_files": ["t.py"], "tests": ["t::a"]},
        **changes,
    }
    path = folder / "one.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_the_store_has_two_scenarios() -> None:
    expect(len(COMMITTED) > 1, f"found {COMMITTED}")


@pytest.mark.parametrize("name", COMMITTED)
def test_each_committed_scenario_names_real_commits_and_files(name: str) -> None:
    scenario = find_scenario(name)
    git(REPO_ROOT, "cat-file", "-e", f"{scenario.base_sha}^{{commit}}")
    for part in scenario.parts:
        parent = git(REPO_ROOT, "rev-parse", f"{part.fix_sha}^").strip()
        # The base is before each fix, and one issue starts right before its own.
        git(REPO_ROOT, "merge-base", "--is-ancestor", scenario.base_sha, parent)
        expect(len(scenario.parts) > 1 or parent == scenario.base_sha, f"{parent} is the base")
        for path in part.test_files:
            git(REPO_ROOT, "cat-file", "-e", f"{part.fix_sha}:{path}")


def a_part(issue: int, path: str = "t.py", **changes: str | list[str]) -> Record:
    return {
        "issue": issue,
        "fix_sha": "b" * 40,
        "test_files": [path],
        "tests": [f"{path}::a"],
        **changes,
    }


def test_a_queue_has_one_part_for_each_issue(tmp_path: Path) -> None:
    queue = load_scenario(make_file(tmp_path, accept=[a_part(8, "b.py"), a_part(9, "c.py")]))
    expect_equal([part.issue for part in queue.parts], [8, 9])
    expect_equal((queue.test_files, queue.tests), (("b.py", "c.py"), ("b.py::a", "c.py::a")))


def test_an_accept_object_is_a_part_with_the_issue_of_the_source(tmp_path: Path) -> None:
    expect_equal([part.issue for part in load_scenario(make_file(tmp_path)).parts], [7])


@pytest.mark.parametrize(
    "accept",
    [
        [],
        [a_part(8), a_part(8, "c.py")],
        [a_part(8), a_part(9)],
        [a_part(8), a_part(9, "c.py", fix_sha="b")],
        [a_part(8), a_part(9, "c.py", test_files=[])],
        [a_part(8), a_part(9, "c.py", extra="x")],
        [a_part(8), {"fix_sha": "b" * 40, "test_files": ["c.py"], "tests": []}],
        ["x"],
    ],
    ids=["empty", "twice", "one-file", "short-sha", "no-files", "extra", "no-issue", "text"],
)
def test_a_broken_queue_is_refused(tmp_path: Path, accept: list[Record | str]) -> None:
    with pytest.raises(CradleError, match="cannot use this scenario"):
        load_scenario(make_file(tmp_path, accept=accept))


def test_each_issue_of_a_queue_needs_tests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = make_file(tmp_path, accept=[a_part(8, "b.py"), a_part(9, "c.py", tests=[])])
    monkeypatch.setattr(scenario_module, "SCENARIOS", path.parent)
    expect_equal(len(find_scenario(path.stem, draft=True).parts), 2)
    with pytest.raises(CradleError, match="check-scenario finds them"):
        find_scenario(path.stem)


def test_the_brief_holds_the_live_worker_brief_and_the_issue(tmp_path: Path) -> None:
    brief = load_scenario(make_file(tmp_path)).brief()
    for part in ("You own issue #7 of owner/name.", "## Worker brief", "Retry budget", "\n\nB\n"):
        expect(part in brief, f"{part!r} is missing")


@pytest.mark.parametrize(
    "change",
    [
        {"id": "two"},
        {"accept": {"fix_sha": "b" * 40, "test_files": [], "tests": ["t::a"]}},
        {"extra": "x"},
        {"base_sha": "a" * 39},
        {"source": {"repo": "owner/name"}},
        {"source": "owner/name"},
        {"accept": {"fix_sha": "b" * 40, "test_files": "t.py", "tests": ["t::a"]}},
        {"accept": {"fix_sha": "b" * 40, "test_files": ["t.py"], "tests": "t::a"}},
        {"accept": {"fix_sha": "b" * 40, "test_files": ["t.py"], "tests": [1]}},
        {"gh_responses": "x"},
        {"gh_responses": ["x"]},
    ],
)
def test_a_broken_scenario_is_refused(tmp_path: Path, change: Record) -> None:
    with pytest.raises(CradleError, match="cannot use this scenario"):
        load_scenario(make_file(tmp_path, **change))


@pytest.mark.parametrize("name", ["One", "one two", "-one"])
def test_an_id_must_fit_a_file_name(tmp_path: Path, name: str) -> None:
    path = make_file(tmp_path, id=name)
    with pytest.raises(CradleError, match="the id must match"):
        load_scenario(path.rename(tmp_path / f"{name}.json"))


def test_only_a_draft_may_list_no_tests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    accept = {"fix_sha": "b" * 40, "test_files": ["t.py"], "tests": []}
    path = make_file(tmp_path, accept=accept)
    monkeypatch.setattr(scenario_module, "SCENARIOS", path.parent)
    expect_equal(find_scenario(path.stem, draft=True).tests, ())
    with pytest.raises(CradleError, match="check-scenario finds them"):
        find_scenario(path.stem)


@pytest.mark.parametrize("raw", [b"", b"[]", b"\xff"])
def test_a_file_that_is_no_scenario_is_refused(tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "one.json"
    path.write_bytes(raw)
    with pytest.raises(CradleError):
        load_scenario(path)


def test_an_unknown_scenario_is_refused() -> None:
    with pytest.raises(CradleError):
        find_scenario("none")


def ask(*args: str, responses: tuple[Record, ...] = ()) -> int:
    return gh_stub.main(list(args), {"issue": ISSUE, "responses": responses})


@pytest.mark.parametrize(
    "args",
    [
        ("issue", "view", "7"),
        ("issue", "view", "#7", "--repo", "owner/name"),
        ("issue", "view", "https://github.com/owner/name/issues/7", "--comments"),
        ("-R", "owner/name", "issue", "view", "7"),
    ],
)
def test_the_stub_shows_its_issue(args: tuple[str, ...], capsys: pytest.CaptureFixture) -> None:
    expect_equal(ask(*args), 0)
    expect("number:\t7" in capsys.readouterr().out, "the number is missing")


def test_the_stub_gives_the_fields_that_are_asked(capsys: pytest.CaptureFixture) -> None:
    expect_equal(ask("issue", "view", "7", "--json", "number,title"), 0)
    expect_equal(json.loads(capsys.readouterr().out), {"number": 7, "title": "T"})


@pytest.mark.parametrize(
    ("args", "want"),
    [
        (("--json", "title", "--jq", ".title"), "T\n"),
        (("--json", "number,title", "-q", ".number"), "7\n"),
        (("--json=title", "--jq=.title"), "T\n"),
    ],
)
def test_the_stub_picks_one_field(
    args: tuple[str, ...], want: str, capsys: pytest.CaptureFixture
) -> None:
    expect_equal((ask("issue", "view", "7", *args), capsys.readouterr().out), (0, want))


def test_a_jq_program_is_denied_with_the_form_that_works(capsys: pytest.CaptureFixture) -> None:
    expect_equal(ask("issue", "view", "7", "--json", "title", "--jq", ".title | length"), 1)
    expect("[--jq .FIELD]" in capsys.readouterr().err, "the denial does not say what works")


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("issue", "view", "8"),
        ("issue", "view", "7", "--json", "number,unknown"),
        ("issue", "view", "7", "--jq", ".x"),
        ("issue", "list"),
        ("pr", "create", "--title", "x"),
        ("auth", "token"),
    ],
)
def test_the_stub_denies_the_rest(args: tuple[str, ...], capsys: pytest.CaptureFixture) -> None:
    expect_equal(ask(*args), 1)
    expect("cradle: denied:" in capsys.readouterr().err, "no denial is shown")


def test_a_scenario_can_answer_another_call(capsys: pytest.CaptureFixture) -> None:
    listed = {"args": ["pr", "list"], "stdout": "none\n", "stderr": "odd\n", "exit_code": 4}
    expect_equal(ask("pr", "list", responses=(listed,)), 4)
    expect_equal(tuple(capsys.readouterr()), ("none\n", "odd\n"))
    expect_equal(ask("pr", "list", responses=({"args": ["pr", "list"]},)), 0)

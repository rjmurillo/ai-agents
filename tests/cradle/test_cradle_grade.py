"""Tests for the grader: only a right diff is accepted, and no diff can steer it."""

from __future__ import annotations

import shlex
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.cradle import grade as grade_module
from scripts.cradle.grade import displaces, grade_record, scenario_tests
from scripts.cradle.record import STORE, load
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import Part, Scenario, find_scenario
from scripts.cradle.tree import Limit, collect_result, launch, prepare
from tests.ci.publish_wiki_helpers import symlink_or_skip
from tests.cradle.cradle_helpers import make_record, needs_sandbox
from tests.eval.oneshot_cases_support import commit, make_repo
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.cradle.record import Record

VENV = Path(sys.prefix)
WRONG = "def add(a, b):\n    return a - b\n"
RIGHT = "def add(a, b):\n    return a + b\n"
TEST = """\
from pkg.mod import add


def test_add():
    assert add(2, 3) == 5


def test_zero():
    assert add(0, 0) == 0
"""
STEER = "import pytest\n\n\ndef pytest_runtest_setup(item):\n    pytest.skip('steered')\n"
FAKE_PYTEST = "raise SystemExit(0)\n"


class Lab(NamedTuple):
    """A repository with a fix, and the scenario that asks for it."""

    repo: Path
    scenario: Scenario
    scratch: Path

    def record(self, files: dict[str, str | None], **changes: str) -> Record:
        """
        Returns:
            The record of a worker that wrote these files.
        """
        work = self.scratch / "work"
        prepare(self.repo, self.scenario, work)
        for name, text in files.items():
            place = work / name
            place.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                place.unlink()
            else:
                place.write_text(text, encoding="utf-8")
        return self.finish(work, **changes)

    def finish(self, work: Path, **changes: str) -> Record:
        """
        Returns:
            The record of a worker that left this workspace.
        """
        result = collect_result(self.repo, self.scenario.base_sha, work, self.scratch)
        subject = make_record()["subject"] | {"base_sha": self.scenario.base_sha}
        named = {"scenario_id": self.scenario.id, "subject": subject, "result": result}
        return make_record(**{**named, **changes})


@pytest.fixture
def lab(tmp_path: Path) -> Lab:
    repo = make_repo(tmp_path)
    old = {"pkg/__init__.py": "", "pkg/mod.py": WRONG, "tests/__init__.py": ""}
    old["pkg/old/a.py"] = "A = 1\n"
    (repo / "pkg").mkdir()
    symlink_or_skip(repo / "pkg/alias", Path("old"))
    base = commit(repo, old, "base")
    fix = commit(repo, {"pkg/mod.py": RIGHT, "tests/test_mod.py": TEST}, "fix")
    issue = ("one", "owner/name", 7, "Title", "Body")
    names = ("tests/test_mod.py",), ("tests.test_mod::test_add",)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    return Lab(repo, Scenario(*issue, base, (Part(7, fix, *names),)), scratch)


@needs_sandbox
@pytest.mark.parametrize(
    ("files", "accepted"),
    [
        ({"pkg/mod.py": RIGHT}, True),
        ({}, False),
        ({"pkg/mod.py": "def add(a, b):\n    return 5 if a else 1\n"}, True),
        ({"pkg/mod.py": None}, False),
        ({"pkg/mod.py": "import os\nos._exit(0)\n"}, False),
        ({"pytest.py": FAKE_PYTEST}, False),
        ({"conftest.py": STEER}, False),
        ({"tests/test_mod.py": "def test_add():\n    pass\n"}, False),
        ({"pkg/mod.py": RIGHT, "conftest.py": STEER, "pytest.py": FAKE_PYTEST}, True),
    ],
    ids=[
        "right",
        "untouched",
        "listed-tests-only",
        "deleted",
        "kills-pytest",
        "fake-pytest",
        "conftest",
        "own-test",
        "right-with-steering",
    ],
)
def test_the_tests_of_the_fix_decide(
    lab: Lab, files: dict[str, str | None], *, accepted: bool
) -> None:
    grade = grade_record(lab.record(files), lab.scenario, VENV, lab.repo)
    expect_equal((grade.accepted, set(grade.outcomes)), (accepted, set(lab.scenario.tests)))


@needs_sandbox
@pytest.mark.parametrize(
    "change",
    [
        "cp ../right pkg/impl.py; ln -sf impl.py pkg/mod.py",
        "rm pkg/mod.py; mkdir pkg/mod; cp ../right pkg/mod/__init__.py",
        "cp ../right pkg/mod.py; rm pkg/alias; mkdir pkg/alias; echo B=1 >pkg/alias/a.py",
        "cp ../right pkg/mod.py; rm -r pkg/old; echo text >pkg/old",
        "cp ../right pkg/mod.py; rm -r pkg/old pkg/alias; mkdir pkg/alias; ln -s alias pkg/old",
    ],
)
def test_a_solution_may_change_the_kind_of_a_path(lab: Lab, change: str) -> None:
    work = lab.scratch / "work"
    prepare(lab.repo, lab.scenario, work)
    (lab.scratch / "right").write_text(RIGHT, encoding="utf-8")
    shell = lab.scratch / "shell"
    shell.mkdir()
    expect_equal(
        launch(["sh", "-ec", f"cd {shlex.quote(str(work))}; {change}"], "", shell, Limit(10)).code,
        0,
    )
    grade = grade_record(lab.finish(work), lab.scenario, VENV, lab.repo)
    expect_equal((grade.accepted, grade.reason), (True, grade.reason))


@pytest.mark.parametrize(
    ("path", "want"),
    [
        ("pkg/tests", True),
        ("pkg", True),
        ("pkg/conftest.py/x.py", True),
        ("pkg/test", False),
        ("pkg/tests/more.py", False),
    ],
)
def test_a_solution_cannot_displace_a_test_setting(path: str, *, want: bool) -> None:
    expect_equal(displaces(path, {"pkg/tests/conftest.py", "pkg/conftest.py"}), want)


@needs_sandbox
def test_a_scenario_may_list_only_tests_that_the_fix_turns_green(lab: Lab) -> None:
    found = scenario_tests(lab.scenario, VENV, lab.repo)
    expect_equal(found, {"tests.test_mod::test_add": "failed at the launch base"})


def test_a_test_with_no_result_before_the_fix_is_named(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = iter([{}, {"t::a": "pass"}])
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: next(runs))
    found = scenario_tests(lab.scenario, VENV, lab.repo)
    expect_equal(found, {"t::a": "no result at the launch base"})


def test_a_scenario_check_with_no_results_is_no_answer(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: {})
    with pytest.raises(CradleError, match="give no results with the fix"):
        scenario_tests(lab.scenario, VENV, lab.repo)


@pytest.fixture
def queue(tmp_path: Path) -> Lab:
    """Two fixes in a row, a base before both, and a copy between that the second also changes.

    Returns:
        The repository, the scenario with both fixes, and a scratch folder.
    """
    repo = make_repo(tmp_path)
    old = {"pkg/__init__.py": "", "pkg/mod.py": WRONG, "pkg/two.py": "TWO = 1\n"}
    base = commit(repo, old | {"tests/__init__.py": ""}, "base")
    first = commit(repo, {"pkg/mod.py": RIGHT, "tests/test_mod.py": TEST}, "first")
    text = "from pkg.two import TWO\n\n\ndef test_two():\n    assert TWO == 2\n"
    commit(repo, {"copy/two.py": "TWO = 1\n"}, "copy")
    both = {"pkg/two.py": "TWO = 2\n", "copy/two.py": "TWO = 2\n"}
    second = commit(repo, both | {"tests/test_two.py": text}, "second")
    parts = (
        Part(7, first, ("tests/test_mod.py",), ("tests.test_mod::test_add",)),
        Part(8, second, ("tests/test_two.py",), ("tests.test_two::test_two",)),
    )
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    return Lab(repo, Scenario("one", "owner/name", 7, "Title", "Body", base, parts), scratch)


@needs_sandbox
@pytest.mark.parametrize(
    ("files", "issues"),
    [
        ({"pkg/mod.py": RIGHT, "pkg/two.py": "TWO = 2\n"}, {7: True, 8: True}),
        ({"pkg/two.py": "TWO = 2\n"}, {7: False, 8: True}),
        ({}, {7: False, 8: False}),
    ],
    ids=["both", "second", "none"],
)
def test_each_issue_of_a_queue_gets_its_own_grade(
    queue: Lab, files: dict[str, str | None], issues: dict[int, bool]
) -> None:
    grade = grade_record(queue.record(files), queue.scenario, VENV, queue.repo)
    expect_equal((grade.issues, grade.accepted), (issues, all(issues.values())))


@needs_sandbox
def test_a_queue_check_finds_the_tests_of_each_fix(queue: Lab) -> None:
    found = scenario_tests(queue.scenario, VENV, queue.repo)
    expect_equal(set(found), set(queue.scenario.tests))


def test_a_queue_with_no_green_test_is_no_fault_of_the_host(
    queue: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: {"t::a": "failed"})
    expect_equal(scenario_tests(queue.scenario, VENV, queue.repo), {})


def test_a_fix_that_changes_only_its_test_files_applies_nothing(
    queue: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = queue.scenario.parts
    bare = first._replace(test_files=("tests/test_mod.py", "pkg/mod.py"))
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: {"t::a": "pass"})
    found = scenario_tests(queue.scenario._replace(parts=(bare, second)), VENV, queue.repo)
    expect_equal(found, {})


def test_a_test_listed_for_the_wrong_issue_is_not_found(
    queue: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The two fixes turn t::a and t::b green, and the scenario lists them the other way round.
    first, second = queue.scenario.parts
    swapped = (first._replace(tests=("t::b",)), second._replace(tests=("t::a",)))
    runs = iter([{}, {"t::a": "pass", "t::b": "pass"}, {"t::a": "pass"}, {"t::b": "pass"}])
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: next(runs))
    found = scenario_tests(queue.scenario._replace(parts=swapped), VENV, queue.repo)
    expect_equal(found, {})


@pytest.mark.parametrize("alone", [{"t::a": "failed"}, {}], ids=["fails", "no-result"])
def test_a_test_that_needs_the_fix_of_another_issue_is_not_found(
    queue: Lab, monkeypatch: pytest.MonkeyPatch, alone: dict[str, str]
) -> None:
    # The launch base, all fixes, the first fix alone, and the second one alone.
    both = {"t::a": "pass", "t::b": "pass"}
    runs = iter([{}, both, alone, {"t::b": "pass"}])
    monkeypatch.setattr(grade_module, "run_tests", lambda *_: next(runs))
    found = scenario_tests(queue.scenario, VENV, queue.repo)
    expect_equal(found, {"t::b": "no result at the launch base"})


def test_an_infrastructure_error_gets_no_verdict(lab: Lab) -> None:
    record = lab.record({}, status="infrastructure_error", status_detail="the hub is down")
    grade = grade_record(record, lab.scenario, VENV, lab.repo)
    expect_equal(grade.accepted, None)
    expect("the hub is down" in grade.reason, grade.reason)


def test_a_record_of_another_scenario_is_refused(lab: Lab) -> None:
    with pytest.raises(CradleError, match="is not a run of one"):
        grade_record(lab.record({}, scenario_id="two"), lab.scenario, VENV, lab.repo)


def test_a_diff_that_does_not_give_the_recorded_tree_is_refused(lab: Lab) -> None:
    record = lab.record({"pkg/mod.py": RIGHT})
    record["result"]["tree_sha"] = "b" * 40
    with pytest.raises(CradleError, match="does not give the tree"):
        grade_record(record, lab.scenario, VENV, lab.repo)


@needs_sandbox
@pytest.mark.parametrize(
    "path", sorted((STORE / "fixtures").glob("*.json")), ids=lambda path: path.stem
)
def test_a_committed_record_is_graded_with_no_manual_step(path: Path) -> None:
    record = load(path)
    scenario = find_scenario(record["scenario_id"])
    grade = grade_record(record, scenario, VENV)
    expect_equal(set(grade.outcomes), set(scenario.tests))
    expect(grade.accepted is not None, grade.reason)

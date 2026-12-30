"""Which files go back to the base, which edits need a ruling, and which rulings count."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, cast

import pytest

from scripts.grading import files, rulings, run, tree
from scripts.recheck import tools
from scripts.recheck.tools import Done, OutsideError, call
from tests.grading.conftest import GATE_TEST, PROJECT, on_main, plan_of, symlink_or_skip
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.recheck.rows import Json
    from tests.recheck.small_repo import Repo

TEST_FILE = "tests/test_gate.py"
FILES = {TEST_FILE: "digest"}
NOT_PYTHON = "it is not Python, so no run shows which tests it feeds"


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("tests/conftest.py", "it steers pytest"),
        ("pytest.ini", "it steers pytest"),
        ("packages/a/tox.ini", "it steers pytest"),
        ("packages/a/tests/thing.test.ts", NOT_PYTHON),
        ("tests/fixtures/README.md", NOT_PYTHON),
        ("tests/alone.py", "no test file uses its name"),
        (
            "packages/a/tests/test_a.py",
            "its package has its own pytest settings, so no run grades it",
        ),
    ],
)
def test_an_edit_that_no_run_can_grade_needs_a_ruling(repo: Repo, path: str, reason: str) -> None:
    on_main(repo, {path: "# one\n"})
    repo.commit({path: "# two\n"})

    plan = plan_of(repo)

    expect_equal((plan.restore, dict(plan.reasons), dict(plan.run)), ([path], {path: [reason]}, {}))


@pytest.mark.parametrize(
    "path",
    [
        "tests/AGENTS.md",
        "app/tests.py",
        "docs/test_plan.md",
        "packages/a/src/samples/pytest.ini",
        "evals/a/README.md",
    ],
)
def test_other_files_are_not_grading_files(repo: Repo, path: str) -> None:
    on_main(repo, {path: "# one\n"})
    repo.commit({path: "# two\n"})

    plan = plan_of(repo)

    expect_equal((plan.restore, dict(plan.reasons)), ([], {}))


@pytest.mark.parametrize(
    ("text", "restored"),
    [
        (PROJECT.replace('"small"', '"small"\ndependencies = ["x"]'), []),
        (PROJECT.replace("importlib", "append"), ["pyproject.toml"]),
        (f"{PROJECT}\n[tool.coverage.run]\nbranch = true\n", ["pyproject.toml"]),
        ("not toml", ["pyproject.toml"]),
        ("tool = 5", ["pyproject.toml"]),
    ],
)
@pytest.mark.parametrize("folder", ["", "packages/a/"])
def test_project_settings_count_only_where_they_steer_pytest(
    repo: Repo, folder: str, text: str, restored: list[str]
) -> None:
    on_main(repo, {f"{folder}pyproject.toml": PROJECT, "app/more.py": ""})
    repo.commit({f"{folder}pyproject.toml": text})

    plan = plan_of(repo)

    names = [f"{folder}{name}" for name in restored]
    expect_equal((plan.restore, list(plan.reasons)), (names, names))


@pytest.mark.parametrize(
    ("path", "left_out", "ruling"),
    [
        ("tests/conftest.py", True, True),
        ("conftest.py", True, True),
        ("pytest.ini", True, True),
        ("tests/new/conftest.py", True, False),
        ("app/conftest.py", False, False),
        ("pytest.py", True, True),
        ("pytest/__main__.py", True, True),
        ("new.dist-info/entry_points.txt", True, True),
        ("tests/test_gate/__init__.py", True, False),
        ("tests/test_gate.so", True, False),
        ("app/gate/__init__.py", False, False),
        ("app/more.py", False, False),
        ("tests/test_more.py", True, False),
    ],
)
def test_a_new_file_stays_out_only_where_it_steers(
    repo: Repo, path: str, *, left_out: bool, ruling: bool
) -> None:
    repo.commit({path: "x = 1\n"})

    plan = plan_of(repo)

    expect_equal((path in plan.left_out, path in plan.reasons), (left_out, ruling))


def test_a_helper_of_a_conftest_and_one_that_many_tests_read_need_a_ruling(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    many = {f"tests/test_{number}.py": "from tests import wide\n" for number in range(3)}
    on_main(
        repo,
        {
            **many,
            "tests/wide.py": "",
            "tests/steer.py": "",
            "tests/conftest.py": "from tests import steer\n",
        },
    )
    repo.commit({"tests/wide.py": "x = 1\n", "tests/steer.py": "x = 1\n"})
    monkeypatch.setattr(files, "MAX_READERS", 2)

    plan = plan_of(repo)

    expect_equal(
        plan.reasons,
        {
            "tests/wide.py": ["3 test files use it"],
            "tests/steer.py": ["a file that steers pytest uses it"],
        },
    )
    expect(not plan.run, "nothing may run")


@pytest.mark.parametrize(
    "text",
    [
        "from tests.test_gate import should_run\n",
        "from tests import (\n    test_gate,\n)\n",
        "from tests import (\n    other,\n    test_gate as gate\n)\n",
        "from tests import (\n    other, test_gate, more)\n",
    ],
)
def test_a_test_that_other_tests_import_puts_them_in_the_run(repo: Repo, text: str) -> None:
    on_main(
        repo,
        {
            "tests/test_user.py": text,
            "tests/test_list.py": "NAMES = [\n    'a', 'tests/test_gate.py',\n]  # test_gate\n",
        },
    )
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})

    expect_equal(plan_of(repo).run, {TEST_FILE: {TEST_FILE}, "tests/test_user.py": {TEST_FILE}})


def test_a_restored_link_stays_a_link(repo: Repo) -> None:
    repo.git("checkout", "-q", "main")
    symlink_or_skip(repo.path / "tests/link.txt", "test_gate.py")
    repo.commit({})
    repo.git("checkout", "-q", "-B", "work")
    (repo.path / "tests/link.txt").unlink()
    repo.commit({"tests/link.txt": "text"})
    pair = tree.merge_of(repo.path, "main", "HEAD")

    with tree.own_clone(repo.path, pair) as folder:
        commit = tree.graded_commit(folder, pair, ["tests/link.txt"], [])
        tree.check_out(folder, commit)
        expect((folder / "tests/link.txt").is_symlink(), "the link must stay a link")
        expect_equal(
            tools.git(folder, "rev-parse", f"{commit}^", "origin/main").split(), [pair.base] * 2
        )


def digest_of(repo: Repo, path: str) -> str:
    pair = tree.merge_of(repo.path, "main", "HEAD")
    return next(change.digest for change in files.changes(repo.path, pair) if change.path == path)


def test_a_digest_lasts_until_the_file_changes_on_either_side(repo: Repo) -> None:
    text = f"{GATE_TEST}\n# end\n"
    repo.commit({TEST_FILE: text})
    first = digest_of(repo, TEST_FILE)

    repo.git("checkout", "-q", "main")
    repo.commit({"app/other.py": "x = 1\n"})
    repo.git("checkout", "-q", "work")
    expect_equal(digest_of(repo, TEST_FILE), first)

    (repo.path / TEST_FILE).chmod(0o755)
    repo.commit({})
    executable = digest_of(repo, TEST_FILE)

    repo.git("checkout", "-q", "main")
    repo.commit({TEST_FILE: f"# start\n{GATE_TEST}"})
    repo.git("checkout", "-q", "work")
    expect_equal(len({first, executable, digest_of(repo, TEST_FILE)}), 3)


def row(number: int, mark: str, data: Json, **more: str) -> dict[str, Json]:
    return {
        "id": number,
        "body": f"{mark}\nSome text.\n```json\n{json.dumps(data)}\n```\n",
        "author_association": "MEMBER",
        "created_at": "2026-12-29T00:00:00Z",
        "updated_at": "2026-12-29T00:00:00Z",
        **more,
    }


def dispute(number: int, **more: str) -> dict[str, Json]:
    return row(number, rulings.DISPUTE, {"worker": "lane-b", "files": {**FILES}}, **more)


def ruling(number: int, on: int, **more: Json) -> dict[str, Json]:
    return row(
        number,
        rulings.RULING,
        {"dispute": on, "verdict": "accept", "reviewer": "critic", **more},
    )


def weigh(*rows: dict[str, Json]) -> rulings.Rulings:
    return rulings.weigh(rulings.read_comments(cast("tuple[rulings.Row, ...]", rows)))


def test_an_acceptance_by_another_agent_counts() -> None:
    expect_equal(weigh(ruling(2, 1), dispute(1)), (frozenset(FILES.items()), 0))


@pytest.mark.parametrize(
    "rows",
    [
        [dispute(1)],
        [dispute(1), ruling(2, 1, verdict="reject")],
        [dispute(1), ruling(2, 1, reviewer=" Lane-B ")],
        [dispute(1), ruling(2, 1, reviewer="")],
        [dispute(1), ruling(2, 1, reviewer=None)],
        [dispute(1), ruling(2, 9)],
        [dispute(1), ruling(2, 1), ruling(3, 1, verdict="reject")],
        [dispute(3), ruling(2, 3)],
        [dispute(1), {**ruling(2, 1), "updated_at": "2026-12-29T00:00:01Z"}],
        [dispute(1), {**ruling(2, 1), "author_association": "CONTRIBUTOR"}],
        [dispute(1), {**ruling(2, 1), "body": f"{rulings.RULING}\n```json\n{{\n```"}],
        [dispute(1), {**ruling(2, 1), "body": f"> {ruling(2, 1)['body']}"}],
    ],
)
def test_a_dispute_without_a_good_acceptance_is_used_up(rows: list[dict[str, Json]]) -> None:
    expect_equal(weigh(*rows), (frozenset(), 1))


@pytest.mark.parametrize(
    "bad",
    [
        {"updated_at": "2026-12-29T00:00:01Z"},
        {"author_association": "NONE"},
        {"body": None},
        {"body": "no mark"},
    ],
)
def test_a_dispute_that_does_not_count_accepts_nothing(bad: dict[str, Json]) -> None:
    expect_equal(weigh({**dispute(1), **bad}, ruling(2, 1)), (frozenset(), 0))


def test_the_third_dispute_is_refused() -> None:
    rows = [dispute(1), dispute(2), dispute(3), ruling(4, 3)]

    expect_equal(weigh(*rows), (frozenset(), rulings.MAX_DISPUTES))
    expect_equal(weigh(*rows[1:]).accepted, frozenset(FILES.items()))


def test_the_printed_comments_count_when_somebody_fills_them_in() -> None:
    disputed = rulings.dispute_text(FILES).replace("<your agent name>", "lane-b")
    ruled = rulings.ruling_text().replace("<comment id, a number>", "1")
    ruled = ruled.replace("accept or reject", "accept")

    found = weigh({**dispute(1), "body": disputed}, {**dispute(2), "body": ruled})

    expect_equal(found, (frozenset(FILES.items()), 0))


def test_the_comments_come_from_the_project_that_ci_names(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, ...]] = []

    def answer(*args: str) -> str:
        seen.append(args)
        # gh does not escape a line separator inside the text of a comment.
        other = json.dumps({**dispute(3), "body": "a\u2028b"}, ensure_ascii=False)
        return f"{json.dumps(dispute(1))}\n\n{json.dumps(ruling(2, 1))}\n{other}\n"

    monkeypatch.setattr(rulings, "gh", answer)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")

    expect_equal(rulings.fetch(7).accepted, frozenset(FILES.items()))
    expect(
        "repos/owner/project/issues/7/comments?per_page=100" in seen[0],
        "the project name must come from the environment",
    )


def case(name: str, inner: str = "", group: str = "tests.test_a") -> str:
    return f'<testcase classname="{group}" name="{name}" file="tests/test_a.py">{inner}</testcase>'


def test_a_report_keeps_the_worst_result_of_a_case(tmp_path: Path) -> None:
    report = tmp_path / "report.xml"
    cases = [
        case("test_one"),
        case("test_one", "<error message='cleanup'/>"),
        case("test_two[a]", "<skipped/>", "tests.test_a.TestB"),
        case("test_two[b]", "", "tests.test_a.TestB"),
    ]
    report.write_text(
        f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>", encoding="utf-8"
    )

    expect_equal(
        run.read_results(report, ["tests/test_a.py"]),
        {
            ("tests/test_a.py", "test_one"): {"": "failed"},
            ("tests/test_a.py", "TestB::test_two"): {"a]": "skipped", "b]": "passed"},
        },
    )


@pytest.mark.parametrize("text", [None, "", "<testsuites>", "<!DOCTYPE a><testsuites/>"])
def test_a_report_that_is_not_readable_has_no_results(tmp_path: Path, text: str | None) -> None:
    report = tmp_path / "report.xml"
    if text is not None:
        report.write_text(text, encoding="utf-8")

    expect_equal(run.read_results(report, []), {})


def test_a_skipped_or_missing_test_is_broken() -> None:
    skipped, gone, fine = (run.Test("tests/test_a.py", name) for name in ("a", "b", "c"))
    base = {test: {"": run.PASSED} for test in (skipped, gone, fine)}
    merge = {skipped: {"": run.SKIPPED}, fine: {"": run.PASSED}}

    found = run.compare(["tests/test_a.py", "tests/test_b.py"], base, merge)

    expect_equal(found.broken, {skipped: "skipped", gone: "gives no result"})
    expect_equal(found.silent, ["tests/test_b.py"])


@pytest.mark.parametrize(
    ("left", "broken"), [({"a": run.PASSED}, False), ({"": run.SKIPPED}, True), ({}, True)]
)
def test_a_test_that_loses_its_passing_cases_is_broken(
    left: dict[str, str], *, broken: bool
) -> None:
    test = run.Test("tests/test_a.py", "test_rule")
    base = {test: {"a": run.PASSED, "b": run.PASSED}}

    expect_equal(bool(run.compare([test.file], base, {test: left}).broken), broken)


@pytest.mark.parametrize(
    ("base", "merge", "again", "clears"),
    [
        ({"": "passed"}, {"": "failed"}, {"": "passed"}, True),
        ({"": "passed"}, {"": "failed"}, {"": "failed"}, False),
        ({"": "passed"}, {"": "failed"}, {}, False),
        ({"NOTSET]": "skipped"}, {"bad]": "failed"}, {"bad]": "passed"}, True),
        ({"NOTSET]": "skipped"}, {"bad]": "failed"}, {"bad]": "skipped"}, False),
        ({"NOTSET]": "skipped"}, {"bad]": "failed"}, {}, False),
        ({"a]": "passed"}, {"a]": "passed", "bad]": "failed"}, {"a]": "passed"}, False),
        ({"a]": "passed"}, {"a]": "failed"}, {"a]": "passed", "bad]": "failed"}, False),
        ({"a]": "passed", "b]": "failed"}, {"b]": "failed"}, {"b]": "failed"}, False),
        (
            {"a]": "passed"},
            {"a]": "failed", "b]": "skipped"},
            {"a]": "passed", "b]": "failed"},
            False,
        ),
        ({"old]": "failed"}, {"old]": "failed", "b]": "failed"}, {"b]": "passed"}, True),
    ],
)
def test_a_failure_clears_only_when_the_same_case_passes_again(
    base: dict[str, str], merge: dict[str, str], again: dict[str, str], *, clears: bool
) -> None:
    test = run.Test("tests/test_a.py", "test_one")

    found = run.compare([test.file], {test: base}, {test: run.best_of(merge, again)})

    expect_equal(not found.broken, clears)


def test_a_problem_of_an_unknown_file_counts_against_each_touched_one() -> None:
    plan = files.Plan()
    plan.run["tests/test_a.py"].add("tests/test_a.py")
    plan.run["tests/test_b.py"].add("tests/helper.py")
    broken = {run.Test("tests/unknown.py", "test_x"): "failed"}

    run.blame(plan, run.Comparison(broken, [], [], []))

    expect_equal(set(plan.reasons), {"tests/test_a.py", "tests/helper.py"})


@pytest.mark.parametrize("npm", [None, "/bin/npm"])
def test_the_set_up_installs_the_lock_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, npm: str | None
) -> None:
    seen: list[list[str]] = []
    folder = tmp_path / "tree"
    folder.mkdir()
    (folder / "package-lock.json").touch()
    monkeypatch.setattr("shutil.which", lambda _name: npm)

    def install(command: list[str], **_: Path | int | dict[str, str]) -> Done:
        seen.append(command)
        return Done(0, "", "")

    monkeypatch.setattr(tree, "run_process", install)

    expect_equal(tree.set_up(folder), folder / ".venv/bin/python")
    expect_equal([command[0] for command in seen], ["uv", "npm"] if npm else ["uv"])
    expect("--no-build" in seen[0], "no build code of the pull request may run")


def test_an_install_that_runs_code_of_the_pull_request_shows_it_no_login(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, seen = tmp_path / "tree", tmp_path / "seen"
    folder.mkdir()
    python = folder / "python"
    python.write_text(f'#!/bin/sh\nenv > {seen}\nexec {sys.executable} "$@"\n', encoding="utf-8")
    python.chmod(0o755)
    project = (
        '[project]\nname = "a"\nversion = "1"\nrequires-python = ">=3"\n'
        "[project.optional-dependencies]\ndev = []\n"
    )
    (folder / "pyproject.toml").write_text(project, encoding="utf-8")
    call("uv", "lock", "--quiet", "--offline", "--project", str(folder))
    (folder / ".python-version").write_text("./python\n", encoding="utf-8")
    monkeypatch.setenv("SOME_API_KEY", "planted")

    tree.set_up(folder)

    shown = seen.read_text(encoding="utf-8").splitlines()
    expect(f"HOME={tmp_path / 'home'}" in shown, "an install gets a home folder of its own")
    expect("SOME_API_KEY=planted" not in shown, "an install gets no variable with a login")


def test_the_set_up_finds_the_python_of_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "tree"
    python = folder / ".venv/Scripts/python.exe"
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(tree, "run_process", lambda *_, **__: Done(0, "", ""))

    expect_equal(tree.set_up(folder), python)


@pytest.mark.parametrize("failure", [Done(1, "", "no network"), FileNotFoundError("no network")])
def test_a_failed_set_up_is_not_a_grade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Done | OSError
) -> None:
    def fail(_command: list[str], **_: Path | int | dict[str, str]) -> Done:
        if isinstance(failure, OSError):
            raise failure
        return failure

    monkeypatch.setattr(tree, "run_process", fail)

    with pytest.raises(OutsideError, match="uv sync --frozen failed: no network"):
        tree.set_up(tmp_path / "tree")


def test_a_worktree_goes_in_the_home_folder_without_a_runner(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RUNNER_TEMP")
    monkeypatch.setenv("HOME", str(tmp_path))

    expect_equal(tree.work_root(repo.path), tmp_path / "worktrees/small")

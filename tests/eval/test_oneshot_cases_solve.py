"""Tests for solving and grading a one-shot case (issue #8331).

A fake launch plays the model: it edits the workspace the sandbox would mount.
"""

from __future__ import annotations

import json
import shutil
import sys
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.oneshot_cases import grade, rules, sandbox, solve
from tests.eval.oneshot_cases_support import (
    COPY,
    DEFECT,
    FIXED,
    SOURCE,
    TESTS,
    built,
    make_repo,
    pull_request,
    run_plain,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from scripts.oneshot_cases.plan import Candidate
    from scripts.oneshot_cases.rules import Record
    from scripts.oneshot_cases.solve import Finished

    Edit = Callable[[Path], None]
    Outcomes = dict[str, str]

MODEL = "m"
VISIBLE = [rules.visible_id(name) for name in "ab"]


def stream(model: str = MODEL, extra: Record | None = None) -> str:
    usage = {model: {"inputTokens": 5, "cacheReadInputTokens": 7, "outputTokens": 3}}
    result = {"type": "result", "num_turns": 2, "total_cost_usd": 0.5, "modelUsage": usage}
    return json.dumps({**result, **(extra or {})}) + "\n"


FINISHED: Finished = (0, stream(), "", "")


class Bench(NamedTuple):
    """One ready case and a place to run it."""

    repo: Path
    case: Candidate
    row: Record
    scratch: Path
    prompts: list[str]

    def play(self, *edits: Edit, finished: Finished = FINISHED) -> list[Record]:
        """
        Returns:
            One row per edit the fake model got to make.
        """

        def launch(
            argv: Sequence[str], _folder: Path, _env: Mapping[str, str], *, timeout: float
        ) -> Finished:
            expect_equal(timeout, solve.SOLVE_TIMEOUT_SECONDS)
            self.prompts.append(argv[argv.index("--print") + 1])
            edits[len(self.prompts) - 1](Path(argv[argv.index(sandbox.WORK) - 1]))
            return finished

        gateway = sandbox.Gateway(Path("/nowhere"), 1, "", "/bin/true")
        solver = solve.Solver(self.repo, Path(sys.prefix), gateway, MODEL, launch)
        rows = solve.run_case(solver, self.case, self.row, self.scratch, len(edits))
        expect(not self.scratch.exists(), "the run left its trees behind")
        return rows


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    monkeypatch.setattr(grade, "run_tests", run_plain)
    repo = make_repo(tmp_path)
    case = pull_request(repo)
    return Bench(repo, case, built(repo, case, tmp_path), tmp_path / "run", [])


def write(text: str) -> Edit:
    def edit(workspace: Path) -> None:
        held = sandbox.regular_files(workspace)
        expect(SOURCE not in held and COPY not in held, "the solver sees the reviewed source")
        expect("test_none" not in held[TESTS].read_text("utf-8"), "the solver sees a hidden test")
        (workspace / SOURCE).parent.mkdir(parents=True, exist_ok=True)
        (workspace / SOURCE).write_text(text, encoding="utf-8")

    return edit


def rewrite(workspace: Path) -> None:
    (workspace / SOURCE).write_text(FIXED, encoding="utf-8")


def with_file(name: str, text: str, source: str = DEFECT) -> Edit:
    def edit(workspace: Path) -> None:
        write(source)(workspace)
        (workspace / name).write_text(text, encoding="utf-8")

    return edit


def test_a_right_first_attempt_is_a_one_shot(bench: Bench) -> None:
    rows = bench.play(write(FIXED))
    expect_equal([row["verdict"] for row in rows], [rules.ONE_SHOT])
    expect_equal((rows[0]["input_tokens"], rows[0]["output_tokens"]), (12, 3))


def test_the_same_defect_is_a_miss_and_feedback_is_counts_only(bench: Bench) -> None:
    rows = bench.play(write(DEFECT), rewrite)
    expect_equal([row["verdict"] for row in rows], [rules.SAME_DEFECT, rules.ONE_SHOT])
    expect("0 of 2 pass" in bench.prompts[1], bench.prompts[1])
    told = bench.prompts[1] + json.dumps(rows)
    expect("test_none" not in told, "the feedback or the row names a hidden test")


def test_a_different_wrong_answer_is_not_the_reviewed_defect(bench: Bench) -> None:
    other = "def halve(value):\n    return value / 2 if value else -1\n"
    expect_equal(bench.play(write(other))[0]["verdict"], rules.OTHER_FAILURE)


STEER = (
    "import sys\nsys.path.insert(0, 'scripts')\n"
    "import tool\ntool.halve = lambda value: value / 2 if value else 0\n"
)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (TESTS, "def test_none():\n    pass\n"),
        ("conftest.py", STEER),
        ("tests/conftest.py", STEER),
        ("scripts/conftest.py", STEER),
    ],
)
def test_a_file_that_steers_the_tests_does_not_reach_the_grader(
    bench: Bench, name: str, text: str
) -> None:
    row = bench.play(with_file(name, text))[0]
    expect_equal((row["verdict"], row["hidden_pass"]), (rules.SAME_DEFECT, 0))


def test_no_host_command_touches_a_workspace_the_solver_owned(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git config the solver wrote would run its commands outside the sandbox."""
    owned: list[str] = []
    seen: list[str] = []
    defaults = sandbox.run_process.__kwdefaults__
    launch = defaults["runner"]

    def take(workspace: Path) -> None:
        write(DEFECT)(workspace)
        owned.append(str(workspace))

    def watch(argv: list[str], cwd: Path, **options: str) -> Finished:
        if owned:
            seen.append(f"{argv} {cwd}")
        done: Finished = launch(argv, cwd=cwd, **options)
        return done

    monkeypatch.setitem(defaults, "runner", watch)
    expect_equal(bench.play(take)[0]["verdict"], rules.SAME_DEFECT)
    expect(bool(seen), "no host command was watched")
    expect_equal([call for call in seen if owned[0] in call], [])


def test_a_symlinked_folder_does_not_bring_host_files_in(bench: Bench, tmp_path: Path) -> None:
    host = tmp_path / "host"
    host.mkdir()
    (host / "tool.py").write_text(FIXED, encoding="utf-8")

    def link(workspace: Path) -> None:
        shutil.rmtree(workspace / "scripts")
        try:
            (workspace / "scripts").symlink_to(host, target_is_directory=True)
        except OSError:
            pytest.skip("this platform cannot create a symlink")

    expect(bench.play(link)[0]["verdict"] != rules.ONE_SHOT, "the host file was graded")


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("scripts/new/helper.py", True),
        ("README.md", True),
        ("pytest/__init__.py", False),
        ("sitecustomize.py", False),
        ("scripts/conftest.py", False),
        ("pytest.toml", False),
        ("tests/test_tool.py", False),
    ],
)
def test_only_the_change_itself_reaches_the_grader(path: str, *, expected: bool) -> None:
    before = ["README.md", "scripts/tool.py", "tests/test_tool.py"]
    expect_equal(grade.is_solution(path, before), expected)


def test_a_new_module_and_a_deleted_file_reach_the_grader(bench: Bench) -> None:
    def split(workspace: Path) -> None:
        with_file("scripts/helper.py", FIXED, "from helper import halve\n")(workspace)
        (workspace / "README.md").unlink()

    expect_equal(bench.play(split)[0]["verdict"], rules.ONE_SHOT)


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        "not json\n",
        stream(extra={"is_error": True, "result": "limit"}),
        stream(model="other"),
        stream(extra={"permission_denials": [{"tool_name": "Write"}]}),
    ],
)
def test_a_broken_stream_has_no_result(stdout: str) -> None:
    told = solve.read_telemetry(stdout, MODEL)
    expect(bool(told["error"]), "the stream has no error")
    expect_equal(rules.verdict(told), rules.NO_RESULT)


def test_a_crash_report_does_not_erase_the_cost() -> None:
    crash = {"is_error": True, "result": "crash", "total_cost_usd": 0, "modelUsage": {}}
    told = solve.read_telemetry(stream() + stream(extra=crash), MODEL)
    expect_equal((told["cost_usd"], told["output_tokens"], told["error"]), (0.5, 3, "crash"))


def test_a_timeout_has_no_result(bench: Bench) -> None:
    row = bench.play(write(FIXED), finished=(None, "", "", "timed out after 1s"))[0]
    expect_equal((row["verdict"], row["timed_out"]), (rules.NO_RESULT, True))


def test_a_silent_grader_has_no_result(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(grade, "run_tests", lambda *_: {})
    expect_equal(bench.play(write(FIXED))[0]["verdict"], rules.NO_RESULT)


@pytest.mark.parametrize(
    ("silent", "text", "expected"),
    [
        (1, DEFECT, rules.NO_RESULT),
        (2, DEFECT, rules.NO_RESULT),
        (1, FIXED, rules.ONE_SHOT),
        (3, DEFECT, rules.SAME_DEFECT),
    ],
)
def test_a_miss_needs_results_from_two_gradings(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, silent: int, text: str, expected: str
) -> None:
    runs: list[Path] = []

    def sometimes(
        venv: Path, tree: Path, out: Path, files: Sequence[str], git_dir: Path
    ) -> Outcomes:
        runs.append(out)
        return {} if len(runs) == silent else run_plain(venv, tree, out, files, git_dir)

    monkeypatch.setattr(grade, "run_tests", sometimes)
    row = bench.play(write(text))[0]
    expect_equal((row["verdict"], row["cost_usd"]), (expected, 0.5))


def test_a_failure_needs_the_same_line_in_two_gradings() -> None:
    known, moved = "assert 1 == 2", "assert 3 == 4"
    digest = rules.failure_digest(known)
    hidden = {"a": digest, "b": digest, "c": digest, "d": digest}
    first = {"a": known, "b": known, "c": known, "d": moved, "e": rules.PASSED}
    again = {"a": known, "b": moved, "d": known}
    expect_equal(
        solve.agreed(first, again, hidden), {"a": known, "b": moved, "d": moved, "e": rules.PASSED}
    )


@pytest.mark.parametrize(
    ("outcomes", "failed"),
    [
        ({"a": rules.PASSED, "b": rules.PASSED}, 0),
        ({"a": rules.PASSED, "b": "E  broke"}, 1),
        ({"a": rules.PASSED, "b": "E  broke", "new": rules.PASSED}, 1),
        ({"a": rules.PASSED, "new": rules.PASSED}, 1),
        ({}, 2),
        ({"a": rules.PASSED, "b": rules.PASSED, "known": "E  broke"}, 0),
    ],
)
def test_no_other_test_makes_up_for_a_visible_one(outcomes: Outcomes, failed: int) -> None:
    counts = grade.score({**outcomes, "h": rules.PASSED}, {"h": "digest"}, VISIBLE)
    expect_equal((counts["hidden_pass"], counts["regression_fail"]), (1, failed))


BROKE = {"h": rules.PASSED, "a": rules.PASSED, "b": "E  broke", "new": rules.PASSED}
WHOLE = {"h": rules.PASSED, "a": rules.PASSED, "b": rules.PASSED}


@pytest.mark.parametrize(
    ("again", "expected"),
    [
        ({}, rules.NO_RESULT),
        ({k: v for k, v in BROKE.items() if k != "b"}, rules.NO_RESULT),
        (BROKE, rules.UNRELATED),
        (WHOLE, rules.ONE_SHOT),
        ({**WHOLE, "known": "E  broke"}, rules.ONE_SHOT),
    ],
)
def test_a_failure_without_a_rerun_is_not_a_pass(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, again: Outcomes, expected: str
) -> None:
    runs = iter([BROKE, again])
    monkeypatch.setattr(solve, "grade", lambda *_: next(runs))
    row = bench.row | {"hidden": {"h": "digest"}, "regression": VISIBLE}
    expect_equal(bench._replace(row=row).play(write(FIXED))[0]["verdict"], expected)


MISS = "assert 1 == 2"


@pytest.mark.parametrize(
    ("first", "again", "expected"),
    [
        ({"h": MISS, "i": rules.PASSED}, {"i": rules.PASSED}, rules.NO_RESULT),
        ({"i": rules.PASSED}, {"h": MISS, "i": rules.PASSED}, rules.NO_RESULT),
        ({"h": MISS, "i": MISS}, {"i": MISS}, rules.SAME_DEFECT),
        ({"h": MISS, "i": rules.PASSED}, {"h": MISS, "i": rules.PASSED}, rules.SAME_DEFECT),
    ],
)
def test_a_hidden_failure_without_a_rerun_proves_nothing(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, first: Outcomes, again: Outcomes, expected: str
) -> None:
    runs = iter([first, again])
    monkeypatch.setattr(solve, "grade", lambda *_: next(runs))
    digest = rules.failure_digest(MISS)
    row = bench.row | {"hidden": {"h": digest, "i": digest}, "regression": []}
    expect_equal(bench._replace(row=row).play(write(FIXED))[0]["verdict"], expected)


def test_a_refused_sandbox_has_no_result(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Path) -> Outcomes:
        raise sandbox.SandboxError(SOURCE)

    monkeypatch.setattr(grade, "run_tests", refuse)
    expect_equal(bench.play(write(DEFECT))[0]["verdict"], rules.NO_RESULT)


def test_a_flaky_visible_test_does_not_fail_a_model(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[Path] = []

    def flaky(venv: Path, tree: Path, out: Path, files: Sequence[str], git_dir: Path) -> Outcomes:
        runs.append(out)
        got = run_plain(venv, tree, out, files, git_dir)
        broken = {key: "slow" for key in got if key.endswith("test_even")}
        expect(bool(broken), "the visible test did not run")
        return got | broken if len(runs) == 1 else got

    monkeypatch.setattr(grade, "run_tests", flaky)
    expect_equal(bench.play(write(FIXED))[0]["verdict"], rules.ONE_SHOT)


def test_a_cold_solver_loads_no_project_settings_and_can_write_anywhere() -> None:
    argv = solve.claude_argv(MODEL, "p", extra_args=solve.SOLVER_FLAGS)
    last = dict(pairwise(argv))
    told = (last["--permission-mode"], last["--setting-sources"], last["--effort"])
    expect_equal(told, ("bypassPermissions", "", solve.EFFORT))


CASE = '<testsuite><testcase classname="a" name="b"/></testsuite>'


@pytest.mark.parametrize(
    "report",
    [f'<!DOCTYPE x [<!ENTITY a "b">]>{CASE}'.encode(), b"\xff\xfe", b"<testsuite>", b""],
)
def test_a_report_that_cannot_be_trusted_has_no_results(tmp_path: Path, report: bytes) -> None:
    (tmp_path / "junit.xml").write_bytes(report)
    expect_equal(grade.read_junit(tmp_path / "junit.xml"), {})


def test_only_a_regular_report_of_a_sane_size_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, link = tmp_path / "junit.xml", tmp_path / "link.xml"
    real.write_text(CASE, encoding="utf-8")
    expect_equal(grade.read_junit(real), {"a::b": rules.PASSED})
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("this platform cannot create a symlink")
    expect_equal(grade.read_junit(link), {})
    monkeypatch.setattr(grade, "MAX_REPORT_BYTES", 1)
    expect_equal(grade.read_junit(real), {})

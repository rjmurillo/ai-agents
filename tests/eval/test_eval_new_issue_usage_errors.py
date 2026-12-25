"""The new-issue-usage-errors eval: every case at its floor, and a broken case is loud."""

from __future__ import annotations

import json
import tempfile
from operator import itemgetter
from typing import TYPE_CHECKING, cast

import pytest

from scripts.eval import eval_new_issue_usage_errors as runner
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

CASES = cast(
    "list[runner.Case]", json.loads(runner.DEFAULT_CASES.read_text(encoding="utf-8"))["cases"]
)
RUNNABLE = [case for case in CASES if runner.runs_here(case)]
NEEDS_BLOCKED_BY: runner.Fix = {
    "named": "--blocked-by is required",
    "set": {"--blocked-by": "Bob on CI"},
}
NEEDS_SIGNAL: runner.Fix = {"named": "--signal is required", "set": {"--signal": "run 1 failed"}}
NEVER_PRINTED: runner.Fix = {"named": "never printed"}
ONE_ERROR_PER_RUN = """
import json
def main(argv):
    for flag in ("--blocked-by", "--signal"):
        if not any(arg.startswith(flag + "=") for arg in argv):
            print(json.dumps({"Error": {"Message": flag + " is required"}}))
            return 2
    return 0
"""
EXTRA_ERROR = """
import json
def main(argv):
    message = "2 usage errors: [1] --signal is required [2] The moon is full"
    print(json.dumps({"Error": {"Message": message}}))
    return 2
"""


def _cases_file(folder: Path, fixes: list[runner.Fix], **args: str) -> list[str]:
    path = folder / "cases.json"
    case = {
        "id": "c",
        "group": "g",
        "args": {"--title": "T", "--source": "agent", **args},
        "fixes": fixes,
    }
    path.write_text(json.dumps({"cases": [case]}), encoding="utf-8")
    return ["--cases", str(path)]


def _use_script(folder: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    script = folder / "script.py"
    script.write_text(text, encoding="utf-8")
    monkeypatch.setattr(runner, "NEW_ISSUE", script)


@pytest.mark.parametrize("case", RUNNABLE, ids=itemgetter("id"))
def test_every_case_is_at_its_floor(case: runner.Case) -> None:
    result = runner.score(case)
    expect_equal(result.failed_runs, result.floor)


def test_the_report_counts_the_failed_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _cases_file(tmp_path, [NEEDS_BLOCKED_BY, NEEDS_SIGNAL])
    expect_equal(runner.main(argv), runner.EXIT_OK)
    expect("failed runs: 1 (floor 1)" in capsys.readouterr().out, "no total for one failed run")


def test_a_script_that_names_one_error_per_run_is_above_the_floor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The negative control: the old behavior costs two runs and exits 1."""
    _use_script(tmp_path, monkeypatch, ONE_ERROR_PER_RUN)
    argv = _cases_file(tmp_path, [NEEDS_BLOCKED_BY, NEEDS_SIGNAL])
    expect_equal(runner.main(argv), runner.EXIT_ABOVE_FLOOR)
    expect("failed runs: 2 (floor 1)" in capsys.readouterr().out, "no total for two failed runs")


def test_an_error_that_names_no_defect_breaks_the_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A false error beside a true one must not score as a clean run."""
    _use_script(tmp_path, monkeypatch, EXTRA_ERROR)
    expect_equal(runner.main(_cases_file(tmp_path, [NEEDS_SIGNAL])), runner.EXIT_CONFIG)
    expect("The moon is full" in capsys.readouterr().err, "the false error was not reported")


def test_an_unlisted_defect_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(runner.main(_cases_file(tmp_path, [])), runner.EXIT_CONFIG)
    expect("c: exit 2 names no open defect" in capsys.readouterr().err, "no reason")


def test_a_defect_the_script_never_reports_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixes = [NEEDS_BLOCKED_BY, NEEDS_SIGNAL, NEVER_PRINTED]
    expect_equal(runner.main(_cases_file(tmp_path, fixes)), runner.EXIT_CONFIG)
    expect("open defect: never printed" in capsys.readouterr().err, "no reason")


def test_a_valid_milestone_never_reaches_github(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty PATH hides gh, so a real lookup would break the case."""
    monkeypatch.setenv("PATH", str(tmp_path))
    argv = _cases_file(tmp_path, [NEEDS_BLOCKED_BY, NEEDS_SIGNAL], **{"--milestone": "v1"})
    expect_equal(runner.main(argv), runner.EXIT_OK)
    expect("failed runs: 1 (floor 1)" in capsys.readouterr().out, "the milestone case failed")


@pytest.mark.skipif(not runner.HAS_FILE_MODES, reason="needs POSIX file modes")
def test_a_private_tmpdir_does_not_hide_the_file_mode_defect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", None)
    case = next(case for case in CASES if case["id"] == "control-file-mode")
    expect_equal(runner.score(case).failed_runs, 1)


def test_file_mode_cases_are_skipped_without_file_modes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(runner, "HAS_FILE_MODES", False)
    expect_equal(runner.main([]), runner.EXIT_OK)
    output = capsys.readouterr()
    expect_equal(output.err.count("skipped"), 3)
    expect("of 12" in output.out, "a skipped case was scored")


def test_a_false_file_switch_is_off() -> None:
    """``missing: false`` writes the file, and ``create: false`` does not write it again."""
    body: runner.BodyFile = {"text": "Context.\n", "mode": "600", "missing": False}
    fix: runner.Fix = {**NEEDS_BLOCKED_BY, "create": False}
    args = {"--title": "T", "--source": "agent", "--signal": "run 1 failed"}
    case: runner.Case = {"id": "c", "group": "g", "args": args, "fixes": [fix], "file": body}
    expect_equal(runner.score(case).failed_runs, 1)


def test_an_unreadable_cases_file_exits_2(tmp_path: Path) -> None:
    expect_equal(runner.main(["--cases", str(tmp_path / "none.json")]), runner.EXIT_CONFIG)

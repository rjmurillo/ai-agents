"""file_issue against a fake github script runner: the filing flow and its arguments."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import (
    MILESTONE,
    TEST_MILESTONE,
    FakeRunner,
    file_with,
    write_body,
)
from tests.skills.friction.friction_bodies import (
    ISSUE_8207,
    VALID_MEASURED,
    VALID_UNMEASURED,
)
from tests.skills.friction.skill_modules import file_issue, gh_runner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def _label_batches(runner: FakeRunner) -> list[str]:
    calls = [args for script, args in runner.calls if script == "set_issue_labels.py"]
    return [args[args.index("--labels") + 1] for args in calls]


def test_invalid_body_creates_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    code = file_with(tmp_path, runner, body=ISSUE_8207)
    expect_equal(code, 1)
    expect_equal(runner.calls, [])
    expect_equal(json.loads(capsys.readouterr().out)["created"], None)


def test_valid_body_with_blocked_by_creates_links_and_reads_back(tmp_path: Path) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    )
    code = file_with(tmp_path, runner, "--blocked-by", "5", "--label", "extra")
    expect_equal(code, 0)
    expect_equal(
        runner.scripts(),
        [
            "new_issue.py",
            "set_issue_relationship.py",
            "get_issue_relationships.py",
            "set_issue_labels.py",
            "set_issue_labels.py",
        ],
    )
    create = runner.args_for("new_issue.py")
    expect("--labels" not in create, "new_issue.py cannot create a missing label")
    expect_equal(_label_batches(runner), ["extra", "friction"])
    expect("5" not in create, "numeric --blocked-by must not reach new_issue.py")
    link = runner.args_for("set_issue_relationship.py")
    expect_equal(link[:6], ["--issue", "42", "--relation", "blocked-by", "--target", "5"])


def test_read_back_missing_relation_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": None})
    code = file_with(tmp_path, runner, "--blocked-by", "5")
    expect_equal(code, 1)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(payload["created"], 42)
    expect_equal(payload["missing"], ["blocked-by #5"])


def test_parent_is_linked_and_read_back(tmp_path: Path) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": {"number": 9}})
    expect_equal(file_with(tmp_path, runner, "--parent", "9"), 0)
    expect_equal(runner.args_for("set_issue_relationship.py")[3], "parent")


def test_wrong_parent_on_read_back_exits_one(tmp_path: Path) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": {"number": 3}})
    expect_equal(file_with(tmp_path, runner, "--parent", "9"), 1)


def test_unmeasured_body_adds_unmeasured_label(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, body=VALID_UNMEASURED), 0)
    expect_equal(_label_batches(runner), ["friction:unmeasured", "friction"])


def test_a_label_the_repository_lacks_still_lands_and_the_relations_link(tmp_path: Path) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    )
    runner.missing_labels = {"friction:unmeasured"}
    code = file_with(tmp_path, runner, "--blocked-by", "5", body=VALID_UNMEASURED)
    expect_equal(code, 0)
    expect_equal(_label_batches(runner), ["friction:unmeasured", "friction"])
    expect("set_issue_relationship.py" in runner.scripts(), "the relation was never linked")


def test_a_label_failure_exits_one_with_the_created_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    )
    runner.fail["set_issue_labels.py"] = gh_runner.RunResult(3, "", "api down")
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "5"), 1)
    out = json.loads(capsys.readouterr().out)
    expect_equal(out["created"], 42)
    expect("set_issue_labels.py" in out["error"], str(out))


def test_a_failed_state_label_leaves_the_issue_out_of_the_queue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The queue lists issues by the friction label. Without friction:unmeasured on the
    # issue, read_state and the queue would name different states.
    runner = FakeRunner()
    runner.fail["set_issue_labels.py"] = gh_runner.RunResult(3, "", "api down")
    expect_equal(file_with(tmp_path, runner, body=VALID_UNMEASURED), 1)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)
    expect_equal(_label_batches(runner), ["friction:unmeasured"])


def test_a_given_friction_label_is_applied_once_and_last(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, "--label", "friction", "--label", "extra"), 0)
    expect_equal(_label_batches(runner), ["extra", "friction"])


@pytest.mark.parametrize("given", ["Friction", "friction,extra", " friction ", "extra, FRICTION"])
def test_no_spelling_of_the_queue_label_goes_early(tmp_path: Path, given: str) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, "--label", given, body=VALID_UNMEASURED), 0)
    first, last = _label_batches(runner)
    expect("friction" not in first.lower().split(","), f"queued early: {first}")
    expect_equal(last, "friction")


def test_an_unloadable_provenance_module_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(gh_runner, "PLUGIN_ROOT", tmp_path)
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 2)
    expect_equal(runner.calls, [])
    expect("issue_provenance.py: cannot load" in capsys.readouterr().err, "no named reason")


def test_a_relation_failure_leaves_the_issue_out_of_the_queue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The factory queue lists issues by label: an issue whose blocker failed to link
    # must not carry the label that makes it ready work.
    runner = FakeRunner()
    runner.fail["set_issue_relationship.py"] = gh_runner.RunResult(3, "", "nope")
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "5"), 1)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)
    expect("set_issue_labels.py" not in runner.scripts(), "an unlinked issue was labeled")


def test_a_relation_missing_after_read_back_leaves_the_issue_unlabeled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": None})
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "5"), 1)
    expect_equal(json.loads(capsys.readouterr().out)["missing"], ["blocked-by #5"])
    expect("set_issue_labels.py" not in runner.scripts(), "an unlinked issue was labeled")


def test_step0_flags_are_skipped_when_body_has_step0(tmp_path: Path) -> None:
    runner = FakeRunner()
    body = VALID_MEASURED + "\n## Step 0\n\n### Q3\n\nx\n\n### Q5\n\ny\n"
    expect_equal(file_with(tmp_path, runner, body=body), 0)
    create = runner.args_for("new_issue.py")
    expect("--signal" not in create and "--blocked-by" not in create, "Step 0 flags passed twice")


def test_step0_flags_are_passed_when_body_lacks_step0(tmp_path: Path) -> None:
    runner = FakeRunner()
    file_with(tmp_path, runner)
    create = runner.args_for("new_issue.py")
    expect("--signal" in create and "--blocked-by" in create, "Step 0 flags missing")


def test_dry_run_calls_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect(json.loads(capsys.readouterr().out)["dry_run"], "dry run flag missing")


def test_create_failure_propagates_external_code(tmp_path: Path) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, "", "boom")
    expect_equal(file_with(tmp_path, runner), 3)
    expect_equal(runner.scripts(), ["new_issue.py"])


def test_relation_failure_reports_created_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["set_issue_relationship.py"] = gh_runner.RunResult(3, "", "nope")
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "5"), 1)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)


def test_unreadable_body_is_usage_error(tmp_path: Path) -> None:
    code = file_issue.main(
        ["--title", "T", "--body-file", str(tmp_path / "absent.md"), *MILESTONE],
        runner=FakeRunner(),
    )
    expect_equal(code, 2)


def test_missing_required_args_is_usage_error() -> None:
    expect_equal(file_issue.main([], runner=FakeRunner()), 2)


def test_scope_flags_reach_every_call(tmp_path: Path) -> None:
    relationships = {"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    runner = FakeRunner(relationships=relationships)
    code = file_with(tmp_path, runner, "--blocked-by", "5", "--owner", "o", "--repo", "r")
    expect_equal(code, 0)
    expect_equal(
        runner.scripts(),
        [
            "new_issue.py",
            "set_issue_relationship.py",
            "get_issue_relationships.py",
            "set_issue_labels.py",
        ],
    )
    for script, args in runner.calls:
        expect(_pair(args, "--owner") == "o", f"{script} lost --owner o: {args}")
        expect(_pair(args, "--repo") == "r", f"{script} lost --repo r: {args}")


def _pair(args: Sequence[str], flag: str) -> str | None:
    """Find the value that follows ``flag``.

    Returns:
        The value after ``flag`` when it appears exactly once, else None.
    """
    if args.count(flag) != 1 or args.index(flag) + 1 >= len(args):
        return None
    return args[args.index(flag) + 1]


@pytest.mark.parametrize(
    "bad",
    [
        ["--blocked-by", "0"],
        ["--blocked-by", "-1"],
        ["--blocked-by", "5", "--blocked-by", "0"],
        ["--blocked-by", "abc"],
        ["--parent", "0"],
        ["--parent", "-1"],
        ["--parent", "x"],
    ],
)
@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
def test_a_nonpositive_relationship_number_is_a_usage_error_before_any_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: list[str], dry_run: list[str]
) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, *bad, *dry_run), 2)
    expect_equal(runner.calls, [])
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("issue number" in captured.err or "invalid" in captured.err, captured.err)


def test_positive_relationship_numbers_still_pass_a_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, "--blocked-by", "1", "--parent", "9", "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect(json.loads(capsys.readouterr().out)["dry_run"], "dry run flag missing")


def _main_without_milestone(tmp_path: Path, runner: FakeRunner, *milestone: str) -> int:
    body = write_body(tmp_path, VALID_MEASURED)
    return file_issue.main(["--title", "T", "--body-file", body, *milestone], runner=runner)


@pytest.mark.parametrize("milestone", [[], ["--milestone", ""], ["--milestone", "   "]])
def test_a_missing_or_blank_milestone_is_a_usage_error_and_creates_nothing(
    tmp_path: Path, milestone: list[str]
) -> None:
    runner = FakeRunner()
    expect_equal(_main_without_milestone(tmp_path, runner, *milestone), 2)
    expect_equal(runner.calls, [])


def test_a_missing_milestone_fails_a_dry_run_too(tmp_path: Path) -> None:
    runner = FakeRunner()
    body = write_body(tmp_path, VALID_MEASURED)
    expect_equal(
        file_issue.main(["--title", "T", "--body-file", body, "--dry-run"], runner=runner), 2
    )
    expect_equal(runner.calls, [])


def test_the_milestone_reaches_new_issue_argv(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner), 0)
    expect(f"--milestone={TEST_MILESTONE}" in runner.args_for("new_issue.py"), "missing milestone")


def test_the_milestone_title_is_trimmed_before_it_reaches_new_issue(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(_main_without_milestone(tmp_path, runner, "--milestone", " Future "), 0)
    expect("--milestone=Future" in runner.args_for("new_issue.py"), "missing trimmed milestone")


def test_dash_prefixed_milestone_is_forwarded_as_one_argument(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(_main_without_milestone(tmp_path, runner, "--milestone=-roadmap"), 0)
    expect("--milestone=-roadmap" in runner.args_for("new_issue.py"), "missing milestone")


def test_a_nonexistent_milestone_creates_nothing_and_returns_the_new_issue_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    error = {"Message": "Milestone 'v9' does not exist. No issue was created.", "Type": "NotFound"}
    envelope = {"Success": False, "Data": {"milestone": "v9"}, "Error": error}
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, json.dumps(envelope), "")
    expect_equal(file_with(tmp_path, runner, "--milestone", "v9"), 3)
    expect_equal(runner.scripts(), ["new_issue.py"])
    stderr = capsys.readouterr().err
    expect("No issue was created" in stderr, stderr)
    expect("create outcome is unknown" not in stderr, stderr)


def _post_create_failure(data: dict | None) -> gh_runner.RunResult:
    # new_issue.py exits 3 with the issue number when labeling fails after creation.
    error = {"Message": "Issue #77 created but label application failed", "Code": 3}
    return gh_runner.RunResult(3, json.dumps({"Success": False, "Data": data, "Error": error}), "")


def test_a_post_create_failure_exits_one_with_the_created_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    data = {"issue_number": 77, "url": "https://example/77"}
    runner.fail["new_issue.py"] = _post_create_failure(data)
    expect_equal(file_with(tmp_path, runner), 1)
    out = json.loads(capsys.readouterr().out)
    expect_equal(out["created"], 77)
    expect("label application failed" in out["error"], str(out))
    expect_equal(runner.scripts(), ["new_issue.py"])


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"url": "https://example/x"},
        {"issue_number": None},
        {"issue_number": True},
        {"issue_number": 0},
        {"issue_number": "77"},
        {"issue_number": 7.5},
    ],
)
def test_a_create_failure_without_a_usable_created_number_still_exits_external(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], data: dict | None
) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = _post_create_failure(data)
    expect_equal(file_with(tmp_path, runner), 3)
    expect_equal(capsys.readouterr().out, "")

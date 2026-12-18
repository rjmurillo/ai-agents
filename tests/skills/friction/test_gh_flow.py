"""file_issue and read_state against a fake github script runner."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import file_issue
import gh_runner
import pytest
import read_state
from friction_bodies import ISSUE_8207, VALID_MEASURED, VALID_UNMEASURED

from tests.lib.expectations import expect, expect_equal


def _envelope(data: object) -> str:
    return json.dumps({"Success": True, "Data": data, "Error": None})


class FakeRunner:
    """Record each call and answer from a per-script reply table."""

    def __init__(
        self, relationships: dict[str, object] | None = None, labels: list[str] | None = None
    ) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        default: dict[str, object] = {"blocked_by": [], "parent": None}
        self.relationships = relationships if relationships is not None else default
        self.labels = labels or []
        self.fail: dict[str, gh_runner.RunResult] = {}

    def __call__(self, script: str, args: Sequence[str]) -> gh_runner.RunResult:
        self.calls.append((script, list(args)))
        if script in self.fail:
            return self.fail[script]
        replies: dict[str, object] = {
            "new_issue.py": {"number": 42, "url": "https://example/42"},
            "set_issue_relationship.py": {"status": "linked"},
            "get_issue_relationships.py": self.relationships,
            "get_issue_context.py": {"number": 7, "labels": self.labels, "body": "b"},
        }
        return gh_runner.RunResult(0, _envelope(replies[script]), "")

    def scripts(self) -> list[str]:
        return [script for script, _ in self.calls]

    def args_for(self, script: str) -> list[str]:
        return next(args for name, args in self.calls if name == script)


def _body(tmp_path: Path, text: str) -> str:
    path = tmp_path / "body.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def _file(tmp_path: Path, runner: FakeRunner, *extra: str, body: str = VALID_MEASURED) -> int:
    return file_issue.main(
        ["--title", "T", "--body-file", _body(tmp_path, body), *extra], runner=runner
    )


def test_invalid_body_creates_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    code = _file(tmp_path, runner, body=ISSUE_8207)
    expect_equal(code, 1)
    expect_equal(runner.calls, [])
    expect_equal(json.loads(capsys.readouterr().out)["created"], None)


def test_valid_body_with_blocked_by_creates_links_and_reads_back(tmp_path: Path) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    )
    code = _file(tmp_path, runner, "--blocked-by", "5", "--label", "extra")
    expect_equal(code, 0)
    expect_equal(
        runner.scripts(),
        ["new_issue.py", "set_issue_relationship.py", "get_issue_relationships.py"],
    )
    create = runner.args_for("new_issue.py")
    expect_equal(create[create.index("--labels") + 1], "extra,friction")
    expect("5" not in create, "numeric --blocked-by must not reach new_issue.py")
    link = runner.args_for("set_issue_relationship.py")
    expect_equal(link[:6], ["--issue", "42", "--relation", "blocked-by", "--target", "5"])


def test_read_back_missing_relation_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": None})
    code = _file(tmp_path, runner, "--blocked-by", "5")
    expect_equal(code, 1)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(payload["created"], 42)
    expect_equal(payload["missing"], ["blocked-by #5"])


def test_parent_is_linked_and_read_back(tmp_path: Path) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": {"number": 9}})
    expect_equal(_file(tmp_path, runner, "--parent", "9"), 0)
    expect_equal(runner.args_for("set_issue_relationship.py")[3], "parent")


def test_wrong_parent_on_read_back_exits_one(tmp_path: Path) -> None:
    runner = FakeRunner(relationships={"blocked_by": [], "parent": {"number": 3}})
    expect_equal(_file(tmp_path, runner, "--parent", "9"), 1)


def test_unmeasured_body_adds_unmeasured_label(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner, body=VALID_UNMEASURED), 0)
    create = runner.args_for("new_issue.py")
    expect_equal(create[create.index("--labels") + 1], "friction,friction:unmeasured")


def test_step0_flags_are_skipped_when_body_has_step0(tmp_path: Path) -> None:
    runner = FakeRunner()
    body = VALID_MEASURED + "\n## Step 0\n\n### Q3\n\nx\n\n### Q5\n\ny\n"
    expect_equal(_file(tmp_path, runner, body=body), 0)
    create = runner.args_for("new_issue.py")
    expect("--signal" not in create and "--blocked-by" not in create, "Step 0 flags passed twice")


def test_step0_flags_are_passed_when_body_lacks_step0(tmp_path: Path) -> None:
    runner = FakeRunner()
    _file(tmp_path, runner)
    create = runner.args_for("new_issue.py")
    expect("--signal" in create and "--blocked-by" in create, "Step 0 flags missing")


def test_dry_run_calls_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner, "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect_equal(json.loads(capsys.readouterr().out)["dry_run"], True)


def test_create_failure_propagates_external_code(tmp_path: Path) -> None:
    runner = FakeRunner()
    runner.fail["new_issue.py"] = gh_runner.RunResult(3, "", "boom")
    expect_equal(_file(tmp_path, runner), 3)
    expect_equal(runner.scripts(), ["new_issue.py"])


def test_relation_failure_reports_created_number(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["set_issue_relationship.py"] = gh_runner.RunResult(3, "", "nope")
    expect_equal(_file(tmp_path, runner, "--blocked-by", "5"), 3)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)


def test_unreadable_body_is_usage_error(tmp_path: Path) -> None:
    code = file_issue.main(
        ["--title", "T", "--body-file", str(tmp_path / "absent.md")], runner=FakeRunner()
    )
    expect_equal(code, 2)


def test_missing_required_args_is_usage_error() -> None:
    expect_equal(file_issue.main([], runner=FakeRunner()), 2)


def test_scope_flags_reach_every_call(tmp_path: Path) -> None:
    runner = FakeRunner(relationships={"blocked_by": [{"number": 5}], "parent": None})
    _file(tmp_path, runner, "--blocked-by", "5", "--owner", "o", "--repo", "r")
    for _, args in runner.calls:
        expect(args[-4:-2] == ["--owner", "o"] or "--owner" in args, f"scope missing in {args}")


def test_state_blocked_by_open_issue() -> None:
    state = read_state.issue_state(["friction"], [5])
    expect_equal(state.state, "blocked")
    expect_equal(state.blocked_by, [5])


def test_state_attempted_label() -> None:
    expect_equal(read_state.issue_state(["friction", "friction:attempted"], []).state, "attempted")


def test_state_open_without_labels() -> None:
    expect_equal(read_state.issue_state([], []).state, "open")


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (["friction:unmeasured", "friction:needs-format", "friction:attempted"], "unmeasured"),
        (
            ["friction:needs-format", "friction:attempted", "friction:below-threshold"],
            "needs-format",
        ),
        (["friction:attempted", "friction:below-threshold"], "attempted"),
        (["friction:below-threshold"], "below-threshold"),
        (["friction"], "open"),
    ],
)
def test_state_label_precedence(labels: list[str], expected: str) -> None:
    expect_equal(read_state.issue_state(labels, []).state, expected)


def test_blocked_outranks_every_label() -> None:
    expect_equal(read_state.issue_state(["friction:unmeasured"], [1]).state, "blocked")


def test_open_blockers_ignores_closed_issues() -> None:
    nodes = [gh_runner.Relation(1, "CLOSED"), gh_runner.Relation(2, "OPEN")]
    expect_equal(read_state.open_blockers(nodes), [2])
    expect_equal(read_state.open_blockers([]), [])


def test_cli_reads_labels_and_relationships_never_comments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}]},
        labels=["friction", "friction:attempted"],
    )
    code = read_state.main(["--issue", "7"], runner=runner)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(code, 0)
    expect_equal(
        payload,
        {"state": "blocked", "blocked_by": [5], "labels": ["friction", "friction:attempted"]},
    )
    expect_equal(sorted(runner.scripts()), ["get_issue_context.py", "get_issue_relationships.py"])
    expect("get_issue_comments.py" not in runner.scripts(), "state must not come from comments")


def test_cli_attempted_label_with_no_blockers(capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner(relationships={"blocked_by": []}, labels=["friction:attempted"])
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    expect_equal(json.loads(capsys.readouterr().out)["state"], "attempted")


def test_cli_rejects_bad_issue_number() -> None:
    expect_equal(read_state.main(["--issue", "0"], runner=FakeRunner()), 1)
    expect_equal(read_state.main([], runner=FakeRunner()), 2)


def test_cli_external_failure_exit_three() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(3, "", "api down")
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 3)


def test_launcher_failure_maps_to_exit_two() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(2, "", "ptk_run: no plugin root")
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 2)


def test_call_json_rejects_bad_output() -> None:
    bad_json = gh_runner.RunResult(0, "not json", "")
    failed = gh_runner.RunResult(0, json.dumps({"Success": False, "Data": None}), "")
    for result in (bad_json, failed):
        with pytest.raises(gh_runner.GithubScriptError):
            gh_runner.call_json(lambda _s, _a, r=result: r, "x.py", [])


def test_default_runner_builds_launcher_command(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake_run(command: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 0, "out", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = gh_runner.default_runner("new_issue.py", ["--title", "T"])
    expect_equal(result, gh_runner.RunResult(0, "out", ""))
    expect(seen[0][1].endswith("lib/ptk_run.py"), "launcher path")
    expect_equal(seen[0][2:], ["skills/github/scripts/issue/new_issue.py", "--title", "T"])
    expect(
        (gh_runner.PLUGIN_ROOT / "lib" / "ptk_run.py").is_file(),
        "launcher exists at the plugin root",
    )


def test_default_runner_timeout_is_external(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(command: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    expect_equal(gh_runner.default_runner("x.py", []).returncode, 3)

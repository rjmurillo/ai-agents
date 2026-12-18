"""file_issue and read_state against a fake github script runner."""

from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.friction_bodies import ISSUE_8207, VALID_MEASURED, VALID_UNMEASURED
from tests.skills.friction.skill_modules import file_issue, gh_runner, read_state, validate_issue

if TYPE_CHECKING:
    from collections.abc import Sequence


def _envelope(data: dict) -> str:
    return json.dumps({"Success": True, "Data": data, "Error": None})


class FakeRunner:
    """Record each call and answer from a per-script reply table."""

    def __init__(self, relationships: dict | None = None, labels: list[str] | None = None) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        default: dict = {"blocked_by": [], "parent": None}
        self.relationships = relationships if relationships is not None else default
        self.labels = labels or []
        self.issue_state = "OPEN"
        self.missing_labels: set[str] = set()
        self.fail: dict[str, gh_runner.RunResult] = {}

    def __call__(self, script: str, args: Sequence[str]) -> gh_runner.RunResult:
        self.calls.append((script, list(args)))
        if script in self.fail:
            return self.fail[script]
        if script == "new_issue.py" and self._names_a_missing_label(args):
            # The real script creates the issue, then its gh issue edit step fails.
            return gh_runner.RunResult(3, "", "label not found")
        replies: dict = {
            "new_issue.py": {"number": 42, "url": "https://example/42"},
            "set_issue_labels.py": {"applied": True},
            "set_issue_relationship.py": {"status": "linked"},
            "get_issue_relationships.py": self.relationships,
            "get_issue_context.py": {
                "number": 7,
                "state": self.issue_state,
                "labels": self.labels,
                "body": "b",
            },
        }
        return gh_runner.RunResult(0, _envelope(replies[script]), "")

    def _names_a_missing_label(self, args: Sequence[str]) -> bool:
        if "--labels" not in args:
            return False
        return bool(set(args[list(args).index("--labels") + 1].split(",")) & self.missing_labels)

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
        [
            "new_issue.py",
            "set_issue_labels.py",
            "set_issue_relationship.py",
            "get_issue_relationships.py",
        ],
    )
    create = runner.args_for("new_issue.py")
    expect("--labels" not in create, "new_issue.py cannot create a missing label")
    labels = runner.args_for("set_issue_labels.py")
    expect_equal(labels[:4], ["--issue", "42", "--labels", "extra,friction"])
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
    labels = runner.args_for("set_issue_labels.py")
    expect_equal(labels[labels.index("--labels") + 1], "friction,friction:unmeasured")


def test_a_label_the_repository_lacks_still_lands_and_the_relations_link(tmp_path: Path) -> None:
    runner = FakeRunner(
        relationships={"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    )
    runner.missing_labels = {"friction:unmeasured"}
    code = _file(tmp_path, runner, "--blocked-by", "5", body=VALID_UNMEASURED)
    expect_equal(code, 0)
    labels = runner.args_for("set_issue_labels.py")
    expect_equal(labels[labels.index("--labels") + 1], "friction,friction:unmeasured")
    expect("set_issue_relationship.py" in runner.scripts(), "the relation was never linked")


def test_a_label_failure_exits_one_with_the_created_number_and_links_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    runner.fail["set_issue_labels.py"] = gh_runner.RunResult(3, "", "api down")
    expect_equal(_file(tmp_path, runner, "--blocked-by", "5"), 1)
    out = json.loads(capsys.readouterr().out)
    expect_equal(out["created"], 42)
    expect("set_issue_labels.py" in out["error"], str(out))
    expect("set_issue_relationship.py" not in runner.scripts(), "a relation was linked unlabeled")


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
    expect(json.loads(capsys.readouterr().out)["dry_run"], "dry run flag missing")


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
    expect_equal(_file(tmp_path, runner, "--blocked-by", "5"), 1)
    expect_equal(json.loads(capsys.readouterr().out)["created"], 42)


def test_unreadable_body_is_usage_error(tmp_path: Path) -> None:
    code = file_issue.main(
        ["--title", "T", "--body-file", str(tmp_path / "absent.md")], runner=FakeRunner()
    )
    expect_equal(code, 2)


def test_missing_required_args_is_usage_error() -> None:
    expect_equal(file_issue.main([], runner=FakeRunner()), 2)


def test_scope_flags_reach_every_call(tmp_path: Path) -> None:
    relationships = {"blocked_by": [{"number": 5, "state": "OPEN"}], "parent": None}
    runner = FakeRunner(relationships=relationships)
    code = _file(tmp_path, runner, "--blocked-by", "5", "--owner", "o", "--repo", "r")
    expect_equal(code, 0)
    expect_equal(
        runner.scripts(),
        [
            "new_issue.py",
            "set_issue_labels.py",
            "set_issue_relationship.py",
            "get_issue_relationships.py",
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


@pytest.mark.parametrize(
    ("labels", "blockers"),
    [
        ([], []),
        (["friction:attempted"], []),
        (["friction:unmeasured"], [{"number": 5, "state": "OPEN"}]),
    ],
)
def test_a_closed_issue_reports_closed_before_any_other_state(
    capsys: pytest.CaptureFixture[str], labels: list[str], blockers: list[dict]
) -> None:
    runner = FakeRunner(relationships={"blocked_by": blockers}, labels=labels)
    runner.issue_state = "CLOSED"
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(
        (payload["state"], payload["blocked_by"], payload["labels"]), ("closed", [], labels)
    )


def test_an_open_issue_keeps_the_existing_order(capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner(relationships={"blocked_by": []}, labels=["friction:unmeasured"])
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 0)
    expect_equal(json.loads(capsys.readouterr().out)["state"], "unmeasured")


def test_a_context_without_a_state_is_an_external_failure() -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(
        0, json.dumps({"Success": True, "Data": {"number": 7, "labels": []}, "Error": None}), ""
    )
    expect_equal(read_state.main(["--issue", "7"], runner=runner), 3)


def test_closed_outranks_blocked_in_issue_state() -> None:
    state = read_state.issue_state(["friction"], [5], closed=True)
    expect_equal((state.state, state.blocked_by), ("closed", []))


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


@pytest.mark.parametrize(
    ("returncode", "stderr", "expected"),
    [
        (2, "usage: new_issue.py: error", 2),
        (2, "ptk_run: no plugin root", 2),
        (4, "not authenticated", 4),
        (1, "logic error", 3),
        (3, "api down", 3),
        (5, "other", 3),
        (127, "not found", 3),
        (-9, "killed", 3),
    ],
)
def test_script_failure_code_keeps_config_and_auth_and_maps_the_rest_to_three(
    returncode: int, stderr: str, expected: int
) -> None:
    runner = FakeRunner()
    runner.fail["get_issue_context.py"] = gh_runner.RunResult(returncode, "", stderr)
    expect_equal(read_state.main(["--issue", "7"], runner=runner), expected)


def test_call_json_rejects_bad_output() -> None:
    bad_json = gh_runner.RunResult(0, "not json", "")
    failed = gh_runner.RunResult(0, json.dumps({"Success": False, "Data": None}), "")
    for result in (bad_json, failed):
        with pytest.raises(gh_runner.GithubScriptError):
            gh_runner.call_json(lambda _s, _a, r=result: r, "x.py", [])


def _script_tree(tmp_path: Path, body: str) -> Path:
    issue_dir = tmp_path / gh_runner.ISSUE_SCRIPT_DIR
    issue_dir.mkdir(parents=True)
    (issue_dir / "fake.py").write_text(body, encoding="utf-8")
    return tmp_path


def test_default_runner_runs_script_and_captures_output(tmp_path: Path) -> None:
    body = (
        "import sys\n"
        "print('out ' + ' '.join(sys.argv[1:]))\n"
        "print('err', file=sys.stderr)\n"
        "if __name__ == '__main__':\n"
        "    sys.exit(3)\n"
    )
    root = _script_tree(tmp_path, body)
    before = list(sys.argv)
    result = gh_runner.default_runner("fake.py", ["--issue", "7"], root)
    expect_equal(result, gh_runner.RunResult(3, "out --issue 7\n", "err\n"))
    expect_equal(sys.argv, before)


def test_default_runner_maps_exit_payloads(tmp_path: Path) -> None:
    for payload, code in (("None", 0), ("2", 2), ("'boom'", 1)):
        root = _script_tree(tmp_path / payload.strip("'"), f"raise SystemExit({payload})\n")
        expect_equal(gh_runner.default_runner("fake.py", [], root).returncode, code)


def test_default_runner_missing_script_is_config_error(tmp_path: Path) -> None:
    result = gh_runner.default_runner("absent.py", [], tmp_path)
    expect_equal(result.returncode, 2)
    expect(result.stderr.startswith(gh_runner.LAUNCHER_ERROR_PREFIX), "launcher prefix missing")


def test_default_runner_import_error_is_config_error(tmp_path: Path) -> None:
    root = _script_tree(tmp_path, "import module_that_does_not_exist\n")
    expect_equal(gh_runner.default_runner("fake.py", [], root).returncode, 2)


@pytest.mark.parametrize(
    "raising",
    ["raise ValueError('bad value')", "{}['missing']", "1 / 0", "raise LookupError('gone')"],
)
def test_default_runner_maps_any_other_exception_to_external(tmp_path: Path, raising: str) -> None:
    root = _script_tree(tmp_path, f"import sys\nsys.path.insert(0, '/nowhere')\n{raising}\n")
    before_argv, before_path = list(sys.argv), list(sys.path)
    with pytest.raises(gh_runner.GithubScriptError) as raised:
        gh_runner.default_runner("fake.py", [], root)
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)
    expect(gh_runner.LAUNCHER_ERROR_PREFIX in str(raised.value), "launcher prefix missing")
    expect("fake.py raised " in str(raised.value), str(raised.value))
    expect_equal((sys.argv, sys.path), (before_argv, before_path))


def test_a_script_exception_reaches_the_filer_as_exit_three(tmp_path: Path) -> None:
    root = _script_tree(tmp_path / "root", "raise KeyError('number')\n")
    code = file_issue.main(
        ["--title", "T", "--body-file", _body(tmp_path, VALID_MEASURED)],
        runner=lambda _script, args: gh_runner.default_runner("fake.py", args, root),
    )
    expect_equal(code, 3)


def test_default_runner_restores_sys_path(tmp_path: Path) -> None:
    root = _script_tree(tmp_path, "import sys\nsys.path.insert(0, '/nowhere')\n")
    before = list(sys.path)
    gh_runner.default_runner("fake.py", [], root)
    expect_equal(sys.path, before)


def test_github_scripts_exist_where_the_runner_looks() -> None:
    for script in (
        "new_issue.py",
        "set_issue_labels.py",
        "set_issue_relationship.py",
        "get_issue_relationships.py",
        "get_issue_context.py",
    ):
        path = gh_runner.PLUGIN_ROOT / gh_runner.ISSUE_SCRIPT_DIR / script
        expect(path.is_file(), f"missing github script: {path}")


def _blocker_nodes(count: int) -> list[dict]:
    return [{"number": n, "state": "OPEN"} for n in range(1, count + 1)]


def test_read_relationships_accepts_a_list_that_matches_its_total() -> None:
    reply = {"blocked_by": _blocker_nodes(2), "blocked_by_total": 2, "parent": None}
    found = gh_runner.read_relationships(FakeRunner(relationships=reply), ["--issue", "7"])
    expect_equal([r.number for r in found.blocked_by], [1, 2])


@pytest.mark.parametrize(("read", "total"), [(100, 101), (0, 3), (2, 250)])
def test_read_relationships_refuses_a_truncated_blocker_list(read: int, total: int) -> None:
    reply = {"blocked_by": _blocker_nodes(read), "blocked_by_total": total, "parent": None}
    with pytest.raises(
        gh_runner.GithubScriptError, match=f"read {read} of {total} blockers"
    ) as raised:
        gh_runner.read_relationships(FakeRunner(relationships=reply), ["--issue", "7"])
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)


def test_read_relationships_refuses_a_total_that_is_not_a_number() -> None:
    reply: dict[str, list[int] | str | None] = {
        "blocked_by": [],
        "blocked_by_total": "many",
        "parent": None,
    }
    with pytest.raises(gh_runner.GithubScriptError, match="unexpected response shape"):
        gh_runner.read_relationships(FakeRunner(relationships=reply), ["--issue", "7"])


def test_a_truncated_blocker_list_is_not_read_back_as_complete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reply = {"blocked_by": _blocker_nodes(100), "blocked_by_total": 101, "parent": None}
    code = _file(tmp_path, FakeRunner(relationships=reply), "--blocked-by", "5")
    expect_equal(code, 1)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(payload["created"], 42)
    expect("truncated" in payload["error"], str(payload))


def test_read_state_fails_instead_of_reporting_a_truncated_blocker_list() -> None:
    reply = {"blocked_by": _blocker_nodes(100), "blocked_by_total": 101}
    runner = FakeRunner(relationships=reply)
    expect_equal(read_state.main(["--issue", "7"], runner=runner), gh_runner.EXIT_EXTERNAL)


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
    expect_equal(_file(tmp_path, runner, *bad, *dry_run), 2)
    expect_equal(runner.calls, [])
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("issue number" in captured.err or "invalid" in captured.err, captured.err)


def test_positive_relationship_numbers_still_pass_a_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner, "--blocked-by", "1", "--parent", "9", "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect(json.loads(capsys.readouterr().out)["dry_run"], "dry run flag missing")


def test_the_filed_body_is_the_validated_text_not_the_path(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner), 0)
    create = runner.args_for("new_issue.py")
    expect("--body-file" not in create, "new_issue.py would read the file a second time")
    expect(f"--body={VALID_MEASURED}" in create, "the validated text did not reach new_issue.py")


def test_a_body_file_changed_after_validation_is_not_what_gets_filed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _body(tmp_path, VALID_MEASURED)
    validate = file_issue.validate

    def validate_then_tamper(body: str) -> validate_issue.Result:
        result = validate(body)
        Path(path).write_text(ISSUE_8207, encoding="utf-8")
        return result

    monkeypatch.setattr(file_issue, "validate", validate_then_tamper)
    runner = FakeRunner()
    expect_equal(file_issue.main(["--title", "T", "--body-file", path], runner=runner), 0)
    create = runner.args_for("new_issue.py")
    expect(f"--body={VALID_MEASURED}" in create, "the filed body is not the validated body")
    expect(not any(ISSUE_8207[:40] in arg for arg in create), "the tampered text was forwarded")


def test_new_issue_reads_the_forwarded_body_with_its_own_parser() -> None:
    script = gh_runner.PLUGIN_ROOT / gh_runner.ISSUE_SCRIPT_DIR / gh_runner.SCRIPT_NEW_ISSUE
    saved_path = list(sys.path)
    try:
        parser = runpy.run_path(str(script), run_name="new_issue_probe")["build_parser"]()
    finally:
        sys.path[:] = saved_path
    body = "- starts with a dash\n<!-- friction-key: x -->\nline\n"
    args = parser.parse_args(["--title", "T", f"--body={body}", "--source", "agent"])
    expect_equal((args.body, args.body_file), (body, ""))


OUTSIDE_FILE = Path("/etc/hostname")


@pytest.mark.skipif(not OUTSIDE_FILE.is_file(), reason="needs a readable file outside the roots")
@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
@pytest.mark.parametrize("via_symlink", [False, True])
def test_a_body_file_outside_the_approved_roots_is_refused_before_any_call(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    dry_run: list[str],
    *,
    via_symlink: bool,
) -> None:
    target = OUTSIDE_FILE
    if via_symlink:
        target = tmp_path / "body.md"
        try:
            target.symlink_to(OUTSIDE_FILE)
        except OSError:
            pytest.skip("symlinks are not available")
    runner = FakeRunner()
    code = file_issue.main(["--title", "T", "--body-file", str(target), *dry_run], runner=runner)
    expect_equal(code, 2)
    expect_equal(runner.calls, [])
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect("body file must be under" in captured.err, captured.err)


def test_a_body_file_under_an_approved_root_still_files(tmp_path: Path) -> None:
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner), 0)
    expect(f"--body={VALID_MEASURED}" in runner.args_for("new_issue.py"), "body not forwarded")


def test_reading_the_body_file_leaves_sys_path_as_it_was(tmp_path: Path) -> None:
    before = list(sys.path)
    runner = FakeRunner()
    expect_equal(_file(tmp_path, runner, "--dry-run"), 0)
    expect_equal(runner.calls, [])
    expect_equal(sys.path, before)

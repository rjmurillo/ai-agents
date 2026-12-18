"""gh_runner: the process runner and the relationship reads."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import (
    MILESTONE,
    FakeRunner,
    blocker_nodes,
    file_with,
    write_body,
)
from tests.skills.friction.friction_bodies import VALID_MEASURED
from tests.skills.friction.skill_modules import file_issue, gh_runner, read_state

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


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
        ["--title", "T", "--body-file", write_body(tmp_path, VALID_MEASURED), *MILESTONE],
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


def test_read_relationships_accepts_a_list_that_matches_its_total() -> None:
    reply = {"blocked_by": blocker_nodes(2), "blocked_by_total": 2, "parent": None}
    found = gh_runner.read_relationships(FakeRunner(relationships=reply), ["--issue", "7"])
    expect_equal([r.number for r in found.blocked_by], [1, 2])


@pytest.mark.parametrize(("read", "total"), [(100, 101), (0, 3), (2, 250)])
def test_read_relationships_refuses_a_truncated_blocker_list(read: int, total: int) -> None:
    reply = {"blocked_by": blocker_nodes(read), "blocked_by_total": total, "parent": None}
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
    reply = {"blocked_by": blocker_nodes(100), "blocked_by_total": 101, "parent": None}
    code = file_with(tmp_path, FakeRunner(relationships=reply), "--blocked-by", "5")
    expect_equal(code, 1)
    payload = json.loads(capsys.readouterr().out)
    expect_equal(payload["created"], 42)
    expect("truncated" in payload["error"], str(payload))


def test_read_state_fails_instead_of_reporting_a_truncated_blocker_list() -> None:
    reply = {"blocked_by": blocker_nodes(100), "blocked_by_total": 101}
    runner = FakeRunner(relationships=reply)
    expect_equal(read_state.main(["--issue", "7"], runner=runner), gh_runner.EXIT_EXTERNAL)


def _create_failure(stdout: str, stderr: str = "") -> gh_runner.GithubScriptError:
    def runner(_script: str, _args: Sequence[str]) -> gh_runner.RunResult:
        return gh_runner.RunResult(3, stdout, stderr)

    with pytest.raises(gh_runner.GithubScriptError) as raised:
        gh_runner.create_issue(runner, [])
    return raised.value


def test_a_failure_envelope_carries_the_created_issue_number() -> None:
    body = json.dumps({"Success": False, "Data": {"issue_number": "12"}})
    error = _create_failure(body)
    expect_equal((error.created, error.uncertain, error.code), (12, False, 3))


def test_a_failure_envelope_on_stderr_is_read_too() -> None:
    body = json.dumps({"Success": False, "Data": {"existing_issue": 13}})
    error = _create_failure("not json", stderr=body)
    expect_equal((error.created, error.uncertain), (13, True))


@pytest.mark.parametrize("stdout", ["", "plain text", "[]", '{"Data": []}', '{"Data": null}'])
def test_output_without_an_envelope_names_no_created_issue(stdout: str) -> None:
    expect_equal(_create_failure(stdout).created, None)

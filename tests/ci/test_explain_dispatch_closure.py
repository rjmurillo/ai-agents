"""Tests for the pull request comment on a red dispatch closure (issue #7852).

``fixtures/dispatch_closure_red_runs.jsonl`` holds the findings of the newest failed run of
each of 73 pull requests, 2026-10-24 to 2026-12-23, read from the job logs. Two of them
have only STALE files, which failed then and pass today. The other 71 are red today.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from scripts.ci import _closure_report as closure_report  # noqa: E402
from scripts.ci import explain_dispatch_closure as explain  # noqa: E402
from scripts.ci import verify_dispatch_closure as vdc  # noqa: E402

SHA = "a" * 40
REPO_URL = "https://github.com/o/r"
RUN_URL = f"{REPO_URL}/actions/runs/1"
FIXTURE = Path(__file__).parent / "fixtures" / "dispatch_closure_red_runs.jsonl"
RED_RUNS = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
KEYS = {
    "DIFFERS": "changed",
    "REMOVED": "removed",
    "SYMLINK": "symlinks",
    "NEW": "added",
    "UNRESOLVED": "unresolved",
    "STALE": "stale",
    "EXEMPT": "exempt_links",
}
BLOCKING = ("changed", "removed", "symlinks", "added", "unresolved")


def _data(**found: list[str]) -> dict[str, Any]:
    empty: dict[str, Any] = {key: [] for key in (*KEYS.values(), "checker_changed")}
    return {"examined": 68, **empty, **found}


def _report(**found: list[str]) -> dict[str, Any]:
    clean = not any(found.get(key) for key in BLOCKING)
    crossed = json.dumps(closure_report.payload(_data(**found), clean))
    return explain.parse_report(crossed)


def _body(**found: list[str]) -> str:
    return explain.render(_report(**found), SHA, RUN_URL, REPO_URL)


class TestRedRunReplay:
    def test_the_corpus_is_loaded(self) -> None:
        assert len(RED_RUNS) == 73

    @pytest.mark.parametrize("run", RED_RUNS, ids=lambda run: f"pr{run['pr']}")
    def test_each_real_red_run_gets_a_complete_explanation(self, run: dict[str, Any]) -> None:
        found = {KEYS[label]: items for label, items in run["findings"].items()}
        blocking = [item for key in BLOCKING for item in found.get(key, [])]
        if not blocking:
            assert set(found) == {"stale"}, "only a STALE run, which passes today, may be clean"
            assert "has no findings" in _body(**found)
            return
        checker = run.get("checker", [])

        body = _body(**found, checker_changed=checker)

        assert all(f"- `{item}`" in body for item in blocking)
        registry_only = blocking == [explain.REGISTRY]
        assert ("Do not open another registry pull request" in body) is registry_only
        assert ("Record a disposition" in body) is not registry_only
        assert ("also changes the checker" in body) is bool(checker)


class TestRender:
    def test_a_registry_change_with_a_code_change_cannot_waive_itself(self) -> None:
        body = _body(changed=[explain.REGISTRY, "src/gate.py"])

        assert "Record a disposition" in body
        assert "cannot waive this pull request" in body

    def test_a_hostile_file_name_cannot_leave_its_code_span(self) -> None:
        body = _body(changed=["a`\n## Approved @owner\r<!-- x -->`"])

        line = next(row for row in body.splitlines() if "Approved" in row)
        assert line.startswith("- `a")
        assert line.count("`") == 2
        assert line.endswith("`")

    def test_a_file_name_cannot_carry_another_workflows_comment_marker(self) -> None:
        assert "<!-- PR-VALIDATION -->" not in _body(symlinks=["<!-- PR-VALIDATION -->"])

    def test_the_longest_hostile_comment_fits_the_github_limit(self) -> None:
        body = _body(**{key: ["`<" * 2000] * 100 for key in (*BLOCKING, "checker_changed")})

        assert len(body) < 65_536

    def test_the_disposition_step_names_every_field_the_gate_reads(self) -> None:
        body = _body(changed=["a.py"])

        assert all(f"`{field}`" in body for field in ("pull_requests", "reason", "expires"))

    def test_a_long_list_says_how_many_items_are_hidden(self) -> None:
        body = _body(changed=[f"f{i}.py" for i in range(closure_report.MAX_ITEMS + 5)])

        assert "- and 5 more in the job log" in body

    def test_a_checker_change_alone_is_clean(self) -> None:
        assert "has no findings" in _body(checker_changed=["scripts/ci/_ref_links.py"])

    def test_stale_files_beside_a_finding_are_explained(self) -> None:
        assert "STALE" in _body(changed=["a.py"], stale=["b.py"])
        assert "STALE" not in _body(changed=["a.py"])

    def test_a_registry_change_past_the_display_cap_is_still_named(self) -> None:
        many = [f".claude/lib/f{i:02}.py" for i in range(closure_report.MAX_ITEMS)]

        assert "cannot waive this pull request" in _body(changed=[*many, explain.REGISTRY])

    @pytest.mark.parametrize("changed", [["a.py"], [explain.REGISTRY]])
    def test_every_red_comment_says_who_decides(self, changed: list[str]) -> None:
        assert "It needs no owner approval" in _body(changed=changed)

    def test_every_field_that_fails_the_check_has_a_heading(self) -> None:
        fields = [f.name for f in dataclasses.fields(vdc.Report) if f.name != "examined"]
        failing = {name for name in fields if not vdc.Report(**{name: ["x"]}).clean}

        assert failing == {key for key, _ in explain._FINDINGS}

    def test_the_policy_link_names_a_file_in_this_repository(self) -> None:
        assert (REPO_ROOT / closure_report.POLICY).is_file()
        assert (REPO_ROOT / explain.REGISTRY).is_file()
        assert explain.CHECK_NAME in json.loads((REPO_ROOT / explain.REGISTRY).read_text("utf-8"))


class TestPayload:
    def test_the_worst_case_fits_in_one_environment_variable(self) -> None:
        keys = (*KEYS.values(), "checker_changed")
        hostile = {key: ["\\" * 4000] * 1000 for key in keys}

        assert len(json.dumps(closure_report.payload(_data(**hostile), False))) < 128 * 1024

    def test_the_step_output_is_one_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        target = tmp_path / "out"
        monkeypatch.setenv("GITHUB_OUTPUT", str(target))

        closure_report.write_step_output(_data(changed=["a\nreport={}"]), False)

        lines = target.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1
        assert explain.parse_report(lines[0].removeprefix("report="))["clean"] is False

    @pytest.mark.parametrize("name", ["##[add-mask]clean", "###[error]x"])
    def test_a_file_name_cannot_run_an_older_form_workflow_command(
        self, name: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        data = _data(symlinks=[name])

        closure_report.print_text(data, False)

        assert "##[" not in capsys.readouterr().out
        assert "##[" not in json.dumps(closure_report.payload(data, False))

    @pytest.mark.parametrize("value", [None, "missing/dir/out"])
    def test_an_unwritable_output_prints_a_note_and_does_not_raise(
        self,
        value: str | None,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
        if value:
            monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / value))

        closure_report.write_step_output(_data(), True)

        assert "note:" in capsys.readouterr().err


class FakeComments:
    """The three GitHub calls, over a list of comments."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *comments: dict[str, Any]) -> None:
        self.comments = list(comments)
        self.created: list[str] = []
        self.updated: list[tuple[int, str]] = []
        monkeypatch.setattr(explain, "get_issue_comments", lambda *_: self.comments)
        monkeypatch.setattr(
            explain, "create_issue_comment", lambda _o, _r, _n, body: self.created.append(body)
        )
        monkeypatch.setattr(
            explain, "update_issue_comment", lambda _o, _r, i, body: self.updated.append((i, body))
        )


def _comment(body: str, login: str = explain.BOT_LOGIN) -> dict[str, Any]:
    return {"id": 7, "body": body, "user": {"login": login}}


def _main(monkeypatch: pytest.MonkeyPatch, report: str, *extra: str) -> int:
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    monkeypatch.setenv("CLOSURE_REPORT", report)
    return explain.main(["--pull-number", "5", "--head-sha", SHA, *extra])


RED = json.dumps(closure_report.payload(_data(changed=["gate.py"]), False))
GREEN = json.dumps(closure_report.payload(_data(), True))


class TestMain:
    def test_a_red_result_posts_one_comment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        api = FakeComments(monkeypatch)

        assert _main(monkeypatch, RED) == explain.EXIT_OK
        assert len(api.created) == 1
        assert api.created[0].startswith(explain.MARKER)
        assert api.updated == []

    def test_a_second_red_result_updates_the_same_comment(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = FakeComments(monkeypatch, _comment(f"{explain.MARKER}\nold"))

        assert _main(monkeypatch, RED) == explain.EXIT_OK
        assert api.created == []
        assert [i for i, _ in api.updated] == [7]

    def test_an_unchanged_comment_is_left_alone(self, monkeypatch: pytest.MonkeyPatch) -> None:
        first = FakeComments(monkeypatch)
        _main(monkeypatch, RED)
        again = FakeComments(monkeypatch, _comment(first.created[0]))

        assert _main(monkeypatch, RED) == explain.EXIT_OK
        assert (again.created, again.updated) == ([], [])

    def test_no_findings_never_posts_a_new_comment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        api = FakeComments(monkeypatch, _comment("unrelated"))

        assert _main(monkeypatch, GREEN) == explain.EXIT_OK
        assert (api.created, api.updated) == ([], [])

    def test_a_green_result_updates_an_earlier_explanation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = FakeComments(monkeypatch, _comment(f"{explain.MARKER}\nold"))

        assert _main(monkeypatch, GREEN) == explain.EXIT_OK
        assert "has no findings" in api.updated[0][1]

    @pytest.mark.parametrize("report", ["", "  "])
    def test_a_missing_report_changes_no_comment_and_is_an_error(
        self, report: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        api = FakeComments(monkeypatch, _comment(f"{explain.MARKER}\ncurrent"))

        assert _main(monkeypatch, report) == explain.EXIT_CONFIG
        assert "wrote no report" in capsys.readouterr().err
        assert (api.created, api.updated) == ([], [])

    def test_a_marker_that_another_account_pasted_is_not_adopted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = FakeComments(monkeypatch, _comment(f"{explain.MARKER}\nApproved", "mallory"))

        assert _main(monkeypatch, RED) == explain.EXIT_OK
        assert api.updated == []
        assert len(api.created) == 1

    def test_a_deleted_account_and_an_empty_body_are_skipped(self) -> None:
        ghost = {"id": 1, "user": None, "body": explain.MARKER}
        empty = {"id": 2, "user": {"login": explain.BOT_LOGIN}, "body": None}

        assert explain.find_comment([ghost, empty]) is None

    def test_dry_run_prints_the_body_and_calls_nothing(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        api = FakeComments(monkeypatch)

        assert _main(monkeypatch, RED, "--dry-run") == explain.EXIT_OK
        assert "- `gate.py`" in capsys.readouterr().out
        assert api.created == []

    @pytest.mark.parametrize(
        "report",
        [
            "{",
            "[]",
            "{}",
            RED.replace('"clean": false', '"clean": "no"'),
            RED.replace('"gate.py"', "3"),
            RED.replace('["gate.py"]', '"gate.py"'),
            RED.replace('"registry_changed": false', '"registry_changed": null'),
        ],
    )
    def test_a_malformed_report_is_a_config_error(
        self, report: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        api = FakeComments(monkeypatch)

        assert _main(monkeypatch, report) == explain.EXIT_CONFIG
        assert "ERROR:" in capsys.readouterr().err
        assert api.created == []

    @pytest.mark.parametrize(
        "error", [subprocess.TimeoutExpired("gh", 30), RuntimeError("not valid JSON")]
    )
    def test_a_failed_api_call_is_an_external_error(
        self,
        error: Exception,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def fail(*_: object) -> None:
            raise error

        FakeComments(monkeypatch)
        monkeypatch.setattr(explain, "create_issue_comment", fail)

        assert _main(monkeypatch, RED) == explain.EXIT_EXTERNAL
        assert "ERROR:" in capsys.readouterr().err

    @pytest.mark.parametrize("code", [3, 4])
    def test_the_exit_code_of_a_github_helper_reaches_the_caller(
        self, code: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def refuse(*_: object) -> None:
            raise SystemExit(code)

        FakeComments(monkeypatch, _comment(f"{explain.MARKER}\nold"))
        monkeypatch.setattr(explain, "update_issue_comment", refuse)

        with pytest.raises(SystemExit) as stopped:
            _main(monkeypatch, RED)
        assert stopped.value.code == code

    def test_a_bad_repository_or_sha_is_a_config_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLOSURE_REPORT", RED)
        monkeypatch.setenv("GITHUB_REPOSITORY", "not-a-slug")
        assert explain.main(["--pull-number", "5", "--head-sha", SHA]) == explain.EXIT_CONFIG
        monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
        assert explain.main(["--pull-number", "5", "--head-sha", "main"]) == explain.EXIT_CONFIG

"""--output-format behavior of the PR commands whose ``auto`` keeps their old default (issue #7855).

Callers read a bare path, a table, or progress text from most of these commands,
so ``auto`` must not switch to JSON when stdout is redirected.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

import pytest

from tests.new_pr_test_support import _completed, _mod, main
from tests.skills.claude_skills_import import import_skill_script
from tests.skills.github.session_refusal_helpers import (
    FAILING,
    PASSING,
    Session,
    make_gate_runner,
)


def _load(name: str) -> ModuleType:
    return import_skill_script(
        f".claude/skills/github/scripts/pr/{name}.py", f"{name}_output_format"
    )


class TestNewPr:
    _CREATE = ("--title", "feat: test", "--head", "feat/x", "--base", "main")
    _URL = "https://github.com/o/r/pull/9"

    @pytest.fixture(autouse=True)
    def _head_is_on_origin(self, monkeypatch):
        monkeypatch.setattr(main.__globals__["_pr_val"], "head_on_origin", lambda head: True)

    def _run(self, tmp_path: Path, *argv: str, gh: Any = None, validations: Any = None) -> Any:
        """Run main with repo root, ``gh --version``, and base probe answered, then ``gh``."""
        calls = [_completed(stdout=str(tmp_path)), _completed(), _completed()]
        if gh is not None:
            calls.append(gh)
        with (
            patch("subprocess.run", side_effect=calls) as run,
            patch.object(_mod, "run_validations", side_effect=validations),
        ):
            return main(list(argv)), run

    def test_json_create_reports_the_url_alone_on_stdout(self, tmp_path, capsys):
        gh = _completed(stdout=f"{self._URL}\n")
        rc, run = self._run(tmp_path, *self._CREATE, "--output-format", "json", gh=gh)

        captured = capsys.readouterr()
        assert rc == 0
        assert json.loads(captured.out) == {
            "success": True,
            "exit_code": 0,
            "action": "create",
            "head": "feat/x",
            "base": "main",
            "draft": False,
            "url": self._URL,
        }
        assert "PR created successfully!" in captured.err
        assert run.call_args.kwargs["stdout"] is subprocess.PIPE

    def test_auto_create_leaves_the_gh_url_on_the_inherited_stdout(self, tmp_path, capsys):
        rc, run = self._run(tmp_path, *self._CREATE, gh=_completed())

        assert rc == 0
        assert "PR created successfully!" in capsys.readouterr().out
        assert run.call_args.kwargs["stdout"] is None

    def test_json_reports_a_failed_gh_call(self, tmp_path, capsys):
        gh = _completed(rc=1)
        rc, _ = self._run(tmp_path, *self._CREATE, "--output-format", "json", gh=gh)

        result = json.loads(capsys.readouterr().out)
        assert rc == 1
        assert (result["success"], result["exit_code"], result["url"]) == (False, 1, None)

    @pytest.mark.parametrize(("code", "expected"), [(1, 1), ("message", 1), (None, 0)])
    def test_json_reports_a_validation_that_exits(self, code, expected, tmp_path, capsys):
        rc, _ = self._run(
            tmp_path, *self._CREATE, "--output-format", "json", validations=SystemExit(code)
        )

        result = json.loads(capsys.readouterr().out)
        assert rc == expected
        assert result["exit_code"] == expected
        assert result["success"] is (expected == 0)

    def test_json_dry_run_and_bad_title(self, tmp_path, capsys):
        rc, _ = self._run(tmp_path, *self._CREATE, "--dry-run", "--output-format", "json")
        result = json.loads(capsys.readouterr().out)
        assert (rc, result["action"], result["head"]) == (0, "would_create", "feat/x")

        rc, _ = self._run(tmp_path, "--title", "Bad", "--preflight", "--output-format", "json")
        result = json.loads(capsys.readouterr().out)
        assert (rc, result["action"], result["success"]) == (2, "preflight", False)

    def test_prepare_body_file_prints_a_bare_path_unless_json(self, tmp_path, capsys):
        body = Path(".project-toolkit/scratch/pr-body-x.md")
        with patch.object(_mod, "prepare_pr_body", return_value=body):
            assert self._run(tmp_path, "--prepare-body-file")[0] == 0
            assert capsys.readouterr().out == f"{body.as_posix()}\n"

            self._run(tmp_path, "--prepare-body-file", "--output-format", "json")
        result = json.loads(capsys.readouterr().out)
        assert (result["action"], result["body_file"]) == ("prepare_body_file", body.as_posix())


class TestPreparePrBody:
    @pytest.mark.parametrize("fmt", ["auto", "human", "json"])
    def test_formats(self, fmt, monkeypatch, capsys):
        mod = _load("prepare_pr_body")
        monkeypatch.setattr(mod, "prepare_pr_body", lambda *_: Path("a/pr-body-x.md"))

        assert mod.main(["--output-format", fmt]) == 0
        out = capsys.readouterr().out
        if fmt == "json":
            assert json.loads(out) == {"success": True, "body_file": "a/pr-body-x.md"}
        else:
            assert out == "a/pr-body-x.md\n"


class TestValidatePrDescription:
    @pytest.mark.parametrize("fmt", ["auto", "json"])
    def test_json_on_stdout_report_on_stderr(self, fmt, capsys):
        mod = _load("validate_pr_description")

        assert mod.main(["--title", "fix: a", "--output-format", fmt]) == 0
        captured = capsys.readouterr()
        assert json.loads(captured.out)["Success"] is True
        assert "Validation passed" in captured.err

    def test_human_prints_the_report_and_keeps_the_exit_code(self, capsys):
        mod = _load("validate_pr_description")
        argv = ["--title", "bad", "--fail-on-violation", "--output-format", "human"]

        assert mod.main(argv) == 1
        captured = capsys.readouterr()
        assert "Validation failed" in captured.out
        assert '"Success"' not in captured.out
        assert captured.err == ""


class TestWaitForUnresolvedZero:
    @pytest.mark.parametrize(
        ("result", "exit_code", "text"),
        [
            ({"settled": True, "reason": None}, 0, "PR #7: settled at zero"),
            ({"settled": False, "reason": "timed out"}, 1, "PR #7: not settled: timed out"),
        ],
    )
    def test_formats(self, result, exit_code, text, monkeypatch, capsys):
        mod = _load("wait_for_unresolved_zero")
        payload = {"pull_request": 7, "observations": [], **result}
        monkeypatch.setattr(mod, "wait_for_settled_zero", lambda **_: payload)

        assert mod.main(["--pull-request", "7", "--output-format", "human"]) == exit_code
        assert capsys.readouterr().out == f"{text}\n"
        for argv in ([], ["--output-format", "json"]):
            assert mod.main(["--pull-request", "7", *argv]) == exit_code
            assert json.loads(capsys.readouterr().out) == payload

    @pytest.mark.parametrize("bad", [["--pull-request", "0"], ["--interval-seconds", "0"]])
    def test_a_refused_argument_follows_the_format(self, bad, capsys):
        mod = _load("wait_for_unresolved_zero")

        assert mod.main(["--pull-request", "7", *bad, "--output-format", "human"]) == 2
        assert "must be positive" in capsys.readouterr().out
        assert mod.main(["--pull-request", "7", *bad]) == 2
        assert json.loads(capsys.readouterr().out)["success"] is False


class TestInvokePrCommentProcessing:
    @staticmethod
    def _run(mod: ModuleType, findings: Any, *argv: str, verdict: str = "WARN") -> int:
        base = ["--pr-number", "7", "--verdict", verdict, "--owner", "o", "--repo", "r"]
        code: int = mod.main([*base, "--findings-json", json.dumps(findings), *argv])
        return code

    @pytest.mark.parametrize(
        ("findings", "verdict", "exit_code", "action", "success"),
        [
            ({"comments": [{"id": 1, "classification": "stale"}]}, "WARN", 0, "processed", True),
            ({"comments": [{"classification": "stale"}]}, "WARN", 3, "processed", False),
            ({"comments": []}, "PASS", 0, "no_comments", True),
            ({"comments": []}, "FAIL", 0, "skipped", True),
        ],
    )
    def test_json_is_alone_on_stdout(self, findings, verdict, exit_code, action, success, capsys):
        mod = _load("invoke_pr_comment_processing")
        argv = ("--dry-run", "--output-format", "json")

        assert self._run(mod, findings, *argv, verdict=verdict) == exit_code
        captured = capsys.readouterr()
        result = json.loads(captured.out)
        assert (result["action"], result["success"]) == (action, success)
        assert (result["stats"] is None) is (action != "processed")
        assert "=== PR Comment Processing ===" in captured.err

    def test_auto_keeps_the_progress_text_on_a_redirected_stdout(self, capsys):
        mod = _load("invoke_pr_comment_processing")

        assert self._run(mod, {"comments": []}) == 0
        assert "No comments to process" in capsys.readouterr().out


@pytest.mark.parametrize("script", ["run_completion_gate", "pr_evidence_rules"])
def test_the_json_flag_is_an_alias_on_the_real_command(script, monkeypatch):
    """``--json`` predates ``--output-format`` and callers still pass it."""
    mod = _load(script)
    seen: list[str] = []

    class _StopError(Exception):
        pass

    real_parse = mod.argparse.ArgumentParser.parse_args

    def record(self, args=None, namespace=None):
        seen.append(real_parse(self, args, namespace).output_format)
        raise _StopError

    monkeypatch.setattr(mod.argparse.ArgumentParser, "parse_args", record)
    base = ["--pull-request", "7"] if script == "run_completion_gate" else []
    for argv in ([], ["--json"], ["--output-format", "json"], ["--output-format", "human"]):
        with pytest.raises(_StopError):
            mod.main([*base, *argv])

    assert seen == ["auto", "json", "json", "human"]


@pytest.mark.parametrize("flag", [("--json",), ("--output-format", "json")])
def test_the_evidence_rules_print_one_json_object(flag, monkeypatch, capsys):
    mod = _load("pr_evidence_rules")
    monkeypatch.setattr(mod, "find_rules", lambda *_: mod.Report(rules=(), scoped=True))

    assert mod.main([*flag, "--base", "HEAD"]) == 0
    assert json.loads(capsys.readouterr().out)["rules"] == []


class TestCompletionGate:
    @pytest.fixture
    def run_gate(self, tmp_path, monkeypatch, capsys):
        return make_gate_runner(tmp_path, monkeypatch, capsys)

    def test_json_matches_the_json_flag(self, run_gate):
        by_alias = run_gate(Session({"a": PASSING}))
        rc, out = run_gate(
            Session({"a": PASSING}), as_json=False, extra_args=("--output-format", "json")
        )

        assert (rc, json.loads(out)) == by_alias
        assert json.loads(out)["all_passed"] is True

    @pytest.mark.parametrize("argv", [(), ("--output-format", "human")])
    def test_human_and_auto_print_the_table(self, argv, run_gate):
        rc, out = run_gate(Session({"a": FAILING}), as_json=False, extra_args=argv)

        assert rc == 1
        assert "a" in out
        assert '"all_passed"' not in out

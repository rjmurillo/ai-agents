"""--output-format behavior of the PR commands whose ``auto`` keeps their old default (issue #7855).

Callers read a bare path, a table, or progress text from most of these commands,
so ``auto`` must not switch to JSON when stdout is redirected.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import Mock, patch

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.new_pr_test_support import _completed, _mod, main
from tests.run_tool_support import run_tool
from tests.skills.claude_skills_import import import_skill_script
from tests.skills.github.session_refusal_helpers import (
    FAILING,
    PASSING,
    Session,
    make_gate_runner,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

_AS_JSON = ("--output-format", "json")
_CREATE = ("--title", "feat: test", "--head", "feat/x", "--base", "main")
_URL = "https://github.com/o/r/pull/9"


def _load(name: str) -> ModuleType:
    return import_skill_script(
        f".claude/skills/github/scripts/pr/{name}.py", f"{name}_output_format"
    )


@pytest.fixture
def new_pr(tmp_path, monkeypatch):
    # Runs new_pr's main. The mocks on the runner stand for ``gh`` and the validations.
    gh = Mock(return_value=_completed())
    validations = Mock()

    def answer(argv, **kwargs):
        if argv[:3] == ["gh", "pr", "create"]:
            return gh(argv, **kwargs)
        return _completed(stdout=str(tmp_path))

    monkeypatch.setattr(main.__globals__["_pr_val"], "head_on_origin", lambda _: True)
    monkeypatch.setattr(_mod, "run_validations", validations)
    monkeypatch.setattr("subprocess.run", answer)
    return Mock(side_effect=lambda *argv: main(list(argv)), gh=gh, validations=validations)


def test_new_pr_json_reports_the_url_alone_on_stdout(new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout=f"{_URL}\n")

    rc = new_pr(*_CREATE, *_AS_JSON)

    captured = capsys.readouterr()
    expect_equal(rc, 0)
    expect_equal(
        json.loads(captured.out),
        {
            "success": True,
            "exit_code": 0,
            "action": "create",
            "head": "feat/x",
            "base": "main",
            "draft": False,
            "number": 9,
            "url": _URL,
        },
    )
    expect("PR created successfully!" in captured.err, captured.err)
    expect(new_pr.gh.call_args.kwargs["stdout"], "gh wrote its URL to the inherited stdout")


@pytest.mark.parametrize("fmt", [(), ("--output-format", "human")])
def test_new_pr_text_names_the_number_and_the_url(fmt, new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout=f"Warning: 1 uncommitted change\n{_URL}\n")

    rc = new_pr(*_CREATE, *fmt)

    lines = capsys.readouterr().out.splitlines()
    expect_equal(rc, 0)
    expect("PR created successfully!" in lines, lines)
    expect(f"PR: number=9 url={_URL}" in lines, lines)


@pytest.mark.parametrize("stdout", ["", "https://github.com/o/r/compare\n", "created\n"])
def test_new_pr_reports_a_url_that_gh_did_not_print(stdout, new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout=stdout)

    rc = new_pr(*_CREATE)

    captured = capsys.readouterr()
    expect_equal(rc, 0)
    expect("PR: number=" not in captured.out, captured.out)
    expect(stdout.strip() in captured.out, "the text gh printed was lost")
    expect("gh printed no pull request URL" in captured.err, captured.err)


def test_new_pr_json_reports_a_null_number_without_a_url(new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout="created\n")

    rc = new_pr(*_CREATE, *_AS_JSON)

    captured = capsys.readouterr()
    result = json.loads(captured.out)
    expect_equal((rc, result["number"], result["url"]), (0, None, None))
    expect("created" in captured.err, captured.err)


def test_new_pr_json_reports_a_failed_gh_call(new_pr, capsys):
    new_pr.gh.return_value = _completed(rc=1)

    rc = new_pr(*_CREATE, *_AS_JSON)

    result = json.loads(capsys.readouterr().out)
    expect_equal((rc, result["success"], result["exit_code"], result["url"]), (1, False, 1, None))
    expect_equal(result["number"], None)


def test_new_pr_text_keeps_what_a_failed_gh_call_printed(new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout="partial output\n", rc=1)

    rc = new_pr(*_CREATE)

    captured = capsys.readouterr()
    expect_equal(rc, 1)
    expect("partial output" in captured.out, captured.out)
    expect("PR created successfully!" not in captured.out, captured.out)
    expect("PR creation failed (exit code: 1)" in captured.err, captured.err)


@pytest.mark.parametrize(
    "case",
    [
        (True, (), True),
        (False, (), False),
        (True, ("--body", "text"), False),
        (True, _AS_JSON, False),
    ],
)
def test_new_pr_leaves_gh_the_terminal_only_to_ask_for_a_body(case, new_pr, monkeypatch, capsys):
    terminal, flags, prompts = case
    new_pr.gh.return_value = _completed(stdout=None if prompts else f"{_URL}\n")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: terminal)

    rc = new_pr(*_CREATE, *flags)

    expect_equal(rc, 0)
    expect_equal(new_pr.gh.call_args.kwargs["stdout"], None if prompts else _mod.subprocess.PIPE)
    expect("WARNING" not in capsys.readouterr().err, "it warned about a URL that gh showed")


def test_new_pr_text_names_the_pull_request_of_a_failed_gh_call(new_pr, capsys):
    new_pr.gh.return_value = _completed(stdout="https://github.com/o/r/pull/9\n", rc=1)

    rc = new_pr(*_CREATE)

    captured = capsys.readouterr()
    expect_equal(rc, 1)
    expect("PR: number=9 url=https://github.com/o/r/pull/9" in captured.out, captured.out)
    expect("PR created successfully!" not in captured.out, captured.out)
    expect("gh created PR #9, then failed" in captured.err, captured.err)
    expect("PR creation failed" not in captured.err, captured.err)


def test_new_pr_text_calls_the_result_unknown_after_a_bare_timeout(new_pr, capsys):
    new_pr.gh.side_effect = _mod.subprocess.TimeoutExpired(["gh"], 60)

    rc = new_pr(*_CREATE)

    captured = capsys.readouterr()
    expect_equal(rc, 3)
    expect("PR creation has an unknown result" in captured.err, captured.err)
    expect("PR creation failed" not in captured.err, captured.err)


@pytest.mark.parametrize(
    ("partial", "number"),
    [
        (b"https://github.com/o/r/pull/9\n", 9),
        ("https://github.com/o/r/pull/9\n", 9),
        (None, None),
    ],
)
def test_new_pr_json_reports_a_gh_call_that_times_out(partial, number, new_pr, capsys):
    new_pr.gh.side_effect = _mod.subprocess.TimeoutExpired(["gh"], 60, output=partial)

    rc = new_pr(*_CREATE, *_AS_JSON)

    captured = capsys.readouterr()
    result = json.loads(captured.out)
    expect_equal(
        (rc, result["exit_code"], result["success"], result["number"]), (3, 3, False, number)
    )
    expect("passed its 60 second limit" in captured.err, captured.err)


@pytest.mark.parametrize(("code", "expected"), [(1, 1), ("message", 1), (None, 0)])
def test_new_pr_json_reports_a_validation_that_exits(code, expected, new_pr, capsys):
    new_pr.validations.side_effect = SystemExit(code)

    rc = new_pr(*_CREATE, *_AS_JSON)

    result = json.loads(capsys.readouterr().out)
    expect_equal((rc, result["exit_code"], result["success"]), (expected, expected, not expected))


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ((*_CREATE, "--dry-run"), (0, "would_create")),
        (("--title", "Bad", "--preflight"), (2, "preflight")),
    ],
)
def test_new_pr_json_names_the_requested_action(argv, expected, new_pr, capsys):
    rc = new_pr(*argv, *_AS_JSON)

    result = json.loads(capsys.readouterr().out)
    expect_equal((rc, result["action"]), expected)
    expect_equal(result["success"], not rc)


def test_new_pr_prints_a_bare_body_path_unless_json(new_pr, capsys):
    body = ".project-toolkit/scratch/pr-body-x.md"
    with patch.object(_mod, "prepare_pr_body", return_value=Path(body)):
        rc = new_pr("--prepare-body-file")
        expect_equal((rc, capsys.readouterr().out), (0, f"{body}\n"))

        new_pr("--prepare-body-file", *_AS_JSON)
    result = json.loads(capsys.readouterr().out)
    expect_equal((result["action"], result["body_file"]), ("prepare_body_file", body))


@pytest.mark.parametrize(
    ("fmt", "read", "expected"),
    [
        ("auto", str, "a/pr-body-x.md\n"),
        ("human", str, "a/pr-body-x.md\n"),
        ("json", json.loads, {"success": True, "body_file": "a/pr-body-x.md"}),
    ],
)
def test_prepare_pr_body(fmt, read, expected, monkeypatch, capsys):
    mod = _load("prepare_pr_body")
    monkeypatch.setattr(mod, "prepare_pr_body", lambda *_: Path("a/pr-body-x.md"))

    rc = mod.main(["--output-format", fmt])

    expect_equal((rc, read(capsys.readouterr().out)), (0, expected))


@pytest.mark.parametrize("fmt", ["auto", "json"])
def test_description_report_goes_to_stderr_beside_the_json(fmt, capsys):
    rc = _load("validate_pr_description").main(["--title", "fix: a", "--output-format", fmt])

    captured = capsys.readouterr()
    expect_equal((rc, json.loads(captured.out)["Success"]), (0, True))
    expect("Validation passed" in captured.err, captured.err)


def test_description_human_output_is_the_report_with_the_same_exit_code(capsys):
    rc = _load("validate_pr_description").main(
        ["--title", "bad", "--fail-on-violation", "--output-format", "human"]
    )

    captured = capsys.readouterr()
    expect_equal((rc, captured.err), (1, ""))
    expect("Validation failed" in captured.out, captured.out)
    expect('"Success"' not in captured.out, captured.out)


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_a_code_page_without_the_symbols_keeps_the_exit_code(fmt):
    """capsys accepts every character, so only a real process shows this failure."""
    script = _load("validate_pr_description").__file__ or ""
    argv = (sys.executable, script, "--title", "fix: a", "--output-format", fmt)

    result = run_tool(*argv, env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})

    expect(not result.returncode, result.stderr)


@pytest.fixture
def process_comments() -> Callable[..., int]:
    mod = _load("invoke_pr_comment_processing")
    base = ("--pr-number", "7", "--owner", "o", "--repo", "r")
    return lambda comments, *argv: mod.main(
        [*base, "--findings-json", json.dumps({"comments": comments}), *argv]
    )


@pytest.mark.parametrize(
    ("comments", "verdict", "expected"),
    [
        ([{"id": 1, "classification": "stale"}], "WARN", (0, "processed")),
        ([{"classification": "stale"}], "WARN", (3, "processed")),
        ([], "PASS", (0, "no_comments")),
        ([], "FAIL", (0, "skipped")),
    ],
)
def test_comment_processing_json_is_alone_on_stdout(
    comments, verdict, expected, process_comments, capsys
):
    exit_code, action = expected

    rc = process_comments(comments, "--verdict", verdict, "--dry-run", *_AS_JSON)

    captured = capsys.readouterr()
    result = json.loads(captured.out)
    stats = result.pop("stats")
    expect_equal(rc, exit_code)
    expect_equal(
        result,
        {
            "success": not exit_code,
            "pr_number": 7,
            "verdict": verdict,
            "dry_run": True,
            "action": action,
        },
    )
    expect_equal(stats and bool(stats["errors"]), bool(exit_code) if comments else None)
    expect("=== PR Comment Processing ===" in captured.err, captured.err)


def test_comment_processing_auto_keeps_the_progress_text(process_comments, capsys):
    rc = process_comments([], "--verdict", "WARN")

    out = capsys.readouterr().out
    expect_equal(rc, 0)
    expect("No comments to process" in out, out)


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ((), "auto"),
        (("--json",), "json"),
        (_AS_JSON, "json"),
        (("--output-format", "human"), "human"),
    ],
)
@pytest.mark.parametrize(
    ("script", "base"),
    [("run_completion_gate", ("--pull-request", "7")), ("pr_evidence_rules", ())],
)
def test_the_json_flag_is_an_alias_on_the_real_command(script, base, argv, expected, monkeypatch):
    """``--json`` predates ``--output-format`` and callers still pass it."""
    mod = _load(script)
    parsed = []
    real_parse = mod.argparse.ArgumentParser.parse_args

    def record(parser, args=None, namespace=None):
        parsed.append(real_parse(parser, args, namespace).output_format)
        raise SystemExit

    monkeypatch.setattr(mod.argparse.ArgumentParser, "parse_args", record)
    with pytest.raises(SystemExit):
        mod.main([*base, *argv])

    expect_equal(parsed, [expected])


@pytest.mark.parametrize("flag", [("--json",), _AS_JSON])
def test_the_evidence_rules_print_one_json_object(flag, monkeypatch, capsys):
    mod = _load("pr_evidence_rules")
    monkeypatch.setattr(mod, "find_rules", lambda *_: mod.Report(rules=(), scoped=True))

    rc = mod.main([*flag, "--base", "HEAD"])

    expect_equal((rc, json.loads(capsys.readouterr().out)["rules"]), (0, []))


@pytest.fixture
def run_gate(tmp_path, monkeypatch, capsys):
    return make_gate_runner(tmp_path, monkeypatch, capsys)


def test_completion_gate_json_matches_the_json_flag(run_gate):
    by_alias = run_gate(Session({"a": PASSING}))
    rc, out = run_gate(Session({"a": PASSING}), as_json=False, extra_args=_AS_JSON)

    expect_equal((rc, json.loads(out)), by_alias)
    expect(json.loads(out)["all_passed"], out)


@pytest.mark.parametrize("argv", [(), ("--output-format", "human")])
def test_completion_gate_human_and_auto_print_the_table(argv, run_gate):
    rc, out = run_gate(Session({"a": FAILING}), as_json=False, extra_args=argv)

    expect_equal(rc, 1)
    expect("a" in out, out)
    expect('"all_passed"' not in out, out)

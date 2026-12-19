"""Hardening fixes: undecodable files, the first-run ledger race, label quoting, and the CLI."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.ci import merge_tree_materialization as mtm
from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_queue, loop_remote
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    REPO_ROOT,
    LoopError,
)
from tests.factory.factory_helpers import (
    CONFIG,
    LEDGER_TITLE,
    FakeGitHub,
    GhReply,
    check_contains,
    check_equal,
    check_flag,
    check_in,
    fenced,
    issue,
    printed,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from scripts.factory.loop_core import Issue, Json, JsonObject

BAD_BYTES = b"\xff\xfe\x00 not utf-8 \x80"
SCRIPT = REPO_ROOT / "scripts" / "factory" / "improvement_loop.py"


def test_a_blueprint_that_is_not_utf8_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "blueprint.yaml"
    path.write_bytes(BAD_BYTES)
    check_equal(cli.main(["validate", "--blueprint", str(path)]), EXIT_CONFIG, "exit code")
    check_contains(str(printed(capsys)["error"]), "cannot read the blueprint")


def test_a_record_file_that_is_not_utf8_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [])
    path = tmp_path / "record.json"
    path.write_bytes(BAD_BYTES)
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_CONFIG, "exit code")
    check_contains(str(printed(capsys)["error"]), "cannot read the record file")


def _rival_ledger(number: int) -> Issue:
    return issue(number, "", title=LEDGER_TITLE, state="open")


def test_the_run_that_lost_the_first_ledger_issue_race_skips_the_cycle(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    fake.rival_issue = _rival_ledger(3)
    check_equal(cli.main(["claim"]), EXIT_LOGIC, "exit code")
    check_contains(str(printed(capsys)["error"]), "created the ledger issue first")


def test_the_run_with_the_lowest_ledger_issue_keeps_its_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    fake.rival_issue = _rival_ledger(9)
    check_equal(cli.main(["claim"]), EXIT_OK, "exit code")
    check_equal(printed(capsys)["issue"], 7, "ledger issue")


def _capture_gh(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(args: list[str], **_kwargs: int) -> GhReply:
        calls.append(args)
        return GhReply(0, "{}", "")

    monkeypatch.setattr(github, "_run_gh", run)
    return calls


def test_a_label_with_a_slash_is_fully_percent_encoded_in_the_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _capture_gh(monkeypatch)
    github.ensure_label("o", "r", "a/b c")
    check_in("repos/o/r/labels/a%2Fb%20c", calls[0], "lookup endpoint")


def test_a_label_with_a_slash_is_fully_percent_encoded_in_the_issue_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoints: list[str] = []

    def paginated(endpoint: str) -> list[Issue]:
        endpoints.append(endpoint)
        return []

    monkeypatch.setattr(github, "gh_api_paginated", paginated)
    github.fetch_issues("o", "r", "a/b c", "open")
    check_contains(endpoints[0], "labels=a%2Fb%20c")


def test_the_script_runs_without_the_repository_on_the_import_path(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = [
        entry for entry in sys.path if not (Path(entry or ".") / "scripts" / "factory").is_dir()
    ]
    monkeypatch.setattr(sys, "path", bare)
    # An editable install adds a finder that resolves ``scripts`` without sys.path.
    plain = [finder for finder in sys.meta_path if "editable" not in repr(finder).lower()]
    monkeypatch.setattr(sys, "meta_path", plain)
    for name in [name for name in sys.modules if name == "scripts" or name.startswith("scripts.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--help"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    check_equal(excinfo.value.code, EXIT_OK, "exit code")
    check_contains(capsys.readouterr().out, "check-paths")


@pytest.mark.parametrize(
    "argv",
    [
        ["--days", "-1"],
        ["--days", "0"],
        ["--cost-usd", "-0.5"],
        ["--agent-hours", "-2"],
        ["--cost-usd", "nan"],
        ["--agent-hours", "inf"],
        ["--days", "many"],
    ],
)
def test_bad_scoreboard_numbers_are_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.build_parser().parse_args(["scoreboard", *argv])
    check_equal(excinfo.value.code, EXIT_CONFIG, "exit code")


def test_zero_is_a_valid_scoreboard_number() -> None:
    args = cli.build_parser().parse_args(
        ["scoreboard", "--days", "1", "--cost-usd", "0", "--agent-hours", "0.5"]
    )
    check_equal([args.days, args.cost_usd, args.agent_hours], [1, 0.0, 0.5], "parsed")


@pytest.mark.parametrize(
    "cost",
    [
        {"tokens": 1, "bogus": "abc"},
        {"bogus": 5},
        {"tokens": "abc"},
        {"tokens": True},
        {"tokens": -1},
        {"tokens": 10**13},
    ],
)
def test_one_bad_cost_lands_that_issue_as_unparsed_and_keeps_the_rest(
    cost: dict[str, Json],
) -> None:
    bad = issue(1, fenced(cost=cost))
    good = issue(2, fenced())
    queue = loop_queue.build_queue([bad, good], CONFIG)
    unparsed = cast("list[JsonObject]", queue["needs_format"])
    check_equal([item["issue"] for item in unparsed], [1], "needs_format")
    check_flag(bool(unparsed[0]["problems"]), "reason is listed", expected=True)
    ready = cast("list[JsonObject]", queue["ready"])
    check_equal([item["issue"] for item in ready], [2], "ready")


SHA = "a" * 40
LS_REMOTE_OUTPUT = f"{SHA}\trefs/heads/main\n"


def _fake_run(
    captured: dict[str, Json], *, stdout: str = LS_REMOTE_OUTPUT
) -> Callable[..., mtm.subprocess.CompletedProcess[str]]:
    def run(command: list[str], **kwargs: Json) -> mtm.subprocess.CompletedProcess[str]:
        captured.update(kwargs)
        return mtm.subprocess.CompletedProcess(command, 0, stdout, "")

    return run


def test_ls_remote_runs_with_a_timeout_and_the_inherited_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Json] = {}
    monkeypatch.setattr(mtm.subprocess, "run", _fake_run(captured))
    check_equal(loop_remote.remote_main_sha(tmp_path), SHA, "sha")
    check_equal(captured["timeout"], loop_remote.LS_REMOTE_TIMEOUT_SECONDS, "timeout")
    check_flag("env" in captured, "env passed", expected=False)


def test_an_ls_remote_timeout_is_an_external_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def slow(command: list[str], **_kwargs: Json) -> mtm.subprocess.CompletedProcess[str]:
        raise mtm.subprocess.TimeoutExpired(command, loop_remote.LS_REMOTE_TIMEOUT_SECONDS)

    monkeypatch.setattr(mtm.subprocess, "run", slow)
    with pytest.raises(LoopError, match="timed out") as excinfo:
        loop_remote.remote_main_sha(tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_ls_remote_without_git_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(_command: list[str], **_kwargs: Json) -> mtm.subprocess.CompletedProcess[str]:
        raise FileNotFoundError

    monkeypatch.setattr(mtm.subprocess, "run", missing)
    with pytest.raises(LoopError, match="not installed") as excinfo:
        loop_remote.remote_main_sha(tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_a_failing_ls_remote_process_is_an_external_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(command: list[str], **_kwargs: Json) -> mtm.subprocess.CompletedProcess[str]:
        return mtm.subprocess.CompletedProcess(command, 128, "", "fatal: no remote")

    monkeypatch.setattr(mtm.subprocess, "run", failing)
    with pytest.raises(LoopError, match="failed") as excinfo:
        loop_remote.remote_main_sha(tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")

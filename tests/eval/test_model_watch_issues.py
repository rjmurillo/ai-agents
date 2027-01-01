"""Tests for model_watch.py issue filing: skip on FAILED, per model, races, limit, redaction."""

from __future__ import annotations

import json
import re
import sys
from typing import TYPE_CHECKING, NamedTuple

import pytest

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    mwrep,
    mwrun,
    mwv,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_registry import JsonObject
    from model_watch_values import RunResult

NEW = catalog(**{"claude-opus-5-6": "2026-12-21"})
TWO_NEW = catalog(**{"claude-haiku-5-6": "2026-12-01", "claude-sonnet-5-6": "2026-12-21"})
TITLE = "Model release benchmarks: "
KEY = "sk-test-0123456789abcdef"


def creates(run: StubRun) -> list[list[str]]:
    return [call for call in run.calls if call[:3] == ["gh", "issue", "create"]]


def first_index(calls: list[list[str]], model: str, *, create: bool) -> int:
    for index, call in enumerate(calls):
        is_create = call[:3] == ["gh", "issue", "create"]
        if is_create == create and any(model in part for part in call):
            return index
    return -1


class RacingRun(StubRun):
    """Another run files the issue after the first list and before the create."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer an empty first list, then a list that holds the model's issue.

        Returns:
            The StubRun result, with the second `gh issue list` replaced.
        """
        seen = sum(1 for call in self.calls if call[:3] == ["gh", "issue", "list"])
        result = super().__call__(argv, timeout_s)
        if list(argv)[:3] == ["gh", "issue", "list"] and seen >= 1:
            return mwv.RunResult(0, json.dumps([{"title": f"{TITLE}claude-opus-5-6"}]), "")
        return result


class CreateFailsForSonnet(StubRun):
    """`gh issue create` fails for one model, as a later model raising would."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, except the sonnet issue create.

        Returns:
            The StubRun result, or a failed create for sonnet.
        """
        command = list(argv)
        result = super().__call__(argv, timeout_s)
        if command[:3] == ["gh", "issue", "create"] and "claude-sonnet-5-6" in " ".join(command):
            return mwv.RunResult(1, "", "HTTP 500")
        return result


BANNER = (
    "One or more corpora FAILED. Fix the cause, then re-run with "
    "`EVAL_PROVIDER=claude-cli python3 scripts/eval/model_watch.py check "
    "--model claude-opus-5-6 --live`."
)


def test_live_failed_row_files_one_issue_with_the_banner_and_exits_one(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    summary = tmp_path / "summary.md"
    run = StubRun(Canned(live_rc=2), environ={mwrep.SUMMARY_ENV: str(summary)})
    argv = ("--live", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, *argv, run=run), 1)
    expect_equal(len(creates(run)), 1)
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    expect(body.startswith(BANNER), f"the banner opens the issue body: {body[:120]!r}")
    expect_equal(rows_of(tmp_path)[0]["status"], "FAILED")
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "filed")
    expect("claude-opus-5-6" in read_markdown(tmp_path), "the model stays in report.md")
    expect("FAILED" in summary.read_text(encoding="utf-8"), "the job summary carries the row")


def test_issue_body_has_no_banner_when_no_row_failed(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", "--file-issues", run=run), 0)
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    expect("FAILED" not in body, "a clean run carries no failure banner")


def test_issue_body_asks_for_the_difficulty_audit_of_the_new_model(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=StubRun()), 0)
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    command = "scripts/eval/difficulty_audit.py run --model claude-opus-5-6 "
    expect(command in body, "the watch issue carries the audit command")


@pytest.mark.parametrize("stage", ["dry", "fetch", "baseline"])
def test_non_live_failure_files_no_issue(tmp_path: Path, stage: str) -> None:
    corpora = (
        [corpus_entry(prepare_fetch=["refs/pull/12/head"])]
        if stage == "fetch"
        else [corpus_entry()]
    )
    if stage != "baseline":
        write_baseline(tmp_path)
    canned = Canned(dry_rc=2) if stage == "dry" else Canned(fetch_rc=1)
    run = StubRun(canned)
    expect_equal(
        run_main(tmp_path, registry_dict(corpora), NEW, "--live", "--file-issues", run=run), 1
    )
    expect_equal(creates(run), [])
    expect_equal(rows_of(tmp_path)[0]["status"], "FAILED")
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")


def test_issue_is_filed_before_the_next_model_runs(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), TWO_NEW, "--file-issues", run=run), 0)
    filed = first_index(run.calls, "claude-haiku-5-6", create=True)
    next_model = first_index(run.calls, "claude-sonnet-5-6", create=False)
    expect(0 < filed < next_model, f"haiku issue at {filed}, sonnet first call at {next_model}")
    expect_equal(len(creates(run)), 2)


def test_a_later_model_raising_still_writes_both_reports(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = CreateFailsForSonnet()
    expect_equal(run_main(tmp_path, registry_dict(), TWO_NEW, "--file-issues", run=run), 3)
    models = [m["model"] for m in read_report(tmp_path)["new_models"]]
    expect_equal(models, ["claude-haiku-5-6", "claude-sonnet-5-6"])
    markdown = read_markdown(tmp_path)
    expect("claude-haiku-5-6" in markdown and "claude-sonnet-5-6" in markdown, "both in report.md")
    expect_equal(len(creates(run)), 2)


def test_issue_list_is_read_again_and_a_raced_issue_wins(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RacingRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 0)
    expect_equal(creates(run), [])
    lists = [call for call in run.calls if call[:3] == ["gh", "issue", "list"]]
    expect_equal(len(lists), 2)
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "existing")


@pytest.mark.parametrize(("count", "code"), [(1000, 3), (999, 0)])
def test_issue_list_at_the_limit_is_unsafe(tmp_path: Path, count: int, code: int) -> None:
    write_baseline(tmp_path)
    titles = json.dumps([{"title": f"unrelated {i}"} for i in range(count)])
    run = StubRun(Canned(gh_list=titles))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), code)


@pytest.mark.parametrize(
    "canned",
    [
        Canned(dry_rc=2, dry_err=f"auth failed for {KEY}"),
        Canned(dry_out=f"planning with {KEY}"),
    ],
)
def test_a_secret_in_child_output_never_reaches_a_report_file(
    tmp_path: Path, canned: Canned
) -> None:
    write_baseline(tmp_path)
    summary = tmp_path / "summary.md"
    environ = {"ANTHROPIC_API_KEY": KEY, mwrep.SUMMARY_ENV: str(summary)}
    run = StubRun(canned, environ=environ)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 1)
    files = [*sorted((tmp_path / "out").rglob("*")), summary]
    for path in (f for f in files if f.is_file()):
        expect(KEY not in path.read_text(encoding="utf-8"), f"secret leaked into {path.name}")
    expect("***" in read_markdown(tmp_path), "the redaction marker shows where it was")


def test_secret_values_pick_credential_named_long_values() -> None:
    environ = {"ANTHROPIC_API_KEY": "abcdefgh", "GH_TOKEN": "short", "PATH": "/usr/bin/xxxxxxxx"}
    environ |= {"my_password": "12345678", "Client_Secret": "s3cr3t-value"}
    expect_equal(mwrun.secret_values(environ), ("abcdefgh", "12345678", "s3cr3t-value"))


@pytest.mark.parametrize(
    ("url", "said"),
    [
        ("http://hub.internal.example:8317", "no answer from hub.internal.example:8317 yet"),
        ("http://hub.internal.example:8317", "cannot resolve hub.internal.example yet"),
        (" http://Hub.Internal.example:8317\n", "no answer from HUB.internal.Example:8317 yet"),
        ("http://[hub", "cannot parse http://[hub yet"),
        ("http://hub:8317/a-long-secret-path-key", "GET /a-long-secret-path-key at hub yet"),
    ],
)
def test_a_failure_reason_never_names_the_model_gateway(url: str, said: str) -> None:
    environ = {"ANTHROPIC_BASE_URL": url}
    run = mwrun.redacting(lambda *_: mwv.RunResult(1, said, said), environ)
    result = run([], 1)
    expect("hub" not in result.stderr.lower() and "secret-path" not in result.stderr, result.stderr)
    expect(re.search(r"\[(gateway|redacted)\].* yet$", result.stderr), result.stderr)
    expect_equal(result.stdout, said)


@pytest.mark.parametrize("url", ["", "http://[broken", "http://hub:8317"])
def test_text_without_the_gateway_address_stays_as_it_is(url: str) -> None:
    said = "github.com and hub-logs say: hubris"
    expect_equal(mwrun.hide_gateway(said, {"ANTHROPIC_BASE_URL": url}), said)


def test_catalog_name_and_hostile_release_dates_are_never_rendered(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    models = {
        "claude-opus-5-6": {"name": "@octocat injected", "release_date": "@octocat x"},
        "claude-sonnet-5-6": {"name": "@octocat again", "release_date": "2026-12-21\n# x"},
    }
    summary = tmp_path / "summary.md"
    run = StubRun(environ={mwrep.SUMMARY_ENV: str(summary)})
    cat = {"anthropic": {"models": models}}
    expect_equal(run_main(tmp_path, registry_dict(), cat, "--file-issues", run=run), 0)
    out = tmp_path / "out"
    texts = [p.read_text(encoding="utf-8") for p in out.glob("issue-*.md")]
    expect_equal(len(texts), 2)
    for text in [*texts, read_markdown(tmp_path), summary.read_text(encoding="utf-8")]:
        expect("@octocat" not in text and "# x" not in text, "catalog free text rendered")
        expect("released unknown" in text, "bad dates read as unknown")
    expect(sys.executable not in read_markdown(tmp_path), "no argv in the report")


class Leak(NamedTuple):
    """A stub answer that carries the secret, the registry and argv that reach it, and the exit."""

    canned: Canned
    registry: JsonObject
    argv: tuple[str, ...]
    code: int


LEAKS = [
    Leak(
        Canned(fetch_rc=128, fetch_err=f"denied for {KEY}"),
        registry_dict([corpus_entry(prepare_fetch=["refs/pull/12/head"])]),
        ("--file-issues",),
        1,
    ),
    Leak(Canned(gh_rc=1, gh_err=f"HTTP 401 {KEY}"), registry_dict(), ("--file-issues",), 3),
    Leak(Canned(live_rc=2, live_err=f"key {KEY} rejected"), registry_dict(), ("--live",), 1),
]


@pytest.mark.parametrize("leak", LEAKS, ids=["git-fetch", "gh", "live-run"])
def test_a_secret_in_each_child_stream_never_reaches_a_report_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], leak: Leak
) -> None:
    write_baseline(tmp_path)
    summary = tmp_path / "summary.md"
    environ = {"ANTHROPIC_API_KEY": KEY, mwrep.SUMMARY_ENV: str(summary)}
    run = StubRun(leak.canned, environ)
    expect_equal(run_main(tmp_path, leak.registry, NEW, *leak.argv, run=run), leak.code)
    shown = capsys.readouterr()
    expect(KEY not in shown.out + shown.err, "secret reached the terminal")
    for path in (f for f in [*sorted((tmp_path / "out").rglob("*")), summary] if f.is_file()):
        expect(KEY not in path.read_text(encoding="utf-8"), f"secret leaked into {path.name}")


def test_a_failed_dry_run_files_no_issue_and_exits_one(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(dry_rc=2))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 1)
    expect_equal(creates(run), [])
    expect_equal(rows_of(tmp_path)[0]["status"], "FAILED")


def test_a_non_string_issue_title_is_ignored_not_a_crash(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    titles = [{"title": 5}, {"title": None}, {"title": f"{TITLE}claude-opus-5-6"}]
    run = StubRun(Canned(gh_list=json.dumps(titles)))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 0)
    expect_equal(read_report(tmp_path)["new_models"], [])


@pytest.mark.parametrize("out", ["[" * 100_000, '[{"title": ' + "9" * 5_000 + "}]"])
def test_hostile_gh_json_exits_three(tmp_path: Path, out: str) -> None:
    run = StubRun(Canned(gh_list=out))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 3)

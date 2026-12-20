"""One hub error cluster per finding key, and a filer that refuses a plan with a repeated key."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import __main__ as judge_main
from scripts.friction_judge import cycle, hub
from scripts.friction_judge.filing_gate import FilingGateError
from scripts.friction_judge.findings import Finding, read_findings, write_findings
from tests.friction_judge.builders import expect_conforms
from tests.friction_judge.conftest import make_finding
from tests.friction_judge.fake_github import CONFIG, FakeGitHub
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import HubRow

START, END = "2026-12-11 00:00:00", "2026-12-18 00:00:00"
TOTALS = {"codex": 100}
REPEATED_KEY = "actions:red:known"


class _Rows:
    def __init__(self, rows: list[HubRow]) -> None:
        self.rows = rows
        self.sql: list[str] = []

    def __call__(self, sql: str) -> list[HubRow]:
        self.sql.append(sql)
        return self.rows


def _row(statuses: list[int | str], msg_class: str = "bad gateway") -> HubRow:
    return {
        "client_status": 502,
        "statuses": statuses,
        "provider": "codex",
        "msg_class": msg_class,
        "sample": "",
        "n": 12,
        "sessions": 2,
        "never_sent": 0,
        "first": START,
        "last": END,
        "ids": ["a"],
        "models": [],
    }


def _findings(rows: list[HubRow]) -> list[Finding]:
    return hub.error_findings(hub.error_rows(_Rows(rows), START, END, 5), TOTALS)


def test_the_error_query_groups_by_the_key_fields_and_lists_the_statuses() -> None:
    query = _Rows([])
    hub.error_rows(query, START, END, 5)
    sql = query.sql[0]
    expect("GROUP BY client_status, provider, msg_class" in sql, "the group by left the key")
    expect("GROUP BY client_status, status" not in sql, "the group by still has the status")
    expect("groupUniqArray(status) AS statuses" in sql, "the statuses are not collected")


def test_two_upstream_statuses_make_one_finding_that_lists_both() -> None:
    [finding] = _findings([_row([503, 502])])
    expect_equal(finding.key, "hub:error:502:codex:bad-gateway")
    expect("(upstream status 502, 503)" in finding.root_cause, finding.root_cause)
    expect_conforms(finding)


def test_one_upstream_status_reads_as_before() -> None:
    [finding] = _findings([_row([502])])
    expect("(upstream status 502)" in finding.root_cause, finding.root_cause)


def test_an_error_without_a_message_keeps_its_status_in_the_key() -> None:
    [finding] = _findings([_row([500], msg_class="")])
    expect_equal(finding.key, "hub:error:502:codex:status-500")


def test_the_filer_refuses_a_plan_with_a_repeated_key_before_any_create(run_dir: Path) -> None:
    found, meta = read_findings(run_dir / "findings.json")
    write_findings(run_dir / "findings.json", [*found, make_finding(REPEATED_KEY, ["twin"])], meta)
    gh = FakeGitHub()
    with pytest.raises(FilingGateError) as caught:
        cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    expect_equal(gh.created, [])
    expect_equal(list(caught.value.problems), [REPEATED_KEY])
    expect("2 times" in caught.value.problems[REPEATED_KEY][0], str(caught.value.problems))


def test_the_filer_refuses_a_repeated_key_in_a_dry_run_too(run_dir: Path) -> None:
    found, meta = read_findings(run_dir / "findings.json")
    write_findings(run_dir / "findings.json", [*found, make_finding(REPEATED_KEY, ["twin"])], meta)
    with pytest.raises(FilingGateError):
        cycle.file_findings(
            CONFIG, FakeGitHub(), run_dir, dry_run=True, duplicates={}, file_anyway=set()
        )


def test_the_cli_exits_1_for_a_repeated_key(
    run_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    found, meta = read_findings(run_dir / "findings.json")
    write_findings(run_dir / "findings.json", [*found, make_finding(REPEATED_KEY, ["twin"])], meta)
    gh = FakeGitHub()
    monkeypatch.setattr(judge_main, "GitHub", lambda *_args, **_kwargs: gh)
    expect_equal(judge_main.main(["file", "--run-dir", str(run_dir)]), 1)
    error = json.loads(capsys.readouterr().err)
    expect(REPEATED_KEY in error["findings"], str(error))
    expect_equal(gh.created, [])


def test_distinct_keys_are_still_filed(run_dir: Path) -> None:
    gh = FakeGitHub()
    cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    expect_equal(len(gh.created), 3)

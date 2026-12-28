"""Tests for the Cradle commands, with the run and the grading replaced."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import __main__ as cli
from scripts.cradle.grade import Grade
from scripts.cradle.record import dump, load
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import find_scenario
from tests.cradle.cradle_helpers import make_record
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.cradle.record import Record

KNOWN = "issue-7820-non-utf8-skill"


def fake_run(monkeypatch: pytest.MonkeyPatch, record: Record) -> None:
    monkeypatch.setattr(cli, "run_scenario", lambda *_: record)


@pytest.mark.parametrize(("status", "code"), [("completed", 0), ("timed_out", 1)])
def test_run_writes_the_record_and_reports_the_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str, code: int
) -> None:
    fake_run(monkeypatch, make_record(status=status, status_detail=status))
    out = tmp_path / "deep" / "one.json"
    expect_equal(cli.main(["run", KNOWN, "--out", str(out)]), code)
    expect_equal(load(out)["status"], status)


def test_a_paid_run_with_an_invalid_record_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_run(monkeypatch, make_record(status="odd"))
    out = tmp_path / "deep" / "one.json"
    expect_equal(cli.main(["run", KNOWN, "--out", str(out)]), 1)
    kept = out.with_suffix(".invalid.json")
    expect_equal((out.exists(), json.loads(kept.read_text("utf-8"))["status"]), (False, "odd"))
    expect(str(kept) in capsys.readouterr().err, "the message does not name the file")


def test_a_host_that_cannot_run_exits_with_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: str) -> Record:
        message = "no gateway"
        raise CradleError(message)

    monkeypatch.setattr(cli, "run_scenario", fail)
    expect_equal((cli.main(["run", KNOWN]), capsys.readouterr().err), (2, "no gateway\n"))


def test_an_unknown_scenario_exits_with_2(capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(cli.main(["run", "no-such-scenario"]), 2)
    expect("no-such-scenario" in capsys.readouterr().err, "the message does not name it")


@pytest.mark.parametrize(
    ("accepted", "word"),
    [(True, "accepted"), (False, "rejected"), (None, "not graded")],
)
def test_grade_prints_a_verdict_and_fails_unless_accepted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    accepted: bool | None,
    word: str,
) -> None:
    monkeypatch.setattr(cli, "grade_record", lambda *_: Grade(accepted, "why", {}))
    path = tmp_path / "one.json"
    dump(make_record(scenario_id=KNOWN), path)
    expect_equal(cli.main(["grade", str(path)]), int(not accepted))
    expect_equal(capsys.readouterr().out, f"{word}: {path}: why\n")


@pytest.mark.parametrize(("extra", "code"), [((), 0), (("t::gone",), 1)])
def test_check_scenario_fails_on_a_test_that_the_fix_does_not_turn_green(
    monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...], code: int
) -> None:
    scenario = find_scenario(KNOWN)
    listed = scenario._replace(tests=scenario.tests + extra)
    monkeypatch.setattr(cli, "find_scenario", lambda _: listed)
    monkeypatch.setattr(cli, "scenario_tests", lambda *_: list(scenario.tests))
    expect_equal(cli.main(["check-scenario", KNOWN]), code)

"""Tests for the Cradle commands, with the run and the grading replaced."""

from __future__ import annotations

import errno
import json
import signal
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.cradle import __main__ as cli
from scripts.cradle.grade import Grade
from scripts.cradle.record import STORE, dump, load
from scripts.cradle.run import MAX_BUDGET_USD, MAX_REQUESTS, TIMEOUT_SECONDS
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import find_scenario
from tests.cradle.cradle_helpers import make_record
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from threading import Event

    from scripts.cradle.record import Record
    from scripts.cradle.run import Subject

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
    monkeypatch.setattr(cli, "SCRATCH", tmp_path / "spare")
    out = tmp_path / "deep" / "one.json"
    expect_equal(cli.main(["run", KNOWN, "--out", str(out)]), 1)
    kept = out.with_suffix(".invalid.json")
    expect_equal((out.exists(), json.loads(kept.read_text("utf-8"))["status"]), (False, "odd"))
    err = capsys.readouterr().err
    expect(str(kept) in err, "the message does not name the file")
    expect(f"{out}: " in err, "the problem does not name the path that the caller gave")


def test_a_paid_run_is_kept_when_the_out_file_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_run(monkeypatch, make_record())
    monkeypatch.setattr(cli, "SCRATCH", tmp_path / "spare")
    (tmp_path / "file").write_text("", encoding="utf-8")
    expect_equal(cli.main(["run", KNOWN, "--out", str(tmp_path / "file" / "one.json")]), 0)
    kept = tmp_path / "spare" / "one-baseline-1.json"
    expect_equal(load(kept)["run_id"], "one-baseline-1")
    expect(str(kept) in capsys.readouterr().out, "the message does not name the file")


def test_a_paid_run_that_no_folder_takes_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_run(monkeypatch, make_record())
    shut = tmp_path / "file"
    shut.write_text("", encoding="utf-8")
    monkeypatch.setattr(cli, "SCRATCH", shut)
    last = tmp_path / "last"
    last.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(last))
    expect_equal(cli.main(["run", KNOWN]), 0)
    (folder,) = last.iterdir()
    expect_equal(load(folder / "record.json")["status"], "completed")
    expect_equal(folder.stat().st_mode & 0o777, 0o700)
    monkeypatch.setattr(tempfile, "tempdir", str(shut))
    expect_equal(cli.main(["run", KNOWN]), 2)
    expect("no place takes the record" in capsys.readouterr().err, "the loss is silent")


def test_ctrl_c_during_a_run_still_writes_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = []

    def pressed(*args: Event) -> Record:
        signal.raise_signal(signal.SIGINT)
        seen.append(args[4].is_set())
        return make_record()

    monkeypatch.setattr(cli, "run_scenario", pressed)
    old = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        cli.main(["run", KNOWN, "--out", str(tmp_path / "one.json")])
    finally:
        signal.signal(signal.SIGINT, old)
    expect_equal((seen, load(tmp_path / "one.json")), ([True], make_record()))


@pytest.mark.parametrize("status", ["completed", "odd"])
def test_a_record_that_came_first_is_never_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    out = tmp_path / "one.json"
    taken = out if status == "completed" else out.with_suffix(".invalid.json")

    def run_beside_another(*_: str) -> Record:
        taken.write_text("paid", encoding="utf-8")
        return make_record(status=status)

    monkeypatch.setattr(cli, "run_scenario", run_beside_another)
    monkeypatch.setattr(cli, "SCRATCH", tmp_path / "spare")
    cli.main(["run", KNOWN, "--out", str(out)])
    names = sorted(path.name for path in tmp_path.rglob("*.json"))
    expect_equal(taken.read_text(encoding="utf-8"), "paid")
    expect_equal(names, sorted([taken.name, taken.name.replace("one", "one-baseline-1")]))


def test_the_path_of_a_record_never_shows_a_part_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "one.json"
    seen = []

    def watched(record: Record, path: Path) -> None:
        dump(record, path)
        seen.append(out.exists())

    fake_run(monkeypatch, make_record())
    monkeypatch.setattr(cli, "dump", watched)
    expect_equal(cli.main(["run", KNOWN, "--out", str(out)]), 0)
    expect_equal((seen, load(out)["status"]), ([False], "completed"))
    expect_equal([path.name for path in tmp_path.iterdir()], ["one.json"])


def test_a_write_that_stops_halfway_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full_disk(_: Record, path: Path) -> None:
        path.write_text("part", encoding="utf-8")
        message = "no space"
        raise OSError(message)

    fake_run(monkeypatch, make_record())
    monkeypatch.setattr(cli, "dump", full_disk)
    monkeypatch.setattr(cli, "SCRATCH", tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "none"))
    expect_equal(cli.main(["run", KNOWN]), 2)
    expect_equal(list(tmp_path.iterdir()), [])


@pytest.mark.parametrize(
    ("status", "name"), [("completed", "record.json"), ("odd", "record.invalid.json")]
)
def test_a_paid_run_is_kept_where_no_file_system_has_hard_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str, name: str
) -> None:
    def refused(*_: Path) -> None:
        raise PermissionError(errno.EPERM, "Operation not permitted")

    fake_run(monkeypatch, make_record(status=status))
    monkeypatch.setattr(Path, "hardlink_to", refused)
    monkeypatch.setattr(cli, "SCRATCH", tmp_path / "spare")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    cli.main(["run", KNOWN, "--out", str(tmp_path / "one.json")])
    (kept,) = [path for path in tmp_path.rglob("*") if path.is_file()]
    expect(kept.match(name), f"the record is in {kept}")
    expect_equal(json.loads(kept.read_text(encoding="utf-8"))["status"], status)


def never_run(*_: str) -> Record:
    message = "the run started"
    raise AssertionError(message)


@pytest.mark.parametrize("name", ["", "one.json"])
def test_an_out_path_that_exists_is_refused_before_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr(cli, "run_scenario", never_run)
    (tmp_path / "one.json").write_text("paid", encoding="utf-8")
    expect_equal(cli.main(["run", KNOWN, "--out", str(tmp_path / name)]), 2)
    expect_equal((tmp_path / "one.json").read_text(encoding="utf-8"), "paid")


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a right on Windows")
def test_an_out_path_that_is_a_dead_link_is_refused_before_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "run_scenario", never_run)
    out = tmp_path / "one.json"
    out.symlink_to(tmp_path / "gone.json")
    expect_equal(cli.main(["run", KNOWN, "--out", str(out)]), 2)


@pytest.mark.parametrize(
    "words",
    [
        ("--arm", "a b"),
        ("--arm", "../up"),
        ("--arm", ""),
        ("--arm", "a" * 65),
        ("--attempt", "0"),
        ("--attempt", "-1"),
        ("--budget", "0"),
        ("--budget", "nan"),
        ("--budget", "inf"),
        ("--budget", "much"),
        ("--timeout", "0"),
        ("--max-requests", "0"),
        ("--max-requests", "1.5"),
    ],
)
def test_a_wrong_argument_is_refused_before_the_run(
    monkeypatch: pytest.MonkeyPatch, words: tuple[str, str]
) -> None:
    monkeypatch.setattr(cli, "run_scenario", never_run)
    with pytest.raises(SystemExit) as stop:
        cli.main(["run", KNOWN, *words])
    expect_equal(stop.value.code, 2)


def test_the_limits_of_a_run_reach_the_runner(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = []

    def note(*args: Subject) -> Record:
        seen.append(args[1])
        return make_record()

    monkeypatch.setattr(cli, "run_scenario", note)
    limits = ("--budget", "40", "--timeout", "7200", "--max-requests", "900")
    for number, words in enumerate(((), limits)):
        cli.main(["run", KNOWN, *words, "--out", str(tmp_path / f"{number}.json")])
    found = [(one.max_budget_usd, one.timeout, one.max_requests) for one in seen]
    expect_equal(found, [(MAX_BUDGET_USD, TIMEOUT_SECONDS, MAX_REQUESTS), (40.0, 7200.0, 900)])


def test_a_relative_venv_becomes_absolute(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen = []

    def note(*args: Path) -> Record:
        seen.append(args[2])
        return make_record()

    monkeypatch.setattr(cli, "run_scenario", note)
    monkeypatch.chdir(tmp_path)
    cli.main(["run", KNOWN, "--venv", "env", "--out", "one.json"])
    expect_equal(seen, [tmp_path / "env"])


def test_a_host_that_cannot_run_exits_with_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: str) -> Record:
        message = "no gateway"
        raise CradleError(message)

    monkeypatch.setattr(cli, "run_scenario", fail)
    expect_equal((cli.main(["run", KNOWN]), capsys.readouterr().err), (2, "no gateway\n"))


def test_a_host_that_fails_exits_with_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*_: str) -> Record:
        message = "AF_UNIX path too long"
        raise OSError(message)

    monkeypatch.setattr(cli, "run_scenario", fail)
    want = "the host cannot do this: AF_UNIX path too long\n"
    expect_equal((cli.main(["run", KNOWN]), capsys.readouterr().err), (2, want))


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


def test_grade_names_each_issue_of_a_queue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    grade = Grade(accepted=False, reason="why", outcomes={}, issues={7: True, 8: False})
    monkeypatch.setattr(cli, "grade_record", lambda *_: grade)
    record = STORE / "fixtures" / f"{KNOWN}.json"
    expect_equal(cli.main(["grade", str(record)]), 1)
    expect_equal(capsys.readouterr().out.splitlines()[1:], ["  #7: accepted", "  #8: rejected"])


def test_grade_exits_with_2_when_the_record_does_not_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(cli.main(["grade", str(tmp_path / "none.json")]), 2)
    expect("none.json" in capsys.readouterr().err, "the file is not named")


@pytest.mark.parametrize(("extra", "code"), [((), 0), (("t::gone",), 1)])
def test_check_scenario_fails_on_a_test_that_the_fix_does_not_turn_green(
    monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...], code: int
) -> None:
    scenario = find_scenario(KNOWN)
    part = scenario.parts[0]
    listed = scenario._replace(parts=(part._replace(tests=part.tests + extra),))
    monkeypatch.setattr(cli, "find_scenario", lambda _, draft: listed if draft else None)
    monkeypatch.setattr(
        cli, "scenario_tests", lambda *_: {name: f"{name} failed" for name in scenario.tests}
    )
    expect_equal(cli.main(["check-scenario", KNOWN]), code)

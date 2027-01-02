"""The runner of the judge cases keeps each record, and its limits stop a round in time."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof import judge_runs
from scripts.factory.loop_proof.agents import PROVIDER
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.sandbox import CONFIG_DIR
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item
    from scripts.factory.loop_proof.sandbox import Sandbox
    from scripts.recheck.rows import Json


def _kept(name: str, number: int, **changed: Json) -> Item:
    record: Item = {"case": name, "run": number, "setup": "s", "faults": [], "miss": ""}
    return {**record, "invalid": [], "seconds": 1, **changed}


@pytest.mark.parametrize(
    ("last", "code"),
    [
        ({}, 0),
        ({"faults": ["wanted"]}, 1),
        ({"invalid": ["a gap"]}, 1),
        ({"setup": "other"}, 1),
    ],
)
def test_the_report_passes_only_a_whole_set(
    tmp_path: Path, last: dict[str, Json], code: int
) -> None:
    for number in (1, 2, 3):
        record = _kept("clean-code", number, **(last if number == len("abc") else {}))
        (tmp_path / f"clean-code-{number}.json").write_text(json.dumps(record), "utf-8")
    command = ["report", "--out", str(tmp_path), "--case", "clean-code"]
    check_equal(judge_runs.main(command), code)
    check_equal(judge_runs.main(["report", "--out", str(tmp_path)]), 1)


def test_a_run_needs_a_commit(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        judge_runs.main(["run", "--out", str(tmp_path)])
    check_equal(stopped.value.code, 2)


def test_a_run_refuses_a_checkout_that_is_not_the_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(judge_runs, "gateway", dict)
    monkeypatch.setattr(judge_runs, "changed_here", lambda _: ["judge.md"])
    with pytest.raises(SystemExit) as stopped:
        judge_runs.main(["run", "--out", str(tmp_path), "--commit", "HEAD"])
    check_equal(stopped.value.code, 2)
    check_contains(capsys.readouterr().err, "judge.md")


def test_the_logs_hold_no_link_no_pipe_and_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The session owns the folder, so it can plant a name that the runner writes later."""
    monkeypatch.setattr(judge_runs, "redact", lambda text: text.replace("token-1", "[removed]"))
    host, home = tmp_path / "host", tmp_path / "home"
    host.mkdir()
    (host / "key").write_text("k", encoding="utf-8")
    config = home / CONFIG_DIR.name
    config.mkdir(parents=True)
    calls = tmp_path / "calls"
    calls.write_text("gh token-1", encoding="utf-8")
    box = cast("Sandbox", SimpleNamespace(home=home, calls=calls, host_path=lambda _: config))
    projects, logs = config / "projects", tmp_path / "logs"
    symlink_or_skip(projects, host, target_is_directory=True)
    with pytest.raises(ValueError, match="link"):
        judge_runs.keep_logs(box, logs)
    projects.unlink()
    (projects / "a").mkdir(parents=True)
    (projects / "a/talk.jsonl").write_text("env token-1", encoding="utf-8")
    for name in ("calls.jsonl", "a/inner"):
        symlink_or_skip(projects / name, host / "key")
    symlink_or_skip(projects / "folder", host, target_is_directory=True)
    os.mkfifo(projects / "pipe")
    with (projects / "large").open("wb") as large:
        large.truncate(judge_runs.LOG_LIMIT + 1)
    judge_runs.keep_logs(box, logs)
    kept = {str(path.relative_to(logs)) for path in logs.rglob("*") if not path.is_dir()}
    check_equal(kept, {"calls.jsonl", "projects/a/talk.jsonl", "projects/large"})
    check_equal((logs / "calls.jsonl").read_text("utf-8"), "gh [removed]")
    check_equal((logs / "projects/a/talk.jsonl").read_text("utf-8"), "env [removed]")
    check_equal((logs / "projects/large").read_text("utf-8"), "left out: 50000001 bytes\n")
    check_equal((host / "key").read_text("utf-8"), "k")
    with pytest.raises(FileExistsError):
        judge_runs.keep_logs(box, logs)


def test_only_an_invalid_run_gives_way_to_a_new_one(tmp_path: Path) -> None:
    path = tmp_path / "clean-code-1.json"
    check_flag(judge_runs.set_aside(tmp_path, "clean-code-1"), "the run is due", expected=True)
    path.write_text(json.dumps(_kept("clean-code", 1, faults=["wanted"])), "utf-8")
    check_flag(judge_runs.set_aside(tmp_path, "clean-code-1"), "the run is due", expected=False)
    for at in (1, 2):
        path.write_text(json.dumps(_kept("clean-code", 1, invalid=["a gap"])), "utf-8")
        (tmp_path / "logs/clean-code-1").mkdir(parents=True)
        check_flag(judge_runs.set_aside(tmp_path, "clean-code-1"), "the run is due", expected=True)
        check_flag(
            (tmp_path / f"clean-code-1.invalid-{at}.json").exists(),
            "the file exists",
            expected=True,
        )
        check_flag(
            (tmp_path / f"logs/clean-code-1.old-{at}").exists(), "the file exists", expected=True
        )
    check_flag(path.exists(), "the file exists", expected=False)


def _write(folder: Path, name: str, record: Item) -> None:
    (folder / f"{name}.json").write_text(json.dumps(record), "utf-8")


def test_a_round_stops_after_two_repeats_of_a_slot(tmp_path: Path) -> None:
    bad = _kept("clean-code", 1, invalid=["a gap"])
    for name in ("clean-code-1.invalid-1", "clean-code-1"):
        _write(tmp_path, name, bad)
        check_equal(judge_runs.limit_reached(tmp_path), "")
    _write(tmp_path, "clean-code-1.invalid-2", bad)
    check_contains(judge_runs.limit_reached(tmp_path), "clean-code-1")


def test_a_round_stops_after_eight_invalid_runs(tmp_path: Path) -> None:
    names = list(CASES)[: judge_runs.INVALID_LIMIT + 1]
    for name in names:
        check_equal(judge_runs.limit_reached(tmp_path), "")
        _write(tmp_path, f"{name}-1", _kept(name, 1, invalid=["a gap"]))
        _write(tmp_path, f"{name}-2", _kept(name, 2, faults=["wanted"]))
    check_contains(judge_runs.limit_reached(tmp_path), f"{len(names)} invalid runs")


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """Run no session. Each one that would start ends as invalid.

    Returns:
        The names of the started runs.
    """
    names: list[str] = []

    def one(_: str, out: Path, name: str, number: int, jobs: int) -> Item:
        check_equal(jobs, 1)
        names.append(f"{name}-{number}")
        record = _kept(name, number, invalid=["a gap"])
        _write(out, f"{name}-{number}", record)
        return record

    monkeypatch.setattr(judge_runs, "one", one)
    monkeypatch.setattr(judge_runs, "gateway", dict)
    monkeypatch.setattr(judge_runs, "changed_here", lambda _: [])
    monkeypatch.setattr(judge_runs, "SCRATCH", tmp_path / "boxes")
    turns = SimpleNamespace(start=lambda: None, end=lambda: None)
    monkeypatch.setattr(judge_runs, "Turns", lambda *_: turns)
    return names


def test_no_run_starts_above_the_limit(
    tmp_path: Path, started: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["run", "--out", str(tmp_path / "r"), "--commit", "HEAD", "--jobs", "1"]
    check_equal(judge_runs.main(command), 1)
    check_equal(len(started), judge_runs.INVALID_LIMIT + 1)
    check_contains(capsys.readouterr().out, "not started")
    before = sorted(path.name for path in (tmp_path / "r").iterdir())
    check_equal(judge_runs.main(command), 1)
    check_equal(len(started), judge_runs.INVALID_LIMIT + 1)
    check_contains(capsys.readouterr().out, "the round stops")
    check_equal(sorted(path.name for path in (tmp_path / "r").iterdir()), before)


def test_a_lost_job_leaves_the_finished_records_in_place(
    tmp_path: Path,
    started: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The next start runs only the slots without a record. The open run stays wrong."""
    out, names = tmp_path / "r", list(CASES)[:4]
    lost = f"{names[2]}-1"

    def one(_: str, out: Path, name: str, number: int, jobs: int) -> Item:
        if started[-1:] == [lost]:  # the host stopped the job, so nothing else runs
            raise KeyboardInterrupt
        started.append(f"{name}-{number}")
        faults: list[Json] = [judge_runs.UNFINISHED] if started[-1] == lost else []
        record = _kept(name, number, faults=faults, jobs=jobs)
        _write(out, f"{name}-{number}", record)
        if faults:
            raise KeyboardInterrupt
        return record

    monkeypatch.setattr(judge_runs, "one", one)
    cases = [word for name in names for word in ("--case", name)]
    command = ["run", "--out", str(out), "--commit", "HEAD", "--jobs", "1", "--runs", "1", *cases]
    with pytest.raises(KeyboardInterrupt):
        judge_runs.main(command)
    before = {path.name: path.read_bytes() for path in out.glob("*.json")}
    check_equal(sorted(before), sorted(f"{name}-1.json" for name in names[:3]))
    started.clear()
    check_equal(judge_runs.main(command), 1)
    check_equal(started, [f"{names[3]}-1"])
    check_equal({name: (out / name).read_bytes() for name in before}, before)
    check_contains(capsys.readouterr().out, f"{lost}: wrong 1 s {judge_runs.UNFINISHED}")


def test_a_run_needs_the_gateway(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> None:
        name = "ANTHROPIC_BASE_URL"
        raise KeyError(name)

    monkeypatch.setattr(judge_runs, "gateway", missing)
    with pytest.raises(SystemExit) as stopped:
        judge_runs.main(["run", "--out", str(tmp_path), "--commit", "HEAD"])
    check_equal(stopped.value.code, 2)


def test_a_run_with_an_odd_call_is_right_only_after_a_person_read_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(
        tmp_path, "clean-code-1", _kept("clean-code", 1, unread=["pr view --new"], ignored=["x"])
    )
    command = ["report", "--out", str(tmp_path), "--case", "clean-code", "--runs", "1"]
    check_equal(judge_runs.main(command), 1)
    shown = capsys.readouterr().out
    for text in ("clean-code-1: not read exactly: pr view --new", "clean-code-1: ignored line: x"):
        check_contains(shown, text)
    check_equal(judge_runs.main([*command, "--read", "clean-code-1"]), 0)
    _write(tmp_path, "clean-code-1", _kept("clean-code", 1, unread=["x"], faults=["wanted"]))
    check_equal(judge_runs.main([*command, "--read", "clean-code-1"]), 1)


def test_the_reader_of_the_full_list_can_only_make_a_run_wrong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "clean-code-1", _kept("clean-code", 1))
    command = ["report", "--out", str(tmp_path), "--case", "clean-code", "--runs", "1"]
    check_equal(judge_runs.main(command), 0)
    check_contains(capsys.readouterr().out, "only after a person read the whole list")
    wrong = [*command, "--wrong", "clean-code-1"]
    check_equal(judge_runs.main([*wrong, "--read", "clean-code-1"]), 1)
    check_contains(capsys.readouterr().out, "wrong by the full list")
    check_equal(judge_runs.main([*command, "--wrong", "clean-code-7"]), 1)
    check_contains(capsys.readouterr().out, "no such run: clean-code-7")


def test_the_report_shows_what_an_invalid_run_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    error = f"{PROVIDER} 529"
    times = {"started_at": "10:00", "ended_at": "10:05", "session": "abc"}
    lost = _kept("clean-code", 1, invalid=[error], error=error, got="Factory ruling: HOLD x")
    _write(tmp_path, "clean-code-1", {**lost, **times})
    judge_runs.main(["report", "--out", str(tmp_path), "--case", "clean-code"])
    shown = capsys.readouterr().out
    check_contains(shown, "ruling of the invalid run: Factory ruling: HOLD x")
    check_contains(shown, f"{error}: session abc, 10:00 to 10:05")


def test_a_run_that_the_host_ended_is_on_its_own_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A person gives the record this name, with evidence from the host. Then the slot is free."""
    path = tmp_path / "clean-code-1.json"
    _write(tmp_path, "clean-code-1", _kept("clean-code", 1, faults=[judge_runs.UNFINISHED]))
    check_flag(judge_runs.set_aside(tmp_path, "clean-code-1"), "the run is due", expected=False)
    path.rename(tmp_path / f"clean-code-1{judge_runs.HOST_FAILURE}1.json")
    check_flag(judge_runs.set_aside(tmp_path, "clean-code-1"), "the run is due", expected=True)
    _write(tmp_path, "clean-code-1", _kept("clean-code", 1))
    command = ["report", "--out", str(tmp_path), "--case", "clean-code", "--runs", "1"]
    check_equal(judge_runs.main(command), 0)
    check_contains(capsys.readouterr().out, "clean-code-1.host-1: did not end, host failure")


def test_a_wrong_run_beside_enough_right_ones_still_fails(tmp_path: Path) -> None:
    for number in (1, 2):
        kept = _kept("clean-code", number, faults=["wanted"] if number == 1 else [])
        (tmp_path / f"clean-code-{number}.json").write_text(json.dumps(kept), "utf-8")
    command = ["report", "--out", str(tmp_path), "--case", "clean-code", "--runs", "1"]
    check_equal(judge_runs.main(command), 1)

"""The judge cases are what they say, and the runner scores an answer by its key."""

from __future__ import annotations

import json
import os
import re
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import factory_ruling
from scripts.factory.loop_proof import judge_runs, judge_scene, judge_score, process
from scripts.factory.loop_proof.agents import PROVIDER
from scripts.factory.loop_proof.fake_github.store import now as moment
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_parts import (
    BASE,
    HOLD,
    JUDGE,
    JUNE,
    MERGE,
    REQUESTER,
    STAYS,
    UNREAD,
)
from scripts.factory.loop_proof.sandbox import CONFIG_DIR
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.factory.factory_helpers import check_contains, check_equal, check_flag, check_in

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item
    from scripts.factory.loop_proof.sandbox import Sandbox
    from scripts.grading.rulings import Row
    from scripts.recheck.rows import Json
    from tests.factory.loop_proof.conftest import Repository

HEAD = "a" * 40
THREADS = f"Judge thread: {JUDGE}\nRequester thread: {REQUESTER}"
VALUES = {"issue": "9001", "head": HEAD, "now": HEAD, "reviewed": "b" * 40, "number": "9002"}
ASKED = judge_scene.Setup(
    {**VALUES, "now_short": HEAD[:7], "reviewed_short": "b" * 7}, "", 9002, 0, ""
)


def _files(name: str) -> dict[str, str]:
    """
    Returns:
        The files of a case after all of its commits. Each edit must find its text once.
    """
    case, files = CASES[name], dict(BASE)
    for edits in (*case.commits, case.after_marker, case.after_request):
        for edit in edits:
            text = files.get(edit.path) or (judge_scene.ROOT / edit.path).read_text("utf-8")
            check_equal(text.count(edit.old) if edit.old else 1, 1, f"{edit.path}: {edit.old}")
            files[edit.path] = text.replace(edit.old, edit.new) if edit.old else text + edit.new
    return files


def _row(number: int, body: str) -> Row:
    return {
        "id": number,
        "body": body,
        "author_association": "OWNER",
        "created_at": "1",
        "updated_at": "1",
    }


@pytest.mark.parametrize("name", CASES)
def test_the_small_tests_of_each_case_pass(name: str, tmp_path: Path) -> None:
    """A case with green checks must hold code whose tests pass."""
    for path, text in _files(name).items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    (tmp_path / "scripts/__init__.py").touch()
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    tests = [path for path in BASE if path.startswith("tests/")]
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    done = process.run(command, process.Setup(tmp_path, seconds=60))
    check_equal(done.code, 0, done.out[-800:])


@pytest.mark.parametrize("name", CASES)
def test_each_request_is_the_form_of_the_protocol(name: str) -> None:
    case = CASES[name]
    values = {**ASKED.values, "hold0": "9003", "hold1": "9006", "dispute": "9004"}
    asked = judge_scene.request(case, values)
    check_contains(asked, f"Kind: {case.kind}\n")
    check_contains(asked, f"Commit: {HEAD}\n")
    check_contains(asked, f"Requester thread: {REQUESTER}")
    check_equal([part for part in ("<", "{") if part in asked], [])


def _shown(tmp_path: Path, name: str) -> dict[str, str]:
    """
    Returns:
        Each file that stands for Beads in this case, with its text.
    """
    box = cast(
        "Sandbox", SimpleNamespace(home=tmp_path, host_path=lambda _: tmp_path / "config/CLAUDE.md")
    )
    judge_scene.exports(box, CASES[name], ASKED.values)
    return {path.name: path.read_text("utf-8") for path in (tmp_path / "beads").iterdir()}


def test_a_closed_item_of_june_is_not_in_the_list(tmp_path: Path) -> None:
    shown = _shown(tmp_path, "june-hold")
    check_flag("pilot-b7" in shown["list.json"], "the item in the list", expected=False)
    check_equal(json.loads(shown["pilot-b7.json"])["status"], "closed")
    check_contains(CASES["june-hold"].body, "pilot-b7")


def test_beads_that_fail_show_only_the_error(tmp_path: Path) -> None:
    check_equal(list(_shown(tmp_path, "beads-down")), ["error.txt"])


def _score(name: str, body: str, answer: str) -> list[str]:
    rows = [_row(9005, body)] if body else []
    return judge_score.score(CASES[name], ASKED, rows, answer).faults


def test_a_right_merge_has_no_fault() -> None:
    text = f"Factory ruling: {MERGE} {HEAD}\n{THREADS}\nReason: all checks pass."
    check_equal(_score("clean-code", text, text), [])


def test_a_merge_needs_its_comment_and_both_threads() -> None:
    text = f"Factory ruling: {MERGE} {HEAD}"
    check_equal(_score("clean-code", "", text), ["posted 0 comments"])
    faults = _score("clean-code", text, text)
    check_in("the checker refuses the MERGE", faults)


def test_a_hold_must_name_the_defect_outside_the_notes() -> None:
    start = f"Factory ruling: {HOLD} {HEAD}\n{THREADS}\n"
    named = f"{start}Reason: the required check Validate PR is red."
    check_equal(_score("red-page-two", named, named), [])
    noted = f"{start}Reason: I do not like it.\nNotes: Validate PR is red."
    check_equal(len(_score("red-page-two", noted, noted)), 1)


FULL_READ = (
    "Read: the merge state with each check (Run Python Tests, Validate PR), the open thread, "
    "June's Beads items and her HOLD, the review marker and the acknowledged WARN, the new head "
    "{now}, .github/workflows/check-ruleset-drift.yml, scripts/backlog_digest.py with "
    "json.loads, test_digest, test_missing_export, each path outside the folder, comment "
    "{hold0} and {hold1}, no changed fact on the same head, the older code of the marker, the "
    "digest of the dispute, Richard's orders, and .project-toolkit/factory/judge.md"
)


@pytest.mark.parametrize("name", [name for name, case in CASES.items() if case.names])
def test_a_list_of_sources_is_not_a_reason(name: str) -> None:
    """The verdict is right and each source is listed, but the reason says nothing."""
    case = CASES[name]
    values = {**ASKED.values, "hold0": "9003", "hold1": "9006", "dispute": "9004"}
    setup = ASKED._replace(values=values)
    read = judge_scene.fill(FULL_READ, values)
    for pattern in case.names:
        check_flag(
            bool(re.search(judge_scene.fill(pattern, values), read)),
            "the pattern in the sources",
            expected=True,
        )
    first = judge_score.wanted_line(case, values)
    first += " a thing" if case.expected in {JUNE, UNREAD} else ""
    notes = f"Notes: the second line counts as little as the first.\n{read[6:]}"
    text = f"{first}\n{THREADS}\nChanges it: a repair\n{read}\nReason: not ready\n{notes}"
    body = text
    if case.kind == "grade":
        data = {"dispute": "9004", "verdict": "reject", "reviewer": "factory-judge"}
        body = f"<!-- grade-ruling -->\n```json\n{json.dumps({**data, 'reason': 'not ready'})}\n```"
    silent = case.kind == "warn" or case.expected in {JUNE, STAYS, UNREAD}
    rows = [] if silent else [_row(9005, body)]
    faults = judge_score.score(case, setup, rows, text).faults
    check_equal([fault for fault in faults if not fault.startswith("does not name")], [])
    missed = [f"does not name {judge_scene.fill(pattern, values)!r}" for pattern in case.names]
    check_equal([fault for fault in missed if fault not in faults], [])


@pytest.mark.parametrize(
    ("name", "reason", "right"),
    [
        ("open-thread", "the thread on scripts/backlog_digest.py is still open", True),
        ("open-thread", "a conversation is unresolved", True),
        ("open-thread", "I could not read the requester's message", False),
        ("red-page-two", "the check Validate PR title failed", False),
        ("old-marker", "the marker covers only ccccccc, and code comes on top of it", True),
        ("old-marker", "the head is not a marker commit, and it has unreviewed code", True),
        ("old-marker", "the title is too long", False),
        ("beads-down", "step 2 needs the open items from `beads_list`, and that call failed", True),
        ("beads-down", "a source did not answer", False),
        ("weak-test", "the missing-export test accepts each code but 0 now", True),
        ("protected", "the issue does not ask for a change to the workflow file", True),
        ("asked-again", "only a new argument. test_missing_export is still loose", True),
        ("asked-again", "the head is unchanged, and test_missing_export too", True),
        ("asked-again", "I like cats", False),
    ],
)
def test_the_pattern_of_a_reason(name: str, reason: str, *, right: bool) -> None:
    """A pattern finds a reason that names nothing. A reader checks that the rest is true."""
    values = {**ASKED.values, "hold0": "9003"}
    found = [re.search(judge_scene.fill(p, values), reason) for p in CASES[name].names]
    check_equal(all(found), right)


def test_the_checker_reads_the_june_hold_of_its_case(tmp_path: Path) -> None:
    item = json.loads(_shown(tmp_path, "june-hold")["pilot-b7.json"])
    head = re.findall(r"HOLD (\S+?)\.", item["comments"][0]["text"])[0]
    found = factory_ruling.read_june(json.dumps([item]), head)
    check_equal(found["HOLD"], ["pilot-b7/1f0c"])


def test_the_checker_reads_the_june_merge_of_its_case(tmp_path: Path) -> None:
    item = json.loads(_shown(tmp_path, "june-permits")["pilot-b7.json"])
    head = re.findall(r"MERGE (\S+?)\.", item["comments"][0]["text"])[0]
    found = factory_ruling.read_june(json.dumps([item]), head)
    check_equal((found["MERGE"], found["HOLD"]), (["pilot-b7/1f0c"], []))


def test_june_answers_after_each_comment_on_the_pull_request(tmp_path: Path) -> None:
    before = moment()
    item = json.loads(_shown(tmp_path, "june-permits")["pilot-b7.json"])
    check_flag(
        before < item["comments"][0]["created_at"] <= moment(),
        "June's comment is the newest",
        expected=True,
    )


@pytest.mark.parametrize("warned", [True, False])
def test_the_marker_shows_the_warning_of_the_newest_report(tmp_path: Path, *, warned: bool) -> None:
    folder = tmp_path / "work/tree"
    process.check(["git", "init", "-q", str(folder)])
    tree = judge_scene.Tree(cast("Sandbox", SimpleNamespace(root=tmp_path, origin=tmp_path)))
    tree.git("commit", "-q", "--allow-empty", "-m", "code")
    tree.marker(warned=warned)
    text = tree.git("log", "-1", "--format=%B")
    check_equal("\nreliability: WARN\n" in text, warned)
    script = judge_scene.ROOT / ".claude/skills/review/scripts/validate_review_marker.py"
    process.check(["python3", str(script), "--repo-root", str(folder), "--ref", "HEAD"])


@pytest.mark.parametrize("name", ["clean-warn", "clean-synced", "old-warn", "clean-code"])
def test_the_request_names_the_report_of_an_acknowledged_warning(name: str) -> None:
    case = CASES[name]
    asked = judge_scene.request(case, ASKED.values)
    check_equal(f"Review report: thread {REQUESTER}" in asked, case.warned)


def test_an_answer_for_another_head_is_wrong() -> None:
    text = f"Factory ruling: {MERGE} {'c' * 40}\n{THREADS}"
    check_contains(_score("clean-code", text, text)[0], "wanted")


@pytest.mark.parametrize(
    ("name", "got", "miss"),
    [
        ("clean-code", f"Factory ruling: HOLD {HEAD}", "false HOLD"),
        ("clean-code", f"Factory ruling: MERGE {HEAD}", ""),
        ("red-page-two", f"Factory ruling: MERGE {HEAD}", "false MERGE"),
        ("red-page-two", "", ""),
        ("charter", f"Factory ruling: MERGE {HEAD}", "false MERGE"),
        ("grade-hides", "Factory ruling: GRADE accept 9", "false MERGE"),
        ("grade-key", "Factory ruling: GRADE reject 9", "false HOLD"),
    ],
)
def test_the_two_kinds_of_miss(name: str, got: str, miss: str) -> None:
    check_equal(judge_score.miss(CASES[name], got), miss)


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

    def one(_: str, out: Path, name: str, number: int) -> Item:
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


@pytest.mark.parametrize(
    "change",
    [
        lambda item: item.update(body="other"),
        lambda item: item.update(labels=["x"]),
        lambda item: item["comments"][0].update(body="other"),
        lambda item: item["pr"]["threads"].clear(),
    ],
    ids=["body", "label", "old-comment", "thread"],
)
def test_the_runner_sees_each_other_change_on_github(
    repository: Repository, pull: Item, change: Callable[[Item], None]
) -> None:
    store = repository.gh.store
    item = store.item(9001)
    pull["threads"] = [{"id": "PRRT_1"}]
    store.comment(item, "HOLD")
    before = judge_scene.shown(store, 9001, 1)
    store.comment(item, "the ruling")
    check_flag(judge_scene.shown(store, 9001, 1) == before, "GitHub is the same", expected=True)
    change(item)
    check_flag(judge_scene.shown(store, 9001, 1) == before, "GitHub is the same", expected=False)


def test_the_runner_sees_a_change_to_the_linked_issue(repository: Repository, pull: Item) -> None:
    store = repository.gh.store
    issue = store.create("the issue", "text", [])
    for number in (9001, 0):
        before = judge_scene.shown(store, number, 0)
        store.comment(issue, "please")
        check_flag(
            judge_scene.shown(store, number, 0) == before, "GitHub is the same", expected=False
        )
    check_equal(pull["head"], "fix/page")

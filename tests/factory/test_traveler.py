"""Tests for the traveler commands."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatcher_state as ds
from scripts.factory import traveler
from scripts.factory import traveler_events as te
from scripts.factory.dispatch_rules import public_failure
from scripts.factory.loop_core import LoopError
from tests.factory.dispatcher_state_helpers import DISPATCHER, record_example
from tests.factory.traveler_helpers import (
    CHANGE,
    HANG,
    HEAD,
    LATER,
    MERGED,
    NOW,
    PR,
    RUN,
    THREAD,
    WORKER,
    A,
    B,
    comment,
    ids,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


class GitHub:
    """A small stand-in for the issue comment endpoints."""

    def __init__(self) -> None:
        self.comments: dict[int, list[dict]] = {}
        self.calls: list[str] = []
        self.login = te.AUTHOR
        self.fail: dict[int, Exception] = {}
        self.lose_reply = False

    def __call__(self, args: list[str]) -> list | dict:
        if args[1] == "user":
            self.calls.append("user")
            return {"login": self.login}
        issue = int(args[1].split("/issues/")[1].split("/")[0])
        method = "POST" if "POST" in args else "GET"
        self.calls.append(f"{method} {issue}")
        if issue in self.fail:
            raise self.fail[issue]
        rows = self.comments.setdefault(issue, [])
        if method == "GET":
            return [rows[:1], rows[1:]]
        rows.append(comment(args[-1].removeprefix("body="), len(rows) + 1))
        if self.lose_reply:
            raise LoopError(3, "gh api failed: timeout")
        return rows[-1]


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> GitHub:
    fake = GitHub()
    monkeypatch.setattr(traveler, "gh_call", fake)
    monkeypatch.setattr(traveler, "utc_now", lambda: NOW)
    return fake


@pytest.fixture
def state_file(tmp_path: Path) -> Path:
    path = tmp_path / "state.json"
    write(path, active_workers=[WORKER])
    return path


def write(path: Path, **fields: list | dict | str) -> None:
    path.write_text(json.dumps({**record_example(), **fields}), encoding="utf-8")


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run(capsys: pytest.CaptureFixture[str], *argv: str | int | Path) -> tuple[int, dict]:
    code = traveler.main([str(item) for item in argv])
    return code, json.loads(capsys.readouterr().out)


def test_one_issue_from_launch_to_merge_across_a_config_change(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The acceptance case of #8612: a failed post in the middle loses nothing."""
    sync = ("sync", "--state-file", state_file)
    expect_equal(run(capsys, *sync)[0], 0)
    state = read(state_file)
    state["config"] = {"cycle": "8", "commit": A, "version": A, "pinned_at": NOW}
    ds.pin(state, "9", lambda: (B, B), NOW)
    write(state_file, **state)
    github.fail[7] = LoopError(3, "gh api failed: HTTP 502")
    code, out = run(capsys, *sync)
    expect_equal((code, out["failed"]), (3, [7]))
    saved = read(state_file)
    expect_equal(saved["traveler_sync"], {"since": "2026-12-28T08:00:00Z", "7": ""})
    expect_equal(saved["failures"][0]["step"], "traveler_sync")
    github.fail.clear()
    write(state_file, **{**saved, "active_workers": [], "finished": [MERGED]})
    expect_equal(run(capsys, *sync)[0], 0)
    code, shown = run(capsys, "show", "--issue", 7)
    expect_equal(code, 0)
    expect_equal(
        {row["kind"] for row in shown["events"]},
        set(te.KINDS)
        - {
            "exception_enter",
            "exception_exit",
        },
    )
    expect_equal((shown["gaps"], shown["conflicts"], shown["rejected"]), ([], [], []))


def test_a_sync_with_no_news_makes_no_call(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in range(1, 21)])
    run(capsys, "sync", "--state-file", state_file)
    before = state_file.read_bytes()
    github.calls.clear()
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal((code, out["unchanged"], out["posted"], github.calls), (0, 20, {}, []))
    expect_equal(state_file.read_bytes(), before)


def test_a_lost_reply_does_not_post_twice(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    github.lose_reply = True
    expect_equal(run(capsys, "sync", "--state-file", state_file)[0], 3)
    github.lose_reply = False
    expect_equal(run(capsys, "sync", "--state-file", state_file)[1]["posted"], {})
    expect_equal(len(github.comments[7]), 1)
    expect("7" in read(state_file)["traveler_sync"], repr(read(state_file)["traveler_sync"]))


@pytest.mark.parametrize(
    ("error", "waiting"),
    [
        (LoopError(3, "gh api failed: HTTP 404"), []),
        (LoopError(3, "API rate limit exceeded"), [3]),
        (LoopError(4, "gh is not signed in"), [3]),
    ],
)
def test_only_a_shared_failure_stops_the_sync(
    error: LoopError,
    waiting: list[int],
    github: GitHub,
    state_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in (3, 1, 2)])
    github.fail[2] = error
    result, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal((result, out["failed"], out["waiting"]), (error.code, [2], waiting))
    expect(out["next"], "the report names no next step")
    digests = read(state_file)["traveler_sync"]
    expect_equal(digests["2"], "")
    expect_equal(bool(digests.get("3")), not waiting)


@pytest.mark.usefixtures("github")
def test_the_first_sync_keeps_what_this_cycle_finished(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cycle = {**record_example()["last_cycle"], "started_at": "2026-12-29T09:10:00Z"}
    write(state_file, active_workers=[], finished=[MERGED], last_cycle=cycle)
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((list(out["posted"]), out["skipped_old"]), (["7"], 0))
    expect_equal(read(state_file)["traveler_sync"]["since"], cycle["started_at"])


@pytest.mark.usefixtures("github")
def test_the_first_sync_skips_old_work_for_good(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = "2026-12-01T00:00:00Z"
    old = [{**MERGED, "issue": n, "finished_at": before} for n in range(100, 300)]
    changes = [{**CHANGE, "issues": [7, *range(100, 300)], "at": before}]
    write(state_file, active_workers=[WORKER], finished=old, config_changes=changes)
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((list(out["posted"]), out["skipped_old"]), (["7"], 200))
    expect_equal(list(read(state_file)["traveler_sync"]), ["since", "7"])
    state = {**read(state_file), "active_workers": [{**WORKER, "issue": 100}]}
    write(state_file, **{**state, "finished": [*old, MERGED]})
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((list(out["posted"]), out["skipped_old"]), (["7", "100"], 200))
    expect_equal(len(out["posted"]["100"]), 2)


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (HANG, "timed out"),
        (FileNotFoundError("gh"), "cannot run gh"),
    ],
)
def test_a_hang_keeps_what_the_sync_confirmed(
    error: Exception,
    text: str,
    github: GitHub,
    state_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in (1, 2, 3)])
    github.fail[2] = error
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal((code, out["failed"]), (3, [2]))
    saved = read(state_file)
    expect(saved["traveler_sync"]["1"], "issue 1 has no digest")
    expect(text in out["error"], repr(out["error"]))
    expect_equal(saved["failures"][0]["count"], 1)


def test_two_hangs_stop_the_sync_and_failed_issues_go_last(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in (1, 2, 3, 4)])
    github.fail = {1: HANG, 2: HANG}
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((out["posted"], out["failed"], out["waiting"]), ({}, [1, 2], [3, 4]))
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((list(out["posted"]), out["failed"]), (["3", "4"], [1, 2]))


def test_the_saved_issues_keep_their_order(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    workers = [{**WORKER, "issue": n} for n in range(1, 9)]
    saved = {"since": "2026-12-28T00:00:00Z", **{str(n): "old" for n in range(1, 9)}}
    write(state_file, active_workers=workers, traveler_sync=saved)
    github.fail[1] = LoopError(4, "gh is not signed in")
    run(capsys, "sync", "--state-file", state_file)
    expect_equal(list(read(state_file)["traveler_sync"]), list(saved))


def test_an_old_failure_does_not_wait_behind_two_hanging_issues(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    workers = [{**WORKER, "issue": n} for n in (1, 2, 3)]
    failed = {"since": "2026-12-28T00:00:00Z", "1": "", "2": "", "3": ""}
    write(state_file, active_workers=workers, traveler_sync=failed)
    github.fail = {1: HANG, 2: HANG}
    expect_equal(run(capsys, "sync", "--state-file", state_file)[1]["waiting"], [3])
    expect_equal(list(run(capsys, "sync", "--state-file", state_file)[1]["posted"]), ["3"])


@pytest.mark.usefixtures("github")
def test_a_long_list_of_issues_takes_more_than_one_sync(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    numbers = list(range(1, traveler.MAX_ISSUES + 3))
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in numbers])
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal((code, len(out["posted"]), out["waiting"]), (0, traveler.MAX_ISSUES, numbers[-2:]))
    saved = read(state_file)["traveler_sync"]
    expect(str(numbers[-1]) not in saved, repr(saved))
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect_equal((list(out["posted"]), out["waiting"]), ([str(n) for n in numbers[-2:]], []))


def test_each_failed_issue_keeps_its_own_error(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(state_file, active_workers=[{**WORKER, "issue": n} for n in (1, 2)])
    github.fail = {1: LoopError(3, "HTTP 404"), 2: LoopError(3, "HTTP 502")}
    out = run(capsys, "sync", "--state-file", state_file)[1]
    expect(
        out["error"].startswith("issue 1: issue 1 does not exist"),
        "out['error'].startswith('issue 1: issue 1 does not exist')",
    )
    expect(
        out["error"].endswith("; issue 2: HTTP 502"), "out['error'].endswith('; issue 2: HTTP 502')"
    )
    expect_equal(read(state_file)["failures"][0]["count"], 2)


def test_a_repeated_failure_keeps_one_row(
    github: GitHub,
    state_file: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = {"at": NOW, "source": "gh", "error": "x"}
    write(state_file, active_workers=[WORKER], failures=[other])
    github.fail[7] = LoopError(3, "gh api failed: HTTP 410")
    for _ in range(3):
        expect_equal(run(capsys, "sync", "--state-file", state_file)[0], 3)
    [first] = read(state_file)["failures"][1:]
    github.fail[7] = LoopError(3, "gh api failed: HTTP 502")
    monkeypatch.setattr(traveler, "utc_now", lambda: LATER)
    run(capsys, "sync", "--state-file", state_file)
    rows = read(state_file)["failures"]
    expect_equal(rows[0], other)
    expect_equal([(row["at"], row["source"]) for row in rows[1:]], [(LATER, "traveler")])
    expect(rows[1]["signature"] != first["signature"], "a new error kept the old hash")


def test_a_failure_row_holds_no_gh_text_and_no_old_entry(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(state_file, active_workers=[WORKER], finished=[{"issue": 8, "outcome": "abandoned"}])
    warnings = run(capsys, "sync", "--state-file", state_file)[1]["warnings"]
    expect("time are left out: 8" in warnings[0], repr(warnings))
    expect_equal(read(state_file)["failures"], [])
    write(state_file, active_workers=[WORKER])
    github.fail[7] = LoopError(3, "gh api failed: open /@private/client: denied")
    run(capsys, "sync", "--state-file", state_file)
    [row] = read(state_file)["failures"]
    expect("private" not in json.dumps(row), repr(row))
    expect_equal(public_failure(row), row)


@pytest.mark.usefixtures("github")
def test_a_fallback_worker_keeps_its_lane_to_the_merge(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = [*WORKER["attempts"], {"run": f"{RUN}1", "kind": "nudge", "lane": "worker_fallback"}]
    write(state_file, finished=[{**MERGED, "attempts": runs}], active_workers=[WORKER])
    run(capsys, "sync", "--state-file", state_file)
    lanes = {row["kind"]: row["lane"] for row in run(capsys, "show", "--issue", 7)[1]["events"]}
    expect_equal((lanes["dispatch"], lanes["merge"]), ("worker", "worker_fallback"))


@pytest.mark.usefixtures("github")
def test_a_lost_event_is_a_failure_row(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    row = {"id": "stalled 7", "issue": 7, "name": "stalled", "entered_at": NOW}
    write(state_file, active_workers=[WORKER], exceptions=[row] * 7)
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal((code, len(out["warnings"])), (0, 7))
    expect_equal(read(state_file)["failures"][0]["count"], 7)
    before = state_file.read_bytes()
    run(capsys, "sync", "--state-file", state_file)
    expect_equal(state_file.read_bytes(), before)


def test_a_dry_run_changes_nothing(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_file.read_bytes()
    code, out = run(capsys, "sync", "--state-file", state_file, "--dry-run")
    expect_equal((code, out["posted"]["7"]), (0, [f"dispatch:{THREAD}", f"run_start:{RUN}"]))
    expect_equal(state_file.read_bytes(), before)
    expect_equal(github.calls, ["GET 7"])


def test_a_removed_entry_leaves_the_digest_list(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(state_file, traveler_sync={"5": "old"}, active_workers=[])
    run(capsys, "sync", "--state-file", state_file)
    expect_equal(read(state_file)["traveler_sync"], {"since": NOW})
    expect_equal(github.calls, [])


def test_another_account_cannot_post(
    github: GitHub, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    github.login = "someone"
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal(code, 4)
    expect("gh auth switch" in out["error"], repr(out["error"]))
    expect_equal(github.comments, {7: []})


def test_show_separates_no_record_from_no_issue(
    github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, "show", "--issue", 7)
    expect_equal((code, out["events"], out["last_recorded_at"]), (0, [], None))
    github.fail[8] = LoopError(3, "gh api failed: gh: Not Found (HTTP 404)")
    code, out = run(capsys, "show", "--issue", 8)
    expect_equal(code, 2)
    expect("issue 8 does not exist" in out["error"], repr(out["error"]))


VERDICT_ARGS = ("record", "--issue", 7, "--kind", "verdict", "--lane", "critic", "--pointer", PR)


def test_record_posts_once_and_can_correct(
    github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    command = (*VERDICT_ARGS, "--head", HEAD, "--result", "changes", "--detail", "one-finding")
    expect_equal(run(capsys, *command, "--dry-run")[1]["posted"], [])
    code, out = run(capsys, *command)
    expect_equal(
        (code, out["event"]["id"], len(out["posted"])), (0, f"verdict:critic:{HEAD}:{PR}", 1)
    )
    expect(run(capsys, *command)[1]["already_recorded"], "the second call posts the event again")
    expect_equal(len(github.comments[7]), 1)
    run(capsys, *VERDICT_ARGS, "--head", HEAD, "--result", "approve")
    shown = run(capsys, "show", "--issue", 7)[1]
    expect_equal(shown["events"][0]["result"], "approve")
    expect_equal(shown["conflicts"][0]["field"], "result")


@pytest.mark.usefixtures("github")
def test_a_recorded_outcome_can_be_corrected(capsys: pytest.CaptureFixture[str]) -> None:
    base = ("record", "--issue", 7, "--lane", "worker", "--kind", "outcome", "--at", NOW)
    first = run(capsys, *base, "--key", THREAD, "--result", "merged")[1]["event"]["id"]
    key = first.removeprefix("outcome:")
    run(capsys, *base, "--key", key, "--result", "abandoned")
    shown = run(capsys, "show", "--issue", 7)[1]
    expect_equal([(row["id"], row["result"]) for row in shown["events"]], [(first, "abandoned")])
    expect_equal(shown["conflicts"][0]["field"], "result")


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (("--kind", "outcome", "--pointer", PR, "--result", "merged"), "needs --key"),
        (("--kind", "exception_enter", "--pointer", PR), "needs --key"),
        (("--kind", "dispatch"), "needs --key"),
        (("--kind", "outcome", "--key", THREAD, "--result", "merged"), "finish time"),
        (("--kind", "pr", "--pointer", f"{te.REPO_URL}/issues/7"), "pull request URL"),
        (("--kind", "merge", "--pointer", f"{te.REPO_URL}/commit/{HEAD}"), "pull request URL"),
        (("--kind", "verdict", "--pointer", PR), "needs --pointer, --head and"),
        (("--kind", "verdict", "--key", "x"), "needs --pointer, --head and"),
        (("--kind", "verdict", "--pointer", PR, "--head", HEAD), "--head and --result"),
        (("--kind", "dispatch", "--pointer", "https://example.com"), "pointer"),
        (("--kind", "dispatch", "--pointer", THREAD, "--at", "2026-12-29"), "time zone"),
        (("--kind", "pr", "--pointer", PR, "--detail", "/home/me"), "in detail"),
    ],
)
def test_record_refuses_a_bad_event(
    argv: tuple[str, ...], reason: str, github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(capsys, "record", "--issue", 7, "--lane", "critic", *argv)
    expect_equal(code, 1)
    expect(reason in out["error"], repr(out["error"]))
    expect_equal(github.calls, [])


@pytest.mark.usefixtures("github")
def test_record_and_sync_name_the_same_events(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lane that posts by hand must not double what the sync posts later."""
    base = ("record", "--issue", 7, "--lane", "worker")
    run(capsys, *base, "--kind", "pr", "--pointer", PR)
    run(capsys, *base, "--kind", "dispatch", "--pointer", THREAD)
    outcome = ("--kind", "outcome", "--key", THREAD, "--result", "merged", "--pointer", PR)
    run(capsys, *base, *outcome, "--at", MERGED["finished_at"])
    write(state_file, finished=[MERGED], traveler_sync={"since": "2026-12-28T08:00:00Z"})
    run(capsys, "sync", "--state-file", state_file)
    shown = run(capsys, "show", "--issue", 7)[1]
    names = ids(shown["events"])
    expect_equal((len(names), len(set(names))), (6, 6))
    expect_equal(shown["conflicts"], [])


@pytest.mark.usefixtures("github")
def test_an_unwritable_state_is_a_config_error(
    state_file: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def full(_: ds.StateFile) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(traveler, "save_state", full)
    code, out = run(capsys, "sync", "--state-file", state_file)
    expect_equal(code, 2)
    expect("No space left" in out["error"], repr(out["error"]))
    expect_equal(run(capsys, "sync", "--state-file", state_file.parent / "none")[0], 2)


# --- contract ---------------------------------------------------------------


def test_the_cycle_and_the_schema_name_what_the_sync_reads() -> None:
    rules = (DISPATCHER / "dispatcher.md").read_text(encoding="utf-8")
    expect(
        "\n6. [Sync the traveler record](traveler-record.md#sync-the-record)" in rules, repr(rules)
    )
    page = (DISPATCHER / "traveler-record.md").read_text(encoding="utf-8")
    expect("\n## Sync the record\n" in page, repr(page))
    expect_equal([kind for kind in te.KINDS if f"`{kind}`" not in page], [])
    runs = [{**WORKER["attempts"][0], "lane": "worker_fallback"}]
    state = {**record_example(), "finished": [{**MERGED, "attempts": runs}]}
    state["active_workers"] = [{**WORKER, "attempts": runs}]
    state["config_changes"] = [CHANGE]
    expect_equal(ds.check(state), ([], []))

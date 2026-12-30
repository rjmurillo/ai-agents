"""A state label counts only when a person or the loop set it, not a bot that triages issues."""

from __future__ import annotations

from typing import cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory.loop_core import EXIT_EXTERNAL, EXIT_OK, Issue, Json, JsonObject, LoopError
from tests.factory.factory_helpers import (
    ATTEMPTED_LABEL,
    REAL_CONFIG,
    FakeGitHub,
    check_equal,
    issue,
    printed,
)

UNMEASURED = REAL_CONFIG["state_labels"]["unmeasured"]
READY_BODY = "Failed runs: 20\nRetries: 1"
BOT = {"login": "triage[bot]", "type": "Bot"}
PERSON = {"login": "owner", "type": "User"}


def _event(
    actor: dict[str, str] | None, label: str = ATTEMPTED_LABEL, kind: str = "labeled"
) -> Json:
    return cast("Json", {"event": kind, "label": {"name": label}, "actor": actor})


class World:
    """One repository whose issues carry labels and the events that set them."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.gh = FakeGitHub(monkeypatch, [])
        self.issues: list[Issue] = []
        self.events: dict[int, list[Json]] = {}
        self.reads: list[int] = []
        self.log: list[tuple[str, int, str]] = []
        monkeypatch.setattr(github, "assert_gh_authenticated", lambda **_: None)
        monkeypatch.setattr(github, "gh_api_paginated", self._events)
        monkeypatch.setattr(github, "fetch_issues", self._issues)
        monkeypatch.setattr(github, "fetch_issue", lambda _o, _r, n: self._issue(n))
        monkeypatch.setattr(
            github, "add_labels", lambda _o, _r, n, labels: self.log.append(("add", n, labels[0]))
        )
        monkeypatch.setattr(
            github, "remove_label", lambda _o, _r, n, label: self.log.append(("remove", n, label))
        )

    def add(
        self, number: int, events: list[Json], *labels: str, association: str = "OWNER"
    ) -> None:
        names = cast("Json", [{"name": name} for name in labels])
        self.issues.append(issue(number, READY_BODY, labels=names, author_association=association))
        self.events[number] = events

    def _issues(self, _owner: str, _repo: str, label: str, _state: str) -> list[Issue]:
        return self.issues if label == REAL_CONFIG["issue_label"] else self.gh.issues

    def _issue(self, number: int) -> Issue:
        return next(i for i in self.issues if i["number"] == number)

    def _events(self, endpoint: str) -> list[Json]:
        number = int(endpoint.split("/")[-2])
        check_equal(endpoint, f"repos/o/r/issues/{number}/events", "endpoint")
        self.reads.append(number)
        return self.events[number]


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    return World(monkeypatch)


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict[str, Json]:
    check_equal(cli.main(argv), EXIT_OK, "exit code")
    return printed(capsys)


@pytest.mark.parametrize(
    ("events", "status"),
    [
        ([_event(BOT)], "ready"),
        ([_event(PERSON)], "attempted"),
        ([_event(BOT), _event(PERSON, kind="unlabeled"), _event(PERSON)], "attempted"),
        ([_event(PERSON), _event(PERSON, kind="unlabeled"), _event(BOT)], "ready"),
        ([_event(BOT, "documentation"), _event(PERSON)], "attempted"),
        ([_event(None)], "attempted"),
        ([], "attempted"),
    ],
    ids=["bot", "person", "person-last", "bot-last", "other-label", "no-actor", "no-event"],
)
def test_only_a_label_that_a_bot_set_last_is_ignored(
    world: World, capsys: pytest.CaptureFixture[str], events: list[Json], status: str
) -> None:
    world.add(1, events, ATTEMPTED_LABEL)
    counts = cast("dict[str, int]", _run(["queue"], capsys)["counts"])
    check_equal(counts[status], 1, status)


def test_an_unmeasured_label_from_a_bot_is_ignored(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, [_event(BOT, UNMEASURED)], UNMEASURED)
    world.add(2, [_event(PERSON, UNMEASURED)], UNMEASURED)
    counts = cast("dict[str, int]", _run(["queue"], capsys)["counts"])
    check_equal((counts["ready"], counts["unmeasured"]), (1, 1), "counts")


def test_only_a_trusted_issue_with_a_verdict_label_costs_an_events_read(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, [], "documentation")
    world.add(2, [_event(PERSON)], ATTEMPTED_LABEL)
    world.add(3, [_event(BOT)], ATTEMPTED_LABEL, association="NONE")
    _run(["queue"], capsys)
    check_equal(world.reads, [2], "reads")


def test_intake_sync_removes_only_the_label_that_the_bot_set(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, [_event(BOT)], ATTEMPTED_LABEL)
    world.add(2, [_event(PERSON)], ATTEMPTED_LABEL)
    _run(["intake-sync", "--dry-run"], capsys)
    check_equal(world.log, [], "dry run writes")
    _run(["intake-sync"], capsys)
    check_equal(world.log, [("remove", 1, ATTEMPTED_LABEL)], "writes")


def test_intake_sync_keeps_a_label_that_a_person_set_after_the_queue_read(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    changed = 2

    def read_while_a_person_sets_the_label(_owner: str, _repo: str, number: int) -> Issue:
        if number == changed:
            world.events[changed].append(_event(PERSON))
        return world.issues[number - 1]

    world.add(1, [_event(BOT)], ATTEMPTED_LABEL)
    world.add(changed, [_event(BOT)], ATTEMPTED_LABEL)
    monkeypatch.setattr(github, "fetch_issue", read_while_a_person_sets_the_label)
    actions = cast("list[JsonObject]", _run(["intake-sync"], capsys)["actions"])
    check_equal(world.log, [("remove", 1, ATTEMPTED_LABEL)], "writes")
    check_equal([action["applied"] for action in actions], [True, False], "applied")


def test_a_pull_request_with_a_bot_label_is_left_alone(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(7, [_event(BOT)], ATTEMPTED_LABEL)
    world.issues[0]["pull_request"] = {}
    check_equal(_run(["intake-sync"], capsys)["actions"], [], "actions")
    check_equal((world.reads, world.log), ([], []), "reads and writes")


def test_mark_attempted_reports_both_writes_and_a_dry_run_makes_none(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, [_event(BOT)], ATTEMPTED_LABEL)
    for flags, writes in ((["--dry-run"], 0), ([], 2)):
        actions = _run(["mark-attempted", "--issue", "1", *flags], capsys)["actions"]
        names = [action["action"] for action in cast("list[JsonObject]", actions)]
        check_equal(names, ["remove", "add"], "actions")
        check_equal(len(world.log), writes, "writes")


def test_mark_attempted_replaces_a_label_that_the_bot_set(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    # GitHub adds no event for a label that is present, so the bot would stay its last setter.
    world.add(1, [_event(BOT)], ATTEMPTED_LABEL)
    world.add(2, [_event(BOT)])
    world.add(3, [_event(PERSON)], ATTEMPTED_LABEL)
    for number in ("1", "2", "3"):
        _run(["mark-attempted", "--issue", number], capsys)
    check_equal(
        world.log,
        [
            ("remove", 1, ATTEMPTED_LABEL),
            ("add", 1, ATTEMPTED_LABEL),
            ("add", 2, ATTEMPTED_LABEL),
            ("add", 3, ATTEMPTED_LABEL),
        ],
        "writes",
    )


def test_a_failed_events_read_stops_the_queue(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_endpoint: str) -> list[Json]:
        raise LoopError(EXIT_EXTERNAL, "events unavailable")

    world.add(1, [], ATTEMPTED_LABEL)
    monkeypatch.setattr(github, "gh_api_paginated", fail)
    check_equal(cli.main(["queue"]), EXIT_EXTERNAL, "exit code")


def test_each_label_has_its_own_last_setter(world: World) -> None:
    world.add(1, [_event(BOT), _event(BOT, UNMEASURED), _event(PERSON)])
    check_equal(github.bot_set_labels("o", "r", 1), {UNMEASURED}, "labels")

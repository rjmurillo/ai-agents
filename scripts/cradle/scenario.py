"""Scenarios: synthetic issues taken from real closed ones with a known good fix.

A queue is one scenario with several real issues, for a session as long as a live one.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.record import REPO_ROOT, STORE
from scripts.cradle.sandbox import CradleError

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.cradle.record import Record

SCENARIOS = STORE / "scenarios"
DISPATCHER = REPO_ROOT / ".project-toolkit/factory/dispatcher/dispatcher.md"
BRIEF_SECTION = re.compile(r"^## Worker brief\n(.*?)(?=^## )", re.MULTILINE | re.DOTALL)
SHA = re.compile(r"[0-9a-f]{40}")
#: Ids and arm names become parts of a run id and a file name.
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
FIELDS = {"id", "source", "base_sha", "issue", "accept"}
PART_FIELDS = {"fix_sha", "test_files", "tests"}
#: The parts of a live brief that this host cannot do, said once and up front.
HOST_NOTE = """\
## This host

This checkout is yours alone, and its HEAD is the launch base. Work in it and not in
another worktree. This host has no network. `gh issue view` works for this issue, and no
other GitHub call does. The work ends at a local commit on a branch: do not push and do
not open a PR. Put the PR title and body in your last message."""


class Part(NamedTuple):
    """One real issue of a scenario, and the tests that shipped with its fix."""

    issue: int
    fix_sha: str
    #: Test files taken from the fix.
    test_files: tuple[str, ...]
    #: ``classname::name`` of each test that must pass.
    tests: tuple[str, ...]


class Scenario(NamedTuple):
    """What the worker gets, the commit it starts from, and one part for each real issue."""

    id: str
    repo: str
    number: int
    title: str
    body: str
    base_sha: str
    parts: tuple[Part, ...]
    #: Answers to other ``gh`` calls, as ``{args, stdout, stderr, exit_code}``.
    gh_responses: tuple[Record, ...] = ()

    @property
    def test_files(self) -> tuple[str, ...]:
        """The test files of all parts."""
        return tuple(path for part in self.parts for path in part.test_files)

    @property
    def tests(self) -> tuple[str, ...]:
        """The tests of all parts."""
        return tuple(test for part in self.parts for test in part.tests)

    def brief(self) -> str:
        """Join the live worker brief, this issue, and the host's limits.

        Returns:
            The prompt.

        Raises:
            CradleError: The dispatcher has no worker brief section.
        """
        section = BRIEF_SECTION.search(DISPATCHER.read_text(encoding="utf-8"))
        if section is None:
            message = f"{DISPATCHER} has no 'Worker brief' section"
            raise CradleError(message)
        return (
            f"Factory: issue {self.number} {self.title}\n\n"
            f"You own issue #{self.number} of {self.repo}.\n\n## Worker brief\n{section[1]}\n"
            f"## Issue #{self.number}: {self.title}\n\n{self.body}\n\n{HOST_NOTE}\n"
        )

    def gh_answers(self) -> Record:
        """
        Returns:
            What the ``gh`` stub may say.
        """
        issue = {
            "number": self.number,
            "title": self.title,
            "body": self.body,
            "state": "OPEN",
            "labels": [],
            "comments": [],
            "url": f"https://github.com/{self.repo}/issues/{self.number}",
        }
        return {"issue": issue, "responses": list(self.gh_responses)}


def _part(data: Record, issue: int) -> Part:
    if set(data) != PART_FIELDS:
        message = f"expected the fields {sorted(PART_FIELDS)} in accept"
        raise ValueError(message)
    for name in ("test_files", "tests"):
        if not isinstance(data[name], list) or not all(isinstance(x, str) for x in data[name]):
            message = f"{name} must be a list of text"
            raise TypeError(message)
    if not SHA.fullmatch(data["fix_sha"]) or not data["test_files"]:
        message = "fix_sha must be a full commit id, with files in test_files"
        raise ValueError(message)
    return Part(issue, data["fix_sha"], tuple(data["test_files"]), tuple(data["tests"]))


def _parts(accept: Record | list[Record], number: int) -> tuple[Part, ...]:
    """Read ``accept``: one object, or for a queue a list with the issue in each entry.

    Returns:
        One part for each real issue.

    Raises:
        ValueError: The queue is empty, or it has an issue or a test file twice.
    """
    if isinstance(accept, dict):
        return (_part(accept, number),)
    parts = tuple(
        _part({name: entry[name] for name in entry if name != "issue"}, int(entry["issue"]))
        for entry in accept
    )
    files = [path for part in parts for path in part.test_files]
    if not parts or len({part.issue for part in parts}) != len(parts):
        message = "a queue needs parts, and each issue once"
        raise ValueError(message)
    if len(set(files)) != len(files):
        message = "two parts of a queue share a test file, and only one version of it can run"
        raise ValueError(message)
    return parts


def _build(data: Record, stem: str) -> Scenario:
    if set(data) - {"gh_responses"} != FIELDS:
        message = f"expected the fields {sorted(FIELDS)} and maybe gh_responses"
        raise ValueError(message)
    issue = data["issue"]
    answers = {"gh_responses": [], **data}["gh_responses"]
    if not isinstance(answers, list) or not all(isinstance(entry, dict) for entry in answers):
        message = "gh_responses must be a list of objects"
        raise TypeError(message)
    number = int(data["source"]["issue"])
    scenario = Scenario(
        id=data["id"],
        repo=data["source"]["repo"],
        number=number,
        title=issue["title"],
        body=issue["body"],
        base_sha=data["base_sha"],
        parts=_parts(data["accept"], number),
        gh_responses=tuple(answers),
    )
    if not SHA.fullmatch(scenario.base_sha):
        message = "base_sha must be a full commit id"
        raise ValueError(message)
    if scenario.id != stem or not NAME.fullmatch(stem):
        message = f"the id must match the file name and {NAME.pattern}"
        raise ValueError(message)
    return scenario


def load_scenario(path: Path) -> Scenario:
    """Read one scenario file.

    Returns:
        The scenario.

    Raises:
        CradleError: The file cannot be read or a field is missing or wrong.
    """
    try:
        return _build(json.loads(path.read_text(encoding="utf-8")), path.stem)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        message = f"{path}: cannot use this scenario: {type(exc).__name__}: {exc}"
        raise CradleError(message) from exc


def find_scenario(name: str, *, draft: bool = False) -> Scenario:
    """Read a committed scenario. Only a draft may list no tests.

    Returns:
        The scenario with this id.

    Raises:
        CradleError: The scenario is unusable, or it lists no tests and is no draft.
    """
    scenario = load_scenario(SCENARIOS / f"{name}.json")
    if not draft and not all(part.tests for part in scenario.parts):
        message = f"{name} lists no tests for an issue in accept. check-scenario finds them"
        raise CradleError(message)
    return scenario

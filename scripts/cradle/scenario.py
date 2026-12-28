"""Scenarios: synthetic issues taken from real closed ones with a known good fix."""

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
#: The parts of a live brief that this host cannot do, said once and up front.
HOST_NOTE = """\
## This host

This checkout is yours alone, and its HEAD is the launch base. Work in it and not in
another worktree. This host has no network. `gh issue view` works for this issue, and no
other GitHub call does. The work ends at a local commit on a branch: do not push and do
not open a PR. Put the PR title and body in your last message."""


class Scenario(NamedTuple):
    """One issue, the commit it starts from, and the tests that shipped with its fix."""

    id: str
    repo: str
    number: int
    title: str
    body: str
    base_sha: str
    fix_sha: str
    #: Test files taken from the fix.
    test_files: tuple[str, ...]
    #: ``classname::name`` of each test that must pass.
    tests: tuple[str, ...]
    #: Answers to other ``gh`` calls, as ``{args, stdout, stderr, exit_code}``.
    gh_responses: tuple[Record, ...] = ()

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


def _build(data: Record, stem: str) -> Scenario:
    if set(data) - {"gh_responses"} != FIELDS:
        message = f"expected the fields {sorted(FIELDS)} and maybe gh_responses"
        raise ValueError(message)
    accept, issue = data["accept"], data["issue"]
    answers = {"gh_responses": [], **data}["gh_responses"]
    lists = ((accept["test_files"], str), (accept["tests"], str), (answers, dict))
    if not all(
        isinstance(part, list) and all(isinstance(entry, kind) for entry in part)
        for part, kind in lists
    ):
        message = "test_files and tests must be lists of text, and gh_responses a list of objects"
        raise TypeError(message)
    scenario = Scenario(
        id=data["id"],
        repo=data["source"]["repo"],
        number=int(data["source"]["issue"]),
        title=issue["title"],
        body=issue["body"],
        base_sha=data["base_sha"],
        fix_sha=accept["fix_sha"],
        test_files=tuple(accept["test_files"]),
        tests=tuple(accept["tests"]),
        gh_responses=tuple(answers),
    )
    if not SHA.fullmatch(scenario.base_sha) or not SHA.fullmatch(scenario.fix_sha):
        message = "base_sha and fix_sha must be full commit ids"
        raise ValueError(message)
    if scenario.id != stem or not NAME.fullmatch(stem) or not scenario.test_files:
        message = f"the id must match the file name and {NAME.pattern}, with files in accept"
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
    if not scenario.tests and not draft:
        message = f"{name} lists no tests in accept.tests. check-scenario finds them"
        raise CradleError(message)
    return scenario

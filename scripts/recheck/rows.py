"""The shapes of the data that a recheck reads and writes (issue #8520).

They describe data that a check accepted. ``read_definition`` and ``is_usable`` make that
check, because the types do not exist when the program runs.
"""

from __future__ import annotations

from typing import NotRequired, Required, TypeAlias, TypedDict

#: Any value that a JSON file can hold.
Json: TypeAlias = "str | int | float | list[Json] | dict[str, Json] | None"


class Expect(TypedDict, total=False):
    """What a step must return; without a field, that part is free. No exit means 0."""

    exit: int
    stdout_has: list[str]
    stdout_lacks: list[str]
    stderr_has: list[str]
    stderr_lacks: list[str]


class Step(TypedDict, total=False):
    """One process of a definition, and the files that it finds in its work folder."""

    name: Required[str]
    run: Required[list[str]]
    stdin: str
    write: dict[str, str]
    append: dict[str, str]
    expect: Expect


class RawDefinition(TypedDict, total=False):
    """One entry of the definitions file, before ``read_definition`` checks it."""

    id: str
    kind: str
    touches: list[str]
    condition: str
    steps: list[Step]
    workflow: str
    needs_text: list[str]
    needs_files: list[str]


class Judgment(TypedDict):
    """What a definition says about a merge."""

    verdict: str
    evidence: str
    steps: NotRequired[int]


class Check(Judgment):
    """A judgment with the definition that made it."""

    id: str
    condition: str
    seconds: NotRequired[float]


class Row(TypedDict):
    """The result of one merge: a line of the output file."""

    pr: int
    merge: str
    merged_at: NotRequired[str]
    issues: list[int]
    definitions_from: NotRequired[str]
    verdict: str
    checks: list[Check]
    seconds: float
    note: NotRequired[str]


class ScheduledRun(TypedDict):
    """A run of a workflow, as GitHub lists it."""

    created_at: str
    head_sha: str
    html_url: str
    conclusion: str


class Owner(TypedDict):
    """The account of a repository."""

    login: str


class Repository(TypedDict):
    """The repository of an issue."""

    name: str
    owner: Owner


class ClosedIssue(TypedDict):
    """An issue that a pull request closed."""

    number: int
    repository: Repository


class Commit(TypedDict):
    """The commit of a merge."""

    oid: str


class Author(TypedDict, total=False):
    """Who opened a pull request."""

    is_bot: bool


class PullRequest(TypedDict):
    """A pull request, as ``gh`` lists it."""

    number: int
    author: Author | None
    mergeCommit: Commit | None
    mergedAt: str
    closingIssuesReferences: list[ClosedIssue]

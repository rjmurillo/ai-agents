"""Say what a loop PR needs when the grade with the base tests is red.

``pytest.yml`` runs the base text of each touched test against a pull request. A base test
that fails there needs a ruling from outside the loop. This read only tells the run that owns
the PR what comes next. It never writes a dispute or a ruling.

The grader has the last word: it reads the comments again on each run. ``scripts/grading`` holds
its rules, and a test checks that this read gives the same answers. The loop does not import it,
because every module that the loop imports must be a protected path.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast
from urllib.parse import urlencode

from scripts.factory import loop_github as github
from scripts.factory.loop_core import EXIT_EXTERNAL, EXIT_OK, JsonObject, LoopError

if TYPE_CHECKING:
    import argparse
    from collections.abc import Iterable, Iterator, Sequence

    from scripts.factory.loop_core import Json

GRADE_JOB = "Grade with the base tests (blocking)"
# The required check that is red whenever the grade is red.
SUMMARY_JOB = "Run Python Tests"
PASSED = frozenset({"success", "neutral", "skipped"})
PAGE_SIZE = 100
DISPUTE, RULING = "<!-- grade-dispute -->", "<!-- grade-ruling -->"
VERDICTS = frozenset({"accept", "reject"})
MEMBERS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
BLOCK = re.compile(r"```json\s*\n(.*?)\n\s*```", re.DOTALL)


class CheckRun(TypedDict):
    """The fields of one check run that this read uses, as GitHub gives them."""

    name: str
    status: str
    conclusion: str | None
    started_at: str | None


class Row(TypedDict):
    """One PR comment, as GitHub gives it."""

    id: int
    body: str | None
    author_association: str
    created_at: str
    updated_at: str


class Note(NamedTuple):
    """One dispute or ruling that counts."""

    number: int
    kind: str
    data: JsonObject
    created_at: str


class Answer(NamedTuple):
    """The newest dispute, and the newest ruling on it that counts."""

    dispute: Note | None
    ruling: Note | None

    @property
    def accepted(self) -> bool:
        """Whether the ruling accepts the dispute."""
        return self.ruling is not None and self.ruling.data.get("verdict") == "accept"


def _data(body: str) -> JsonObject | None:
    block = BLOCK.search(body)
    try:
        data = json.loads(block[1]) if block else None
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _notes(row: Row) -> Iterator[Note]:
    trusted = row["author_association"] in MEMBERS and row["created_at"] == row["updated_at"]
    body = (row["body"] or "").strip()
    for kind in (DISPUTE, RULING):
        if trusted and body.startswith(kind) and (data := _data(body)) is not None:
            yield Note(row["id"], kind, data, row["created_at"])


def read_notes(rows: Iterable[Row]) -> list[Note]:
    """Leave out a comment that somebody edited, and one from outside the project.

    Returns:
        The disputes and the rulings, oldest first.
    """
    return sorted((note for row in rows for note in _notes(row)), key=lambda note: note.number)


def _names_another_agent(dispute: Note, ruling: Note) -> bool:
    names = [dispute.data.get("worker"), ruling.data.get("reviewer")]
    known = {name.strip().casefold() for name in names if isinstance(name, str)} - {""}
    return len(known) == len(names)


def answer_to(dispute: Note, notes: Iterable[Note]) -> Answer:
    """Find the last ruling on a dispute.

    An acceptance in the name of the worker, or with no name, does not count.

    Returns:
        The dispute with its ruling, or with None while it waits.
    """
    number = str(dispute.number)
    rulings = [
        note
        for note in notes
        if note.kind == RULING
        and note.number > dispute.number
        and str(note.data.get("dispute")) == number
    ]
    answer = Answer(dispute, rulings[-1] if rulings else None)
    if answer.ruling and answer.accepted and not _names_another_agent(dispute, answer.ruling):
        return Answer(dispute, None)
    return answer


def grade_state(grade: CheckRun | None, answer: Answer) -> str:
    """Name what the PR needs.

    ``accepted`` and ``refused`` hold for a grade that did not start after the ruling. A later
    grade read the ruling, so when it is red, its log says what comes next. In the same second
    the ruling holds: a second dispute costs more than one more run of the job.

    Returns:
        ``none``, ``running``, ``undisputed``, ``waiting``, ``accepted``, or ``refused``.
    """
    if grade is None or (grade["status"] == "completed" and grade["conclusion"] in PASSED):
        return "none"
    if grade["status"] != "completed":
        return "running"
    if answer.dispute is None:
        return "undisputed"
    if answer.ruling is None or answer.ruling.data.get("verdict") not in VERDICTS:
        return "waiting"
    if (grade["started_at"] or "") > answer.ruling.created_at:
        return "undisputed"
    return "accepted" if answer.accepted else "refused"


def newest_runs(runs: Sequence[CheckRun]) -> dict[str, CheckRun]:
    """Keep the newest run of each check.

    An open run without a start time is the newest. A finished one without it is the oldest.

    Returns:
        The runs by check name.
    """
    in_order = sorted(
        runs,
        key=lambda run: (
            run["started_at"] is None and run["status"] != "completed",
            run["started_at"] or "",
        ),
    )
    return {run["name"]: run for run in in_order}


def other_red(runs: dict[str, CheckRun]) -> list[str]:
    """List the red checks that no ruling can clear.

    Returns:
        The names, without the grade, and without the summary while the grade is red.
    """
    grade = runs.get(GRADE_JOB)
    red_grade = grade is not None and grade["conclusion"] not in PASSED
    left_out = {GRADE_JOB, SUMMARY_JOB} if red_grade else {GRADE_JOB}
    return sorted(
        name
        for name, run in runs.items()
        if name not in left_out and run["status"] == "completed" and run["conclusion"] not in PASSED
    )


def fetch_check_runs(owner: str, repo: str, sha: str) -> list[CheckRun]:
    """Read every check run of a commit.

    Returns:
        The runs.

    Raises:
        LoopError: Exit 3 when GitHub gives another shape or fewer runs than it counts.
    """
    runs: list[CheckRun] = []
    page = 1
    while True:
        query = urlencode({"per_page": PAGE_SIZE, "page": page})
        data = github.gh_call(["api", f"repos/{owner}/{repo}/commits/{sha}/check-runs?{query}"])
        found = data.get("check_runs") if isinstance(data, dict) else None
        if not isinstance(data, dict) or not isinstance(found, list):
            raise LoopError(EXIT_EXTERNAL, "check-runs returned an unexpected shape")
        runs.extend(cast("list[CheckRun]", found))
        if len(runs) >= cast("int", data["total_count"]):
            return runs
        if not found:
            raise LoopError(EXIT_EXTERNAL, "check-runs ended before its own total")
        page += 1


def cmd_grade_state(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Report the state of the grade on the head of a PR. It changes nothing.

    Returns:
        Exit 0 and the report.

    Raises:
        LoopError: Exit 3 when GitHub gives no head.
    """
    repo = github.current_repo()
    pull = github.gh_call(["api", f"repos/{repo.owner}/{repo.repo}/pulls/{args.pull_request}"])
    head = pull.get("head") if isinstance(pull, dict) else None
    if not isinstance(head, dict) or not isinstance(head.get("sha"), str):
        raise LoopError(EXIT_EXTERNAL, "the pull request has no head")
    sha = cast("str", head["sha"])
    runs = newest_runs(fetch_check_runs(repo.owner, repo.repo, sha))
    rows = cast("list[Row]", github.fetch_comments(repo.owner, repo.repo, args.pull_request))
    notes = read_notes(rows)
    answers = [answer_to(note, notes) for note in notes if note.kind == DISPUTE]
    answer = answers[-1] if answers else Answer(None, None)
    return EXIT_OK, {
        "head": sha,
        "state": grade_state(runs.get(GRADE_JOB), answer),
        "other_red": cast("Json", other_red(runs)),
        "dispute": answer.dispute.number if answer.dispute else None,
        "files": answer.dispute.data.get("files") if answer.dispute else None,
        "ruling": answer.ruling.number if answer.ruling else None,
        "disputes_without_acceptance": sum(not item.accepted for item in answers),
    }

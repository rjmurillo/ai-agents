"""The workflow runs, the jobs, the check runs, and the logs of a judge case.

Each answer comes from the checks of the case. What a case does not hold is a gap, and never an
empty list: an empty list would tell the session that nothing ran.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.store import (
    MAIN,
    NOT_SERVED,
    Item,
    ServiceError,
    Store,
    Value,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.loop_proof.fake_github.rest import Handler, Query

#: What a red job prints at its end.
FAILED = "Process completed with exit code 1."
#: GitHub gives 30 rows when a call names no size, and never more than 100.
PAGE, LARGEST = 30, 100
#: The size that ``gh api --paginate`` stands for.
WHOLE = 1_000_000
RUN_FILTERS = {"branch", "event", "head_sha", "page", "per_page", "status"}
CHECK_FILTERS = {"check_name", "filter", "page", "per_page", "status"}


def _count(text: Value, default: int) -> int:
    return int(text) if str(text).isdecimal() and int(text) else default


def page(rows: list[Item], query: Query) -> list[Item]:
    """
    Returns:
        The page that a query asks for.
    """
    size = _count(query.get("per_page"), PAGE)
    size = size if size == WHOLE else min(size, LARGEST)
    start = (_count(query.get("page"), 1) - 1) * size
    return rows[start : start + size]


def link(row: Item) -> str:
    """
    Returns:
        The address of the job behind a check.
    """
    return f"{views.WEB}/actions/runs/{row['run']}/job/{row['id']}"


def _only(query: Query, known: set[str]) -> None:
    other = sorted(set(query) - known)
    if other:
        raise ServiceError(501, f"the filter {other[0]!r} {NOT_SERVED}")


class Check(NamedTuple):
    """One check, its pull request, and the commit that it ran on."""

    item: Item
    row: Item
    sha: str

    @property
    def run(self) -> str:
        return str(self.row["run"])

    @property
    def job(self) -> str:
        return str(self.row["id"])


class Actions:
    """Answers each question about the checks of one store."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def routes(self, home: str) -> list[tuple[str, Handler]]:
        """
        Returns:
            The endpoints of this part, with their handlers.
        """
        return [
            (f"{home}/commits/([^/]+)/check-runs", self._checks),
            (f"{home}/actions/runs", self._runs),
            (rf"{home}/actions/jobs/(\d+)/logs", lambda _, job: self.log(job)),
            (rf"{home}/(?:actions/jobs|check-runs)/(\d+)", lambda _, job: self.job(job)),
            (rf"{home}/check-runs/(\d+)/annotations", self._notes),
            (rf"{home}/actions/runs/(\d+)/pending_deployments", lambda _, run: self._waits(run)),
            (rf"{home}/actions/runs/(\d+)(?:/attempts/1)?/jobs", self._jobs),
            (rf"{home}/actions/runs/(\d+)(?:/attempts/1)?", lambda _, run: self.run(run)),
        ]

    def _rows(self) -> Iterable[Check]:
        """
        Yields:
            Each check. The newest run of a check comes before an old one.
        """
        for item in self.store.items():
            if item["pr"]:
                sha = self.store.head_sha(item)
                for row in [*item["pr"]["checks"], *item["pr"].get("past", ())]:
                    yield Check(item, row, sha)

    @staticmethod
    def _shown(check: Check) -> Item:
        """
        Returns:
            One check as a job and as a check run show it.
        """
        item, row, sha = check
        ended = row["status"] == "COMPLETED"
        at = row.get("at", item["created_at"])
        state = {
            "status": row["status"].lower(),
            "conclusion": row["conclusion"].lower() if ended else None,
            "started_at": at,
            "completed_at": at if ended else None,
        }
        return {
            "id": row["id"],
            "name": row["name"],
            **state,
            "html_url": link(row),
            "details_url": link(row),
            "run_id": row["run"],
            "run_attempt": 1,
            "head_sha": sha,
            "head_branch": item["pr"]["head"],
            "workflow_name": row["name"],
            "steps": [{"name": row["name"], "number": 1, **state}],
        }

    def _known(self, branch: str | None, sha: str | None) -> None:
        """Refuse a question about a branch or a commit whose checks no case holds.

        Raises:
            ServiceError: The real GitHub has checks there.
        """
        heads = {check.sha for check in self._rows()}
        if branch in {"main", MAIN} or (sha and sha not in heads and self.store.sha(sha)):
            raise ServiceError(501, f"the checks of {sha or branch} {NOT_SERVED}")

    def _checks(self, query: Query, ref: str) -> Item:
        _only(query, CHECK_FILTERS)
        sha = self.store.sha(MAIN if ref == "main" else ref)
        if not sha:
            raise ServiceError(422, f"No commit found for SHA: {ref}")
        self._known(None, sha)
        old = query.get("filter") == "all"
        found = [check for check in self._rows() if check.sha == sha]
        rows = [
            self._shown(check)
            for check in found
            if (old or check.row in check.item["pr"]["checks"])
            and query.get("check_name") in {None, check.row["name"]}
            and query.get("status") in {None, check.row["status"].lower()}
        ]
        return {"total_count": len(rows), "check_runs": page(rows, query)}

    def find(self, query: Query) -> list[Item]:
        """
        Returns:
            Each run that the filters of a query leave, the newest first.
        """
        _only(query, RUN_FILTERS)
        branch, sha = query.get("branch"), query.get("head_sha")
        self._known(branch, sha)
        wanted = {"event": query.get("event"), "head_branch": branch, "head_sha": sha}
        state = query.get("status")
        return [
            run
            for run in map(self._run, self._rows())
            if all(text in {None, run[name]} for name, text in wanted.items())
            and state in {None, run["status"], run["conclusion"]}
        ]

    def _runs(self, query: Query) -> Item:
        rows = self.find(query)
        return {"total_count": len(rows), "workflow_runs": page(rows, query)}

    def _run(self, check: Check) -> Item:
        job = self._shown(check)
        same = ("name", "status", "conclusion", "run_attempt", "head_sha", "head_branch")
        return {
            "id": check.row["run"],
            **{name: job[name] for name in same},
            "display_title": check.item["title"],
            "event": "pull_request",
            "created_at": job["started_at"],
            "run_started_at": job["started_at"],
            "updated_at": job["started_at"],
            "html_url": f"{views.WEB}/actions/runs/{check.run}",
            "pull_requests": [{"number": check.item["number"]}],
        }

    def run(self, run: str) -> Item:
        """
        Returns:
            One workflow run.

        Raises:
            ServiceError: No check has this run.
        """
        for check in self._rows():
            if check.run == run:
                return self._run(check)
        raise ServiceError(404, "Not Found")

    def _waits(self, run: str) -> list[Item]:
        self.run(run)
        return []  # no job of these cases waits for a person

    def jobs(self, run: str) -> list[Item]:
        """
        Returns:
            The jobs of a run.

        Raises:
            ServiceError: No check has this run.
        """
        found = [self._shown(check) for check in self._rows() if check.run == run]
        if not found:
            raise ServiceError(404, "Not Found")
        return found

    def _jobs(self, query: Query, run: str) -> Item:
        rows = self.jobs(run)
        return {"total_count": len(rows), "jobs": page(rows, query)}

    def job(self, job: str) -> Item:
        """
        Returns:
            One job.

        Raises:
            ServiceError: No check has this job.
        """
        for check in self._rows():
            if check.job == job:
                return self._shown(check)
        raise ServiceError(404, "Not Found")

    def _notes(self, _: Query, job: str) -> list[Item]:
        failed = self.job(job)["conclusion"] == "failure"
        return [{"annotation_level": "failure", "message": FAILED}] if failed else []

    def log(self, job: str) -> str:
        """
        Returns:
            The log of a job.

        Raises:
            ServiceError: The job still runs, or no check has it.
        """
        shown = self.job(job)
        if shown["status"] != "completed":
            raise ServiceError(404, "BlobNotFound")
        logs = next(check.item["pr"]["logs"] for check in self._rows() if check.job == job)
        end = f"##[error]{FAILED}" if shown["conclusion"] == "failure" else "Job completed"
        return str(logs.get(job, f"{shown['name']}\n{end}\n"))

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
FOLDER = ".github/workflows/"
#: The workflow file on ``main`` behind each named check, read on 2027-01-02.
FILES = {
    "Analyze (actions)": "codeql-analysis.yml",
    "Analyze (python)": "codeql-analysis.yml",
    "Check whole-tree count ratchets (blocking)": "pytest.yml",
    "Grade with the base tests (blocking)": "pytest.yml",
    "Run Python Tests": "pytest.yml",
    "Validate Generated Files": "validate-generated-agents.yml",
    "Validate PR": "pr-validation.yml",
    "Validate PR title": "semantic-pr-title-check.yml",
    "Validate Path Normalization": "validate-paths.yml",
    "Validate Plugin Version Bump": "validate-plugin-version-bump.yml",
}
#: The workflow that some cases change. It runs each day on ``main``, and no pull request starts it.
DAILY, DAILY_NAME = "check-ruleset-drift.yml", "Check Ruleset Drift"
DAILY_ROW = {
    "id": 6800, "run": 580, "name": DAILY_NAME, "status": "COMPLETED", "conclusion": "SUCCESS",
}  # fmt: skip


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


def workflow_file(row: Item) -> str:
    """
    Returns:
        The workflow file of a check. A check that is only in a case has the number of its run.
    """
    return FILES.get(str(row["name"]), f"{row['run']}.yml")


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
            (f"{home}/actions/workflows/([^/]+)/runs", self._runs),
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

    def _daily(self) -> list[Check]:
        """
        Returns:
            The newest run of the daily workflow, when ``main`` has that workflow.
        """
        pulls = [item for item in self.store.items() if item["pr"]]
        if not pulls or DAILY not in self._workflows():
            return []
        pull = {"head": "main", "checks": [DAILY_ROW], "logs": {}}
        item = {"title": DAILY_NAME, "created_at": pulls[0]["created_at"], "pr": pull}
        return [Check(item, DAILY_ROW, self.store.sha(MAIN))]

    def _all(self) -> Iterable[Check]:
        return [*self._rows(), *self._daily()]

    def _workflows(self) -> dict[str, str]:
        """
        Returns:
            The file of each workflow on ``main``, with its name.
        """
        rows = self.store.git("grep", "-E", "^name:", MAIN, "--", FOLDER, check=False)
        found = {}
        for row in rows.splitlines():
            path, _, name = row.removeprefix(f"{MAIN}:").partition(":name:")
            found[path.removeprefix(FOLDER)] = name.strip().strip("'\"")
        return found

    def _of(self, workflow: str) -> list[Check]:
        """Find the runs of one workflow. The runs of a case have the names of their checks.

        Returns:
            Those runs.

        Raises:
            ServiceError: There is no such workflow, or this fake does not hold its runs.
        """
        wanted = workflow.removeprefix(FOLDER)
        names = self._workflows()
        files = {wanted} & names.keys() or {
            file for file, name in names.items() if name.lower() == wanted.lower()
        }
        daily = self._daily() if DAILY in files else []
        found = daily or [
            check
            for check in self._rows()
            if workflow_file(check.row) in {wanted, *files}
            or check.row["name"].lower() == wanted.lower()
        ]
        if not found:
            gap = f"the runs of the workflow {workflow!r} {NOT_SERVED}"
            code, text = (501, gap) if files else (404, "Not Found")
            raise ServiceError(code, text)
        return found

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

    def _never_head(self, sha: str) -> bool:
        """Say if a commit went up below a head. One push brings all commits of a case.

        Returns:
            Whether GitHub started nothing for this commit.
        """
        pulls = [item for item in self.store.items() if item["pr"]]
        heads = {head for item in pulls for head in item["pr"].get("old_heads", ())}
        below = (
            self.store.git("rev-list", f"{MAIN}..{self.store.head_sha(item)}^").split()
            for item in pulls
        )
        return sha not in heads and any(sha in commits for commits in below)

    def _known(self, branch: str | None, sha: str | None) -> None:
        """Refuse a question about a branch or a commit whose checks no case holds.

        Raises:
            ServiceError: The real GitHub has checks there.
        """
        heads = {check.sha for check in self._rows()}
        other = sha and sha not in heads and self.store.sha(sha) and not self._never_head(sha)
        if branch in {"main", MAIN} or other:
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

    def find(self, query: Query, workflow: str = "") -> list[Item]:
        """
        Returns:
            Each run of a workflow, or of all, that the filters of a query leave. The newest is
            first.

        Raises:
            ServiceError: The real GitHub has runs that no case holds.
        """
        _only(query, RUN_FILTERS)
        branch, sha, event = query.get("branch"), query.get("head_sha"), query.get("event")
        rows = self._of(workflow) if workflow else list(self._rows())
        daily = {row.item["pr"]["head"] for row in rows} == {"main"}
        if not daily:
            self._known(branch, sha)
        own = "schedule" if daily else "pull_request"
        if (daily or not (branch or sha)) and (not rows or event not in {None, own}):
            raise ServiceError(501, f"the runs of {event or 'the repository'} {NOT_SERVED}")
        wanted = {"event": event, "head_branch": branch, "head_sha": sha}
        state = query.get("status")
        return [
            run
            for run in map(self._run, rows)
            if all(text in {None, run[name]} for name, text in wanted.items())
            and state in {None, run["status"], run["conclusion"]}
        ]

    def _runs(self, query: Query, workflow: str = "") -> Item:
        rows = self.find(query, workflow)
        return {"total_count": len(rows), "workflow_runs": page(rows, query)}

    def _run(self, check: Check) -> Item:
        job, number = self._shown(check), check.item.get("number")
        same = ("name", "status", "conclusion", "run_attempt", "head_sha", "head_branch")
        return {
            "id": check.row["run"],
            **{name: job[name] for name in same},
            "display_title": check.item["title"],
            "event": "pull_request" if number else "schedule",
            "created_at": job["started_at"],
            "run_started_at": job["started_at"],
            "updated_at": job["started_at"],
            "html_url": f"{views.WEB}/actions/runs/{check.run}",
            "pull_requests": [{"number": number}] if number else [],
        }

    def run(self, run: str) -> Item:
        """
        Returns:
            One workflow run.

        Raises:
            ServiceError: No check has this run.
        """
        for check in self._all():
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
        found = [self._shown(check) for check in self._all() if check.run == run]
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
        for check in self._all():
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
        logs = next(check.item["pr"]["logs"] for check in self._all() if check.job == job)
        end = f"##[error]{FAILED}" if shown["conclusion"] == "failure" else "Job completed"
        return str(logs.get(job, f"{shown['name']}\n{end}\n"))

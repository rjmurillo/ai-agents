"""The fake GitHub of the judge cases: real pages of checks, review threads, and job logs.

The fake of the loop proof shows one fixed green check. The judge must find a red one on a
later page, so this adds what a case needs and leaves the finished proof as it was.
"""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from functools import partial
from http import HTTPStatus
from threading import Thread
from typing import TYPE_CHECKING, override

from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.fields import pick
from scripts.factory.loop_proof.fake_github.graphql import Field, GraphQL
from scripts.factory.loop_proof.fake_github.rest import Handler, Query, Rest
from scripts.factory.loop_proof.fake_github.server import Server
from scripts.factory.loop_proof.fake_github.store import (
    NOT_SERVED,
    SLUG,
    Item,
    ServiceError,
    Store,
    Value,
)
from scripts.factory.loop_proof.judge_actions import WHOLE, Actions, link, page, workflow_file
from scripts.factory.loop_proof.judge_gaps import not_served
from scripts.factory.loop_proof.judge_parts import REQUIRED
from scripts.factory.loop_proof.judge_threads import find_node, reviews, thread_node

if TYPE_CHECKING:
    from collections.abc import Generator

    from scripts.factory.loop_proof.fake_github.graphql import Root
    from scripts.factory.loop_proof.sandbox import Sandbox

#: The flags of ``gh run list``, and the filter of the REST API that each one stands for.
RUN_FILTERS = {
    "--branch": "branch", "--commit": "head_sha", "--event": "event", "--status": "status",
}  # fmt: skip
#: The fields of a job in ``gh run view --json jobs``, and their names in the REST API.
JOB_FIELDS = {
    "completedAt": "completed_at", "conclusion": "conclusion", "databaseId": "id", "name": "name",
    "startedAt": "started_at", "status": "status", "steps": "steps", "url": "html_url",
}  # fmt: skip
#: The bucket of each state, from ``pkg/cmd/pr/checks/aggregate.go`` of ``gh`` 2.108.0.
BUCKETS = {
    "action_required": "fail",
    "cancelled": "cancel",
    "failure": "fail",
    "neutral": "skipping",
    "pending": "pending",
    "skipped": "skipping",
    "stale": "pending",
    "success": "pass",
    "timed_out": "fail",
}
PASSED = {"SUCCESS", "SKIPPED", "NEUTRAL"}
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):? #(\d+)", re.IGNORECASE)
#: The endpoints of the shared fake whose fixed answer is not true for a case.
UNTRUE = ("/rulesets", "/actions/workflows/[^/]+/runs")


class Page(views.Connection):
    """A part of a longer connection."""

    whole = 0
    end = 0


class Checks(views.Connection):
    """All checks of a head. A GraphQL call gets one page, and ``gh --json`` gets all."""

    def __call__(self, args: Item) -> Page:
        start = int(args.get("after") or 0)
        page = Page(self[start : start + int(args.get("first") or 100)])
        page.whole, page.end = len(self), start + len(page)
        return page


def check_node(row: Item) -> Item:
    """
    Returns:
        One check run as GraphQL shows it.
    """
    name = str(row["name"])
    path = f"/{SLUG}/actions/workflows/{workflow_file(row)}"
    workflow = {"name": name, "resourcePath": path}
    run = {"databaseId": row["run"], "runAttempt": 1, "event": "pull_request", "workflow": workflow}
    return {
        **views.check_run(),
        **row,
        "databaseId": row["id"],
        "workflowName": name,
        "detailsUrl": link(row),
        "checkSuite": {"workflowRun": run},
    }


def rollup(pull: Item) -> Item:
    """
    Returns:
        The state of all checks of a pull request.
    """
    states = {row["conclusion"] for row in pull["checks"]}
    state = "FAILURE" if "FAILURE" in states else "PENDING" if "" in states else "SUCCESS"
    return {"state": state, "contexts": Checks(check_node(row) for row in pull["checks"])}


def merge_state(pull: Item) -> str:
    """
    Returns:
        What GitHub says about a pull request without a conflict.
    """
    red = [row for row in pull["checks"] if row["conclusion"] not in PASSED]
    opened = any(not thread["isResolved"] for thread in pull["threads"])
    if opened or any(row["isRequired"] for row in red):
        return "BLOCKED"
    return "UNSTABLE" if red else "CLEAN"


class JudgeGraphQL(GraphQL):
    """Adds the checks, the pages of checks, and the review threads of a case."""

    @override
    def roots(self) -> dict[str, Root]:
        def several(args: Item) -> list[Item]:
            return [find_node(self, {"id": name}) for name in args.get("ids") or ()]

        return {**super().roots(), "node": partial(find_node, self), "nodes": several}

    @override
    def node(self, item: Item) -> Item:
        node = super().node(item)
        del node["timelineItems"]  # the events of a case are in the REST API only
        if not item["pr"]:
            closers = [i for i in self.store.items() if i["pr"] and self._closes(i, item)]
            links = views.Connection(views.reference(i) for i in closers)
            return {**node, "closedByPullRequestsReferences": links}
        issues = [i for i in self.store.items() if not i["pr"] and self._closes(item, i)]
        links = views.Connection(views.reference(i) for i in issues)
        pull = item["pr"]
        threads = views.Connection(thread_node(t, item["created_at"]) for t in pull["threads"])
        commits = [row["commit"] for row in node["commits"]]
        for commit in commits:
            if commit["oid"] in pull.get("old_heads", ()):
                del commit["statusCheckRollup"]  # a case holds the checks of the head only
            else:
                commit["statusCheckRollup"] = None  # it went up below the head
        commits[-1]["statusCheckRollup"] = rollup(pull)
        read = {"commit": {"oid": commits[-1]["oid"]}}
        seen = views.Connection({**row, **read} for row in reviews(item))
        if node["mergeStateStatus"] == "CLEAN":
            node["mergeStateStatus"] = merge_state(pull)
        node |= {"reviews": seen, "latestReviews": seen, "reviewThreads": threads}
        return {**node, "statusCheckRollup": rollup(pull), "closingIssuesReferences": links}

    @staticmethod
    def _closes(pull: Item, issue: Item) -> bool:
        return str(issue["number"]) in CLOSES.findall(pull["body"])

    @override
    def _repository(self, args: Item) -> Item:
        shown = super()._repository(args)
        find = shown["object"]

        def found(given: Item) -> Item | None:
            node: Item | None = find(given)
            if node is None:
                return None
            pulls = [item for item in self.store.items() if item["pr"]]
            tested = [i["pr"] for i in pulls if self.store.head_sha(i) == node["oid"]]
            del node["statusCheckRollup"]
            if node["oid"] == self.store.sha("main"):
                return {**node, "statusCheckRollup": self._green()}
            return {**node, "statusCheckRollup": rollup(tested[-1])} if tested else node

        return {**shown, "object": found, "ref": self._ref}

    def _green(self) -> Item:
        rows = {r["name"]: r for i in self.store.items() if i["pr"] for r in i["pr"]["checks"]}
        green = [{**row, "status": "COMPLETED", "conclusion": "SUCCESS"} for row in rows.values()]
        return rollup({"checks": green})

    def _ref(self, args: Item) -> Item | None:
        """Show a branch. Each check that a case has is green on its newest commit.

        Returns:
            The branch, or nothing when it does not exist.
        """
        name = str(args["qualifiedName"])
        node = views.commit_node(self.store, name)
        if node is None:
            return None
        node["statusCheckRollup"] = self._green()
        history = views.Connection([dict(node)])
        return {"name": name.rpartition("/")[2], "target": {**node, "history": history}}

    @override
    def _connection(self, rows: views.Connection, fields: list[Field]) -> Item:
        if isinstance(rows, Page):
            whole = {
                "totalCount": rows.whole,
                "pageInfo": {"hasNextPage": rows.end < rows.whole, "endCursor": str(rows.end)},
                "nodes": list(rows),
            }
            return self._cut(whole, fields)
        return super()._connection(rows, fields)


class JudgeRest(Rest):
    """Adds the required checks, the check runs, and the job logs of a case."""

    def __init__(self, store: Store) -> None:
        super().__init__(store)
        self.actions = Actions(store)
        home = f"repos/{SLUG}"
        own: list[tuple[str, Handler]] = [
            *self.actions.routes(home),
            (f"{home}/commits/([^/]+)/status", self._status_of),
            (f"{home}/rules/branches/main", self._rules),
            (rf"{home}/pulls/(\d+)/comments", self._review_comments),
            (rf"{home}/pulls/(\d+)/reviews", self._reviews),
        ]
        shared = [route for route in self.routes if not route[1].endswith(UNTRUE)]
        self.routes = [*(("GET", path, handler) for path, handler in own), *shared]

    @override
    def call(self, method: str, endpoint: str, fields: Item) -> Value:
        path = endpoint.partition("?")[0].strip("/").replace("{owner}/{repo}", SLUG)
        known = {m for m, p, _ in self.routes if re.fullmatch(p, path, re.IGNORECASE)}
        if not known:
            # A plain 404 would read as an answer of GitHub, and hide a gap of this fake.
            raise ServiceError(501, f"{method} {path} {NOT_SERVED}")
        return super().call(method, endpoint, fields)

    @staticmethod
    @override
    def _page(rows: list[Value], query: Query) -> list[Value]:
        return page(rows, query)

    def _status_of(self, _: Query, ref: str) -> Item:
        # No case uses the older commit status. The real GitHub then says the same.
        return {"sha": self._commit({}, ref)["sha"], "state": "pending", "statuses": []}

    @staticmethod
    def _rules(_: Query) -> list[Item]:
        checks = [{"context": name} for name in REQUIRED]
        return [
            {"type": "required_status_checks", "parameters": {"required_status_checks": checks}},
            {"type": "pull_request", "parameters": {"required_review_thread_resolution": True}},
        ]

    @override
    def _pull(self, query: Query, number: str) -> Item:
        shown = super()._pull(query, number)
        if shown["mergeable_state"] == "clean":
            pull = self.store.item(number, pull=True)["pr"]
            shown["mergeable_state"] = merge_state(pull).lower()
        return shown

    @override
    def _files(self, query: Query, number: str) -> list[Item]:
        item = self.store.item(number, pull=True)
        span = f"{item['pr']['base_sha']}...{self.store.head_sha(item)}"
        rows = []
        for row in super()._files(query, number):
            patch = self.store.git("diff", span, "--", row["filename"]).partition("\n@@")[2]
            rows.append({**row, "patch": f"@@{patch}"})
        return rows

    def _reviews(self, _: Query, number: str) -> list[Item]:
        item = self.store.item(number, pull=True)
        return [
            {
                "id": row["databaseId"],
                "user": row["author"],
                "state": row["state"],
                "body": row["body"],
                "submitted_at": row["submittedAt"],
            }
            for row in reviews(item)
        ]

    def _review_comments(self, _: Query, number: str) -> list[Item]:
        item = self.store.item(number, pull=True)
        rows = [thread_node(row, item["created_at"]) for row in item["pr"]["threads"]]
        return [
            {
                "id": comment["databaseId"],
                "user": comment["author"],
                "path": row["path"],
                "line": row["line"],
                "body": comment["body"],
                "created_at": comment["createdAt"],
                "html_url": comment["url"],
            }
            for row in rows
            for comment in row["comments"]
        ]


def _pages(pair: str) -> bool:
    return pair.partition("=")[0] in {"per_page", "page"}


class JudgeGh(Gh):
    """The ``gh`` of a case."""

    def __init__(self, store: Store) -> None:
        super().__init__(store)
        rest = JudgeRest(store)
        self.rest, self.actions = rest, rest.actions
        self.graphql = JudgeGraphQL(store, rest.search)
        #: The exit code of a command that worked and still reports a problem.
        self.code = 0

    @override
    def run(self, call: Call) -> tuple[int, str, str]:
        self.code = 0
        flag = not_served(call.args)
        if flag:
            return 1, "", f"gh {' '.join(call.args[:2])}: {flag} {NOT_SERVED}\n"
        code, out, err = super().run(call)
        return code or self.code, out, err

    @override
    def _api(self, call: Call, options: Options) -> tuple[int, str, str]:
        code, out, err = super()._api(call, options)
        if code == 0 and options.words[0].endswith("/logs"):
            # A log is plain text, not JSON.
            out = str(json.loads(out))
        return code, out, err

    @override
    def _answer(self, call: Call, options: Options) -> Value:
        if "--paginate" in options.flags and options.words[0] != "graphql":
            path, _, query = options.words[0].partition("?")
            kept = [part for part in query.split("&") if part and not _pages(part)]
            options.words[0] = f"{path}?{'&'.join([*kept, f'per_page={WHOLE}'])}"
            if (options.one("--method") or "").upper() == "GET":
                for name in ("--raw-field", "--field"):
                    pairs = options.flags[name]
                    options.flags[name] = [pair for pair in pairs if not _pages(pair)]
        return super()._answer(call, options)

    @override
    def _pr_checks(self, options: Options, call: Call) -> str:
        pull = self._number(options, call, pull=True)["pr"]
        needed = "--required" in options.flags
        rows = [(row, (row["conclusion"] or "pending").lower()) for row in pull["checks"]]
        rows = [(row, state) for row, state in rows if row["isRequired"] or not needed]
        buckets = {BUCKETS[state] for _, state in rows}
        if "--watch" in options.flags and "pending" in buckets:
            raise ServiceError(501, f"gh pr checks --watch on a waiting check {NOT_SERVED}")
        names = options.many("--json")
        if not names:
            # The real ``gh`` ends with these codes, but never with ``--json``.
            self.code = 1 if "fail" in buckets else 8 if "pending" in buckets else 0
            # The text calls a cancelled check ``fail``, but it does not change the exit code.
            words = {**BUCKETS, "cancelled": "fail"}
            return "\n".join(f"{r['name']}\t{words[s]}\t1m\t{link(r)}\t" for r, s in rows)
        full = [
            {
                **check_node(r),
                "state": "IN_PROGRESS" if s == "pending" else s.upper(),
                "bucket": BUCKETS[s],
                "link": link(r),
                "workflow": r["name"],
                "event": "pull_request",
                "description": "",
            }
            for r, s in rows
        ]
        return json.dumps([pick(row, names, "pr checks") for row in full])

    def _run_view(self, options: Options, _: Call) -> str:
        job = options.one("--job")
        if not job and not options.words:
            raise ServiceError(400, "run or job ID required when not running interactively")
        run = str(self.actions.job(job)["run_id"]) if job else options.words[0].rpartition("/")[2]
        jobs = [self.actions.job(job)] if job else self.actions.jobs(run)
        if not {"--log", "--log-failed"}.isdisjoint(options.flags):
            return self._logs(jobs, failed="--log-failed" in options.flags)
        rows = [{name: row[field] for name, field in JOB_FIELDS.items()} for row in jobs]
        shown = {**self._run(self.actions.run(run)), "jobs": rows}
        names = options.many("--json")
        return json.dumps(pick(shown, names, "run view") if names else shown)

    def _logs(self, jobs: list[Item], *, failed: bool) -> str:
        for job in jobs:
            if job["status"] != "completed":
                name = f"job {job['id']} is still in progress"
                raise ServiceError(400, f"{name}; logs will be available when it is complete")
        wanted = [job for job in jobs if job["conclusion"] == "failure" or not failed]
        return "".join(self.actions.log(str(job["id"])) for job in wanted)

    @staticmethod
    def _run(found: Item) -> Item:
        return {
            "databaseId": found["id"],
            "headSha": found["head_sha"],
            "headBranch": found["head_branch"],
            "event": found["event"],
            "name": found["name"],
            "workflowName": found["name"],
            "displayTitle": found["display_title"],
            "status": found["status"],
            "conclusion": found["conclusion"] or "",
            "createdAt": found["created_at"],
            "startedAt": found["run_started_at"],
            "updatedAt": found["updated_at"],
            "url": found["html_url"],
            "attempt": found["run_attempt"],
        }

    @override
    def _run_list(self, options: Options, _: Call) -> str:
        given = [name for name in RUN_FILTERS if name in options.flags]
        query = {RUN_FILTERS[name]: options.one(name) or "" for name in given}
        workflow = options.one("--workflow") or ""
        try:
            found = [self._run(run) for run in self.actions.find(query, workflow)]
        except ServiceError as exc:
            if exc.status != HTTPStatus.NOT_FOUND:
                raise
            # The real ``gh`` 2.108.0 gave these two messages on 2027-01-02.
            text = f"could not find any workflows named {workflow}"
            if workflow.isdecimal() or workflow.endswith((".yml", ".yaml")):
                text = f"HTTP 404: workflow {workflow} not found on the default branch"
            raise ServiceError(404, text) from exc
        found = found[: int(options.one("--limit") or 20)]
        names = options.many("--json")
        if names:
            return json.dumps([pick(run, names, "run list") for run in found])
        first = ("status", "conclusion", "displayTitle", "workflowName", "headBranch", "event")
        rows = [[*(run[name] for name in first), run["databaseId"]] for run in found]
        ends = [["1m", run["createdAt"]] for run in found]
        return "\n".join(
            "\t".join(map(str, [*row, *end])) for row, end in zip(rows, ends, strict=True)
        )


@contextmanager
def serving(box: Sandbox) -> Generator[Store]:
    """Serve the fake GitHub of a case while the block runs.

    Yields:
        The live store.
    """
    server = Server(box.link, box.store(), box.calls)
    server.gh = JudgeGh(server.gh.store)
    Thread(target=partial(server.serve_forever, poll_interval=0.05), daemon=True).start()
    try:
        yield server.gh.store
    finally:
        server.shutdown()
        server.server_close()

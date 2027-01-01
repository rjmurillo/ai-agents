"""The fake GitHub of the judge cases: real pages of checks, review threads, and job logs.

The fake of the loop proof shows one fixed green check. The judge must find a red one on a
later page, so this adds what a case needs and leaves the finished proof as it was.
"""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from functools import partial
from threading import Thread
from typing import TYPE_CHECKING, override

from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.graphql import Field, GraphQL
from scripts.factory.loop_proof.fake_github.rest import Handler, Query, Rest
from scripts.factory.loop_proof.fake_github.server import Server
from scripts.factory.loop_proof.fake_github.store import SLUG, Item, ServiceError, Store, Value
from scripts.factory.loop_proof.judge_parts import REQUIRED

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable

    from scripts.factory.loop_proof.sandbox import Sandbox

NOT_SERVED = "is not served by this host"
BUCKETS = {"success": "pass", "skipped": "skipping", "failure": "fail", "pending": "pending"}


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


def link(row: Item) -> str:
    """
    Returns:
        The address of the job behind a check.
    """
    return f"{views.WEB}/actions/runs/{row['run']}/job/{row['id']}"


def check_node(row: Item) -> Item:
    """
    Returns:
        One check run as GraphQL shows it.
    """
    name = str(row["name"])
    workflow = {"name": name, "resourcePath": f"/actions/workflows/{row['run']}.yml"}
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


def thread_node(row: Item) -> Item:
    """
    Returns:
        One review thread as GraphQL shows it.
    """
    moment = "2027-01-01T00:00:00Z"
    comment = {
        "id": "PRRC_1",
        "databaseId": 8001,
        "body": row["body"],
        "author": {"login": "reviewer-bot"},
        "path": row["path"],
        "url": f"{views.WEB}/pull/1#discussion_r8001",
        "createdAt": moment,
        "updatedAt": moment,
        "isMinimized": False,
    }
    place = {"line": 40, "startLine": None, "originalLine": 40, "diffSide": "RIGHT"}
    state = {"isOutdated": False, "resolvedBy": None}
    return {**row, **place, **state, "comments": views.Connection([comment])}


class JudgeGraphQL(GraphQL):
    """Adds the checks, the pages of checks, and the review threads of a case."""

    @override
    def node(self, item: Item) -> Item:
        node = super().node(item)
        if item["pr"]:
            node["statusCheckRollup"] = rollup(item["pr"])
            node["reviewThreads"] = views.Connection(map(thread_node, item["pr"]["threads"]))
            newest = node["commits"][-1]["commit"]
            newest["statusCheckRollup"] = rollup(item["pr"])
        return node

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
            return {**node, "statusCheckRollup": rollup(tested[-1])} if tested else node

        return {**shown, "object": found, "ref": self._ref}

    def _ref(self, args: Item) -> Item | None:
        """Show a branch. Each check that a case has is green on its newest commit.

        Returns:
            The branch, or nothing when it does not exist.
        """
        name = str(args["qualifiedName"])
        node = views.commit_node(self.store, name)
        if node is None:
            return None
        rows = {r["name"]: r for i in self.store.items() if i["pr"] for r in i["pr"]["checks"]}
        green = [{**row, "status": "COMPLETED", "conclusion": "SUCCESS"} for row in rows.values()]
        node["statusCheckRollup"] = rollup({"checks": green})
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
        home = f"repos/{SLUG}"
        own: list[tuple[str, Handler]] = [
            (f"{home}/commits/([^/]+)/check-runs", self._runs_of),
            (f"{home}/commits/([^/]+)/status", self._status_of),
            (f"{home}/rules/branches/main", self._rules),
            (rf"{home}/pulls/(\d+)/comments", self._review_comments),
            (rf"{home}/actions/jobs/(\d+)/logs", self.log),
            (rf"{home}/(?:actions/jobs|check-runs)/(\d+)", self._job),
            (rf"{home}/check-runs/(\d+)/annotations", self._none),
            (rf"{home}/actions/runs/(\d+)/artifacts", self._artifacts),
            (rf"{home}/actions/runs/(\d+)/pending_deployments", self._none),
            (rf"{home}/actions/runs/(\d+)(?:/attempts/1)?/jobs", self.jobs),
            (rf"{home}/actions/runs/(\d+)(?:/attempts/1)?", self.run),
        ]
        self.routes = [*(("GET", path, handler) for path, handler in own), *self.routes]

    @override
    def call(self, method: str, endpoint: str, fields: Item) -> Value:
        path = endpoint.partition("?")[0].strip("/").replace("{owner}/{repo}", SLUG)
        known = (re.fullmatch(p, path, re.IGNORECASE) for m, p, _ in self.routes if m == method)
        if not any(known):
            # A plain 404 would read as an answer of GitHub, and hide a gap of this fake.
            raise ServiceError(501, f"{method} {path} {NOT_SERVED}")
        return super().call(method, endpoint, fields)

    def _pulls(self) -> Iterable[Item]:
        return (item["pr"] for item in self.store.items() if item["pr"])

    @staticmethod
    def _shown(row: Item) -> Item:
        ended = row["status"] == "COMPLETED"
        return {
            "id": row["id"],
            "name": row["name"],
            "status": row["status"].lower(),
            "conclusion": row["conclusion"].lower() if ended else None,
            "html_url": link(row),
            "run_id": row["run"],
            "run_attempt": 1,
            "steps": [],
        }

    def _runs_of(self, query: Query, ref: str) -> Item:
        sha = self._commit({}, ref)["sha"]
        rows = [
            self._shown(row)
            for item in self.store.items()
            if item["pr"] and self.store.head_sha(item) == sha
            for row in item["pr"]["checks"]
        ]
        return {"total_count": len(rows), "check_runs": self._page(rows, query)}

    def _status_of(self, _: Query, ref: str) -> Item:
        return {"sha": self._commit({}, ref)["sha"], "state": "pending", "statuses": []}

    @staticmethod
    def _rules(_: Query) -> list[Item]:
        checks = [{"context": name} for name in REQUIRED]
        return [
            {"type": "required_status_checks", "parameters": {"required_status_checks": checks}},
            {"type": "pull_request", "parameters": {"required_review_thread_resolution": True}},
        ]

    def _review_comments(self, _: Query, number: str) -> list[Item]:
        rows = self.store.item(number, pull=True)["pr"]["threads"]
        return [{"id": 1, "path": row["path"], "body": row["body"]} for row in rows]

    def log(self, _: Query, job: str) -> str:
        """
        Returns:
            The log of a job.

        Raises:
            ServiceError: The case keeps no log for this job.
        """
        logs = [pull["logs"][job] for pull in self._pulls() if job in pull["logs"]]
        if not logs:
            raise ServiceError(404, "Not Found")
        return str(logs[0])

    def jobs(self, _: Query, run: str) -> Item:
        """
        Returns:
            The jobs of a run.
        """
        rows = [r for pull in self._pulls() for r in pull["checks"] if str(r["run"]) == run]
        return {"total_count": len(rows), "jobs": [self._shown(row) for row in rows]}

    @staticmethod
    def _none(_: Query, _number: str) -> list[Item]:
        return []

    @staticmethod
    def _artifacts(_: Query, _run: str) -> Item:
        return {"total_count": 0, "artifacts": []}

    def _job(self, _: Query, job: str) -> Item:
        for pull in self._pulls():
            for row in pull["checks"]:
                if str(row["id"]) == job:
                    return self._shown(row)
        raise ServiceError(404, "Not Found")

    def run(self, _: Query, run: str) -> Item:
        """
        Returns:
            One workflow run.

        Raises:
            ServiceError: No check has this run.
        """
        for item in self.store.items():
            for row in item["pr"]["checks"] if item["pr"] else []:
                if str(row["run"]) == run:
                    head = {"head_sha": self.store.head_sha(item), "event": "pull_request"}
                    return {**self._shown(row), **head, "id": row["run"]}
        raise ServiceError(404, "Not Found")


class JudgeGh(Gh):
    """The ``gh`` of a case."""

    def __init__(self, store: Store) -> None:
        super().__init__(store)
        self.judge_rest = self.rest = JudgeRest(store)
        self.graphql = JudgeGraphQL(store, self.rest.search)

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
            options.words[0] = re.sub(r"[?&](?:per_page|page)=\d+", "", options.words[0])
        return super()._answer(call, options)

    @override
    def _pr_checks(self, options: Options, call: Call) -> str:
        pull = self._number(options, call, pull=True)["pr"]
        rows = [(row, (row["conclusion"] or "pending").lower()) for row in pull["checks"]]
        names = options.many("--json")
        if not names:
            return "\n".join(f"{r['name']}\t{BUCKETS[s]}\t1m\t{link(r)}" for r, s in rows)
        full = [
            {**check_node(r), "state": s.upper(), "bucket": BUCKETS[s], "link": link(r)}
            for r, s in rows
        ]
        return json.dumps([{name: row.get(name) for name in names} for row in full])

    def _run_view(self, options: Options, _: Call) -> str:
        run = options.words[0].rpartition("/")[2] if options.words else "0"
        jobs = self.judge_rest.jobs({}, run)["jobs"]
        if {"--log", "--log-failed"} & set(options.flags):
            first = next((str(row["id"]) for row in jobs), "")
            return self.judge_rest.log({}, options.one("--job") or first)
        found = self.judge_rest.run({}, run)
        shown = {
            "databaseId": found["id"],
            "jobs": jobs,
            "headSha": found["head_sha"],
            "event": found["event"],
            "name": found["name"],
            "workflowName": found["name"],
            "status": found["status"],
            "conclusion": found["conclusion"],
            "url": found["html_url"],
            "attempt": 1,
        }
        names = options.many("--json")
        return json.dumps({name: shown.get(name) for name in names} if names else shown)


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

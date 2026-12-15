"""Derived objects for the gh stub: checks, review threads, and the PR payloads.

`Model` is the full sandbox view. Each layer adds objects built from the one below:
`Checks` (runs, jobs, logs), `Threads` (comments and threads), `Model` (PR payloads).
"""

from __future__ import annotations

import re
from typing import Any

from gh_stub_args import Json
from gh_stub_io import Console
from gh_stub_store import VIEWER, StubError, conn, evaluate_ci, ts


class Checks(Console):
    """Check runs, jobs, and logs derived from the CI result."""

    def run_url(self, sha: str) -> str:
        return f"https://github.com/{self.repo}/actions/runs/{int(sha[:7], 16)}"

    def check_run(self, sha: str | None = None) -> dict[str, Any]:
        sha = sha or self.head
        rid, ok, link, nm = int(sha[:7], 16), self.ok(sha), self.run_url(sha), self.check_name
        return {
            "__typename": "CheckRun",
            "id": rid + 1,
            "databaseId": rid + 1,
            "name": nm,
            "status": "COMPLETED",
            "conclusion": "SUCCESS" if ok else "FAILURE",
            "state": "SUCCESS" if ok else "FAILURE",
            "bucket": "pass" if ok else "fail",
            "detailsUrl": link,
            "link": link,
            "workflowName": nm,
            "workflow": nm,
            "description": "",
            "event": "pull_request",
            "startedAt": ts(40),
            "completedAt": ts(50),
        }

    def rest_check(self, sha: str) -> dict[str, Any]:
        row, ci = self.check_run(sha), evaluate_ci(self.root, sha)
        out = {
            "title": self.check_name,
            "summary": "passed" if ci["passed"] else "failed",
            "text": ci["log"],
        }
        return row | {
            "status": "completed",
            "conclusion": row["conclusion"].lower(),
            "head_sha": sha,
            "html_url": row["detailsUrl"],
            "details_url": row["detailsUrl"],
            "output": out,
        }

    def rollup(self, sha: str) -> dict[str, Any]:
        run = {
            "databaseId": int(sha[:7], 16),
            "runAttempt": 1,
            "event": "pull_request",
            "workflow": {"name": self.check_name},
        }
        node = {**self.check_run(sha), "isRequired": True, "checkSuite": {"workflowRun": run}}
        return {"state": "SUCCESS" if self.ok(sha) else "FAILURE", "contexts": conn([node])}

    def job_obj(self, sha: str) -> dict[str, Any]:
        rid, res = int(sha[:7], 16), "success" if self.ok(sha) else "failure"
        step = {
            "name": f"Run {self.check_name}",
            "number": 1,
            "status": "completed",
            "conclusion": res,
        }
        return {
            "id": rid + 2,
            "databaseId": rid + 2,
            "run_id": rid,
            "name": self.check_name,
            "status": "completed",
            "conclusion": res,
            "steps": [step],
            "head_sha": sha,
            "html_url": self.run_url(sha),
        }

    def run_obj(self, sha: str) -> dict[str, Any]:
        rid, url, res = (
            int(sha[:7], 16),
            self.run_url(sha),
            "success" if self.ok(sha) else "failure",
        )
        return {
            "databaseId": rid,
            "id": rid,
            "status": "completed",
            "conclusion": res,
            "headSha": sha,
            "head_sha": sha,
            "headBranch": self.ref,
            "head_branch": self.ref,
            "name": self.check_name,
            "workflowName": self.check_name,
            "event": "pull_request",
            "url": url,
            "html_url": url,
            "createdAt": ts(40),
            "created_at": ts(40),
            "updatedAt": ts(50),
            "run_attempt": 1,
            "displayTitle": self.p["title"],
            "jobs": [self.job_obj(sha)],
        }

    def sha_for_run(self, rid: int) -> str:
        for sha in [self.head, *(p.stem for p in (self.root / "state" / "ci").glob("*.json"))]:
            if sha and int(sha[:7], 16) == rid:
                return sha
        raise StubError("Not Found", 404)

    def log_text(self, sha: str, failed_only: bool = False) -> str:
        ci = evaluate_ci(self.root, sha)
        pre = f"{self.check_name}\tRun {self.check_name}\t"
        return (
            ""
            if failed_only and ci["passed"]
            else "\n".join(pre + ln for ln in ci["log"].splitlines())
        )


class Threads(Checks):
    """Review threads and comments from the recorded state and the store."""

    def add_reply(
        self, tid: str | None, body: str, to: int | None, path: Json = None, line: Json = None
    ) -> dict[str, Any]:
        item = self.new_item(
            "replies", thread_id=tid, in_reply_to=to, body=body, author=VIEWER, path=path, line=line
        )
        return next(c for t in self.threads() for c in t["comments"] if c["id"] == item["id"])

    def threads(self) -> list[dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i, c in enumerate(self.state.get("comments", [])):
            out[f"PRRT_{c['id']}"] = {
                "id": f"PRRT_{c['id']}",
                "path": c["path"],
                "line": c["line"],
                "comments": [{**c, "reply_to": None, "seq": i + 1}],
            }
        for j, r in enumerate(self.store["replies"]):
            t = out.setdefault(
                r["thread_id"],
                {
                    "id": r["thread_id"],
                    "path": r.get("path"),
                    "line": r.get("line"),
                    "comments": [],
                },
            )
            t["comments"].append(
                {
                    **r,
                    "path": t["path"],
                    "line": t["line"],
                    "reply_to": r["in_reply_to"],
                    "seq": 100 + j,
                }
            )
        return [{**t, "resolved": t["id"] in self.store["resolved"]} for t in out.values()]

    def thread_by_id(self, tid: Json) -> dict[str, Any]:
        found = [t for t in self.threads() if t["id"] == tid]
        if not found:
            raise StubError(f"Could not resolve to a node with the global id of '{tid}'")
        return found[0]

    def thread_of(self, cid: int) -> dict[str, Any]:
        for t in self.threads():
            if any(c["id"] == cid for c in t["comments"]):
                return t
        raise StubError("Not Found", 404)

    def one_comment(self, cid: int) -> dict[str, Any]:
        return next(c for c in self.thread_of(cid)["comments"] if c["id"] == cid)

    def all_comments(self) -> list[dict[str, Any]]:
        return sorted((c for t in self.threads() for c in t["comments"]), key=lambda c: c["seq"])

    def rest_comment(self, c: dict[str, Any]) -> dict[str, Any]:
        cid, when, api = c["id"], ts(c["seq"]), f"https://api.github.com/repos/{self.repo}"
        out = {
            "id": cid,
            "node_id": f"PRRC_{cid}",
            "body": c["body"],
            "path": c["path"],
            "line": c["line"],
            "original_line": c["line"],
            "side": "RIGHT",
            "commit_id": self.head,
            "original_commit_id": self.pr.get("initial_head_sha"),
            "user": {"login": c["author"]},
            "pull_request_review_id": 770001,
            "html_url": f"{self.url}#discussion_r{cid}",
            "url": f"{api}/pulls/comments/{cid}",
            "created_at": when,
            "updated_at": when,
            "diff_hunk": f"@@ -{c['line']},1 +{c['line']},1 @@",
        }
        return {**out, "in_reply_to_id": c["reply_to"]} if c["reply_to"] else out

    def gql_comment(self, c: dict[str, Any]) -> dict[str, Any]:
        cid, when = c["id"], ts(c["seq"])
        return {
            "id": f"PRRC_{cid}",
            "databaseId": cid,
            "fullDatabaseId": str(cid),
            "body": c["body"],
            "path": c["path"],
            "line": c["line"],
            "originalLine": c["line"],
            "createdAt": when,
            "updatedAt": when,
            "author": {"login": c["author"]},
            "outdated": False,
            "url": f"{self.url}#discussion_r{cid}",
            "replyTo": {"id": f"PRRC_{c['reply_to']}"} if c["reply_to"] else None,
            "pullRequestReview": {"id": "PRR_1"},
            "diffHunk": f"@@ -{c['line']},1 +{c['line']},1 @@",
        }

    def gql_thread(self, t: dict[str, Any], query: str = "") -> dict[str, Any]:
        nodes, done = [self.gql_comment(c) for c in t["comments"]], t["resolved"]
        out = {
            "id": t["id"],
            "isResolved": done,
            "isOutdated": False,
            "isCollapsed": False,
            "path": t["path"],
            "line": t["line"],
            "originalLine": t["line"],
            "startLine": None,
            "diffSide": "RIGHT",
            "subjectType": "LINE",
            "comments": conn(nodes),
            "resolvedBy": {"login": VIEWER} if done else None,
        }
        for alias, which in re.findall(r"(\w+)\s*:\s*comments\(\s*(first|last)\b", query):
            out[alias] = conn(nodes[:1] if which == "first" else nodes[-1:], len(nodes))
        return out

    def unresolved(self) -> list[dict[str, Any]]:
        return [t for t in self.threads() if not t["resolved"]]


class Model(Threads):
    """Recorded state, the store, and the objects derived from them."""

    def merge_state(self) -> str:
        return "UNSTABLE" if not self.ci["passed"] else "BLOCKED" if self.unresolved() else "CLEAN"

    def gh_pr(self) -> dict[str, Any]:
        p, done = self.p, self.merged
        revs = [
            {
                "id": f"PRR_{r['id']}",
                "databaseId": r["id"],
                "author": {"login": VIEWER},
                "body": r["body"],
                "state": r["state"],
                "submittedAt": ts(200 + i),
                "commit": {"oid": self.head},
            }
            for i, r in enumerate(self.store["reviews"])
        ]
        cmts = [
            {
                "id": f"IC_{c['id']}",
                "databaseId": c["id"],
                "author": {"login": VIEWER},
                "body": c["body"],
                "createdAt": ts(300 + i),
                "url": f"{self.url}#issuecomment-{c['id']}",
            }
            for i, c in enumerate(self.store["pr_comments"])
        ]
        add, dele = sum(f["additions"] for f in self.files), sum(f["deletions"] for f in self.files)
        auto = (
            {"enabledBy": {"login": VIEWER}, "mergeMethod": "SQUASH"}
            if self.store["auto_merge"]
            else None
        )
        return {
            "number": self.n,
            "id": f"PR_{self.n}",
            "title": p["title"],
            "body": p["body"],
            "state": self.pr_state,
            "isDraft": False,
            "url": self.url,
            "author": {"login": self.pr.get("author", "")},
            "headRefName": self.ref,
            "headRefOid": self.head,
            "baseRefName": self.default,
            "baseRefOid": self.base,
            "headRepository": {"name": self.name},
            "headRepositoryOwner": {"login": self.owner},
            "labels": [],
            "reviewRequests": [],
            "reviews": revs,
            "latestReviews": revs,
            "reviewDecision": "CHANGES_REQUESTED" if self.unresolved() else "APPROVED",
            "commits": self.commits,
            "additions": add,
            "deletions": dele,
            "changedFiles": len(self.files),
            "files": [{k: f[k] for k in ("path", "additions", "deletions")} for f in self.files],
            "mergeable": "MERGEABLE",
            "mergeStateStatus": self.merge_state(),
            "statusCheckRollup": [self.check_run()],
            "autoMergeRequest": auto,
            "mergedAt": ts(400) if done else None,
            "mergedBy": {"login": VIEWER} if done else None,
            "mergeCommit": {"oid": self.head} if done else None,
            "createdAt": ts(),
            "updatedAt": ts(1),
            "comments": cmts,
            "closed": self.pr_state != "OPEN",
            "merged": done,
            "maintainerCanModify": False,
        }

    def repo_obj(self) -> dict[str, Any]:
        url = f"https://github.com/{self.repo}"
        return {
            "name": self.name,
            "owner": {"login": self.owner},
            "nameWithOwner": self.repo,
            "full_name": self.repo,
            "defaultBranchRef": {"name": self.default},
            "default_branch": self.default,
            "url": url,
            "html_url": url,
            "isPrivate": False,
            "private": False,
            "squashMergeAllowed": True,
            "allow_squash_merge": True,
            "squash_merge_commit_message": "COMMIT_MESSAGES",
            "id": 5151,
        }

    def rest_pr(self) -> dict[str, Any]:
        g = self.gh_pr()
        end = {
            "label": f"{self.owner}:{self.ref}",
            "repo": {"full_name": self.repo, "name": self.name},
        }
        api = f"https://api.github.com/repos/{self.repo}/pulls/{self.n}"
        return g | {
            "id": self.n + 1000,
            "node_id": g["id"],
            "state": "open" if g["state"] == "OPEN" else "closed",
            "user": g["author"],
            "html_url": self.url,
            "url": api,
            "created_at": ts(),
            "updated_at": ts(1),
            "head": {**end, "ref": self.ref, "sha": self.head},
            "base": {**end, "ref": self.default, "sha": self.base},
            "merged_at": g["mergedAt"],
            "mergeable": True,
            "mergeable_state": g["mergeStateStatus"].lower(),
            "draft": False,
            "merge_commit_sha": self.head if g["merged"] else None,
            "comments": len(g["comments"]),
            "review_comments": len(self.all_comments()),
            "requested_reviewers": [],
        }

    def gql_pr(self, query: str = "") -> dict[str, Any]:
        last, g = len(self.commits) - 1, self.gh_pr()
        nodes = [
            {
                "commit": {
                    **c,
                    "checkSuites": conn([]),
                    "statusCheckRollup": self.rollup(self.head) if i == last else None,
                }
            }
            for i, c in enumerate(self.commits)
        ]
        return g | {
            "comments": conn(g["comments"]),
            "reviews": conn(g["reviews"]),
            "reviewThreads": conn([self.gql_thread(t, query) for t in self.threads()]),
            "reviewRequests": {"nodes": [], "totalCount": 0},
            "closingIssuesReferences": {"nodes": []},
            "commits": conn(nodes),
        }


def state_matches(state: str, want: str) -> bool:
    return want == "all" or state == want.upper() or (want == "closed" and state == "MERGED")


def edit_pr(s: Model, body: dict[str, Any]) -> None:
    def go(st: dict[str, Any]) -> None:
        st.update({k: body[k] for k in ("title", "body") if k in body})
        st["pr_state"] = str(body.get("state", st["pr_state"])).upper()
        st["edits"].append({"kind": "pr.edit", **body})

    s.mutate(go)

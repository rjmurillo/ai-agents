"""The PR payloads of the gh stub.

`Model` is the full sandbox view. Each layer adds objects built from the one below:
`Checks` (runs, jobs, logs), `Threads` (comments and threads), `Model` (PR payloads).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .gh_stub_store import VIEWER, conn, ts
from .gh_stub_threads import Threads

if TYPE_CHECKING:
    from .gh_stub_args import Doc


class Model(Threads):
    """Recorded state, the store, and the objects derived from them."""

    def merge_state(self) -> str:
        return "UNSTABLE" if not self.ci["passed"] else "BLOCKED" if self.unresolved() else "CLEAN"

    def gh_pr(self) -> Doc:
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

    def repo_obj(self) -> Doc:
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

    def rest_pr(self) -> Doc:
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

    def gql_pr(self, query: str = "") -> Doc:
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


def edit_pr(s: Model, body: Doc) -> None:
    def go(st: Doc) -> None:
        st.update({k: body[k] for k in ("title", "body") if k in body})
        st["pr_state"] = str(body.get("state", st["pr_state"])).upper()
        st["edits"].append({"kind": "pr.edit", **body})

    s.mutate(go)

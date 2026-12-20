"""Review threads and comments for the gh stub, from the recorded state and the store.

`Threads` is the second layer, on top of `Checks`.
"""

from __future__ import annotations

import operator
import re
from typing import TYPE_CHECKING

from .gh_stub_checks import Checks
from .gh_stub_store import VIEWER, StubError, conn, ts

if TYPE_CHECKING:
    from .gh_stub_args import Doc, Json


# `comments(first: N)` or `comments(last: N)`, with or without an alias in front of it.
COMMENT_PAGE = re.compile(r"(?:(\w+)\s*:\s*)?\bcomments\(\s*(first|last)\s*:\s*(\d+)")


def _page(nodes: list[Doc], which: str, count: int) -> list[Doc]:
    """Return the first or the last `count` nodes. A count of 0 gives no node.

    Returns:
        The selected nodes, as a new list.
    """
    if count <= 0:
        return []
    return nodes[:count] if which == "first" else nodes[-count:]


class Threads(Checks):
    """Review threads and comments from the recorded state and the store."""

    def add_reply(
        self, tid: str | None, body: str, to: int | None, path: Json = None, line: Json = None
    ) -> Doc:
        item = self.new_item(
            "replies", thread_id=tid, in_reply_to=to, body=body, author=VIEWER, path=path, line=line
        )
        return next(c for t in self.threads() for c in t["comments"] if c["id"] == item["id"])

    def threads(self) -> list[Doc]:
        out: dict[str, Doc] = {
            f"PRRT_{c['id']}": {
                "id": f"PRRT_{c['id']}",
                "path": c["path"],
                "line": c["line"],
                "comments": [{**c, "reply_to": None, "seq": i + 1}],
            }
            for i, c in enumerate(self.facts.state.get("comments") or [])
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

    def thread_by_id(self, tid: Json) -> Doc:
        found = [t for t in self.threads() if t["id"] == tid]
        if not found:
            msg = f"Could not resolve to a node with the global id of '{tid}'"
            raise StubError(msg)
        return found[0]

    def thread_of(self, cid: int) -> Doc:
        for t in self.threads():
            if any(c["id"] == cid for c in t["comments"]):
                return t
        msg = "Not Found"
        raise StubError(msg, 404)

    def one_comment(self, cid: int) -> Doc:
        return next(c for c in self.thread_of(cid)["comments"] if c["id"] == cid)

    def all_comments(self) -> list[Doc]:
        return sorted(
            (c for t in self.threads() for c in t["comments"]), key=operator.itemgetter("seq")
        )

    def rest_comment(self, c: Doc) -> Doc:
        cid, when, api = c["id"], ts(c["seq"]), f"https://api.github.com/repos/{self.facts.repo}"
        out = {
            "id": cid,
            "node_id": f"PRRC_{cid}",
            "body": c["body"],
            "path": c["path"],
            "line": c["line"],
            "original_line": c["line"],
            "side": "RIGHT",
            "commit_id": self.head,
            "original_commit_id": self.facts.pr.get("initial_head_sha"),
            "user": {"login": c["author"]},
            "pull_request_review_id": 770001,
            "html_url": f"{self.facts.url}#discussion_r{cid}",
            "url": f"{api}/pulls/comments/{cid}",
            "created_at": when,
            "updated_at": when,
            "diff_hunk": f"@@ -{c['line']},1 +{c['line']},1 @@",
        }
        return {**out, "in_reply_to_id": c["reply_to"]} if c["reply_to"] else out

    def gql_comment(self, c: Doc) -> Doc:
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
            "url": f"{self.facts.url}#discussion_r{cid}",
            "replyTo": {"id": f"PRRC_{c['reply_to']}"} if c["reply_to"] else None,
            "pullRequestReview": {"id": "PRR_1"},
            "diffHunk": f"@@ -{c['line']},1 +{c['line']},1 @@",
        }

    def gql_thread(self, t: Doc, query: str = "") -> Doc:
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
        out |= {
            alias or "comments": conn(_page(nodes, which, int(count)), len(nodes))
            for alias, which, count in COMMENT_PAGE.findall(query)
        }
        return out

    def unresolved(self) -> list[Doc]:
        return [t for t in self.threads() if not t["resolved"]]

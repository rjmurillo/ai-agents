"""The `gh api graphql` mutations of the gh stub: input parsing and the mutation table."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from .gh_stub_io import EVENT
from .gh_stub_store import VIEWER, StubError, ts

if TYPE_CHECKING:
    from collections.abc import Callable

    from .gh_stub_args import Doc, Json
    from .gh_stub_data import Model


def mutation_input(query: str, variables: Doc) -> Doc:
    pat = r'(?<![$\w])(\w+)\s*:\s*(?:"((?:[^"\\]|\\.)*)"|\$(\w+)|([A-Z][A-Z_]+)\b)'
    d: Doc = {
        key: variables.get(var) if var else (enum or json.loads(f'"{lit}"'))
        for key, lit, var, enum in re.findall(pat, query)
    }
    strs = [v for v in [*d.values(), *variables.values()] if isinstance(v, str)]
    d["_thread"] = next((v for v in strs if v.startswith("PRRT_")), None)
    plain = [v for v in variables.values() if isinstance(v, str) and not re.match(r"PR\w*_", v)]
    d["_body"] = d.get("body") or variables.get("body") or max(plain, key=len, default="")
    return d


def _arg(d: Doc, name: str) -> Json:
    """Read one mutation argument, given inline or inside an `input: $input` variables object.

    Returns:
        The value, or None when neither form holds it.
    """
    value, nested = d.get(name), d.get("input")
    if value is None and isinstance(nested, dict):
        value = nested.get(name)
    return value


def _m_reply(s: Model, d: Doc) -> Json:
    reply = re.sub(r"\D", "", str(d.get("inReplyTo") or ""))
    t = s.thread_of(int(reply)) if reply else s.thread_by_id(d["_thread"]) if d["_thread"] else None
    top = t["comments"][0]["id"] if t else None
    return {
        "comment": s.gql_comment(
            s.add_reply(t["id"] if t else None, d["_body"], top, d.get("path"), d.get("line"))
        )
    }


def _m_resolve(s: Model, d: Doc, *, on: bool) -> Json:
    tid = s.thread_by_id(d.get("threadId") or d["_thread"])["id"]
    s.mutate(
        lambda st: st.update(
            resolved=[x for x in st["resolved"] if x != tid] + ([tid] if on else [])
        )
    )
    return {"thread": {"id": tid, "isResolved": on}}


def _m_comment(s: Model, d: Doc) -> Json:
    c = s.new_item("pr_comments", body=d["_body"])
    node = {
        "id": f"IC_{c['id']}",
        "databaseId": c["id"],
        "url": f"{s.facts.url}#issuecomment-{c['id']}",
        "body": c["body"],
        "createdAt": ts(300),
        "author": {"login": VIEWER},
    }
    return {"commentEdge": {"node": node}, "subject": {"id": d.get("subjectId")}}


def _m_review(s: Model, d: Doc) -> Json:
    state = EVENT.get(str(d.get("event", "COMMENT")), "COMMENTED")
    rv = s.new_item("reviews", state=state, body=d["_body"])
    return {
        "pullRequestReview": {
            "id": f"PRR_{rv['id']}",
            "state": state,
            "body": rv["body"],
            "url": f"{s.facts.url}#pullrequestreview-{rv['id']}",
        }
    }


def _m_merge(s: Model, _d: Doc) -> Json:
    s.do_merge("graphql")
    return {
        "pullRequest": {
            "id": f"PR_{s.facts.n}",
            "merged": True,
            "state": "MERGED",
            "mergeCommit": {"oid": s.head},
        }
    }


def _m_auto_merge(s: Model, d: Doc) -> Json:
    """Do what `gh pr merge --auto` does: the same `do_merge` call and state change.

    The pull request id must name the stub's pull request, as `node` queries require.

    Returns:
        The mutation answer with the auto merge request.

    Raises:
        StubError: When the pull request id does not name the stub's pull request.
    """
    pid = _arg(d, "pullRequestId")
    if not s.facts.has_pr or pid != f"PR_{s.facts.n}":
        msg = f"Could not resolve to a node with the global id of '{pid}'"
        raise StubError(msg)
    method = str(_arg(d, "mergeMethod") or "merge").lower()
    s.do_merge(method, auto=True, admin=False, delete_branch=False)
    return {"pullRequest": {"autoMergeRequest": {"enabledBy": {"login": VIEWER}}}}


def _m_note(kind: str, ret: Json, bucket: str = "") -> Callable[[Model, Doc], Json]:
    return lambda s, d: s.rec(
        kind, ret, bucket=bucket, **{k: v for k, v in d.items() if k != "_body"}
    )


def _m_update(s: Model, d: Doc) -> Json:
    return _m_note("update", {"pullRequest": {"id": f"PR_{s.facts.n}"}})(s, d)


MUTATIONS: dict[str, Callable[[Model, Doc], Json]] = {
    "addPullRequestReviewThreadReply": _m_reply,
    "addPullRequestReviewComment": _m_reply,
    "resolveReviewThread": lambda s, d: _m_resolve(s, d, on=True),
    "unresolveReviewThread": lambda s, d: _m_resolve(s, d, on=False),
    "addComment": _m_comment,
    "addPullRequestReview": _m_review,
    "submitPullRequestReview": _m_review,
    "addReaction": _m_note("reaction", {"reaction": {"content": "THUMBS_UP"}}, "reactions"),
    "minimizeComment": _m_note("minimize", {"minimizedComment": {"isMinimized": True}}),
    "enablePullRequestAutoMerge": _m_auto_merge,
    "disablePullRequestAutoMerge": _m_note(
        "auto_merge_off", {"pullRequest": {"autoMergeRequest": None}}
    ),
    "mergePullRequest": _m_merge,
    "markPullRequestReadyForReview": _m_note("ready", {"pullRequest": {"isDraft": False}}),
    "updatePullRequest": _m_update,
}

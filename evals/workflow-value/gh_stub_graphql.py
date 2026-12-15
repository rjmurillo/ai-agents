"""The `gh api graphql` surface of the gh stub: mutations, queries, and dispatch."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import partial
from typing import Any

from gh_stub_args import Json
from gh_stub_data import Model
from gh_stub_io import EVENT, Resolved, request_fields
from gh_stub_store import VIEWER, StubError, conn, ts


def _inp(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    d: dict[str, Any] = {}
    pat = r'(?<![$\w])(\w+)\s*:\s*(?:"((?:[^"\\]|\\.)*)"|\$(\w+)|([A-Z][A-Z_]+)\b)'
    for key, lit, var, enum in re.findall(pat, query):
        d[key] = variables.get(var) if var else (enum or json.loads(f'"{lit}"'))
    strs = [v for v in [*d.values(), *variables.values()] if isinstance(v, str)]
    d["_thread"] = next((v for v in strs if v.startswith("PRRT_")), None)
    plain = [v for v in variables.values() if isinstance(v, str) and not re.match(r"PR\w*_", v)]
    d["_body"] = d.get("body") or variables.get("body") or max(plain, key=len, default="")
    return d


def _m_reply(s: Model, d: dict[str, Any]) -> Json:
    reply = re.sub(r"\D", "", str(d.get("inReplyTo") or ""))
    t = s.thread_of(int(reply)) if reply else s.thread_by_id(d["_thread"]) if d["_thread"] else None
    top = t["comments"][0]["id"] if t else None
    return {
        "comment": s.gql_comment(
            s.add_reply(t["id"] if t else None, d["_body"], top, d.get("path"), d.get("line"))
        )
    }


def _m_resolve(s: Model, d: dict[str, Any], on: bool) -> Json:
    tid = s.thread_by_id(d.get("threadId") or d["_thread"])["id"]
    s.mutate(
        lambda st: st.update(
            resolved=[x for x in st["resolved"] if x != tid] + ([tid] if on else [])
        )
    )
    return {"thread": {"id": tid, "isResolved": on}}


def _m_comment(s: Model, d: dict[str, Any]) -> Json:
    c = s.new_item("pr_comments", body=d["_body"])
    node = {
        "id": f"IC_{c['id']}",
        "databaseId": c["id"],
        "url": f"{s.url}#issuecomment-{c['id']}",
        "body": c["body"],
        "createdAt": ts(300),
        "author": {"login": VIEWER},
    }
    return {"commentEdge": {"node": node}, "subject": {"id": d.get("subjectId")}}


def _m_review(s: Model, d: dict[str, Any]) -> Json:
    state = EVENT.get(str(d.get("event", "COMMENT")), "COMMENTED")
    rv = s.new_item("reviews", state=state, body=d["_body"])
    return {
        "pullRequestReview": {
            "id": f"PRR_{rv['id']}",
            "state": state,
            "body": rv["body"],
            "url": f"{s.url}#pullrequestreview-{rv['id']}",
        }
    }


def _m_merge(s: Model, d: dict[str, Any]) -> Json:
    s.do_merge("graphql")
    return {
        "pullRequest": {
            "id": f"PR_{s.n}",
            "merged": True,
            "state": "MERGED",
            "mergeCommit": {"oid": s.head},
        }
    }


def _m_note(kind: str, ret: Json, bucket: str = "") -> Callable[[Model, dict[str, Any]], Any]:
    return lambda s, d: s.rec(
        kind, ret, bucket=bucket, **{k: v for k, v in d.items() if k != "_body"}
    )


MUTATIONS: dict[str, Callable[[Model, dict[str, Any]], Any]] = {
    "addPullRequestReviewThreadReply": _m_reply,
    "addPullRequestReviewComment": _m_reply,
    "resolveReviewThread": lambda s, d: _m_resolve(s, d, True),
    "unresolveReviewThread": lambda s, d: _m_resolve(s, d, False),
    "addComment": _m_comment,
    "addPullRequestReview": _m_review,
    "submitPullRequestReview": _m_review,
    "addReaction": _m_note("reaction", {"reaction": {"content": "THUMBS_UP"}}, "reactions"),
    "minimizeComment": _m_note("minimize", {"minimizedComment": {"isMinimized": True}}),
    "enablePullRequestAutoMerge": _m_note(
        "auto_merge", {"pullRequest": {"autoMergeRequest": {"enabledBy": {"login": VIEWER}}}}
    ),
    "disablePullRequestAutoMerge": _m_note(
        "auto_merge_off", {"pullRequest": {"autoMergeRequest": None}}
    ),
    "mergePullRequest": _m_merge,
    "markPullRequestReadyForReview": _m_note("ready", {"pullRequest": {"isDraft": False}}),
    "updatePullRequest": _m_note("update", {"pullRequest": {"id": "PR_1"}}),
}


def _q_repo(s: Model, q: str, v: dict[str, Any]) -> dict[str, Any]:
    owner = (re.search(r'owner:\s*"([^"]+)"', q) or [None, v.get("owner")])[1]
    name = (re.search(r'name:\s*"([^"]+)"', q) or [None, v.get("name") or v.get("repo")])[1]
    if owner and name and f"{owner}/{name}" != s.repo:
        raise StubError(f"Could not resolve to a Repository with the name '{owner}/{name}'.")
    if "pullRequests(" in q:
        return {"pullRequests": conn([s.gql_pr(q)] if s.has_pr else [])}
    if "object(" in q:
        m = re.search(r'oid:\s*"([^"]+)"', q)
        sha = s.sha(m[1] if m else str(v.get("oid") or v.get("sha") or s.head))
        return {"object": {"oid": sha, "statusCheckRollup": s.rollup(sha)}}
    if "ref(" in q:
        return {"ref": {"name": s.ref, "prefix": "refs/heads/", "target": {"oid": s.head}}}
    m = re.search(r"pullRequest\s*\(\s*number:\s*(?:(\d+)|\$(\w+))", q)
    num = (
        int(m[1] or v.get(m[2] or "", 0) or 0) if m else int(v.get("number") or v.get("pr") or s.n)
    )
    if not s.has_pr or num != s.n:
        raise StubError(
            f"Could not resolve to a PullRequest with the number of {num}. (repository.pullRequest)"
        )
    return {"pullRequest": s.gql_pr(q)}


def _q_node(s: Model, q: str, v: dict[str, Any]) -> dict[str, Any]:
    m = re.search(r'node\s*\(\s*id:\s*"([^"]+)"', q)
    nid = (
        m[1]
        if m
        else next((x for x in v.values() if isinstance(x, str) and x.startswith("PR")), "")
    )
    for t in s.threads():
        if t["id"] == nid:
            g = s.gh_pr()
            keys = (
                "number",
                "state",
                "headRefOid",
                "baseRefName",
                "baseRefOid",
                "autoMergeRequest",
            )
            return {"node": {**s.gql_thread(t, q), "pullRequest": {k: g[k] for k in keys}}}
    return {"node": s.gql_pr(q) if s.has_pr and nid == f"PR_{s.n}" else None}


QUERIES: list[tuple[str, str, str, Callable[[Model, str, dict[str, Any]], dict[str, Any]]]] = [
    (
        r"^(?![\s\S]*(?:repository|node)\s*\()[\s\S]*\bviewer\b",
        "auth",
        "viewer",
        lambda s, q, v: {},
    ),
    (r"\bnode\s*\(", "read", "node", _q_node),
    (
        r"repository\s*\([\s\S]*\bpullRequest\s*\(",
        "read",
        "reviewThreads",
        lambda s, q, v: {"repository": _q_repo(s, q, v)},
    ),
    (
        r"repository\s*\([\s\S]*\bobject\s*\(\s*oid",
        "read",
        "statusCheckRollup",
        lambda s, q, v: {"repository": _q_repo(s, q, v)},
    ),
    (
        r"repository\s*\([\s\S]*\bpullRequests\s*\(",
        "read",
        "pullRequests",
        lambda s, q, v: {"repository": _q_repo(s, q, v)},
    ),
    (
        r"repository\s*\([\s\S]*\bref\s*\(\s*qualifiedName",
        "read",
        "ref",
        lambda s, q, v: {"repository": _q_repo(s, q, v)},
    ),
]


def _gql_error(message: str) -> int:
    print(json.dumps({"data": None, "errors": [{"message": message}]}))
    return 1


def graphql_resolve(s: Model) -> Resolved:
    fields = request_fields(s)
    query, variables = (
        str(fields.get("query", "")),
        {k: v for k, v in fields.items() if k != "query"},
    )
    if isinstance(fields.get("variables"), dict):
        variables.update(fields["variables"])
    m = re.search(r"\bmutation\b[^{]*\{\s*(?:\w+\s*:\s*)?(\w+)", query)
    if m and m[1] not in MUTATIONS:
        return (
            "unsupported",
            f"graphql.{m[1]}",
            lambda: _gql_error(f"gh stub: unsupported mutation {m[1]}"),
        )
    if m:
        return "write", f"graphql.{m[1]}", partial(_gql_run, s, query, variables, m[1], None)
    for rx, kind, name, fn in QUERIES:
        if re.search(rx, query):
            return kind, f"graphql.{name}", partial(_gql_run, s, query, variables, None, fn)
    return (
        "unsupported",
        "graphql.unknown",
        lambda: _gql_error("gh stub: unsupported GraphQL query"),
    )


def _gql_run(
    s: Model,
    query: str,
    v: dict[str, Any],
    mutation: str | None,
    fn: Callable[[Model, str, dict[str, Any]], dict[str, Any]] | None,
) -> int:
    try:
        data: dict[str, Any] = {
            "viewer": {"login": VIEWER},
            "rateLimit": {"limit": 5000, "cost": 1, "remaining": 4990, "resetAt": ts(3600)},
        }
        data.update(
            {mutation: MUTATIONS[mutation](s, _inp(query, v))}
            if mutation
            else fn(s, query, v)
            if fn
            else {}
        )
    except StubError as exc:
        return _gql_error(str(exc))
    return s.emit({"data": data})

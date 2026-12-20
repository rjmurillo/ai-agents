"""The `gh api graphql` surface of the gh stub: queries and dispatch."""

from __future__ import annotations

import json
import re
from functools import partial
from typing import TYPE_CHECKING

from .gh_stub_io import Resolved, request_fields
from .gh_stub_mutations import MUTATIONS, mutation_input
from .gh_stub_store import VIEWER, StubError, conn, ts

if TYPE_CHECKING:
    from collections.abc import Callable

    from .gh_stub_args import Doc
    from .gh_stub_data import Model


def _repo_prs(s: Model, q: str, _v: Doc) -> Doc:
    return {"pullRequests": conn([s.gql_pr(q)] if s.facts.has_pr else [])}


def _repo_object(s: Model, q: str, v: Doc) -> Doc:
    m = re.search(r'oid:\s*"([^"]+)"', q)
    sha = s.sha(m[1] if m else str(v.get("oid") or v.get("sha") or s.head))
    return {"object": {"oid": sha, "statusCheckRollup": s.rollup(sha)}}


def _repo_ref(s: Model, _q: str, _v: Doc) -> Doc:
    return {"ref": {"name": s.facts.ref, "prefix": "refs/heads/", "target": {"oid": s.head}}}


_REPO_FIELDS: list[tuple[str, Callable[[Model, str, Doc], Doc]]] = [
    ("pullRequests(", _repo_prs),
    ("object(", _repo_object),
    ("ref(", _repo_ref),
]


def _q_repo(s: Model, q: str, v: Doc) -> Doc:
    owner = (re.search(r'owner:\s*"([^"]+)"', q) or [None, v.get("owner")])[1]
    name = (re.search(r'name:\s*"([^"]+)"', q) or [None, v.get("name") or v.get("repo")])[1]
    if owner and name and f"{owner}/{name}" != s.facts.repo:
        msg = f"Could not resolve to a Repository with the name '{owner}/{name}'."
        raise StubError(msg)
    for marker, field in _REPO_FIELDS:
        if marker in q:
            return field(s, q, v)
    m = re.search(r"pullRequest\s*\(\s*number:\s*(?:(\d+)|\$(\w+))", q)
    num = (
        int(m[1] or v.get(m[2] or "") or 0)
        if m
        else int(v.get("number") or v.get("pr") or s.facts.n)
    )
    if not s.facts.has_pr or num != s.facts.n:
        msg = (
            f"Could not resolve to a PullRequest with the number of {num}. (repository.pullRequest)"
        )
        raise StubError(msg)
    return {"pullRequest": s.gql_pr(q)}


def _q_node(s: Model, q: str, v: Doc) -> Doc:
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
    return {"node": s.gql_pr(q) if s.facts.has_pr and nid == f"PR_{s.facts.n}" else None}


QUERIES: list[tuple[str, str, str, Callable[[Model, str, Doc], Doc]]] = [
    (
        r"^(?![\s\S]*(?:repository|node)\s*\()[\s\S]*\bviewer\b",
        "auth",
        "viewer",
        lambda _s, _q, _v: {},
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
    v: Doc,
    mutation: str | None,
    fn: Callable[[Model, str, Doc], Doc] | None,
) -> int:
    try:
        data: Doc = {
            "viewer": {"login": VIEWER},
            "rateLimit": {"limit": 5000, "cost": 1, "remaining": 4990, "resetAt": ts(3600)},
        }
        data.update(
            {mutation: MUTATIONS[mutation](s, mutation_input(query, v))}
            if mutation
            else fn(s, query, v)
            if fn
            else {}
        )
    except StubError as exc:
        return _gql_error(str(exc))
    return s.emit({"data": data})

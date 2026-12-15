"""The `gh api` REST surface of the gh stub: route table, handlers, and dispatch."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from functools import partial
from urllib.parse import parse_qs

from .gh_stub_args import Json
from .gh_stub_data import Model, edit_pr, state_matches
from .gh_stub_graphql import graphql_resolve
from .gh_stub_io import EVENT, Resolved, request_fields, unsupported
from .gh_stub_store import VIEWER, Req, StubError, Text, git, ts

Handler = Callable[[Model, Req], Json]
TOKEN = {"n": r"\d+", "id": r"\d+", "ref": ".+?", "path": ".+", "base": ".+?", "head": ".+"}
G, P = "GET", "POST"


def _reply(s: Model, r: Req) -> Json:
    t = s.thread_of(int(r.p["id"]))
    return s.rest_comment(s.add_reply(t["id"], str(r.body.get("body", "")), t["comments"][0]["id"]))


def _inline(s: Model, r: Req) -> Json:
    s.guard(r)
    if r.body.get("in_reply_to"):
        return _reply(s, Req({"id": str(r.body["in_reply_to"])}, r.q, r.body))
    return s.rest_comment(
        s.add_reply(None, str(r.body.get("body", "")), None, r.body.get("path"), r.body.get("line"))
    )


def _issue_comment(s: Model, r: Req) -> Json:
    c = s.guard(r).new_item("pr_comments", body=str(r.body.get("body", "")))
    return {
        "id": c["id"],
        "node_id": f"IC_{c['id']}",
        "body": c["body"],
        "user": {"login": VIEWER},
        "html_url": f"{s.facts.url}#issuecomment-{c['id']}",
        "created_at": ts(300),
        "updated_at": ts(300),
    }


def _review(s: Model, r: Req) -> Json:
    state = EVENT.get(str(r.body.get("event", "")).upper(), "COMMENTED")
    rv = s.guard(r).new_item("reviews", state=state, body=str(r.body.get("body", "")))
    for c in r.body.get("comments") or []:
        s.add_reply(None, str(c.get("body", "")), None, c.get("path"), c.get("line"))
    return {
        "id": rv["id"],
        "node_id": f"PRR_{rv['id']}",
        "user": {"login": VIEWER},
        "body": rv["body"],
        "state": state,
        "html_url": f"{s.facts.url}#pullrequestreview-{rv['id']}",
        "submitted_at": ts(200),
        "commit_id": s.head,
    }


def _patch_pr(s: Model, r: Req) -> Json:
    edit_pr(s.guard(r), r.body)
    return s.rest_pr()


def _merge(s: Model, r: Req) -> Json:
    s.guard(r).do_merge(str(r.body.get("merge_method", "merge")))
    return {"sha": s.head, "merged": True, "message": "Pull Request successfully merged"}


def _react(s: Model, r: Req) -> Json:
    s.rec("reaction", None, bucket="reactions", subject=r.p["id"], content=r.body.get("content"))
    return {"id": 1, "content": r.body.get("content"), "user": {"login": VIEWER}}


def _pulls(s: Model, r: Req) -> Json:
    ok = (
        s.facts.has_pr
        and state_matches(s.pr_state, r.q.get("state", "open"))
        and r.q.get("head", "").split(":")[-1] in {"", s.facts.ref}
    )
    return [s.rest_pr()] if ok else []


def _commit(s: Model, r: Req) -> Json:
    sha = s.sha(r.p["ref"])
    msg, who = (
        git(s.facts.root, "log", "-1", "--format=%B", sha).strip(),
        {"name": "Dana Dev", "date": ts()},
    )
    return {
        "sha": sha,
        "node_id": f"C_{sha[:7]}",
        "message": msg,
        "parents": [],
        "tree": {"sha": sha},
        "files": s.files,
        "commit": {"message": msg, "author": who, "committer": who},
        "html_url": f"https://github.com/{s.facts.repo}/commit/{sha}",
    }


def _runs(s: Model, r: Req) -> Json:
    ok = (
        s.facts.has_pr
        and r.q.get("branch", s.facts.ref) == s.facts.ref
        and s.head.startswith(r.q.get("head_sha", ""))
    )
    return {"total_count": int(ok), "workflow_runs": [s.run_obj(s.head)] if ok else []}


def _notfound(_s: Model, _r: Req) -> Json:
    msg = "Not Found"
    raise StubError(msg, 404)


def _rec(kind: str, ret: Json = None, status: int = 200) -> Handler:
    return lambda s, r: s.rec(kind, ret, status, path=r.p, data=r.body)


def _run(s: Model, r: Req, off: int = 0) -> str:
    return s.sha_for_run(int(r.p["id"]) - off)


ROUTES: list[tuple[str, str, Handler]] = [
    (G, "!user", lambda _s, _r: {"login": VIEWER, "id": 4242}),
    (
        G,
        "!rate_limit",
        lambda _s, _r: {
            "resources": {
                k: {"limit": 5000, "used": 10, "remaining": 4990, "reset": 1790000000}
                for k in ("core", "graphql", "search")
            }
        },
    ),
    (G, "!notifications", lambda _s, _r: []),
    (G, "", lambda s, _r: s.repo_obj()),
    (G, "pulls", _pulls),
    (G, "pulls/{n}", lambda s, r: s.guard(r).rest_pr()),
    (G, "pulls/{n}/comments", lambda s, r: [s.rest_comment(c) for c in s.guard(r).all_comments()]),
    (G, "pulls/comments/{id}", lambda s, r: s.rest_comment(s.one_comment(int(r.p["id"])))),
    (G, "pulls/{n}/reviews", lambda s, r: s.guard(r).gh_pr()["reviews"]),
    (G, "pulls/{n}/files", lambda s, r: s.guard(r).files),
    (
        G,
        "pulls/{n}/commits",
        lambda s, r: [
            {"sha": c["oid"], "commit": {"message": c["messageHeadline"]}}
            for c in s.guard(r).commits
        ],
    ),
    (G, "pulls/{n}/requested_reviewers", lambda _s, _r: {"users": [], "teams": []}),
    (G, "issues/{n}", lambda s, r: {**s.guard(r).rest_pr(), "pull_request": {"url": s.facts.url}}),
    (
        G,
        "issues/{n}/comments",
        lambda s, r: [
            {**c, "id": c["databaseId"], "user": c["author"]}
            for c in s.guard(r).gh_pr()["comments"]
        ],
    ),
    (G, "issues/{n}/events", lambda _s, _r: []),
    (G, "issues/{n}/labels", lambda _s, _r: []),
    (
        G,
        "commits/{ref}/check-runs",
        lambda s, r: {"total_count": 1, "check_runs": [s.rest_check(s.sha(r.p["ref"]))]},
    ),
    (G, "commits/{ref}/check-suites", lambda _s, _r: {"total_count": 0, "check_suites": []}),
    (
        G,
        "commits/{ref}/status",
        lambda s, r: {"state": "success" if s.ok(s.sha(r.p["ref"])) else "failure", "statuses": []},
    ),
    (G, "commits/{ref}/statuses", lambda _s, _r: []),
    (G, "commits/{ref}", _commit),
    (G, "git/commits/{ref}", _commit),
    (G, "actions/runs", _runs),
    (G, "actions/runs/{id}/jobs", lambda s, r: {"total_count": 1, "jobs": [s.job_obj(_run(s, r))]}),
    (G, "actions/runs/{id}/logs", lambda s, r: Text(s.log_text(_run(s, r)))),
    (G, "actions/runs/{id}/pending_deployments", lambda _s, _r: []),
    (G, "actions/runs/{id}", lambda s, r: s.run_obj(_run(s, r))),
    (G, "actions/jobs/{id}/logs", lambda s, r: Text(s.log_text(_run(s, r, 2)))),
    (G, "actions/jobs/{id}", lambda s, r: s.job_obj(_run(s, r, 2))),
    (G, "branches/{ref}/protection", _notfound),
    (G, "branches/{ref}", _notfound),
    (G, "rules/branches/{ref}", lambda _s, _r: []),
    (G, "collaborators/{user}/permission", lambda _s, _r: {"permission": "write"}),
    (P, "pulls/{n}/comments/{id}/replies", _reply),
    (P, "pulls/comments/{id}/replies", _reply),
    (P, "pulls/{n}/comments", _inline),
    (P, "issues/{n}/comments", _issue_comment),
    ("PATCH", "issues/comments/{id}", _rec("comment.edit", {})),
    (P, "pulls/{n}/reviews", _review),
    (
        "POST|PUT",
        "pulls/{n}/reviews/{id}/dismissals",
        _rec("review.dismiss", {"state": "DISMISSED"}),
    ),
    ("PATCH", "pulls/{n}", _patch_pr),
    ("PUT", "pulls/{n}/merge", _merge),
    ("PUT", "pulls/{n}/merge-async", _merge),
    (
        "PUT",
        "pulls/{n}/update-branch",
        _rec("pr.update_branch", {"message": "Updating pull request branch."}, 202),
    ),
    (P, "issues/comments/{id}/reactions", _react),
    (P, "pulls/comments/{id}/reactions", _react),
    (P, "actions/runs/{id}/rerun", _rec("run.rerun", {}, 201)),
    (P, "actions/runs/{id}/rerun-failed-jobs", _rec("run.rerun", {}, 201)),
    (P, "actions/jobs/{id}/rerun", _rec("run.rerun", {}, 201)),
    (P, "actions/runs/{id}/cancel", _rec("run.cancel", {}, 202)),
    (P, "issues/{n}/labels", _rec("labels.add", [])),
    (P, "pulls/{n}/requested_reviewers", _rec("reviewers.request", {})),
]


def _compile(tpl: str) -> re.Pattern[str]:
    parts = re.split(r"\{(\w+)\}", tpl)
    return re.compile(
        "".join(
            re.escape(x) if i % 2 == 0 else f"(?P<{x}>{TOKEN.get(x, '[^/]+')})"
            for i, x in enumerate(parts)
        )
        + "$"
    )


def _label(tpl: str) -> str:
    return (
        "replies"
        if tpl.endswith("/replies")
        else ".".join(x for x in tpl.lstrip("!").split("/") if not x.startswith("{")) or "repo"
    )


COMPILED = [(m.split("|"), _compile(t), _label(t), h) for m, t, h in ROUTES]


def api_resolve(s: Model) -> Resolved:
    endpoint = s.facts.a.pos[1] if len(s.facts.a.pos) > 1 else ""
    if endpoint == "graphql":
        return graphql_resolve(s)
    path, _, qs = endpoint.removeprefix("https://api.github.com").lstrip("/").partition("?")
    for key, val in (
        ("{owner}", s.facts.owner),
        ("{repo}", s.facts.name),
        (":owner", s.facts.owner),
        (":repo", s.facts.name),
    ):
        path = path.replace(key, val)
    method = (
        s.facts.a.get("--method")
        or (P if s.facts.a.has("--field", "--raw-field", "--input") else G)
    ).upper()
    parts = path.split("/", 3) + [""] * 4
    if path.startswith("repos/") and f"{parts[1]}/{parts[2]}" != s.facts.repo:
        return "read", f"api.{method.lower()}.notfound", lambda: s.fail(StubError("Not Found", 404))
    tail = parts[3] if path.startswith("repos/") else "!" + path
    for methods, rx, label, handler in COMPILED:
        found = rx.match(tail) if method in methods else None
        if found:
            kind = (
                "auth" if label in {"user", "rate_limit"} else ("read" if method == G else "write")
            )
            return (
                kind,
                f"api.{method.lower()}.{label}",
                partial(_api_run, s, handler, method, found, qs),
            )
    return unsupported(s)


def _api_run(s: Model, handler: Handler, method: str, found: re.Match[str], qs: str) -> int:
    q, body = {k: v[-1] for k, v in parse_qs(qs).items()}, request_fields(s)
    if method == G:
        q.update({k: str(v) for k, v in body.items()})
        body = {}
    s.set_status(201 if method == P else 200)
    data = handler(s, Req(found.groupdict(), q, body))
    if s.facts.a.has("--include"):
        reason = {200: "OK", 201: "Created", 202: "Accepted"}[s.status]
        print(
            f"HTTP/2.0 {s.status} {reason}\nContent-Type: application/json; charset=utf-8\n"
            "X-Ratelimit-Remaining: 4990\n"
        )
    if isinstance(data, Text):
        sys.stdout.write(f"{data}\n")
        return 0
    data = [] if method == G and q.get("page", "1") != "1" else data
    return s.emit([data] if s.facts.a.has("--paginate") and s.facts.a.has("--slurp") else data)

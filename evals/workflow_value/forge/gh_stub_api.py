"""The `gh api` REST surface of the gh stub: route matching and dispatch."""

from __future__ import annotations

import re
import sys
from functools import partial
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

from .gh_stub_graphql import graphql_resolve
from .gh_stub_io import Resolved, request_fields, unsupported
from .gh_stub_routes import ROUTES, G, Handler, P
from .gh_stub_store import Req, StubError, Text

if TYPE_CHECKING:
    from .gh_stub_data import Model

TOKEN = {"n": r"\d+", "id": r"\d+", "ref": ".+?", "path": ".+", "base": ".+?", "head": ".+"}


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

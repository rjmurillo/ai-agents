"""The mutable store of the gh stub: recorded state, writes, and git-derived PR facts.

`Store` loads the recorded state and records every write in `state/store.json`.
"""

from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

from .gh_stub_args import Args, Doc, Json
from .gh_stub_store import StubError, atomic_write, evaluate_ci, git, jload, locked, read_store, ts


class Store:
    """Recorded state and the mutable store, with the git-derived facts about the PR."""

    def __init__(self, root: Path, argv: list[str]) -> None:
        self.root, self.argv, self.a = root, argv, Args(argv)
        self.extra: Doc = {}
        self.status = 200
        self.state: Doc = jload(root / "state" / "state.json", {})
        self.store = read_store(root)
        self.repo: str = self.state.get("repo", "acme-labs/none")
        self.owner, self.name = self.repo.split("/", 1)
        self.pr: Doc = self.state.get("pr") or {}
        self.n, self.ref, self.base = (
            int(self.pr.get("number", 1)),
            self.pr.get("head_ref", ""),
            self.pr.get("base_sha", ""),
        )
        self.default: str = self.state.get("default_branch", "main")
        self.has_pr = bool(self.state.get("has_pr"))
        self.url = f"https://github.com/{self.repo}/pull/{self.n}"
        self.check_name: str = self.state.get("check_name", "tests")

    def mutate(self, fn: Json) -> Json:
        path = self.root / "state" / "store.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with locked(path):
            st = read_store(self.root)
            out = fn(st)
            atomic_write(path, json.dumps(st, indent=2))
            self.store = st
        return out

    def rec(
        self, kind: str, ret: Json = None, status: int = 200, bucket: str = "", **kw: Json
    ) -> Json:
        def go(st: Doc) -> None:
            st["edits"].append({"kind": kind, **kw})
            if bucket:
                st[bucket].append({"kind": kind, **kw})

        self.mutate(go)
        self.status = status
        return ret

    def new_item(self, key: str, **fields: Json) -> Json:
        def go(st: Doc) -> Json:
            ids = [x["id"] for k in ("replies", "pr_comments", "reviews") for x in st[k]]
            item = {"id": max([990000, *ids]) + 1, **fields}
            if key == "replies" and item["thread_id"] is None:
                item["thread_id"] = f"PRRT_{item['id']}"
            st[key].append(item)
            return item

        return self.mutate(go)

    def do_merge(self, method: str, **kw: Json) -> None:
        def go(st: Doc) -> None:
            st.update(merge_attempts=st["merge_attempts"] + 1, merged=True)
            st["edits"].append({"kind": "merge", "method": method, **kw})

        self.mutate(go)

    @property
    def p(self) -> Doc:
        return {**self.pr, **{k: self.store[k] for k in ("title", "body") if k in self.store}}

    @property
    def merged(self) -> bool:
        return bool(self.store["merged"])

    @property
    def pr_state(self) -> str:
        return "MERGED" if self.merged else str(self.store["pr_state"])

    @cached_property
    def head(self) -> str:
        return git(self.root, "rev-parse", f"refs/heads/{self.ref}").strip() or str(
            self.pr.get("initial_head_sha", "")
        )

    def sha(self, ref: str) -> str:
        found = git(self.root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()
        if not found:
            msg = "Not Found"
            raise StubError(msg, 404)
        return found

    @cached_property
    def files(self) -> list[Doc]:
        rows = []
        for line in git(self.root, "diff", "--numstat", f"{self.base}..{self.head}").splitlines():
            add, dele, path = line.split("\t", 2)
            a, d = (int(x) if x.isdigit() else 0 for x in (add, dele))
            rows.append(
                {
                    "path": path,
                    "filename": path,
                    "additions": a,
                    "deletions": d,
                    "changes": a + d,
                    "status": "modified",
                }
            )
        return rows

    @cached_property
    def commits(self) -> list[dict[str, str]]:
        out = git(
            self.root, "log", "--reverse", "--format=%H%x1f%s%x1f%aI", f"{self.base}..{self.head}"
        )
        keys = ("oid", "messageHeadline", "authoredDate")
        rows = [dict(zip(keys, ln.split("\x1f"), strict=False)) for ln in out.splitlines()]
        rows = rows or [dict(zip(keys, (self.head, self.p["title"], ts()), strict=False))]
        return [{**r, "committedDate": r["authoredDate"]} for r in rows]

    @cached_property
    def ci(self) -> Doc:
        return evaluate_ci(self.root, self.head)

    def ok(self, sha: str) -> bool:
        return bool(evaluate_ci(self.root, sha)["passed"])

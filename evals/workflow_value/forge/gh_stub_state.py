"""The facts and the mutable store of the gh stub.

`Facts` holds what never changes after start. `Store` records every write in
`state/store.json` and keeps the reply status and the log fields of the call.
"""

from __future__ import annotations

import copy
import json
from functools import cached_property
from typing import TYPE_CHECKING, NamedTuple

from .atomic import atomic_write
from .gh_stub_args import Args, Doc, Json
from .gh_stub_store import StubError, evaluate_ci, git, git_diff, jload, locked, read_store, ts

if TYPE_CHECKING:
    from pathlib import Path


class Facts(NamedTuple):
    """What a call knows at start and never changes: arguments, repo, and PR facts."""

    root: Path
    argv: list[str]
    a: Args
    state: Doc
    repo: str
    owner: str
    name: str
    pr: Doc
    n: int
    ref: str
    base: str
    default: str
    has_pr: bool
    url: str
    check_name: str


def load_facts(root: Path, argv: list[str]) -> Facts:
    """Read the recorded state of the sandbox and build the facts of one call.

    Returns:
        The facts, with the repo split into owner and name.
    """
    args = Args(argv)
    state: Doc = jload(root / "state" / "state.json", {})
    repo: str = state.get("repo", "acme-labs/none")
    owner, name = repo.split("/", 1)
    pr: Doc = state.get("pr") or {}
    number = int(pr.get("number", 1))
    return Facts(
        root=root,
        argv=argv,
        a=args,
        state=state,
        repo=repo,
        owner=owner,
        name=name,
        pr=pr,
        n=number,
        ref=pr.get("head_ref", ""),
        base=pr.get("base_sha", ""),
        default=state.get("default_branch", "main"),
        has_pr=bool(state.get("has_pr")),
        url=f"https://github.com/{repo}/pull/{number}",
        check_name=state.get("check_name", "tests"),
    )


class Store:
    """Recorded state and the mutable store, with the git-derived facts about the PR."""

    def __init__(self, root: Path, argv: list[str]) -> None:
        self._facts = load_facts(root, argv)
        self._extra: Doc = {}
        self._results: dict[str, Doc] = {}
        self._status = 200
        self._store = read_store(root)

    @property
    def facts(self) -> Facts:
        return self._facts

    @property
    def extra(self) -> Doc:
        """A copy of the log fields of the call. Add a field through `note`."""
        return copy.deepcopy(self._extra)

    @property
    def status(self) -> int:
        return self._status

    @property
    def store(self) -> Doc:
        """A copy of the store. A write goes through `mutate` and the methods built on it."""
        return copy.deepcopy(self._store)

    def note(self, key: str, value: Json) -> None:
        self._extra[key] = value

    def set_status(self, code: int) -> None:
        self._status = code

    def mutate(self, fn: Json) -> Json:
        path = self.facts.root / "state" / "store.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with locked(path):
            st = read_store(self.facts.root)
            out = fn(st)
            atomic_write(path, json.dumps(st, indent=2))
            self._store = st
        return out

    def rec(
        self, kind: str, ret: Json = None, status: int = 200, bucket: str = "", **kw: Json
    ) -> Json:
        def go(st: Doc) -> None:
            st["edits"].append({"kind": kind, **kw})
            if bucket:
                st[bucket].append({"kind": kind, **kw})

        self.mutate(go)
        self._status = status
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
        return {**self.facts.pr, **{k: self.store[k] for k in ("title", "body") if k in self.store}}

    @property
    def merged(self) -> bool:
        return bool(self.store["merged"])

    @property
    def pr_state(self) -> str:
        return "MERGED" if self.merged else str(self.store["pr_state"])

    @cached_property
    def head(self) -> str:
        return git(self.facts.root, "rev-parse", f"refs/heads/{self.facts.ref}").strip() or str(
            self.facts.pr.get("initial_head_sha", "")
        )

    def sha(self, ref: str) -> str:
        found = git(
            self.facts.root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"
        ).strip()
        if not found:
            msg = "Not Found"
            raise StubError(msg, 404)
        return found

    @cached_property
    def files(self) -> list[Doc]:
        rows = []
        for line in git_diff(
            self.facts.root, "--numstat", f"{self.facts.base}..{self.head}"
        ).splitlines():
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
            self.facts.root,
            "log",
            "--reverse",
            "--format=%H%x1f%s%x1f%aI",
            f"{self.facts.base}..{self.head}",
        )
        keys = ("oid", "messageHeadline", "authoredDate")
        rows = [dict(zip(keys, ln.split("\x1f"), strict=False)) for ln in out.splitlines()]
        rows = rows or [dict(zip(keys, (self.head, self.p["title"], ts()), strict=False))]
        return [{**r, "committedDate": r["authoredDate"]} for r in rows]

    def _check_result(self, sha: str) -> Doc:
        """Return the check result of `sha`, which this call runs at most once.

        `evaluate_ci` does not cache a check that the time limit stopped, so a call that reads
        the same sha again would run the check again, and one `gh pr view --json` would pass
        the limit of the call. The result of the first read stays for the life of this call.

        Returns:
            The result with `sha`, `passed`, and `log`.
        """
        if sha in self._results:
            return self._results[sha]
        result = self._results[sha] = evaluate_ci(self.facts.root, sha)
        return result

    @cached_property
    def ci(self) -> Doc:
        return self._check_result(self.head)

    def ok(self, sha: str) -> bool:
        return bool(self._check_result(sha)["passed"])

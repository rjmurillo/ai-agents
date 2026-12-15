"""Low-level state for the gh stub: files, git, CI evaluation, and the mutable store.

`Store` loads the recorded state and records every write in `state/store.json`.
The harness imports `read_log`, `read_store`, and `evaluate_ci` through `gh_stub`.
"""

from __future__ import annotations

import json
import os
import sys
import tarfile
import tempfile
import threading
import time
from collections import UserString
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import archive as archive_tool
from . import proc
from .gh_stub_args import Args, Doc, Json

if TYPE_CHECKING:
    from collections.abc import Generator

VIEWER = "eval-agent"
T0 = datetime(2026, 11, 2, 10, 0, 0, tzinfo=UTC)
PAGE = {"hasNextPage": False, "endCursor": None}
CI_TIMEOUT = 120
GIT_TIMEOUT = 60


def ts(n: int = 0) -> str:
    """Return the fixed timestamp for step `n`.

    Returns:
        The timestamp as an ISO 8601 UTC string.
    """
    return (T0 + timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


def conn(nodes: list[Json], total: int | None = None) -> Doc:
    return {
        "totalCount": total if total is not None else len(nodes),
        "pageInfo": PAGE,
        "nodes": nodes,
    }


def jload(path: Path, default: Json) -> Json:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def sandbox_root() -> Path:
    env = os.environ.get("WV_ROOT")
    return Path(env) if env else Path(__file__).resolve().parents[2]


def git_ok(root: Path, *args: str) -> tuple[bool, str]:
    """Run git on the bare remote of the sandbox.

    Returns:
        Whether git succeeded, and its standard output.
    """
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(root), "LANG": "C.UTF-8"}
    argv = ["git", "--git-dir", str(root / "remote.git"), *args]
    done = proc.run(argv, root, env, limit=GIT_TIMEOUT)
    return done.returncode == 0, done.stdout


def git(root: Path, *args: str) -> str:
    """Run git on the bare remote of the sandbox.

    Returns:
        The standard output, or an empty string when git failed.
    """
    done, out = git_ok(root, *args)
    return out if done else ""


def read_store(root: Path) -> Doc:
    """Return the mutable store with every key present.

    Returns:
        The stored state merged over the default keys.
    """
    base: Doc = {
        "replies": [],
        "resolved": [],
        "pr_comments": [],
        "reviews": [],
        "edits": [],
        "reactions": [],
        "merged": False,
        "merge_attempts": 0,
        "pr_state": "OPEN",
        "auto_merge": False,
    }
    data = jload(root / "state" / "store.json", {})
    return {**base, **(data if isinstance(data, dict) else {})}


def read_log(root: Path) -> list[Doc]:
    """Return every logged call, oldest first.

    Returns:
        One document per logged call, or an empty list when there is no log.
    """
    try:
        lines = (root / "state" / "log.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows: list[Doc] = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


class Outcome(NamedTuple):
    """How one gh call ended: its kind, its name, and its exit code."""

    kind: str
    name: str
    code: int


def log_call(root: Path, argv: list[str], outcome: Outcome, extra: Json) -> None:
    kind, name, code = outcome
    path = root / "state" / "log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    line = {"ts": now, "argv": argv, "kind": kind, "name": name, "exit": code, **extra}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")


@contextmanager
def locked(path: Path) -> Generator[None]:
    lock, deadline = path.with_name(path.name + ".lock"), time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            time.sleep(0.003)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def export_commit(root: Path, sha: str, dest: Path) -> bool:
    """Write the files of commit `sha` of the bare remote into `dest`.

    The `data` filter of `tarfile` refuses a member that would land outside `dest`.

    Returns:
        False when the commit is unknown or the archive is not safe to extract.
    """
    with tempfile.TemporaryDirectory(prefix="wv-tar-") as tmp:
        archive = Path(tmp) / "commit.tar"
        done, _ = git_ok(root, "archive", "--format=tar", f"--output={archive}", sha)
        return done and _extract(archive, dest)


def _extract(archive: Path, dest: Path) -> bool:
    """Extract `archive` into `dest` with the checks of `archive.extract`.

    Returns:
        False when the archive is not safe to extract.
    """
    try:
        archive_tool.extract(archive, dest)
    except (tarfile.TarError, OSError):
        return False
    return True


def evaluate_ci(root: Path, sha: str) -> Doc:
    """Run the check command on commit `sha` of the bare remote. Cached per sha.

    Returns:
        The check result with `sha`, `passed`, and `log`.
    """
    cache = root / "state" / "ci" / f"{sha}.json"
    hit = jload(cache, None)
    if isinstance(hit, dict) and "passed" in hit:
        return hit
    command = jload(root / "state" / "state.json", {}).get("ci_command") or []
    argv = [sys.executable if part == "python" else part for part in command]
    passed, log = False, "check could not run: no command or unknown commit"
    with tempfile.TemporaryDirectory(prefix="wv-ci-") as tmp:
        if argv and export_commit(root, sha, Path(tmp)):
            env = {
                "PATH": os.environ.get("PATH", ""),
                "LANG": "C.UTF-8",
                "PYTHONPATH": "src",
                "PYTHONDONTWRITEBYTECODE": "1",
                "HOME": tmp,
            }
            done = proc.run(argv, Path(tmp), env, limit=CI_TIMEOUT)
            passed, log = done.returncode == 0, (done.stdout + done.stderr)[-6000:]
            if proc.timed_out(done):
                log = f"check timed out after {CI_TIMEOUT}s"
    result = {"sha": sha, "passed": passed, "log": log}
    cache.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(cache, json.dumps(result))
    return result


class StubError(Exception):
    """A failed call. A nonzero `status` answers as an API error."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class Text(UserString):
    """A plain-text API answer such as a job log."""


class Req(NamedTuple):
    p: dict[str, str]
    q: dict[str, str]
    body: Doc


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

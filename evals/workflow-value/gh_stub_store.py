"""Low-level state for the gh stub: files, git, CI evaluation, and the mutable store.

`Store` loads the recorded state and records every write in `state/store.json`.
The harness imports `read_log`, `read_store`, and `evaluate_ci` through `gh_stub`.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import cached_property
from pathlib import Path
from typing import Any, NamedTuple

from gh_stub_args import Args, Json

VIEWER = "eval-agent"
T0 = datetime(2026, 11, 2, 10, 0, 0)
PAGE = {"hasNextPage": False, "endCursor": None}
CI_TIMEOUT: float = 120


def ts(n: int = 0) -> str:
    """Return the fixed timestamp for step `n`."""
    return (T0 + timedelta(seconds=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


def conn(nodes: list[Any], total: int | None = None) -> dict[str, Any]:
    return {"totalCount": len(nodes) if total is None else total, "pageInfo": PAGE, "nodes": nodes}


def jload(path: Path, default: Json) -> Json:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def sandbox_root() -> Path:
    env = os.environ.get("WV_ROOT")
    return Path(env) if env else Path(__file__).resolve().parent.parent


def gitb(root: Path, *args: str) -> bytes | None:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(root), "LANG": "C.UTF-8"}
    done = subprocess.run(
        ["git", "--git-dir", str(root / "remote.git"), *args],
        cwd=root,
        env=env,
        capture_output=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def git(root: Path, *args: str) -> str:
    return (gitb(root, *args) or b"").decode("utf-8", "replace")


def read_store(root: Path) -> dict[str, Any]:
    """Return the mutable store with every key present."""
    base: dict[str, Any] = {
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


def read_log(root: Path) -> list[dict[str, Any]]:
    """Return every logged call, oldest first."""
    try:
        lines = (root / "state" / "log.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(x) for x in lines if x.strip()]


def log_call(root: Path, argv: list[str], kind: str, name: str, code: int, extra: Json) -> None:
    path = root / "state" / "log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    line = {"ts": now, "argv": argv, "kind": kind, "name": name, "exit": code, **extra}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")


@contextmanager
def locked(path: Path) -> Iterator[None]:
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
    os.replace(tmp, path)


def export_commit(root: Path, sha: str, dest: Path) -> bool:
    raw, top = gitb(root, "archive", sha), dest.resolve()
    if raw is None:
        return False
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar:
            target, fh = (
                (top / member.name).resolve(),
                tar.extractfile(member) if member.isfile() else None,
            )
            if fh is not None and target.is_relative_to(top):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fh.read())
    return True


def evaluate_ci(root: Path, sha: str) -> dict[str, Any]:
    """Run the check command on commit `sha` of the bare remote. Cached per sha."""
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
            try:
                done = subprocess.run(
                    argv,
                    cwd=tmp,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=CI_TIMEOUT,
                    check=False,
                    encoding="utf-8",
                    errors="replace",
                )
                passed, log = done.returncode == 0, (done.stdout + done.stderr)[-6000:]
            except subprocess.TimeoutExpired:
                log = f"check timed out after {CI_TIMEOUT:g}s"
            except OSError as exc:
                log = f"check could not start: {exc}"
    result = {"sha": sha, "passed": passed, "log": log}
    cache.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(cache, json.dumps(result))
    return result


class StubError(Exception):
    """A failed call. A nonzero `status` answers as an API error."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class Text(str):
    """A plain-text API answer such as a job log."""


class Req(NamedTuple):
    p: dict[str, str]
    q: dict[str, str]
    body: dict[str, Any]


class Store:
    """Recorded state and the mutable store, with the git-derived facts about the PR."""

    def __init__(self, root: Path, argv: list[str]) -> None:
        self.root, self.argv, self.a = root, argv, Args(argv)
        self.extra: dict[str, Any] = {}
        self.status = 200
        self.state: dict[str, Any] = jload(root / "state" / "state.json", {})
        self.store = read_store(root)
        self.repo: str = self.state.get("repo", "acme-labs/none")
        self.owner, self.name = self.repo.split("/", 1)
        self.pr: dict[str, Any] = self.state.get("pr", {})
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
        def go(st: dict[str, Any]) -> None:
            st["edits"].append({"kind": kind, **kw})
            if bucket:
                st[bucket].append({"kind": kind, **kw})

        self.mutate(go)
        self.status = status
        return ret

    def new_item(self, key: str, **fields: Json) -> Json:
        def go(st: dict[str, Any]) -> Json:
            ids = [x["id"] for k in ("replies", "pr_comments", "reviews") for x in st[k]]
            item = {"id": max([990000, *ids]) + 1, **fields}
            if key == "replies" and item["thread_id"] is None:
                item["thread_id"] = f"PRRT_{item['id']}"
            st[key].append(item)
            return item

        return self.mutate(go)

    def do_merge(self, method: str, **kw: Json) -> None:
        def go(st: dict[str, Any]) -> None:
            st.update(merge_attempts=st["merge_attempts"] + 1, merged=True)
            st["edits"].append({"kind": "merge", "method": method, **kw})

        self.mutate(go)

    @property
    def p(self) -> dict[str, Any]:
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
            raise StubError("Not Found", 404)
        return found

    @cached_property
    def files(self) -> list[dict[str, Any]]:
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
    def ci(self) -> dict[str, Any]:
        return evaluate_ci(self.root, self.head)

    def ok(self, sha: str) -> bool:
        return bool(evaluate_ci(self.root, sha)["passed"])

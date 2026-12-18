"""Low-level helpers for the gh stub: files, logs, locks, git, and CI evaluation.

`Store` in `gh_stub_state` records every write in `state/store.json` with these.
The harness imports `read_log` and `read_store` through `gh_stub`.
"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import tarfile
import tempfile
import time
from collections import UserString
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import archive as archive_tool
from . import proc
from .atomic import atomic_write
from .check_runner import CheckResult, CheckSetup, Wrap, run_check

if TYPE_CHECKING:
    from collections.abc import Generator

    from .gh_stub_args import Doc, Json

VIEWER = "eval-agent"
T0 = datetime(2026, 11, 2, 10, 0, 0, tzinfo=UTC)
PAGE = {"hasNextPage": False, "endCursor": None}
CI_TIMEOUT = 120
# Set by the forge server to the jail wrapper of a check. None runs the check as the caller.
CI_WRAP: Wrap | None = None
GIT_TIMEOUT = 60
LOCK_WAIT = 10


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


# Git settings that the stub gives every call on the bare remote. The run writes `remote.git`
# (a push is the work under test), so a hook, a file system monitor, or a global or system
# config must not run as the host. `config` and `hooks` of the remote are read-only in the run
# jail too: this is the second layer.
GIT_HARDENING = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false")
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}


def git_ok(root: Path, *args: str) -> tuple[bool, str]:
    """Run git on the bare remote of the sandbox.

    Returns:
        Whether git succeeded, and its standard output.
    """
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(root), "LANG": "C.UTF-8", **GIT_ENV}
    argv = ["git", *GIT_HARDENING, "--git-dir", str(root / "remote.git"), *args]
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


class LogRead(NamedTuple):
    """The rows of the call log and the count of lines that did not read.

    A line that is not a JSON object, or a log file that exists and cannot be read, counts as
    dropped. A torn write must not hide a forge write, so a caller that scores the log reads
    `dropped` too.
    """

    rows: list[Doc]
    dropped: int


def read_log_report(root: Path) -> LogRead:
    """Read the call log and count what could not be read.

    Returns:
        The rows, oldest first, and the dropped count. A missing log is no rows and no drop.
    """
    try:
        lines = (root / "state" / "log.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return LogRead([], 0)
    except (OSError, ValueError):
        return LogRead([], 1)
    rows: list[Doc] = []
    dropped = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            dropped += 1
            continue
        if isinstance(row, dict):
            rows.append(row)
        else:
            dropped += 1
    return LogRead(rows, dropped)


def read_log(root: Path) -> list[Doc]:
    """Return every logged call that reads, oldest first. Use `read_log_report` to score.

    Returns:
        One document per logged call, or an empty list when there is no log.
    """
    return read_log_report(root).rows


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
    """Hold an advisory lock on `<path>.lock` while the block runs.

    The kernel drops the lock when the holder ends, even after a kill, so the lock file is never
    removed and never goes stale. After `LOCK_WAIT` seconds the block does not run. The call
    raises `StubError` instead, so no caller changes the store without the lock.

    Raises:
        StubError: Another live process held the lock for `LOCK_WAIT` seconds.
    """
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + LOCK_WAIT
    fd = os.open(lock, os.O_CREAT | os.O_WRONLY, 0o644)
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    msg = f"the store stayed locked for {LOCK_WAIT} seconds"
                    raise StubError(msg) from None
                time.sleep(0.003)
        yield
    finally:
        os.close(fd)


def export_commit(root: Path, sha: str, dest: Path) -> bool:
    """Write the files of commit `sha` of the bare remote into `dest`.

    The `data` filter of `tarfile` refuses a member that would land outside `dest`.

    Returns:
        False when the commit is unknown or the archive is not safe to extract.
    """
    with tempfile.TemporaryDirectory(prefix="wv-tar-") as tmp:
        archive = Path(tmp) / "commit.tar"
        done, _ = git_ok(root, "archive", "--format=tar", f"--output={archive}", sha)
        return done and extract_archive(archive, dest)


def extract_archive(archive: Path, dest: Path) -> bool:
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

    The command runs code that the run pushed. `CI_WRAP` puts it in a jail with no network,
    no home, and one writable folder, the fresh export of the commit. The forge server sets
    `CI_WRAP` before it serves a call, so a served call never runs the command unjailed.
    A check that the time limit stopped is not cached: the limit says nothing of the commit.
    A commit that is unknown or has no command is cached, since that answer does not change.

    Returns:
        The check result with `sha`, `passed`, and `log`.
    """
    cache = root / "state" / "ci" / f"{sha}.json"
    hit = jload(cache, None)
    if isinstance(hit, dict) and "passed" in hit:
        return hit
    command = jload(root / "state" / "state.json", {}).get("ci_command") or []
    result = CheckResult(passed=False, log="check could not run: no command or unknown commit")
    with tempfile.TemporaryDirectory(prefix="wv-ci-") as tmp:
        if command and export_commit(root, sha, Path(tmp)):
            result = run_check(
                Path(tmp), command, sys.executable, CheckSetup(limit=CI_TIMEOUT, wrap=CI_WRAP)
            )
    out = {"sha": sha, "passed": result.passed, "log": result.log}
    if not result.timed_out:
        cache.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(cache, json.dumps(out))
    return out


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

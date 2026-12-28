"""What the host does with a worker's files: make them, and read them back.

The worker owned its workspace, so nothing in there is trusted. No git command
runs in it, and no symlink of it is followed.
"""

from __future__ import annotations

import asyncio
import base64
import os
import shutil
import signal
import socket
import stat
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.sandbox import CradleError, host_environment
from scripts.oneshot_cases.sandbox import (
    SKIPPED_FOLDERS,
    borrow_history,
    fresh_history,
    git,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence
    from types import FrameType

    from scripts.cradle.record import Record
    from scripts.cradle.scenario import Scenario

GIT_TIMEOUT_SECONDS = 180.0
#: How long the last output may take to arrive after a command ends.
DRAIN_SECONDS = 30.0
#: How often a command that runs is checked for a Ctrl+C.
STOP_CHECK_SECONDS = 0.2
CHUNK = 65536
#: The log of a long run is a few MB. The host reads it whole.
MAX_OUTPUT_BYTES = 256 * 1024 * 1024
#: A name such as ``GIT~1`` is odd and harmless here, and git refuses it without these.
ANY_NAME = ("-c", "core.protectNTFS=false", "-c", "core.protectHFS=false")
NO_EXTRA: Mapping[str, str] = MappingProxyType({})


class Finished(NamedTuple):
    """How the process ended. No exit code means that the time ran out.

    ``fault`` says why the host does not have all of the output.
    """

    code: int | None
    stream: bytes
    stderr: str
    wall_seconds: float
    fault: str = ""


@contextmanager
def copied_to(path: Path, faults: list[str]) -> Generator[socket.socket]:
    """Copy what comes in on a socket to a file, until the last writer closes it.

    A process can open a file or a pipe of another process again through ``/proc``,
    and then change or take what that process wrote. A socket cannot be opened so.
    When the copy fails, the writer gets an error too and does not wait for a reader.

    Yields:
        The end to write to.
    """
    ours, theirs = socket.socketpair()

    def copy() -> None:
        room = MAX_OUTPUT_BYTES
        try:
            with path.open("wb") as out:
                while (chunk := ours.recv(CHUNK)) and (room := room - len(chunk)) >= 0:
                    out.write(chunk)
            if room < 0:
                faults.append(f"the {path.name} is longer than {MAX_OUTPUT_BYTES} bytes")
        except OSError as exc:
            faults.append(f"the host could not write the {path.name}: {type(exc).__name__}")
        with suppress(OSError):
            ours.shutdown(socket.SHUT_RDWR)

    reader = threading.Thread(target=copy, daemon=True)
    reader.start()
    try:
        yield theirs
    finally:
        theirs.close()
        reader.join(DRAIN_SECONDS)
        if reader.is_alive():
            faults.append(f"the {path.name} did not end")
        ours.close()


class Setup(NamedTuple):
    """Where a command runs, and the open files that it reads and writes."""

    folder: Path
    env: Mapping[str, str]
    stdin: int
    stdout: int
    stderr: int


class Limit(NamedTuple):
    """When the host stops a command: after some time, or when ``stop`` is set."""

    seconds: float
    stop: threading.Event | None = None

    def reached(self) -> bool:
        """
        Returns:
            Whether somebody asked for the stop.
        """
        return self.stop is not None and self.stop.is_set()


@contextmanager
def held_interrupt() -> Generator[threading.Event]:
    """Turn the first Ctrl+C into a flag, so a paid run can still write its record.

    A second Ctrl+C stops the command at once. A shell makes a command in the background
    ignore Ctrl+C, and that stays so.

    Yields:
        The flag.
    """
    stop = threading.Event()

    def press(*_: int | FrameType | None) -> None:
        if stop.is_set():
            raise KeyboardInterrupt
        stop.set()

    before = signal.getsignal(signal.SIGINT)
    if before != signal.SIG_IGN:
        signal.signal(signal.SIGINT, press)
    try:
        yield stop
    finally:
        signal.signal(signal.SIGINT, before)


async def _wait_for(command: Sequence[str], limit: Limit, setup: Setup) -> int | None:
    """Run a command to its end or to its limit.

    Returns:
        The exit code, or None when the host stopped the command.
    """
    if limit.reached():
        return None
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=setup.stdin,
        stdout=setup.stdout,
        stderr=setup.stderr,
        cwd=setup.folder,
        env=setup.env,
        # A Ctrl+C in a terminal goes to the whole session. Only this process may get it.
        start_new_session=True,
    )
    end = asyncio.ensure_future(process.wait())
    late = time.monotonic() + limit.seconds
    try:
        while not (end.done() or limit.reached()) and (left := late - time.monotonic()) > 0:
            await asyncio.wait({end}, timeout=min(left, STOP_CHECK_SECONDS))
        return end.result() if end.done() else None
    finally:
        # A second Ctrl+C comes this way too, and nothing else would stop the command.
        if process.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            await end


def launch(
    argv: Sequence[str],
    brief: str,
    folder: Path,
    limit: Limit,
    extra: Mapping[str, str] = NO_EXTRA,
) -> Finished:
    """Run a host command with its input and its output in files of ``folder``.

    The output is on disk as it comes, so a killed run keeps what it wrote. A command
    that ``limit.stop`` ended has a fault.

    Returns:
        How the command ended.

    Raises:
        CradleError: The command could not start.
    """
    given, said, warned = (folder / name for name in ("brief", "stdout", "stderr"))
    given.write_text(brief, encoding="utf-8")
    for path in (said, warned):
        path.touch()
    faults: list[str] = []
    env = host_environment() | dict(extra)
    started = time.monotonic()
    with (
        given.open("rb") as stdin,
        copied_to(said, faults) as out,
        copied_to(warned, faults) as err,
    ):
        setup = Setup(folder, env, *(end.fileno() for end in (stdin, out, err)))
        try:
            code = asyncio.run(_wait_for(argv, limit, setup))
        except OSError as exc:
            message = f"{argv[0]} did not start: {type(exc).__name__}"
            raise CradleError(message) from exc
        if limit.reached():
            faults.append("Ctrl+C stopped the run")
    wall = round(time.monotonic() - started, 1)
    stderr = warned.read_text("utf-8", "replace")
    return Finished(code, said.read_bytes(), stderr, wall, "; ".join(faults))


def export_files(repo: Path, sha: str, tree: Path) -> None:
    """Write every file of a commit, with no git metadata.

    ``git archive`` would leave out ``.gitignore``, which this repository marks
    ``export-ignore``, and a worker copy would then commit its caches.
    """
    tree.mkdir(parents=True)
    index = {"GIT_INDEX_FILE": str(tree.with_name(f"{tree.name}.index"))}
    own_git(repo, "read-tree", sha, extra=index)
    own_git(repo, "checkout-index", "--all", f"--prefix={tree}/", extra=index)


def prepare(repo: Path, scenario: Scenario, workspace: Path) -> None:
    """Write the launch base with a one-commit history that holds no later fix.

    Raises:
        CradleError: The new tree is not the tree of the launch base.
    """
    export_files(repo, scenario.base_sha, workspace)
    fresh_history(workspace)
    want = own_git(repo, "rev-parse", f"{scenario.base_sha}^{{tree}}")
    if own_git(workspace, "rev-parse", "HEAD^{tree}") != want:
        message = f"the exported tree is not the tree of {scenario.base_sha}"
        raise CradleError(message)
    git(workspace, "branch", "-M", "main")
    git(workspace, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(workspace, "config", "user.name", "factory-worker")
    git(workspace, "config", "user.email", "factory-worker@example.invalid")
    git(workspace, "remote", "add", "origin", f"https://github.com/{scenario.repo}.git")


def own_git(tree: Path, *args: str, extra: Mapping[str, str] = NO_EXTRA) -> bytes:
    """Run git with no user or system config, since the worker chose the attributes.

    Returns:
        The stdout, byte for byte.

    Raises:
        CradleError: The command failed, or its output is not whole.
    """
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **extra}
    with tempfile.TemporaryDirectory(prefix="cradle-git-") as folder:
        done = launch(
            ["git", *ANY_NAME, "-C", str(tree), *args],
            "",
            Path(folder),
            Limit(GIT_TIMEOUT_SECONDS),
            env,
        )
    if done.code != 0:
        message = f"git {args[0]} exited {done.code}: {done.stderr[-300:]}"
        raise CradleError(message)
    if done.fault:
        message = f"git {args[0]}: {done.fault}"
        raise CradleError(message)
    return done.stream


def unlock(tree: Path) -> None:
    """Make every file readable. A worker can take that right away, and hide its work."""
    left = [tree]
    while left:
        folder = left.pop()
        folder.chmod(0o700)
        for path in folder.iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                left.append(path)
            elif stat.S_ISREG(mode) and not mode & stat.S_IRUSR:
                path.chmod(stat.S_IMODE(mode) | 0o600)


def entries(root: Path) -> dict[str, Path]:
    """Find what git would store. No symlink is followed, and no ``.git`` is read.

    Returns:
        Every regular file and every symlink under ``root``.
    """
    found: dict[str, Path] = {}
    left = [root]
    while left:
        for path in left.pop().iterdir():
            mode = path.lstat().st_mode
            if path.name.lower() in SKIPPED_FOLDERS:
                continue
            if stat.S_ISDIR(mode):
                left.append(path)
            elif stat.S_ISREG(mode) or stat.S_ISLNK(mode):
                found[path.relative_to(root).as_posix()] = path
    return found


def clear_spot(tree: Path, path: str) -> Path:
    """Make a place in ``tree`` free, through no symlink of the tree.

    What is in the way goes: a worker can turn a folder into a file, or a symlink
    into a folder.

    Returns:
        The free place.
    """
    spot = tree
    *folders, name = Path(path).parts
    for folder in folders:
        spot /= folder
        if spot.is_symlink() or not spot.is_dir():
            spot.unlink(missing_ok=True)
            spot.mkdir()
    spot /= name
    if spot.is_dir() and not spot.is_symlink():
        shutil.rmtree(spot)
    spot.unlink(missing_ok=True)
    return spot


def put_entry(held: Path, tree: Path, path: str) -> None:
    """Copy a file or a symlink to a place in ``tree``."""
    spot = clear_spot(tree, path)
    if held.is_symlink():
        spot.symlink_to(held.readlink())
    else:
        shutil.copy(held, spot)


def collect_result(repo: Path, base_sha: str, workspace: Path, scratch: Path) -> Record:
    """Compare the workspace with the launch base in a repository of the host's own.

    The worker owned the workspace, its ``.git`` included, so no git command runs
    there: a planted config would run on the host. Files that the ignore rules
    cover are left out. The files move, because a copy of a worker's caches can
    fill the disk after the run is paid for.

    Returns:
        The ``result`` part of a record.
    """
    tree = scratch / "result"
    tree.mkdir()
    borrow_history(repo, base_sha, tree)
    unlock(workspace)
    for path, held in entries(workspace).items():
        held.replace(clear_spot(tree, path))
    own_git(tree, "add", "-A")
    changes = ("diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv")
    raw = own_git(tree, *changes, "--binary", "HEAD")
    names = own_git(tree, *changes, "--name-only", "-z", "HEAD")
    try:
        diff, encoding = raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        diff, encoding = base64.b64encode(raw).decode("ascii"), "base64"
    return {
        "tree_sha": own_git(tree, "write-tree").decode("ascii").strip(),
        "diff": diff,
        "diff_encoding": encoding,
        "changed_paths": [name for name in names.decode("utf-8", "replace").split("\0") if name],
    }

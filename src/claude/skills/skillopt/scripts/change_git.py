"""Ask git which files a repository holds, for change_record.py.

The repository can name programs that git runs, and a hook can point git at
another repository. Each call here turns both off.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
from pathlib import Path
from tempfile import TemporaryFile
from typing import IO, NamedTuple

from change_text import refuse

GIT_TIMEOUT_SECONDS = 120
# A git hook exports these, and each one would point git at another repository.
_GIT_LOCATION = frozenset(
    {
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_WORK_TREE",
    }
)


class Files(NamedTuple):
    """What git knows about the working tree."""

    names: list[str]
    # Changed files, and files with an index flag that hides a change from git.
    uncommitted: frozenset[str]
    # Folders that git could not open, so it could not list their files.
    closed: list[str]


async def _run(command: list[str], env: dict[str, str], out: IO[bytes], err: IO[bytes]) -> int:
    # The outputs are files and not pipes: a child that keeps a pipe open would block the read.
    child = await asyncio.create_subprocess_exec(
        *command, stdin=asyncio.subprocess.DEVNULL, stdout=out, stderr=err, env=env
    )
    ended = asyncio.ensure_future(child.wait())
    await asyncio.wait({ended}, timeout=GIT_TIMEOUT_SECONDS)
    if not ended.done():
        with contextlib.suppress(ProcessLookupError):
            child.kill()
        await ended
        message = f"no answer in {GIT_TIMEOUT_SECONDS} seconds"
        raise OSError(message)
    return ended.result()


def _environment(blank: tuple[str, ...]) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _GIT_LOCATION}
    # Variables and not `-c`, because a key can hold an equals sign.
    given = env.get("GIT_CONFIG_COUNT") or "0"
    if not re.fullmatch(r"[0-9]{1,4}", given):
        refuse(f"GIT_CONFIG_COUNT is not a count: {given!r}")
    count = int(given)
    named = list(enumerate(blank, start=count))
    return {
        **env,
        **{f"GIT_CONFIG_KEY_{index}": key for index, key in named},
        **{
            f"GIT_CONFIG_VALUE_{index}": "false" if key.endswith(".required") else ""
            for index, key in named
        },
        "LC_ALL": "C",
        "GIT_OPTIONAL_LOCKS": "0",
        # A missing object makes git fetch, by a program that the repository can name.
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_CONFIG_COUNT": str(count + len(blank)),
    }


def _git(
    repo: Path, *args: str, no_match: bool = False, blank: tuple[str, ...] = ()
) -> tuple[str, str]:
    # The two outputs of git. `no_match` accepts exit 1 with no error text.
    # `blank` names config keys to empty.
    env = _environment(blank)
    # The repository can name a program in core.fsmonitor, and git would run it.
    command = ["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args]
    try:
        with TemporaryFile() as out, TemporaryFile() as err:
            code = asyncio.run(_run(command, env, out, err))
            out.seek(0)
            err.seek(0)
            listed, warnings = out.read(), err.read()
    except OSError as exc:
        refuse(f"git {args[0]} failed in {repo}: {exc}", exc)
    detail = warnings.decode("utf-8", "replace").strip()
    if code == 1 and no_match and not detail:
        return "", ""
    if code:
        refuse(f"git {args[0]} failed in {repo}: {detail}")
    return listed.decode("utf-8", "surrogateescape"), warnings.decode("utf-8", "surrogateescape")


def _repository_filters(repo: Path) -> tuple[str, ...]:
    # The content filters that the repository's own config names. `git status`
    # runs a filter to compare a changed file. The user's global filters are the
    # user's choice. The ones in the repository can be anything.
    listed, _ = _git(
        repo,
        "config",
        "-z",
        "--show-scope",
        "--name-only",
        "--get-regexp",
        r"^filter\..*\.(clean|smudge|process)$",
        no_match=True,
    )
    fields = listed.split("\0")
    keys = {
        key
        for scope, key in zip(fields[::2], fields[1::2], strict=False)
        if scope in {"local", "worktree"}
    }
    blank = tuple(sorted(keys | {key.rpartition(".")[0] + ".required" for key in keys}))
    for key in sorted(keys):
        # Git before 2.31 ignores the variables that blank a key.
        if _git(repo, "config", "--get", key, blank=blank)[0].strip():
            refuse(f"this git cannot turn off {key}, so the check does not run")
    return blank


def list_files(repo: Path) -> Files:
    # Tracked files plus new files that git does not ignore.
    top = Path(_git(repo, "rev-parse", "--show-toplevel")[0].rstrip("\r\n")).resolve()
    if top != repo:
        # A sweep of one folder would call the whole repository clean.
        refuse(f"--repo must be the repository root: {top}")
    listed, warnings = _git(repo, "ls-files", "-v", "-z", "-co", "--exclude-standard")
    status, _ = _git(
        repo,
        "status",
        "--porcelain=v1",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignore-submodules=dirty",
        blank=_repository_filters(repo),
    )
    # Each entry is a one-letter tag, a space, and the name.
    entries = [(entry[0], entry[2:]) for entry in listed.split("\0") if entry]
    changed = {entry[3:] for entry in status.split("\0") if entry}
    # A small letter is assume-unchanged, and `S` is skip-worktree.
    hidden = {name for tag, name in entries if tag.islower() or tag == "S"}
    return Files(
        names=sorted({name for _, name in entries}),
        uncommitted=frozenset(changed | hidden),
        closed=[line for line in warnings.splitlines() if "could not open directory" in line],
    )

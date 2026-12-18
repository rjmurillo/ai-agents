"""The Codex rollout files of one sandbox that are safe to read on the host."""

from __future__ import annotations

import stat
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from pathlib import Path


class Rollouts(NamedTuple):
    """The Codex rollout files of one sandbox: the ones safe to read, and the count of the rest."""

    files: list[Path]
    unsafe: int


def _start_folder(root: Path) -> str:
    """Classify the folder where the walk starts, without following a link.

    Each component below `root` is read with `lstat`. A link, or a name that is not a
    folder, is `unsafe` even when the link points inside `root`: the run planted it.
    The part of `root` itself is not checked, because the harness made it.

    Returns:
        `absent` when a component does not exist, `unsafe` for a link or a non-folder,
        else `ok`.
    """
    here = root
    for part in ("codex-home", "sessions"):
        here = here / part
        try:
            mode = here.lstat().st_mode
        except FileNotFoundError:
            return "absent"
        except OSError:
            return "unsafe"
        if not stat.S_ISDIR(mode):
            return "unsafe"
    return "ok"


def rollout_files(root: Path) -> Rollouts:
    """List the Codex rollout files of the sandbox `root` that are safe to read on the host.

    The run can write `root/codex-home`, so a name that matches `rollout-*.jsonl` may be a
    symlink to a host file or a FIFO that blocks a reader with no limit, and any folder on
    the way may be a link too. A link at `codex-home` or `sessions` (a link that points
    inside `root` too) is counted as one unsafe name and the walk never starts. Below
    `sessions`, only a regular file whose real path is under `root` is safe.
    The other names are counted, so the record shows that the run planted them. A linked
    folder below `sessions` is counted too: the walk does not go into it, so a rollout
    in it is never read.

    Returns:
        The safe paths in path order, and the count of names that are not safe.
    """
    start = _start_folder(root)
    if start != "ok":
        return Rollouts([], 1 if start == "unsafe" else 0)
    real = root.resolve()
    found: list[Path] = []
    unsafe = 0
    sessions = root / "codex-home" / "sessions"
    unsafe += sum(1 for path in sessions.rglob("*") if path.is_symlink() and path.is_dir())
    for path in sorted(sessions.rglob("rollout-*.jsonl")):
        try:
            safe = stat.S_ISREG(path.lstat().st_mode) and path.resolve().is_relative_to(real)
        except OSError:
            safe = False
        if safe:
            found.append(path)
        else:
            unsafe += 1
    return Rollouts(found, unsafe)

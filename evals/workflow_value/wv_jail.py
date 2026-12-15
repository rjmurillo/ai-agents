"""The jail of a run: bubblewrap arguments, read-only binds, and the home check."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .wv_types import HarnessError

if TYPE_CHECKING:
    from .wv_arms import Launch
    from .wv_assets import Assets


class JailSpace(NamedTuple):
    """The folders a jailed run sees.

    `locked` names folders inside `writable` that the run can read and not change.
    """

    writable: Path | None = None
    chdir: Path | None = None
    home: Path | None = None
    locked: tuple[Path, ...] = ()


def _arm_binds(assets: Assets, arm: str) -> list[Path]:
    extra: dict[str, list[Path]] = {
        "base": [],
        "aa": [],
        "toolkit": [assets.export],
        "lean": [assets.lean_plugin.parent] if assets.lean_plugin else [],
    }
    if arm not in extra:
        msg = f"unknown arm {arm}"
        raise HarnessError(msg)
    return extra[arm]


def jail_binds(assets: Assets, arm: str) -> list[Path]:
    """Return the read-only paths a jailed run needs when they sit under the hidden home.

    Every arm gets the check interpreter, its venv, and the install folders of
    the two CLIs and of node. The toolkit arm also gets the export. The lean
    arm also gets the lean folder. No arm sees the plugin tree of another arm.
    The observer and a base run pass `base`.

    A bind that is the home folder, or a folder above it, would show the whole
    hidden home to the run, so it is refused. A tool at `~/bin/node` gives such
    a path.

    Returns:
        The sorted paths that exist.

    Raises:
        HarnessError: When a wanted path is the home folder or a folder above it.
    """
    wanted = [assets.venv_bin.parent, Path(assets.python).resolve().parent.parent]
    wanted += _arm_binds(assets, arm)
    for tool in ("claude", "codex", "node"):
        found = shutil.which(tool)
        if found:
            wanted += [Path(found).parent, Path(found).resolve().parent]
            if tool == "node":
                wanted.append(Path(found).resolve().parent.parent)
    home = Path.home().resolve()
    shows_home = sorted(str(path) for path in wanted if home.is_relative_to(path.resolve()))
    if shows_home:
        msg = f"a bind would show the hidden home {home}: {', '.join(shows_home)}"
        raise HarnessError(msg)
    return sorted({path for path in wanted if path.exists()})


def check_hidden(paths: list[Path]) -> None:
    """Refuse a path that the jail does not hide.

    The jail hides only the home folder. A repo, run folder, or cache outside
    it stays readable by the run.

    Raises:
        HarnessError: When a path is not under `Path.home()`.
    """
    home = Path.home().resolve()
    outside = [str(path) for path in paths if not path.resolve().is_relative_to(home)]
    if outside:
        msg = f"not under the hidden home {home}: {', '.join(outside)}"
        raise HarnessError(msg)


# Folders that hold the sockets of host services. A jailed run sees them empty.
# The paths are data, not temp files, so they are built from parts.
JAIL_HIDDEN = tuple(str(Path(os.sep, *parts)) for parts in (("tmp",), ("var", "tmp"), ("run",)))
# The one part of `/run` a run needs: the resolver file that `/etc/resolv.conf` points to.
JAIL_KEPT = ("/run/systemd/resolve",)


def jail_command(
    argv: list[str], binds: list[Path], space: JailSpace | None = None, *, network: bool = True
) -> list[str]:
    """Return `argv` wrapped in bubblewrap.

    The whole filesystem is read-only. The caller's home and every folder in
    `JAIL_HIDDEN` are replaced by empty ones, so the sockets of host services
    (a container engine, a virtual machine manager, a debugger pipe) are out of
    reach. This holds for sockets that have a path. An abstract unix socket (a name that
    starts with `@` and has no file) is not hidden when `network` is True, because the jail
    keeps the network namespace of the host then. `binds` show again, read-only, inside the hidden home. Only
    `space.writable` (and the new `/tmp`) accepts writes. Each folder in
    `space.locked` is mounted read-only after the writable folder, because a
    later mount wins. The jailed process gets its own session, so it has no
    controlling terminal.

    Returns:
        The wrapped command line.

    Raises:
        HarnessError: When `bwrap` is not on PATH.
    """
    space = space or JailSpace()
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        msg = "bubblewrap (`bwrap`) is not on PATH; a run needs it for isolation"
        raise HarnessError(msg)
    out = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for path in (str(space.home or Path.home()), *JAIL_HIDDEN):
        out += ["--tmpfs", path]
    for path in JAIL_KEPT:
        if Path(path).is_dir():
            out += ["--ro-bind", path, path]
    for bind in binds:
        out += ["--ro-bind", str(bind), str(bind)]
    if space.writable is not None:
        out += ["--bind", str(space.writable), str(space.writable)]
    for folder in space.locked:
        out += ["--ro-bind", str(folder), str(folder)]
    out += ["--new-session", "--die-with-parent"]
    out += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"]
    if not network:
        out.append("--unshare-net")
    out += ["--chdir", str(space.chdir or "/")]
    return [*out, "--", *argv]


def jail(launch: Launch, root: Path, binds: list[Path], home: Path | None = None) -> Launch:
    """Wrap a launch so that it can write only inside `root`. It keeps the network.

    The stand-in forge in `root/bin` stays read-only, so a run cannot change the
    program that answers `gh`.

    Returns:
        The launch with the jailed argv.
    """
    locked = tuple(path for path in (root / "bin",) if path.is_dir())
    space = JailSpace(writable=root, chdir=root / "work", home=home, locked=locked)
    return launch._replace(argv=jail_command(launch.argv, binds, space))

# taste-lint: ignore file-size, one jail command builder with its bind rules and refusals.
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

# The jail mounts a fresh tmpfs at /tmp, so these two folders are jail data, not host data.
# The relay and the forge server import them from here, so the jail imports neither module.
RELAY_JAIL_DIR = "/tmp/wv"
FORGE_JAIL_DIR = "/tmp/wv-forge"


class JailSpace(NamedTuple):
    """The folders a jailed run sees.

    `locked` names folders inside `writable` that the run can read and not change.
    `relay` names the host folder of the egress relay. The jail mounts it read-only at
    `RELAY_JAIL_DIR`, after the empty `/tmp`. `forge` names the host folder of the forge
    server socket. The jail mounts it read-only at `FORGE_JAIL_DIR`.
    """

    writable: Path | None = None
    chdir: Path | None = None
    home: Path | None = None
    locked: tuple[Path, ...] = ()
    relay: Path | None = None
    forge: Path | None = None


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


# A folder is a dedicated install prefix of a tool only when it sits this many folders below
# the hidden home. `~/.local` (1), `~/.cargo` (1), and `~/.local/share` (2) are shared by many
# tools. `~/.nvm/versions/node/v26` (4) and `~/.local/share/uv/python/cpython-3.14` (5) are not.
DEDICATED_DEPTH = 3
ELF_MAGIC = b"\x7fELF"


def is_elf(path: Path) -> bool:
    """Tell whether `path` is an ELF binary, which runs from one file with no folder beside it.

    Returns:
        True when the first bytes of the file are the ELF magic. False when the file cannot be read.
    """
    try:
        with path.open("rb") as handle:
            return handle.read(len(ELF_MAGIC)) == ELF_MAGIC
    except OSError:
        return False


def _masked_by(path: Path) -> str | None:
    """Name the masked folder that a bind of `path` would restore.

    A bind comes after the masks in the jail command. A bind at, below, or above a masked
    folder shows the host content of that folder again.

    Returns:
        The masked folder, or None when the bind leaves every mask in place.
    """
    real = path.resolve()
    return next(
        (
            masked
            for masked in JAIL_HIDDEN
            if real.is_relative_to(Path(masked).resolve())
            or Path(masked).resolve().is_relative_to(real)
        ),
        None,
    )


def _bind_refusal(path: Path, home: Path) -> str | None:
    """Return why a bind of `path` is unsafe, or None when it is safe.

    Returns:
        The reason: the bind shows the whole hidden home, or restores a masked folder.
    """
    real = path.resolve()
    if home.is_relative_to(real):
        return f"a bind would show the hidden home {home}: {path}"
    masked = _masked_by(path)
    return (
        f"a bind would restore the masked folder {masked}: {path}" if masked is not None else None
    )


def _dedicated_refusal(prefix: Path, home: Path, tool: str) -> str | None:
    """Return why `prefix` may not be bound whole for `tool`, or None when it may.

    A prefix below the hidden home is dedicated to one install only when it sits at least
    `DEDICATED_DEPTH` folders below the home. A shallower one (`~/.local`) holds the files
    of other tools, and binding it shows them to the run.

    Returns:
        The reason, or None when the prefix is outside the home or dedicated.
    """
    real = prefix.resolve()
    shared = real.is_relative_to(home) and len(real.relative_to(home).parts) < DEDICATED_DEPTH
    reason = f"{tool} needs its install prefix {prefix}, which is a shared folder of the hidden home {home}"
    return reason if shared else None


def _tool_binds(tool: str, home: Path) -> tuple[list[Path], list[str]]:
    """Return the narrowest binds that let `tool` run, and the reasons it cannot.

    An ELF binary runs from its own file, so only that file (and the link that names it) is
    bound. A script needs the folders beside it, so its install prefix is bound, and only
    when the prefix is dedicated (`bin/<tool>` inside a prefix of at least `DEDICATED_DEPTH`
    folders below the home).

    Returns:
        The paths to bind and the refusal reasons.
    """
    found = shutil.which(tool)
    if not found:
        return [], []
    link = Path(found)
    real = link.resolve()
    if is_elf(real):
        return [link, real], []
    prefix = link.parent.parent
    reason = _dedicated_refusal(prefix, home, tool)
    if reason is None and real.is_relative_to(home):
        reason = _script_refusal(link, real, prefix, tool)
    return ([] if reason else [prefix]), ([reason] if reason else [])


def _script_refusal(link: Path, real: Path, prefix: Path, tool: str) -> str | None:
    """Return why the script `tool` cannot be bound by its prefix, or None when it can.

    Returns:
        The reason, or None when the script can be bound by its prefix.
    """
    if link.parent.name != "bin":
        return f"{tool} at {link} is not in the bin folder of an install prefix"
    outside = not real.is_relative_to(prefix.resolve())
    return f"{tool} at {link} resolves to {real}, outside its prefix {prefix}" if outside else None


def _interpreter_binds(python: str, home: Path) -> tuple[list[Path], list[str]]:
    """Return the bind of the check interpreter prefix and the reasons it cannot be bound.

    The interpreter needs its standard library beside it, so the whole prefix is bound,
    and only when it is dedicated.

    Returns:
        The paths to bind and the refusal reasons.
    """
    prefix = Path(python).resolve().parent.parent
    reason = _dedicated_refusal(prefix, home, "the check interpreter")
    return ([] if reason else [prefix]), ([reason] if reason else [])


def jail_binds(assets: Assets, arm: str) -> list[Path]:
    """Return the read-only paths a jailed run needs when they sit under the hidden home.

    Every arm gets the check interpreter, its venv, and what the two CLIs and node need.
    The toolkit arm also gets the export. The lean arm also gets the lean folder. No arm
    sees the plugin tree of another arm. The observer and a base run pass `base`.

    A bind must not show the hidden home beyond the tool: a bind of the home, or of a
    folder above it, is refused. A bind must not restore a masked folder (`JAIL_HIDDEN`),
    so `/tmp/bin/node` is refused. The binary of an ELF tool binds as a file. The install
    prefix of a script (Codex) and of the interpreter binds whole, and only when it is
    dedicated (`DEDICATED_DEPTH`), so a flat `~/.local/bin/python3` is refused.

    Returns:
        The sorted paths that exist.

    Raises:
        HarnessError: When a wanted path is unsafe. The message names each one.
    """
    home = Path.home().resolve()
    wanted = [assets.venv_bin.parent, *_arm_binds(assets, arm)]
    problems: list[str] = []
    interpreter, reasons = _interpreter_binds(assets.python, home)
    wanted += interpreter
    problems += reasons
    for tool in ("claude", "codex", "node"):
        paths, reasons = _tool_binds(tool, home)
        wanted += paths
        problems += reasons
    problems += [reason for path in wanted if (reason := _bind_refusal(path, home))]
    if problems:
        raise HarnessError("; ".join(dict.fromkeys(problems)))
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


def jail_command(argv: list[str], binds: list[Path], space: JailSpace | None = None) -> list[str]:
    """Return `argv` wrapped in bubblewrap.

    The whole filesystem is read-only. The caller's home and every folder in
    `JAIL_HIDDEN` are replaced by empty ones, so the sockets of host services
    (a container engine, a virtual machine manager, a debugger pipe) are out of
    reach. This holds for sockets that have a path. An abstract unix socket (a name that
    starts with `@` and has no file) is out of reach too, because the jail always has its own
    network namespace (`--unshare-net`). `binds`
    show again, read-only, inside the hidden home. Only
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
    if space.relay is not None:
        out += ["--ro-bind", str(space.relay), RELAY_JAIL_DIR]
    if space.forge is not None:
        out += ["--ro-bind", str(space.forge), FORGE_JAIL_DIR]
    for bind in binds:
        out += ["--ro-bind", str(bind), str(bind)]
    if space.writable is not None:
        out += ["--bind", str(space.writable), str(space.writable)]
    for folder in space.locked:
        out += ["--ro-bind", str(folder), str(folder)]
    out += ["--new-session", "--die-with-parent"]
    out += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"]
    out.append("--unshare-net")
    out += ["--chdir", str(space.chdir or "/")]
    return [*out, "--", *argv]


# What the run may read and not change, inside its sandbox, beside `bin` (the forge program).
# `state` holds the call log, the store, and the CI cache, which the observer and the scorer
# read (ADR-132 rule 4.2). The bare remote is the work under test, so a push writes it. Its
# `config` and `hooks` stay read-only, because the host runs git on it. So do `info` and
# `objects/info`, which can name a second object store (`alternates`) or a graft.
LOCKED_NAMES = (
    "bin",
    "state",
    "remote.git/config",
    "remote.git/hooks",
    "remote.git/info",
    "remote.git/objects/info",
)


def locked_paths(root: Path) -> tuple[Path, ...]:
    """Return the paths of `root` that the run jail mounts read-only.

    Returns:
        The paths of `LOCKED_NAMES` that exist.
    """
    return tuple(path for name in LOCKED_NAMES if (path := root / name).exists())


def jail(launch: Launch, root: Path, binds: list[Path], home: Path | None = None) -> Launch:
    """Wrap a launch so that it can write only inside `root`. It has no network of its own.

    The jail has its own network namespace (`--unshare-net`) and no resolver. A launch with a
    relay plan (`launch.relay`) starts behind the in-jail launcher, which is the one route to
    the provider (ADR-132 rule 4.1). A launch with no plan has no route out. A launch with a
    forge plan (`launch.forge`) reaches the forge server through its socket. The jail holds
    no record of the forge: `state` and the `config` and `hooks` of the bare remote are
    read-only (`LOCKED_NAMES`), and the stand-in forge program in `root/bin` is too, so a run
    cannot change the program that answers `gh` or what the observer reads.

    Returns:
        The launch with the jailed argv.
    """
    plan = launch.relay
    space = JailSpace(
        writable=root,
        chdir=root / "work",
        home=home,
        locked=locked_paths(root),
        relay=plan.folder if plan else None,
        forge=launch.forge.folder if launch.forge else None,
    )
    argv = [*plan.prefix(), *launch.argv] if plan is not None else launch.argv
    return launch._replace(argv=jail_command(argv, binds, space))

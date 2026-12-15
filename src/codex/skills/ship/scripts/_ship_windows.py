"""Build a Windows command for a bare program name, such as ``az`` (``az.cmd``).

Without a shell, CreateProcess finds only ``.exe`` files, so ``run`` resolves
the name here. The lookup reads absolute ``PATH`` entries only, never the
current directory, so a checked-in ``az.cmd`` cannot stand in for the CLI.

A ``.cmd`` or ``.bat`` target runs through cmd.exe, which re-parses the
command line. Every argument is then double-quoted, which keeps ``&``, ``|``,
``<``, ``>``, and ``^`` literal. cmd.exe still expands ``%`` inside quotes,
and ``!`` when delayed expansion is on, so an argument holding one of those,
a quote, a line break, or a trailing backslash is refused rather than
rewritten. ``cmd_rewrites`` lets a caller refuse it before any push.

CreateProcess also searches the current directory before ``PATH`` for a bare
name. ``command`` refuses a name it cannot find, but a helper that spawns a
bare git itself still gets that search, so a ``git.exe`` committed at the
checkout root would run in place of git when a helper runs there. ``planted_programs`` finds those files so the
caller can refuse the checkout (CWE-427).
"""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

BATCH_SUFFIXES = (".cmd", ".bat")
# The programs the ship scripts spawn by bare name.
SPAWNED_PROGRAMS = ("git", "gh", "az")
_DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"
_BATCH_UNSAFE = re.compile(r'[%!"\r\n]|\\\Z')


def on_windows() -> bool:
    """Return whether this host is Windows; one seam for the callers and tests.

    Returns:
        True when ``os.name`` is ``nt``.
    """
    return os.name == "nt"


def cmd_rewrites(arg: str) -> bool:
    """Return whether cmd.exe could rewrite ``arg`` inside double quotes.

    Returns:
        True when ``arg`` holds a character that cmd.exe could rewrite.
    """
    return _BATCH_UNSAFE.search(arg) is not None


def _pathext_suffixes() -> list[str]:
    return [s for s in (os.environ.get("PATHEXT") or _DEFAULT_PATHEXT).split(";") if s]


def _planted_suffixes() -> list[str]:
    """PATHEXT plus ``.EXE``: CreateProcess appends ``.exe`` to a bare name whatever PATHEXT says.

    Returns:
        The suffix list, with ``.EXE`` added when PATHEXT lacks it.
    """
    suffixes = _pathext_suffixes()
    if not any(suffix.lower() == ".exe" for suffix in suffixes):
        suffixes.append(".EXE")
    return suffixes


def planted_programs(root: Path) -> list[str]:
    """Return the files in ``root`` named like a spawned program plus a run suffix.

    Each entry is ``<name><suffix>``, such as ``git.EXE``, for a name in
    ``SPAWNED_PROGRAMS``. The suffixes are PATHEXT plus ``.EXE``. An empty
    list means the root holds none.

    Returns:
        The planted file names, in spawned-program order.
    """
    return [
        name + suffix
        for name in SPAWNED_PROGRAMS
        for suffix in _planted_suffixes()
        if (root / (name + suffix)).is_file()
    ]


def find_program(name: str) -> str | None:
    """Return the first absolute PATH entry holding ``name`` with a run suffix.

    The suffixes are PATHEXT, then ``.EXE``: CreateProcess appends ``.exe``
    whatever PATHEXT says, so an installed ``git.exe`` is found either way.

    Returns:
        The path of the first match, or None when no PATH entry holds one.
    """
    suffixes = _planted_suffixes()
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry or not os.path.isabs(entry):
            continue
        for suffix in suffixes:
            candidate = os.path.join(entry, name + suffix)
            if os.path.isfile(candidate):
                return candidate
    return None


def command(argv: list[str]) -> list[str] | str | None:
    """Return what to pass to ``subprocess.Popen``, or None when cmd.exe would rewrite it.

    Off Windows, and for a name with a directory part, ``argv`` is unchanged.
    An unfound name raises FileNotFoundError, which ``run`` reports as 127: a
    bare name left to CreateProcess would search the current directory first.

    Returns:
        ``argv`` as is, the list with the program resolved, a quoted line for a batch file, or None
        when cmd.exe would rewrite an argument.

    Raises:
        FileNotFoundError: When a bare program name is not on ``PATH`` on Windows.
    """
    if not on_windows() or os.path.dirname(argv[0]):
        return argv
    found = find_program(argv[0])
    if found is None:
        raise FileNotFoundError(argv[0])
    if not found.lower().endswith(BATCH_SUFFIXES):
        return [found, *argv[1:]]
    if any(cmd_rewrites(arg) for arg in argv[1:]):
        return None
    return " ".join(f'"{part}"' for part in [found, *argv[1:]])

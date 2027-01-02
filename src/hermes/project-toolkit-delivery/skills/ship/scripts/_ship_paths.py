"""Scratch-directory guards for the ship scripts, and the mask of a saved log.

Every file a ship script writes or reads in the consumer's scratch directory
goes through these helpers. A symlinked component, or a scratch directory
that resolves outside the real repository root, is refused, never followed.

Stdlib only, Python 3.10 floor. ``_ship_common`` loads this file by path and
re-exports its names.
"""

from __future__ import annotations

import contextlib
import os
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

SCRATCH_REL = Path(".project-toolkit") / "scratch"
MAX_LOG_LINES = 20_000  # per stream, from the end, where a hook runner names the failure
_NAME_RE = r"(?i:key|secret|token|passw(?:or)?d|authorization|\\u00\w*)"
_BROAD_NAME_RE = r"(?i:creds|credentials?|webhook(?:[ _-]?ur[il])?)"
_NAME_END_RE = r"\\*[\"']?[ \t]*[:=]"


def _value_lines(name: str, line: str, first: str, *, prefix: str) -> str:
    """Build the pattern for a line with a credential ``name`` whose value goes on after the line.

    That is an open quote that closes after lines with no space in them, or a value that starts on
    the next line with deeper lines, which can hold a second name and its value. ``line`` is a
    check at the start of each later line, and a line that fails it ends the value. ``first`` is
    one more check, for a first value line that is not deeper than the name. ``prefix`` keeps the
    group names apart.

    Returns:
        The pattern. No two runs of spaces may touch in it: a long run would then take cubic time.
    """
    return (
        rf"(?=[^\n]*\n)(?=(?P<{prefix}indent>[ \t]*))[^\n]*{name}"
        rf"{_NAME_END_RE}[ \t]*(?:(?P<{prefix}quote>[\"'])[^\"'\n]*\n"
        rf"(?:{line}[ \t]*[^\s\"']*\n){{0,99}}{line}[ \t]*[^\s\"']*(?P={prefix}quote)"
        r"(?:(?<!\\[\"'])(?=[\s,;}\])]|\Z)|[^\n]*\n?)"  # a quote inside the value takes the line
        r"|(?:[|>][-+\d]*[ \t]*(?:#[^\n]*)?"
        r"|(?:[\"'(\[{\\]+[ \t]*)?(?:(?i:bearer|basic|token)[ \t]*)?)\n"
        rf"(?:(?:[ \t]*\n)*(?:(?=(?P={prefix}indent)[ \t])|{first}){line}[^\n]+(?:\n|\Z)"
        rf"(?:{line}(?P={prefix}indent)[ \t]+[^\n]+(?:\n|\Z)|[ \t]*\n)*)?)"
    )


_CHUNK_RE = re.compile(
    _value_lines(_NAME_RE, "", "", prefix="a")
    # These names are also headings. Their lines end before a name of the first kind. They start
    # with another of these names only if it is deeper, so any other one keeps its own value.
    + "|"
    + _value_lines(
        _BROAD_NAME_RE,
        rf"(?![^\n]*{_NAME_RE}{_NAME_END_RE})",
        # A name in a URL is a part of the value: after `://`, or after a `/`, `?`, or `&` if a `=`
        # follows it. A `=` with no value counts only after a `?` or `&`: after a path, the value is
        # on the next line.
        rf"(?!(?:[^\n]*[ \t])?(?:[^\s/?&]*?{_BROAD_NAME_RE}{_NAME_END_RE}"
        rf"|(?:(?!://)[^\s?&])*?{_BROAD_NAME_RE}=[ \t]*\n"
        rf"|(?:(?!://)\S)*?{_BROAD_NAME_RE}(?!=){_NAME_END_RE}))",
        prefix="b",
    )
    + r"|[^\n]*\n?"  # any other line
)


def scratch_dir(root: Path, *, create: bool = False) -> Path | None:
    """Return the real scratch directory under ``root``, or None when it is unsafe.

    Each component (``.project-toolkit`` and ``scratch``) must be a real
    directory, not a symlink, and the result must resolve under the real
    repository root. A symlinked component could point the confinement anchor
    anywhere on disk, so it is refused rather than followed.

    Returns:
        The resolved scratch directory, or None when it is unsafe.
    """
    try:
        real_root = root.resolve(strict=True)
        current = _scratch_components(real_root, create=create)
        if current is None:
            return None
        resolved = current.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    return resolved if resolved == real_root / SCRATCH_REL else None


def _scratch_components(real_root: Path, *, create: bool) -> Path | None:
    """Walk the scratch path below ``real_root``, one component at a time.

    Each component must be a real directory. With ``create`` set, a missing one is made.
    A filesystem error propagates to the caller.

    Returns:
        The scratch path, or None when a component is a symlink or not a directory.
    """
    current = real_root
    for part in SCRATCH_REL.parts:
        current /= part
        if current.is_symlink():
            return None
        if create and not current.exists():
            current.mkdir(mode=0o700)
        if not current.is_dir():
            return None
    return current


def _create_private(path: Path, text: str) -> bool:
    """Create ``path`` as a new owner-only file holding ``text``; False on any failure.

    Returns:
        True when the file was created and written.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        return False
    return True


def write_private(root: Path, prefix: str, suffix: str, text: str) -> Path | None:
    """Write ``text`` to a new owner-only file in the scratch directory.

    Returns:
        The path of the new file, or None when it could not be written.
    """
    directory = scratch_dir(root, create=True)
    if directory is None:
        return None
    path = directory / f"{prefix}-{uuid.uuid4().hex}{suffix}"
    return path if _create_private(path, text) else None


def mask_lines(text: str, redact: Callable[..., str]) -> str:
    """Redact about the last ``MAX_LOG_LINES`` lines of ``text`` for a scratch file, line by line.

    One mask of the whole text would take every line after an unclosed quote or bracket. A named
    value that starts on the next line goes with its name, and so do the deeper lines after it.
    After a name such as ``credentials``, they stop before a line that names a ``password``. Each
    such group counts as one line. A second pass over all lines covers a token that is split
    over two lines. The caller removes private keys first.

    Returns:
        The masked lines, after a marker when earlier lines were cut.
    """
    lines = [match[0] for match in _CHUNK_RE.finditer(text) if match[0]]
    cut = "[earlier output cut]\n" if len(lines) > MAX_LOG_LINES else ""
    masked = "".join(redact(line) for line in lines[-MAX_LOG_LINES:])
    return cut + redact(masked, redact_assignments=False)


def stored_int(root: Path, name: str, initial: int, *, store: bool = True) -> int | None:
    """Return the integer stored in scratch file ``name``, else ``initial``.

    A symlinked, unreadable, or corrupt file is not trusted. Read-only
    (``store`` false), the call then returns ``initial`` and leaves the file.
    With ``store`` true, it replaces that file, or creates a missing one,
    holding ``initial``, so later calls read the same value. It returns None
    when the value could not be stored, so a caller can fail closed.

    Returns:
        The stored or initial integer, or None when it could not be stored.
    """
    directory = scratch_dir(root, create=store)
    if directory is None:
        return None if store else initial
    path = directory / name
    if not path.is_symlink() and path.is_file():
        with contextlib.suppress(OSError, ValueError):
            return int(path.read_text(encoding="utf-8").strip())
    if not store:
        return initial
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()  # removes a link itself, never its target
    except OSError:
        return None
    return initial if _create_private(path, str(initial)) else None


def confine_body_file(raw: str, root: Path) -> Path | None:
    """Return the resolved body file when it is a regular file in the scratch dir.

    Returns:
        The resolved path, or None when ``raw`` is not a regular file in the scratch directory.
    """
    if not raw or raw.startswith(("-", "@")) or (scratch := scratch_dir(root)) is None:
        return None
    try:
        resolved = (root / raw).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    return resolved if scratch in resolved.parents and resolved.is_file() else None

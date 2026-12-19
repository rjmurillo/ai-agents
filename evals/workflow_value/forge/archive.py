"""Tar extraction for the harness and the stand-in forge."""

from __future__ import annotations

import tarfile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def checked_members(tar: tarfile.TarFile, dest: Path) -> list[tarfile.TarInfo]:
    """List the members of `tar` after a check that each one lands inside `dest`.

    Returns:
        Every member of the archive.

    Raises:
        tarfile.TarError: When a member name resolves to a path outside `dest`.
    """
    root = dest.resolve()
    members = tar.getmembers()
    for member in members:
        if not (root / member.name).resolve().is_relative_to(root):
            msg = f"member {member.name!r} is outside the destination"
            raise tarfile.TarError(msg)
    return members


def extract(archive: Path, dest: Path) -> None:
    """Extract a tar archive into `dest`.

    Two checks apply. `checked_members` refuses a member name that leaves
    `dest`. The `data` filter of `tarfile` then refuses links that leave
    `dest`, device files, and unsafe modes. A failed check, or a file that is
    not a tar archive, gives `tarfile.TarError`.
    """
    with tarfile.open(archive) as tar:
        tar.extractall(dest, members=checked_members(tar, dest), filter="data")

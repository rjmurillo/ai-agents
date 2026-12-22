"""Build the repository an agent works in, and record what the agent left.

The workspace has two commits and no remote: `main` holds the base tree and `work` holds the
draft tree. No later commit and no version of a file from the fix is in its object store.
"""

from __future__ import annotations

import os
import shutil
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value.wv_types import HarnessError
from .fd_cases import git

if TYPE_CHECKING:
    from pathlib import Path

    from .fd_cases import Case

BRANCH = "work"


class Change(NamedTuple):
    """The size of what an agent changed."""

    files: int
    lines: int


def _blobs(repo: Path, commit: str, paths: list[str]) -> set[str]:
    rows = git(repo, "ls-tree", "-r", commit, "--", *paths).splitlines()
    entries = [row.partition("\t")[0].split() for row in rows]
    return {sha for _mode, kind, sha in entries if kind == "blob"}


def gold_objects(repo: Path, case: Case) -> list[str]:
    """Return the fix commit and each file version that only the fix has.

    Returns:
        Object ids that must be absent from a workspace.
    """
    if case.fix == case.draft:
        return []
    changed = git(repo, "diff", "--name-only", "-z", "--no-renames", case.draft, case.fix).split(
        "\0"
    )
    paths = [path for path in changed if path]
    old = _blobs(repo, case.draft, ["."]) | _blobs(repo, case.base, ["."])
    return [case.fix, *sorted(_blobs(repo, case.fix, paths) - old)]


def present(work: Path, objects: list[str]) -> list[str]:
    """Name the objects that the store of `work` holds.

    Returns:
        The object ids found.
    """
    if not objects:
        return []
    lines = git(work, "cat-file", "--batch-check", stdin="\n".join(objects) + "\n").splitlines()
    return [line.split()[0] for line in lines if not line.endswith(" missing")]


def build(repo: Path, case: Case, root: Path) -> Path:
    """Create `root/work` with the base tree on `main` and the draft tree on `work`.

    Returns:
        The working folder.

    Raises:
        HarnessError: When a version of a file from the fix is in the object store.
    """
    work = root / "work"
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    source = str(repo.resolve())
    git(work, "fetch", "-q", "--no-tags", "--depth=1", source, case.base, case.draft)
    base = git(work, "commit-tree", f"{case.base}^{{tree}}", "-m", "Base").strip()
    draft = git(work, "commit-tree", f"{case.draft}^{{tree}}", "-p", base, "-m", "Draft").strip()
    git(work, "update-ref", "refs/heads/main", base)
    git(work, "update-ref", f"refs/heads/{BRANCH}", draft)
    git(work, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    for name in ("FETCH_HEAD", "shallow"):
        (work / ".git" / name).unlink(missing_ok=True)
    git(work, "reset", "-q", "--hard")
    git(work, "reflog", "expire", "--expire=now", "--all")
    git(work, "repack", "-q", "-a", "-d")
    git(work, "prune", "--expire=now")
    if leaked := present(work, gold_objects(repo, case)):
        msg = f"{case.id}: the workspace holds {len(leaked)} object(s) of the fix"
        raise HarnessError(msg)
    return work


def record(repo: Path, case: Case, work: Path, patch: Path) -> Change:
    """Write to `patch` the diff from the draft to the folder an agent left.

    The agent could write the `.git` folder of its workspace, so git runs here from a fresh
    store that the agent never saw. A commit the agent made counts, because the diff reads files.
    Git writes the patch itself, so no text decoding touches its bytes.

    Returns:
        The size of the change.

    Raises:
        HarnessError: When the agent put a link in place of the workspace. This runs outside the
            jail, so following it would copy files of the host into the patch.
    """
    if work.is_symlink() or not work.is_dir():
        msg = f"{case.id}: the agent replaced its workspace"
        raise HarnessError(msg)
    store = patch.parent / "record.git"
    store.mkdir(parents=True)
    try:
        git(store, "init", "-q", "--bare")
        git(store, "fetch", "-q", "--no-tags", "--depth=1", str(repo.resolve()), case.draft)
        view = (f"--git-dir={store}", f"--work-tree={work}")
        git(work, *view, "read-tree", case.draft)
        git(work, *view, "add", "-A")
        against = ("diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv")
        git(work, *view, *against, "--binary", f"--output={patch}", case.draft)
        stat = git(work, *view, *against, "--numstat", case.draft).splitlines()
    finally:
        shutil.rmtree(store, ignore_errors=True)
    counts = [part for row in stat for part in row.split("\t")[:2] if part.isdigit()]
    return Change(len(stat), sum(int(count) for count in counts))


def overlay(work: Path, rel: str, text: str) -> bool:
    """Write one grader file over the tree of an agent, never through a link it left.

    The path is checked before anything is made, because this runs outside the jail.

    Returns:
        False when the agent left something in the way: a link that leads out of `work`, a
        folder in place of the file, or a file in place of a folder.
    """
    target = work / rel
    folder = target.parent.resolve()
    if work.resolve() not in {folder, *folder.parents}:
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink() or target.is_file():
            target.unlink()
        handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except (FileExistsError, NotADirectoryError):
        return False
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
    return True
